"""Tests for Kobo validation statuses, submissions, review state and the status-change store."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from evaluate_kobo_form_images.evaluation import Evaluation, EvaluationStore, Verdict
from evaluate_kobo_form_images.kobo_export import ImageRecord
from evaluate_kobo_form_images.validation import (
    ReviewState,
    StatusChange,
    StatusChangeStore,
    ValidationStatus,
    allowed_statuses,
    group_submissions,
    parse_validation_status,
    review_state,
    submission_key,
)

A = ValidationStatus.APPROVED
N = ValidationStatus.NOT_APPROVED
H = ValidationStatus.ON_HOLD
NONE = ValidationStatus.NONE


def _record(
    key: str,
    submission_id: str = "1",
    uuid: str = "uuid-1",
    status: str = "",
    sheet: str = "main",
    question: str = "photo",
) -> ImageRecord:
    return ImageRecord(
        key=key,
        form_file="form.xlsx",
        form_title="Form",
        data_file="data.xlsx",
        sheet=sheet,
        excel_row=2,
        submission_id=submission_id,
        submission_uuid=uuid,
        submission_time="",
        submitted_by="",
        validation_status=status,
        row_index="1",
        parent_table="",
        parent_index="",
        question_name=question,
        question_label=question.title(),
        question_group="",
        column_header=question,
        image_file_name=f"{key}.jpg",
        image_url=f"https://kf.kobotoolbox.org/api/v2/assets/aBc123/data/{submission_id}/attachments/{key}/",
        mapped_to_form=True,
    )


# --------------------------------------------------------------------------- parsing
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Approved", A),
        ("approved", A),
        ("validation_status_approved", A),
        ("Not Approved", N),
        ("not_approved", N),
        ("validation_status_not_approved", N),
        ("On Hold", H),
        ("validation_status_on_hold", H),
        ("", NONE),
        ("   ", NONE),
    ],
)
def test_parse_validation_status_accepts_labels_and_codes(
    text: str, expected: ValidationStatus
) -> None:
    status, _raw = parse_validation_status(text)

    assert status is expected


def test_parse_validation_status_keeps_unknown_raw_text() -> None:
    assert parse_validation_status("Weird value") == (NONE, "Weird value")


def test_status_labels_and_codes() -> None:
    assert [s.value for s in (A, N, H, NONE)] == ["Approved", "Not approved", "On hold", ""]
    assert A.code == "validation_status_approved"
    assert N.code == "validation_status_not_approved"
    assert H.code == "validation_status_on_hold"
    assert NONE.code == ""


# --------------------------------------------------------------------------- submissions
def test_submission_key_prefers_id_then_uuid_then_record() -> None:
    assert submission_key(_record("k1", "42", "u")) == "42"
    assert submission_key(_record("k1", "", "u")) == "uuid:u"
    assert submission_key(_record("k1", "", "")) == "record:k1"


def test_group_submissions_joins_main_and_repeat_sheets_in_order() -> None:
    # Arrange
    records = [
        _record("a", "1", status=""),
        _record("b", "2", uuid="uuid-2", status="Approved"),
        _record("c", "1", sheet="tree", status="On Hold"),
    ]

    # Act
    groups = group_submissions(records)

    # Assert
    assert list(groups) == ["1", "2"]
    assert [r.key for r in groups["1"].records] == ["a", "c"]
    assert groups["1"].export_status is H
    assert groups["1"].export_raw == "On Hold"
    assert groups["2"].export_status is A
    assert groups["1"].submission_id == "1"


# --------------------------------------------------------------------------- review state
def _store(tmp_path: Path) -> EvaluationStore:
    return EvaluationStore(tmp_path, "form.xlsx", "data.xlsx")


def test_review_state_counts_unevaluated_and_invalid(tmp_path: Path) -> None:
    # Arrange
    records = [_record("a"), _record("b"), _record("c")]
    submission = group_submissions(records)["1"]
    store = _store(tmp_path)

    # Act / Assert
    empty = review_state(submission, store)
    assert (empty.total, empty.unevaluated, empty.complete) == (3, 3, False)

    for key in "abc":
        store.put(Evaluation(record_key=key, verdict=Verdict.VALID))
    assert review_state(submission, store).fully_valid

    store.put(Evaluation(record_key="b", verdict=Verdict.INVALID, reasons=["Low lighting"]))
    state = review_state(submission, store)
    assert state.complete
    assert not state.fully_valid
    assert [r.key for r in state.invalid] == ["b"]


@pytest.mark.parametrize(
    ("current", "fully_valid", "expected"),
    [
        (NONE, True, [A, N, H]),
        (NONE, False, [N, H]),
        (A, True, [N, H]),
        (H, True, [A, N]),
        (N, False, [H]),
    ],
)
def test_allowed_statuses(
    current: ValidationStatus, fully_valid: bool, expected: list[ValidationStatus]
) -> None:
    review = ReviewState(total=1, unevaluated=0, invalid=[] if fully_valid else [_record("x")])

    assert allowed_statuses(current, review) == expected


def test_approved_needs_a_complete_review() -> None:
    review = ReviewState(total=2, unevaluated=1, invalid=[])

    assert A not in allowed_statuses(NONE, review)


# --------------------------------------------------------------------------- status store
def _change(submission_id: str = "1", status: ValidationStatus = A) -> StatusChange:
    return StatusChange(
        submission_id=submission_id,
        asset_uid="aBc123",
        server="https://kf.kobotoolbox.org",
        status=status,
        previous=NONE,
        kobo_user="rev",
        evaluator="Ana",
        changed_at="2026-12-14T15:02:11+00:00",
    )


def test_status_store_persists_changes(tmp_path: Path) -> None:
    # Arrange
    store = StatusChangeStore(tmp_path, "form.xlsx", "data.xlsx")

    # Act
    store.record(_change())

    # Assert
    assert store.path == tmp_path / "validation" / "form__data.json"
    payload = json.loads(store.path.read_text(encoding="utf-8"))
    assert payload["version"] == 1
    assert payload["changes"][0]["status"] == "Approved"
    assert payload["changes"][0]["previous"] == ""
    again = StatusChangeStore(tmp_path, "form.xlsx", "data.xlsx")
    assert again.get("1") == _change()


def test_status_store_keeps_latest_change_per_submission(tmp_path: Path) -> None:
    store = StatusChangeStore(tmp_path, "form.xlsx", "data.xlsx")

    store.record(_change())
    store.record(_change(status=H))

    payload = json.loads(store.path.read_text(encoding="utf-8"))
    assert [c["status"] for c in payload["changes"]] == ["On hold"]


def test_effective_status_prefers_stored_change(tmp_path: Path) -> None:
    # Arrange
    store = StatusChangeStore(tmp_path, "form.xlsx", "data.xlsx")
    groups = group_submissions([_record("a", "1", status="On Hold"), _record("b", "2")])

    # Act
    store.record(_change("1", A))

    # Assert
    assert store.effective_status(groups["1"]) is A
    assert store.effective_status(groups["2"]) is NONE


def test_status_store_preserves_unreadable_file(tmp_path: Path) -> None:
    # Arrange
    folder = tmp_path / "validation"
    folder.mkdir()
    (folder / "form__data.json").write_text("{not json", encoding="utf-8")

    # Act
    store = StatusChangeStore(tmp_path, "form.xlsx", "data.xlsx")
    assert store.load_error
    assert store.get("1") is None
    store.record(_change())

    # Assert
    backups = list(folder.glob("form__data.json.unreadable-*"))
    assert len(backups) == 1
    assert backups[0].read_text(encoding="utf-8") == "{not json"
    assert StatusChangeStore(tmp_path, "form.xlsx", "data.xlsx").get("1") is not None


def test_status_change_rejects_none_status() -> None:
    with pytest.raises(ValueError, match="status"):
        replace(_change(), status=NONE)
