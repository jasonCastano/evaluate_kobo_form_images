"""Kobo validation statuses of submissions and the changes made to them from the tool.

A *submission* is one filled-in form (one row of the Kobo Data table); its image records may
come from the main sheet and from repeat-group sheets of the export. Changes applied from the
tool are kept per *(form, data export)* pair under ``<evaluations>/validation/`` so they
survive restarts, while a newer export always starts from Kobo's current statuses.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from evaluate_kobo_form_images.evaluation import EvaluationStore, Verdict, _slug
from evaluate_kobo_form_images.kobo_export import ImageRecord

FILE_VERSION = 1
_CODE_PREFIX = "validation_status_"


class ValidationStatus(StrEnum):
    """Validation status of a Kobo submission (value = label shown in UI and reports)."""

    APPROVED = "Approved"
    NOT_APPROVED = "Not approved"
    ON_HOLD = "On hold"
    NONE = ""

    @property
    def code(self) -> str:
        """Kobo's internal code (``validation_status_approved`` ...), empty for NONE."""
        return _CODES[self]

    @property
    def display(self) -> str:
        """Label for the UI (``No status`` for NONE)."""
        return self.value or "No status"


_CODES = {
    ValidationStatus.APPROVED: f"{_CODE_PREFIX}approved",
    ValidationStatus.NOT_APPROVED: f"{_CODE_PREFIX}not_approved",
    ValidationStatus.ON_HOLD: f"{_CODE_PREFIX}on_hold",
    ValidationStatus.NONE: "",
}
_BY_NORMALIZED = {
    "approved": ValidationStatus.APPROVED,
    "notapproved": ValidationStatus.NOT_APPROVED,
    "onhold": ValidationStatus.ON_HOLD,
}
SETTABLE = (ValidationStatus.APPROVED, ValidationStatus.NOT_APPROVED, ValidationStatus.ON_HOLD)


def _normalize(text: str) -> str:
    compact = re.sub(r"[\s_-]+", "", text).casefold()
    return compact.removeprefix("validationstatus")


def parse_validation_status(text: str) -> tuple[ValidationStatus, str]:
    """Parse a label or code from an export; unknown text maps to NONE and is kept as raw."""
    raw = (text or "").strip()
    if not raw:
        return ValidationStatus.NONE, ""
    return _BY_NORMALIZED.get(_normalize(raw), ValidationStatus.NONE), raw


def status_from_label(text: str) -> ValidationStatus:
    """Return the status for a stored label (``""`` → NONE); raises ValueError if unknown."""
    status, raw = parse_validation_status(text)
    if raw and status is ValidationStatus.NONE:
        raise ValueError(f"Unknown validation status {text!r}.")
    return status


# --------------------------------------------------------------------------- submissions
def submission_key(record: ImageRecord) -> str:
    """Identify the submission of a record: Kobo id, else uuid, else the record itself."""
    if record.submission_id:
        return record.submission_id
    if record.submission_uuid:
        return f"uuid:{record.submission_uuid}"
    return f"record:{record.key}"


@dataclass
class Submission:
    """All image records of one Kobo submission, with its status from the export."""

    key: str
    submission_id: str
    records: list[ImageRecord] = field(default_factory=list)
    export_status: ValidationStatus = ValidationStatus.NONE
    export_raw: str = ""


def group_submissions(records: Iterable[ImageRecord]) -> dict[str, Submission]:
    """Group records by submission, keeping export order."""
    groups: dict[str, Submission] = {}
    for record in records:
        key = submission_key(record)
        submission = groups.get(key)
        if submission is None:
            submission = groups[key] = Submission(key=key, submission_id=record.submission_id)
        submission.records.append(record)
        if not submission.export_raw and record.validation_status.strip():
            submission.export_status, submission.export_raw = parse_validation_status(
                record.validation_status
            )
    return groups


# --------------------------------------------------------------------------- review state
@dataclass(frozen=True)
class ReviewState:
    """How far the evaluation of one submission's images has progressed."""

    total: int
    unevaluated: int
    invalid: list[ImageRecord]

    @property
    def complete(self) -> bool:
        """Every image has a Valid or Invalid evaluation."""
        return self.unevaluated == 0

    @property
    def fully_valid(self) -> bool:
        """Review complete and every image Valid."""
        return self.complete and not self.invalid


def review_state(submission: Submission, store: EvaluationStore) -> ReviewState:
    """Count unevaluated and Invalid images of a submission."""
    unevaluated = 0
    invalid: list[ImageRecord] = []
    for record in submission.records:
        evaluation = store.get(record.key)
        if evaluation is None:
            unevaluated += 1
        elif evaluation.verdict is Verdict.INVALID:
            invalid.append(record)
    return ReviewState(total=len(submission.records), unevaluated=unevaluated, invalid=invalid)


def allowed_statuses(current: ValidationStatus, review: ReviewState) -> list[ValidationStatus]:
    """Statuses that may be set: Approved only when fully valid; never the current one."""
    allowed: list[ValidationStatus] = []
    for status in SETTABLE:
        if status is current:
            continue
        if status is ValidationStatus.APPROVED and not review.fully_valid:
            continue
        allowed.append(status)
    return allowed


# --------------------------------------------------------------------------- status changes
@dataclass(frozen=True)
class StatusChange:
    """A validation status applied to one submission from the tool."""

    submission_id: str
    asset_uid: str
    server: str
    status: ValidationStatus
    previous: ValidationStatus
    kobo_user: str
    evaluator: str
    changed_at: str

    def __post_init__(self) -> None:
        if self.status not in SETTABLE:
            raise ValueError("A status change needs a status: Approved, Not approved or On hold.")
        if not self.submission_id:
            raise ValueError("A status change needs a submission id.")

    def to_dict(self) -> dict[str, str]:
        """Serialize with labels as status values."""
        return {
            "submission_id": self.submission_id,
            "asset_uid": self.asset_uid,
            "server": self.server,
            "status": self.status.value,
            "previous": self.previous.value,
            "kobo_user": self.kobo_user,
            "evaluator": self.evaluator,
            "changed_at": self.changed_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StatusChange:
        """Build from a stored entry; raises ValueError/KeyError/TypeError when malformed."""
        return cls(
            submission_id=str(data["submission_id"]),
            asset_uid=str(data.get("asset_uid", "")),
            server=str(data.get("server", "")),
            status=status_from_label(str(data["status"])),
            previous=status_from_label(str(data.get("previous", ""))),
            kobo_user=str(data.get("kobo_user", "")),
            evaluator=str(data.get("evaluator", "")),
            changed_at=str(data.get("changed_at", "")),
        )


def _timestamp() -> str:
    return datetime.now(UTC).strftime("%Y%m%d-%H%M%S")


class StatusChangeStore:
    """Validation status changes applied from the tool for one (form, data export) pair."""

    def __init__(self, directory: Path, form_file: str, data_file: str) -> None:
        name = f"{_slug(Path(form_file).stem)}__{_slug(Path(data_file).stem)}.json"
        self.path = directory / "validation" / name
        self.form_file = form_file
        self.data_file = data_file
        self.load_error: str | None = None
        self.backup_path: Path | None = None
        self._changes: dict[str, StatusChange] = {}
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(payload, dict) or payload.get("version") != FILE_VERSION:
                raise ValueError("unsupported file version")
            items = payload.get("changes", [])
            if not isinstance(items, list):
                raise ValueError("'changes' is not a list")
            for item in items:
                change = StatusChange.from_dict(item)
                self._changes[change.submission_id] = change
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            self._changes = {}
            self.load_error = f"The validation status file {self.path.name} is unreadable ({exc})."

    def get(self, submission_id: str) -> StatusChange | None:
        """Return the change applied to a submission, if any."""
        return self._changes.get(submission_id)

    def record(self, change: StatusChange) -> None:
        """Store (replace) the change of a submission and save atomically."""
        self._changes[change.submission_id] = change
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.load_error and self.path.exists():
            backup = self.path.with_name(f"{self.path.name}.unreadable-{_timestamp()}")
            self.path.replace(backup)
            self.backup_path = backup
            self.load_error = None
        payload = {
            "version": FILE_VERSION,
            "form_file": self.form_file,
            "data_file": self.data_file,
            "updated_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "changes": [item.to_dict() for item in self._changes.values()],
        }
        tmp = self.path.with_name(f"{self.path.name}.tmp")
        tmp.write_bytes(json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8"))
        os.replace(tmp, self.path)

    def effective_status(self, submission: Submission) -> ValidationStatus:
        """The status changed from the tool, else the status in the export."""
        change = self._changes.get(submission.submission_id) if submission.submission_id else None
        return change.status if change else submission.export_status
