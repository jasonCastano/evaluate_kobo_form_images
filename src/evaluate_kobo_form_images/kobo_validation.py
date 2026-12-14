"""Change the validation status of a Kobo submission (the only write the app makes to Kobo).

``PATCH <server>/api/v2/assets/<asset_uid>/data/<submission_id>/validation_status/`` with
``{"validation_status.uid": <code>}``, authenticated with the signed-in session's API key,
which is only ever sent to that session's own server (Constitution Principle IX).
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Protocol

import requests

from evaluate_kobo_form_images.kobo_auth import AuthError, KoboServer, KoboSession
from evaluate_kobo_form_images.kobo_export import ImageRecord
from evaluate_kobo_form_images.validation import SETTABLE, ValidationStatus

TIMEOUT_SECONDS = 30
_ASSET_IN_PATH = re.compile(r"/assets/([A-Za-z0-9]+)(?:/|$)")
_ASSET_IN_FRAGMENT = re.compile(r"#/forms/([A-Za-z0-9]+)")
_BARE_UID = re.compile(r"^[A-Za-z0-9]{6,}$")


class StatusUpdateErrorKind(StrEnum):
    """Why a validation status could not be changed."""

    NOT_SIGNED_IN = "not_signed_in"
    ACCESS_EXPIRED = "access_expired"
    NO_PERMISSION = "no_permission"
    NOT_FOUND = "not_found"
    REJECTED = "rejected"
    UNREACHABLE = "unreachable"
    UNEXPECTED = "unexpected"
    WRONG_SERVER = "wrong_server"
    NO_SUBMISSION_ID = "no_submission_id"
    NO_PROJECT = "no_project"


class StatusUpdateError(Exception):
    """A failed status change with a plain-English message; nothing was changed locally."""

    def __init__(self, kind: StatusUpdateErrorKind, message: str) -> None:
        super().__init__(message)
        self.kind = kind
        self.message = message


NOT_SIGNED_IN_MESSAGE = "Sign in to your Kobo account to change validation statuses."
EXPIRED_MESSAGE = "Your Kobo access expired or was revoked. Please sign in again."
NO_PERMISSION_MESSAGE = (
    "Your Kobo account cannot validate submissions of this project. Ask the project owner "
    "for the 'Validate submissions' permission."
)
NO_PROJECT_MESSAGE = (
    "This export does not identify the Kobo project. Paste the project link in 'Kobo project'."
)
NO_SUBMISSION_ID_MESSAGE = (
    "This submission has no Kobo submission id in the export; its status cannot be changed "
    "from the tool."
)


class HttpPatcher(Protocol):
    """The subset of ``requests.Session`` used here (lets tests inject a fake)."""

    def patch(
        self,
        url: str,
        *,
        headers: dict[str, str] | None = ...,
        json: Any = ...,
        timeout: float | None = ...,
    ) -> Any: ...


@dataclass(frozen=True)
class KoboProject:
    """A Kobo project (asset) on one server."""

    server: KoboServer
    asset_uid: str


def asset_uid_from_url(url: str) -> str | None:
    """Return the asset uid of a Kobo API URL (``/api/v2/assets/<uid>/...``), if any."""
    match = _ASSET_IN_PATH.search(url.split("?", 1)[0])
    return match.group(1) if match else None


def project_from_records(records: Iterable[ImageRecord]) -> KoboProject | None:
    """Identify the project from the first image link that carries an asset uid."""
    for record in records:
        uid = asset_uid_from_url(record.image_url)
        if uid:
            try:
                return KoboProject(server=KoboServer.from_url(record.image_url), asset_uid=uid)
            except AuthError:
                continue
    return None


def project_from_text(text: str, default_server: KoboServer | None) -> KoboProject:
    """Parse a pasted project link or bare uid.

    Raises:
        StatusUpdateError: ``NO_PROJECT`` when no project can be recognized.
    """
    value = text.strip()
    match = _ASSET_IN_FRAGMENT.search(value) or _ASSET_IN_PATH.search(value.split("?", 1)[0])
    if match and "://" in value:
        try:
            return KoboProject(server=KoboServer.from_url(value), asset_uid=match.group(1))
        except AuthError:
            pass
    elif _BARE_UID.match(value) and default_server is not None:
        return KoboProject(server=default_server, asset_uid=value)
    raise StatusUpdateError(
        StatusUpdateErrorKind.NO_PROJECT,
        "Enter the Kobo project link (e.g. https://kf.kobotoolbox.org/#/forms/<uid>/data) "
        "or its uid.",
    )


@dataclass(frozen=True)
class AppliedStatus:
    """The status Kobo stored, who stored it and when (ISO-8601 UTC)."""

    status: ValidationStatus
    kobo_user: str
    changed_at: str


def _changed_at(timestamp: Any) -> str:
    if isinstance(timestamp, int | float) and timestamp > 0:
        moment = datetime.fromtimestamp(timestamp, tz=UTC)
    else:
        moment = datetime.now(UTC)
    return moment.isoformat(timespec="seconds")


class KoboValidationClient:
    """Set a submission's validation status in Kobo with the signed-in session."""

    def __init__(
        self,
        session: KoboSession | None,
        http: HttpPatcher | None = None,
        timeout: int = TIMEOUT_SECONDS,
    ) -> None:
        self.kobo_session = session
        self.http: HttpPatcher = http or requests.Session()
        self.timeout = timeout

    def check(self, project: KoboProject | None, submission_id: str) -> None:
        """Raise the error that would prevent a change, without contacting Kobo."""
        session = self.kobo_session
        if session is None:
            raise StatusUpdateError(StatusUpdateErrorKind.NOT_SIGNED_IN, NOT_SIGNED_IN_MESSAGE)
        if project is None:
            raise StatusUpdateError(StatusUpdateErrorKind.NO_PROJECT, NO_PROJECT_MESSAGE)
        if project.server.base_url != session.server.base_url:
            raise StatusUpdateError(
                StatusUpdateErrorKind.WRONG_SERVER,
                f"This project is on {project.server.label}. Sign in to that server to change "
                "its validation status.",
            )
        if not submission_id.isdigit():
            raise StatusUpdateError(
                StatusUpdateErrorKind.NO_SUBMISSION_ID, NO_SUBMISSION_ID_MESSAGE
            )

    def set_status(
        self, project: KoboProject | None, submission_id: str, status: ValidationStatus
    ) -> AppliedStatus:
        """Store ``status`` for one submission in Kobo.

        Raises:
            StatusUpdateError: with a plain-English message; the status was not changed.
        """
        if status not in SETTABLE:
            raise ValueError("Only Approved, Not approved or On hold can be set.")
        self.check(project, submission_id)
        assert project is not None and self.kobo_session is not None
        session = self.kobo_session
        url = (
            f"{project.server.base_url}/api/v2/assets/{project.asset_uid}"
            f"/data/{submission_id}/validation_status/"
        )
        try:
            response: Any = self.http.patch(
                url,
                headers={
                    "Authorization": f"Token {session.token}",
                    "Accept": "application/json",
                },
                json={"validation_status.uid": status.code},
                timeout=self.timeout,
            )
        except requests.RequestException:
            raise self._unreachable(project) from None
        code = response.status_code
        if code >= 500:
            raise self._unreachable(project)
        if code == 401:
            raise StatusUpdateError(StatusUpdateErrorKind.ACCESS_EXPIRED, EXPIRED_MESSAGE)
        if code == 403:
            raise StatusUpdateError(StatusUpdateErrorKind.NO_PERMISSION, NO_PERMISSION_MESSAGE)
        if code == 404:
            raise StatusUpdateError(
                StatusUpdateErrorKind.NOT_FOUND,
                f"Kobo could not find submission {submission_id} in this project (it may have "
                "been deleted, or the project is not shared with you).",
            )
        if not 200 <= code < 300:
            raise StatusUpdateError(
                StatusUpdateErrorKind.REJECTED, f"Kobo rejected the change (HTTP {code})."
            )
        try:
            payload = response.json()
        except ValueError:
            payload = None
        if not isinstance(payload, dict) or payload.get("uid") != status.code:
            raise StatusUpdateError(
                StatusUpdateErrorKind.UNEXPECTED,
                "Kobo answered unexpectedly; the status may not have changed. Check it in Kobo "
                "and retry.",
            )
        return AppliedStatus(
            status=status,
            kobo_user=str(payload.get("by_whom") or session.username),
            changed_at=_changed_at(payload.get("timestamp")),
        )

    @staticmethod
    def _unreachable(project: KoboProject) -> StatusUpdateError:
        return StatusUpdateError(
            StatusUpdateErrorKind.UNREACHABLE,
            f"Kobo ({project.server.label}) cannot be reached. The status was not changed; "
            "check your connection and retry.",
        )
