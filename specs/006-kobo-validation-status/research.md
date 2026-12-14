# Research: Kobo Validation Status, Approval and Image Download

Feature: [spec.md](./spec.md) · Plan: [plan.md](./plan.md)

No `NEEDS CLARIFICATION` remained in the Technical Context; the items below record the
decisions that shape the design. Kobo API facts come from the KoboToolbox KPI v2 API
(`/api/v2/assets/<asset_uid>/data/...`), the same API family the app already uses for
attachments (`kobo_client.py`) and sign-in (`kobo_auth.py`). They are re-checked against a
real server in [quickstart.md](./quickstart.md) scenario Q4 before release.

## R1 — How a validation status is changed in Kobo

- **Decision**: One request per submission:
  `PATCH <server>/api/v2/assets/<asset_uid>/data/<submission_id>/validation_status/` with
  header `Authorization: Token <key>` and JSON body `{"validation_status.uid": "<code>"}`,
  where `<code>` is `validation_status_approved`, `validation_status_not_approved` or
  `validation_status_on_hold`. A 200 answer carries the stored status
  (`uid`, `label`, `by_whom`, `timestamp`); the change counts as applied only if the answered
  `uid` equals the requested code. Details: [contracts/kobo-validation-api.md](./contracts/kobo-validation-api.md).
- **Rationale**: It is exactly what the Kobo web Data table does when a reviewer picks a status;
  it touches nothing else of the submission (FR-007). Applying the same status twice is
  idempotent (edge case "same status applied twice").
- **Alternatives considered**: The bulk endpoint
  `PATCH .../data/validation_statuses/` (one call for many submissions) — rejected: the spec
  changes one submission at a time after confirmation, and per-submission errors are clearer.
  `DELETE .../validation_status/` (remove status) — not offered (spec FR-011).

## R2 — Identifying the Kobo project (asset uid) and the submission

- **Decision**: Take the asset uid from the image links of the export
  (`/api/v2/assets/<asset_uid>/data/<id>/attachments/...`, regex on the path) and the
  submission id from the `_id` / `_submission__id` column already read into
  `ImageRecord.submission_id`. If no image link of the export carries an asset uid (older
  `/media/original?media_file=...` links), the evaluator may paste the Kobo project URL or uid
  once in a "Kobo project" field; until then status actions are unavailable with a message.
  The server is the server of that link (must match the signed-in session, FR-016).
- **Rationale**: Uses only data already in the export (spec assumption); no API listing of
  projects and no extra file.
- **Alternatives considered**: Searching the account's projects by form title via
  `GET /api/v2/assets/` — rejected: ambiguous titles, more API surface. Asking for the project
  every time — rejected: unnecessary for current exports.

## R3 — Reading the status from the export

- **Decision**: `_validation_status` / `_submission__validation_status` values are parsed
  case-, space- and underscore-insensitively into `ValidationStatus` (`APPROVED`,
  `NOT_APPROVED`, `ON_HOLD`, `NONE`), accepting labels (`Approved`, `Not Approved`,
  `On Hold`) and codes (`validation_status_approved`, ...). Empty → `NONE`. Any other value
  is kept verbatim for display and treated as `NONE` (pending). If the export has no such
  column at all, `ExportScan.has_validation_column` is `False` and the UI says so (FR-004).
- **Rationale**: Kobo writes labels or codes depending on the export settings / version;
  both must work (edge case). Unknown values must never hide images (Principle II).
- **Alternatives considered**: Exact label match only — rejected (fragile).

## R4 — Remembering status changes made from the tool

- **Decision**: A `StatusChangeStore` per *(form, data export)* pair, stored as
  `evaluations/validation/<form>__<data>.json` (atomic write), keyed by submission id; each
  entry keeps the new status, previous status, Kobo username, evaluator name and UTC time.
  The effective status of a submission is the stored change if any, otherwise the export value.
  Format: [contracts/status-changes-file.md](./contracts/status-changes-file.md).
- **Rationale**: Survives restarts (FR-009). Keying by the export pair means a **newer
  export** (new file) starts from Kobo's current statuses, so local overrides can never mask
  later changes made by colleagues in Kobo (spec assumption). The sub-folder keeps the files
  out of the `*__*.json` glob used by `rename_reason_in_stores` and the evaluation stores.
- **Alternatives considered**: Storing changes inside the evaluation autosave file — rejected:
  changes the 002/005 autosave format and its import/merge rules. A single global file keyed
  by asset + submission — rejected: would override statuses of newer exports.

## R5 — When each status may be set

- **Decision**: `Approved` only when the submission is **fully valid** (every image record of
  the submission evaluated, all `Valid`); `Not approved` and `On hold` at any time; the current
  effective status is never offered; no "remove status". Every change needs an explicit
  confirmation step in the UI. Logic lives in `validation.allowed_statuses(...)`.
- **Rationale**: Clarifications Q1 = A and Q2 = C.
- **Alternatives considered**: Allowing Approved with a warning — rejected by the user (Q1).

## R6 — Downloading original images

- **Decision**: New `KoboImageClient.fetch_original(url) -> bytes` reuses the host-scoped
  authentication and the typed `FetchFailure` mapping of `fetch`, but returns the bytes Kobo
  serves unchanged (no EXIF rotation, resize or cache). `image_download.py` plans the target
  paths deterministically and saves each file as `<name>.part-<random>` then `os.replace` into
  place only if the final name does not exist; an existing final file is counted as
  **skipped** without contacting Kobo. Up to 4 downloads run in parallel; progress is reported
  through a callback in the calling thread. Layout and naming:
  [contracts/download-layout.md](./contracts/download-layout.md).
- **Rationale**: Originals are required (spec assumption); deterministic names make re-runs
  skip existing files (SC-005) and never overwrite (FR-014); temp + replace avoids partial
  files; 4 workers match the existing prefetch executor and keep Kobo load modest.
- **Alternatives considered**: Hash comparison of existing files — rejected: needs downloading
  first. Zip archive in the browser — rejected: the user asked for a folder on their computer
  and large zips are slow in Streamlit.

## R7 — Download scopes

- **Decision**: `DownloadScope.CURRENT_SUBMISSION` (all image records of the current
  submission, whatever their evaluation), `DownloadScope.ALL` (every image record of the
  loaded export) and `DownloadScope.VALID_ONLY` (records whose current evaluation is `Valid`;
  Invalid and unevaluated excluded; Kobo validation status ignored). The bulk download shows
  submissions/images counts of the chosen scope before starting (FR-012a).
- **Rationale**: Clarification Q3 = C plus the user's correction ("only approved" means images
  evaluated Valid).
- **Alternatives considered**: Bulk download honouring the viewer filters — not requested.

## R8 — Default download folder and data protection

- **Decision**: Default destination `downloads/` (env `IMAGE_DOWNLOAD_DIR`), added to
  `.gitignore` as `/downloads/`. The folder field accepts any absolute or relative path; it is
  created if missing; an unusable path (not a directory, not writable, invalid on the OS) stops
  the run before any download (FR-012, scenario 4). Tokens are only sent as headers, never
  written to files (FR-016).
- **Rationale**: Principle VI (downloaded images are field data); consistent with `exports/`.

## R9 — Report

- **Decision**: The `Kobo validation status` column holds the **effective** status label
  (`Approved`, `Not approved`, `On hold`, empty, or the unknown raw value); three new columns
  follow it: `Validation set in tool` (`Yes`/empty), `Validation set by`,
  `Validation set at (UTC)`. Report import ignores these columns (it reads by name).
  Contract: [contracts/report-format.md](./contracts/report-format.md).
- **Rationale**: FR-010 with minimal change to the 002/005 report contract.

## R10 — Constitution impact

- **Decision**: Amend `CONSTITUTION.md` (§1 Non-purpose, §2 Scope, §5 modules, §11 decision
  log) and `.specify/memory/constitution.md`: new **Principle IX. Confirmed, Minimal Kobo
  Writes** — the only write to Kobo is a submission's validation status, one submission per
  confirmed action, by the signed-in account; no other submission data is ever changed.
  Version 2.0.0 → **2.1.0** (MINOR: principle added). Principle IV module list gains
  `validation`, `kobo_validation`, `image_download`.
- **Rationale**: The current non-purpose ("does not ... change validation statuses") directly
  conflicts with the feature; the user explicitly asked for it.
