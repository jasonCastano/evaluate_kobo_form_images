# Contract: Python API (new and changed)

## `validation.py` (new)

```python
class ValidationStatus(StrEnum): APPROVED, NOT_APPROVED, ON_HOLD, NONE   # values = labels; NONE = ""
    code: str                                         # Kobo code, "" for NONE
def parse_validation_status(text: str) -> tuple[ValidationStatus, str]
def submission_key(record: ImageRecord) -> str
@dataclass class Submission: key, submission_id, records, export_status, export_raw
def group_submissions(records: Iterable[ImageRecord]) -> dict[str, Submission]
@dataclass(frozen=True) class ReviewState: total, unevaluated, invalid; complete; fully_valid
def review_state(submission: Submission, store: EvaluationStore) -> ReviewState
def allowed_statuses(current: ValidationStatus, review: ReviewState) -> list[ValidationStatus]
@dataclass class StatusChange: submission_id, asset_uid, server, status, previous,
                               kobo_user, evaluator, changed_at
class StatusChangeStore:
    def __init__(self, directory: Path, form_file: str, data_file: str) -> None
    path: Path; load_error: str | None; backup_path: Path | None
    def get(self, submission_id: str) -> StatusChange | None
    def record(self, change: StatusChange) -> None
    def effective_status(self, submission: Submission) -> ValidationStatus
```

## `kobo_validation.py` (new)

```python
class StatusUpdateErrorKind(StrEnum): NOT_SIGNED_IN, ACCESS_EXPIRED, NO_PERMISSION, NOT_FOUND,
    REJECTED, UNREACHABLE, UNEXPECTED, WRONG_SERVER, NO_SUBMISSION_ID, NO_PROJECT
class StatusUpdateError(Exception): kind; message
class HttpPatcher(Protocol): def patch(self, url, *, headers, json, timeout) -> Any
@dataclass(frozen=True) class KoboProject: server: KoboServer; asset_uid: str
def asset_uid_from_url(url: str) -> str | None
def project_from_records(records: Iterable[ImageRecord]) -> KoboProject | None
def project_from_text(text: str, default_server: KoboServer | None) -> KoboProject   # raises StatusUpdateError(NO_PROJECT)
@dataclass(frozen=True) class AppliedStatus: status: ValidationStatus; kobo_user: str; changed_at: str
class KoboValidationClient:
    def __init__(self, session: KoboSession | None, http: HttpPatcher | None = None,
                 timeout: int = 30) -> None
    def set_status(self, project: KoboProject, submission_id: str,
                   status: ValidationStatus) -> AppliedStatus     # raises StatusUpdateError
```

## `image_download.py` (new)

```python
class DownloadScope(StrEnum): CURRENT_SUBMISSION, ALL, VALID_ONLY
class DownloadError(Exception): message
@dataclass(frozen=True) class DownloadItem: record: ImageRecord; relative_path: PurePosixPath
@dataclass class DownloadPlan: destination: Path; items: list[DownloadItem]; submissions: int
@dataclass class DownloadResult: saved: int; skipped: int; failed: list[tuple[DownloadItem, str]]
def safe_component(text: str, max_length: int = 100) -> str
def plan_download(records: Sequence[ImageRecord], scope: DownloadScope, store: EvaluationStore,
                  destination: Path, current_submission: str | None = None) -> DownloadPlan
def check_destination(path: Path) -> Path                                   # raises DownloadError
def run_download(plan: DownloadPlan, fetch: Callable[[str], bytes],
                 progress: Callable[[int, int], None] | None = None,
                 workers: int = 4) -> DownloadResult
```

`fetch` is `KoboImageClient.fetch_original`; its `ImageFetchError` messages become failure
reasons. `ACCESS_EXPIRED` stops queuing new downloads (remaining items fail with that message).

## Changed

- `kobo_client.KoboImageClient.fetch_original(url: str) -> bytes` (new method; no cache, no
  conversion; same `ImageFetchError` mapping as `fetch`).
- `kobo_export.ExportScan.has_validation_column: bool = True` (new field).
- `report.build_report(..., status_changes: StatusChangeStore | None = None)`;
  `report.evaluation_columns()` gains the three validation columns (see report contract).
