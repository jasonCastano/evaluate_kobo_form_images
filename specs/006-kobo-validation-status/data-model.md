# Data Model: Kobo Validation Status, Approval and Image Download

Feature: [spec.md](./spec.md) · Decisions: [research.md](./research.md)

## ValidationStatus (enum, `validation.py`)

| Member | Label (UI / report) | Kobo code |
|--------|---------------------|-----------|
| `APPROVED` | `Approved` | `validation_status_approved` |
| `NOT_APPROVED` | `Not approved` | `validation_status_not_approved` |
| `ON_HOLD` | `On hold` | `validation_status_on_hold` |
| `NONE` | `` (empty; UI shows "No status") | — |

`parse_validation_status(text) -> tuple[ValidationStatus, str]` returns the status and the
raw text. Matching ignores case, spaces, `_` and `-`, and accepts labels or codes. Empty → `NONE`;
any other text → `NONE` with the raw text kept for display (R3).

**Pending approval** = effective status ≠ `APPROVED`.

## ImageRecord / ExportScan (existing, extended)

| Change | Meaning |
|--------|---------|
| `ExportScan.has_validation_column: bool` (new) | `False` when no sheet has `_validation_status` / `_submission__validation_status` (FR-004). |
| `ImageRecord.validation_status` (unchanged, raw text) | Parsed on demand with `parse_validation_status`. |

## SubmissionRef (value, `validation.py`)

```text
SubmissionRef(submission_id: str, submission_uuid: str)
key = submission_id or f"uuid:{submission_uuid}"
```

All image records with the same key (main sheet and repeat sheets) belong to one submission.
Records with neither id nor uuid each form their own submission (`key = "record:<record.key>"`)
and cannot have status actions.

## Submission (derived view, `validation.py`)

| Attribute | Type | Rule |
|-----------|------|------|
| `key` | str | see SubmissionRef |
| `submission_id` | str | Kobo numeric id (needed for status changes) |
| `records` | list[ImageRecord] | export order |
| `export_status` | ValidationStatus | parsed from the first record that has a value |
| `export_raw` | str | raw text for display |

`group_submissions(records) -> dict[str, Submission]` keeps export order.

## ReviewState (derived, `validation.py`)

```text
ReviewState(total: int, unevaluated: int, invalid: list[ImageRecord])
complete    = unevaluated == 0
fully_valid = complete and not invalid
```

`review_state(submission, store: EvaluationStore) -> ReviewState`.

`allowed_statuses(current: ValidationStatus, review: ReviewState) -> list[ValidationStatus]`:
- `APPROVED` only if `review.fully_valid` and `current is not APPROVED`;
- `NOT_APPROVED`, `ON_HOLD` always, except the one equal to `current`;
- `NONE` never.

## StatusChange (persisted, `validation.py`)

| Field | Type | Rule |
|-------|------|------|
| `submission_id` | str | non-empty |
| `asset_uid` | str | Kobo project uid |
| `server` | str | `scheme://host[:port]` |
| `status` | ValidationStatus | `APPROVED`, `NOT_APPROVED` or `ON_HOLD` |
| `previous` | ValidationStatus | effective status before the change |
| `kobo_user` | str | `by_whom` answered by Kobo (fallback: session username) |
| `evaluator` | str | evaluator name typed in the app (may be empty) |
| `changed_at` | str | ISO-8601 UTC, seconds |

## StatusChangeStore (`validation.py`)

- **Location**: `<EVALUATIONS_DIR>/validation/<form>__<data>.json` (same slugs as
  `EvaluationStore`). Format: [contracts/status-changes-file.md](./contracts/status-changes-file.md).
- `get(submission_id) -> StatusChange | None`, `record(change)` (replace + atomic save).
- `effective_status(submission) -> ValidationStatus` = stored change status, else export status.
- Unreadable file → treated as empty, `load_error` set, file preserved and renamed
  `.unreadable-<YYYYMMDD-HHMMSS>` on the next write (same rule as the reason catalogue).

## Status change flow (state transitions of one submission)

```text
NONE | ON_HOLD | NOT_APPROVED --(fully valid + confirm)--> APPROVED
any --(confirm)--> NOT_APPROVED       any --(confirm)--> ON_HOLD
(the target equal to the current status is not offered; no transition back to NONE)
Kobo error ⇒ no transition, nothing stored.
```

## KoboProject (value, `kobo_validation.py`)

```text
KoboProject(server: KoboServer, asset_uid: str)
project_from_records(records) -> KoboProject | None   # first attachment URL with an asset uid
project_from_text(text) -> KoboProject                # pasted project URL or bare uid (+ server)
```

## Download (`image_download.py`)

| Entity | Fields |
|--------|--------|
| `DownloadScope` | `CURRENT_SUBMISSION`, `ALL`, `VALID_ONLY` |
| `DownloadItem` | `record: ImageRecord`, `relative_path: PurePosixPath` (see layout contract) |
| `DownloadPlan` | `destination: Path`, `items: list[DownloadItem]`, `submissions: int` |
| `DownloadOutcome` | `SAVED`, `SKIPPED` (file already there), `FAILED` |
| `DownloadResult` | `saved: int`, `skipped: int`, `failed: list[tuple[DownloadItem, str]]` (reason message) |

`plan_download(records, scope, store, destination, current_submission=None) -> DownloadPlan`
is pure (no I/O). `check_destination(path) -> Path` creates the folder and raises
`DownloadError` with a plain-English message if it cannot be used.
`run_download(plan, client, progress=None, workers=4) -> DownloadResult`.

## Report row (existing, extended)

See [contracts/report-format.md](./contracts/report-format.md): `Kobo validation status` =
effective label; new `Validation set in tool`, `Validation set by`, `Validation set at (UTC)`.
