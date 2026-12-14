---

description: "Task list for feature 006 — Kobo validation status, approval and image download"
---

# Tasks: Kobo Validation Status, Approval and Image Download

**Input**: Design documents from `/specs/006-kobo-validation-status/`

**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md),
[data-model.md](./data-model.md), [contracts/](./contracts/), [quickstart.md](./quickstart.md)

**Tests**: Included. Constitution Principle V requires pytest tests (Arrange-Act-Assert,
synthetic fixtures only, `tmp_path` for every file, fake HTTP only, no network) for all new
behavior.

**Organization**: Tasks are grouped by user story. Paths are relative to the repository root
(single src-layout package `src/evaluate_kobo_form_images/`).

**Commands**:
- Run one test file with `.venv/Scripts/python.exe -m pytest <file> -q`.
- The full gate is `make check` (Ruff lint + format, `ty`, pytest).
- Never use field data from `forms/`, `data/`, `evaluations/` or `downloads/`.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: US1–US3 from spec.md

---

## Phase 1: Setup

**Purpose**: Baseline, governance and ignore rules before touching code

- [X] T001 Verify the baseline:
  - Confirm you are on branch `006-kobo-validation-status` (created from `develop`).
  - Run `make check` and record that all existing tests pass before any change.
- [X] T002 [P] Add **Principle IX "Confirmed, Minimal Kobo Writes"** to `.specify/memory/constitution.md` (research R10):
  - The only write the app makes to Kobo is a submission's validation status (Approved, Not approved, On hold), one submission per explicitly confirmed action.
  - The write is made with the signed-in account's host-scoped key, and no other submission data is ever changed.
  - Each change is recorded locally with the Kobo user, the evaluator and the UTC time.
  - Approved requires every image of the submission to be evaluated Valid.
  - Add `validation`, `kobo_validation` and `image_download` to Principle IV's module list.
  - Add "Kobo validation statuses are changed via `PATCH /api/v2/assets/<uid>/data/<id>/validation_status/`" to Technology & Data Constraints.
  - Update the Sync Impact Report and "Principles defined: I–IX", and bump Version to **2.1.0** / Last Amended 2026-12-14.
  - Update the Governance line "Principles I–VIII" to "I–IX".
- [X] T003 [P] Update `CONSTITUTION.md`:
  - **§1 Non-purpose**: replace "It does **not** edit Kobo data, change validation statuses or upload anything to Kobo." with "It does **not** edit Kobo submission data or upload anything to Kobo; the only change it makes in Kobo is a submission's validation status, one submission per confirmed action (Principle IX)."
  - **§2 In scope**, add three items:
    - filtering by Kobo validation status;
    - setting Approved / Not approved / On hold from the tool;
    - downloading original images to a local folder (default `downloads/`).
  - **§5**: add architecture-diagram lines and module-table rows for:
    - `validation.py` (validation statuses, submissions, review state, allowed statuses, local status-change store);
    - `kobo_validation.py` (Kobo project identification and the validation-status PATCH with typed errors);
    - `image_download.py` (traceable download planning and safe, never-overwriting saving of original images).
  - **§5** `kobo_client.py` row: mention "original download".
  - **§5** configuration line: add `IMAGE_DOWNLOAD_DIR`.
  - **§11**: add decision-log rows dated 2026-12-14:
    - "Allow changing a submission's Kobo validation status from the tool (Principle IX, MINOR 2.1.0)";
    - "Approved only when every image is Valid; Not approved / On hold anytime";
    - "Status changes stored per export pair in `evaluations/validation/`";
    - "Download originals to `downloads/` (git-ignored), never overwrite" (feature 006).
- [X] T004 [P] Add `/downloads/` under the "Field data" block of `.gitignore`. Add `IMAGE_DOWNLOAD_DIR=downloads` with a one-line comment to `.env.example`.

---

## Phase 2: Foundational (blocking prerequisites)

**Purpose**: Parse validation statuses, group image records into submissions, extend the fake HTTP object.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

### Tests for Foundational

- [X] T005 [P] Create `tests/test_validation.py` with foundational tests (see [data-model.md](./data-model.md)):
  - `parse_validation_status` maps each of these inputs to its status:
    - `"Approved"`, `"approved"` and `"validation_status_approved"` → `APPROVED`;
    - `"Not Approved"`, `"not_approved"` and `"validation_status_not_approved"` → `NOT_APPROVED`;
    - `"On Hold"` and `"validation_status_on_hold"` → `ON_HOLD`;
    - `""` and `"   "` → `NONE`;
    - `"Weird value"` → `(NONE, "Weird value")`.
  - Labels:
    - `ValidationStatus.APPROVED.value == "Approved"`;
    - `ValidationStatus.NOT_APPROVED.value == "Not approved"`;
    - `ValidationStatus.ON_HOLD.value == "On hold"`;
    - `ValidationStatus.NONE.value == ""`.
  - Codes: `.code == "validation_status_approved"` etc., and `""` for NONE.
  - `submission_key` returns:
    - `submission_id` when present;
    - else `"uuid:<uuid>"`;
    - else `"record:<record key>"`.
  - `group_submissions`:
    - puts records of a main sheet and a repeat sheet that share `submission_id` in one `Submission`, in export order;
    - takes `export_status` from the first record with a non-empty value;
    - keeps the submission insertion order.
  - Build `ImageRecord`s with a small local factory; no files needed.
- [X] T006 [P] Add tests to `tests/test_kobo_export.py` using synthetic workbooks built in `tmp_path` like the existing ones:
  - an export with a `_validation_status` column gives `scan.has_validation_column is True`, and the records carry the raw text;
  - an export without `_validation_status` / `_submission__validation_status` in any sheet gives `has_validation_column is False`.
- [X] T007 [P] Extend `tests/fake_http.py`:
  - add `json: Any = None` and `method: str = "GET"` to `Call`;
  - add `FakeHttp.patch(url, *, headers=None, json=None, timeout=None)`, which records a `Call(method="PATCH", json=json)` and replays the same queue as `get`.
  - Existing tests must keep passing unchanged.

### Implementation for Foundational

- [X] T008 Create `src/evaluate_kobo_form_images/validation.py` (no Streamlit imports) with:
  - `ValidationStatus(StrEnum)`, with values `"Approved"`, `"Not approved"`, `"On hold"` and `""`, plus a `code` property;
  - `parse_validation_status(text) -> tuple[ValidationStatus, str]`, which normalizes with `re.sub(r"[\s_-]+", "", text).casefold()`, strips a `validationstatus` prefix, and compares against `approved` / `notapproved` / `onhold`;
  - `submission_key(record)`;
  - a `Submission` dataclass (`key`, `submission_id`, `records`, `export_status`, `export_raw`) and `group_submissions(records) -> dict[str, Submission]`.
  - Make T005 pass.
- [X] T009 In `src/evaluate_kobo_form_images/kobo_export.py`, add `has_validation_column: bool = True` to `ExportScan`. In `scan_export`, set it to `True` if any scanned sheet header contains a name from `_VALIDATION_COLUMNS`, else `False`. Make T006 pass.

**Checkpoint**: statuses parse in both forms, records group by submission, and the fake HTTP supports PATCH; the full suite is green.

---

## Phase 3: User Story 1 - Filter submissions by Kobo validation status (Priority: P1) 🎯 MVP

**Goal**: A "Kobo validation" filter (All / Approved / Pending approval), match counters, and the submission's status shown with the image details.

**Independent Test**:
1. Load a synthetic export with mixed statuses.
2. Pick each filter option.
3. Check that only the images of matching submissions are offered, and that the counters are right.

### Tests for User Story 1

- [X] T010 [P] [US1] Create `tests/test_app_validation.py` with `streamlit.testing.v1.AppTest` tests. Follow the setup pattern of `tests/test_app_reasons.py`:
  - synthetic form and export in `tmp_path`;
  - `KOBO_FORMS_DIR` / `KOBO_DATA_DIR` / `EVALUATIONS_DIR` env vars;
  - no network: monkeypatch the image fetch.

  Cases:
  - Submissions A = Approved, B = On hold, C = empty, D = Not approved, each with one or two images:
    - selectbox `filter_validation` defaults to `All`;
    - `Pending approval` offers only the images of B, C and D;
    - `Approved` offers only A;
    - the caption reads `<n> submissions · <m> images match the filters.`
  - Combined with the existing `filter_status` = `Valid`, only the matching images are offered.
  - An export without a validation column shows the info `This export has no validation status column; all submissions are treated as pending.`, and `Pending approval` offers all images.
  - The details show `Kobo validation: Approved` for A and `Kobo validation: No status` for C.

### Implementation for User Story 1

- [X] T011 [US1] In `src/evaluate_kobo_form_images/app.py`:
  - Add `VALIDATION_FILTERS = ("All", "Approved", "Pending approval")`.
  - In `filtered_records`:
    - build `submissions = group_submissions(scan.records)` once;
    - add a 4th column with `st.selectbox("Kobo validation", VALIDATION_FILTERS, key="filter_validation")`;
    - keep a record when:
      - the filter is `All`;
      - or the filter is `Approved` and its submission's status is `APPROVED`;
      - or the filter is `Pending approval` and that status is not `APPROVED`.
    - For now the status is `submission.export_status`; T020 replaces it with the effective status through a small helper `submission_status(submission)` in app.py.
  - Show the caption with the distinct submission count and the image count of the filtered records.
  - Show the `st.info` message when `not scan.has_validation_column`.
  - In `render_details`, add a row `"Kobo validation": <label or "No status">`, plus the raw export text in parentheses when it was unknown.
  - Make T010 pass.

**Checkpoint**: US1 works on its own, read-only, with no sign-in needed.

---

## Phase 4: User Story 2 - Set a submission's validation status in Kobo (Priority: P1)

**Goal**: A confirmed Approved / Not approved / On hold change, sent to Kobo, remembered locally, and shown in the filters, the details and the report.

**Independent Test**:
1. Using the fake HTTP, evaluate all images of a pending submission as Valid.
2. Approve it and confirm.
3. Check that exactly one PATCH with `{"validation_status.uid": "validation_status_approved"}` was sent.
4. Check that the status file holds the change and that the filter now counts the submission as Approved.

### Tests for User Story 2

- [X] T012 [P] [US2] Add tests to `tests/test_validation.py`.
  - `review_state` with an `EvaluationStore(tmp_path, ...)` returns:
    - for 3 records with 0 evaluated: `total=3, unevaluated=3, complete False`;
    - when all are Valid: `fully_valid True`;
    - with one Invalid: `complete True, fully_valid False, invalid == [that record]`.
  - `allowed_statuses`:
    - current `NONE` + fully valid → `[APPROVED, NOT_APPROVED, ON_HOLD]`;
    - current `NONE` + not fully valid → `[NOT_APPROVED, ON_HOLD]`;
    - current `APPROVED` → `[NOT_APPROVED, ON_HOLD]`;
    - current `ON_HOLD` + fully valid → `[APPROVED, NOT_APPROVED]`;
    - `NONE` is never returned.
  - `StatusChangeStore(tmp_path, "form.xlsx", "data.xlsx")`:
    - the path is `tmp_path / "validation" / "form__data.json"`;
    - `record()` writes the contract format of [contracts/status-changes-file.md](./contracts/status-changes-file.md) (`version` 1, `changes` list, labels as status values, `previous` `""` allowed);
    - a new instance reads it back;
    - recording the same `submission_id` twice keeps one entry (the latest);
    - `effective_status` returns the stored status, else the export status;
    - a corrupt file gives `load_error` set and an empty store, and the next `record()` renames it to `*.unreadable-<YYYYMMDD-HHMMSS>` and writes a fresh file;
    - the file never contains the session token string.
- [X] T013 [P] [US2] Create `tests/test_kobo_validation.py` using `tests/fake_http.py`, covering [contracts/kobo-validation-api.md](./contracts/kobo-validation-api.md).
  - `asset_uid_from_url`:
    - returns `"aBc123"` for `https://kf.kobotoolbox.org/api/v2/assets/aBc123/data/5/attachments/xyz/`;
    - returns `None` for `https://kc.kobotoolbox.org/media/original?media_file=a.jpg`.
  - `project_from_records` uses the first record with an asset uid, and its server.
  - `project_from_text`:
    - accepts `https://kf.kobotoolbox.org/#/forms/aBc123/data/table` and a bare `aBc123` with a default server;
    - raises `StatusUpdateError(NO_PROJECT)` for garbage.
  - `set_status` success:
    - one PATCH to `https://kf.kobotoolbox.org/api/v2/assets/aBc123/data/42/validation_status/`;
    - headers `Authorization: Token <key>`;
    - json `{"validation_status.uid": "validation_status_approved"}`;
    - a 200 answer of `{"uid": "validation_status_approved", "by_whom": "rev", "timestamp": 1765724531}` returns `AppliedStatus(APPROVED, "rev", <ISO UTC>)`.
  - Error mapping:
    - 401 → `ACCESS_EXPIRED`;
    - 403 → `NO_PERMISSION`;
    - 404 → `NOT_FOUND`;
    - 400 → `REJECTED`;
    - 503, `requests.ConnectionError` or `requests.Timeout` → `UNREACHABLE`;
    - 200 with a different `uid`, or a non-JSON body → `UNEXPECTED`.
  - Exact messages are as in the contract.
  - No request is sent when:
    - the session is `None` (`NOT_SIGNED_IN`);
    - the session server differs from the project server (`WRONG_SERVER`);
    - `submission_id` is not all digits (`NO_SUBMISSION_ID`).
  - The token never appears in an exception message.
- [X] T014 [P] [US2] Add tests to `tests/test_report.py` (see [contracts/report-format.md](./contracts/report-format.md)):
  - `evaluation_columns()` places `Validation set in tool`, `Validation set by`, `Validation set at (UTC)` right after `Kobo validation status`.
  - `build_report` without `status_changes` writes the parsed export label (`validation_status_on_hold` → `On hold`) and empty new columns.
  - With a `StatusChangeStore` holding an Approved change by `rev` (evaluator `Ana`), the rows of that submission show:
    - `Approved`;
    - `Yes`;
    - `rev (Ana)`;
    - the timestamp.
  - Other submissions are unchanged.
  - `tests/test_report_import.py` still imports a report with the new columns: add one case.
- [X] T015 [P] [US2] Add AppTest tests to `tests/test_app_validation.py`. Put a `FakeHttp` into the signed-in session's validation client: monkeypatch the factory created in T020 and set a `KoboSession` in `st.session_state` as `test_app_login.py` does.
  - The submission panel shows `Review: <done>/<total> images evaluated · <k> Invalid`.
  - With one unevaluated image:
    - `✅ Approve in Kobo` is disabled;
    - the caption is `1 image(s) of this submission are not evaluated yet.`
  - With one Invalid image:
    - Approve is disabled;
    - the caption is `Approval needs every image Valid; Invalid: <label>`;
    - Not approved and On hold stay enabled.
  - When all images are Valid:
    1. Click Approve, which shows the confirmation `Set submission 42 to **Approved** in Kobo project aBc123?`.
    2. Click **Cancel**: no PATCH is sent.
    3. Click Approve, then **Confirm**: exactly one PATCH is sent, the success message is `Submission 42 set to Approved in Kobo.`, and the status file has the change.
    4. After a rerun, the `Approved` filter includes the submission and the details show `set in tool by rev`.
  - A 403 answer shows the permission message and no change is stored.
  - A 401 answer signs out (the session is cleared).
  - Not signed in: all status buttons are disabled with the caption `Sign in to your Kobo account to change validation statuses.`
  - An export whose links have no asset uid shows the sidebar `Kobo project` input; after typing a uid, the buttons enable.

### Implementation for User Story 2

- [X] T016 [US2] Add to `src/evaluate_kobo_form_images/validation.py`:
  - frozen `ReviewState(total, unevaluated, invalid)` with properties `complete` and `fully_valid`;
  - `review_state(submission, store)`, which uses `store.get(record.key)` and `Verdict`;
  - `allowed_statuses(current, review)` per data-model rules:
    - "`APPROVED` only if `review.fully_valid` and `current is not APPROVED`";
    - "`NOT_APPROVED`, `ON_HOLD` always, except the one equal to `current`";
    - "`NONE` never".
- [X] T017 [US2] Add to `src/evaluate_kobo_form_images/validation.py`:
  - a `StatusChange` dataclass with fields `submission_id`, `asset_uid`, `server`, `status`, `previous`, `kobo_user`, `evaluator`, `changed_at`, where `status` must be one of `APPROVED`/`NOT_APPROVED`/`ON_HOLD`;
  - `StatusChangeStore(directory, form_file, data_file)`:
    - the path is `directory / "validation" / f"{_slug(stem(form))}__{_slug(stem(data))}.json"`; reuse `evaluation._slug`;
    - `load_error` / `backup_path`;
    - `get`;
    - `record` (replace by `submission_id`, atomic write via temp + `os.replace`, `ensure_ascii=False`, indent 2, renaming an unreadable file first);
    - `effective_status(submission)`.
  - Make T012 pass.
- [X] T018 [US2] Create `src/evaluate_kobo_form_images/kobo_validation.py` per [contracts/python-api.md](./contracts/python-api.md) and [contracts/kobo-validation-api.md](./contracts/kobo-validation-api.md):
  - `StatusUpdateErrorKind`;
  - `StatusUpdateError(kind, message)`;
  - an `HttpPatcher` Protocol;
  - `KoboProject`;
  - `asset_uid_from_url` (regex `/api/v2/assets/([A-Za-z0-9]+)/`);
  - `project_from_records`;
  - `project_from_text` (regex `#/forms/([A-Za-z0-9]+)` or `/assets/([A-Za-z0-9]+)`, or a bare `^[A-Za-z0-9]{6,}$` with the default server);
  - `AppliedStatus`;
  - `KoboValidationClient(session, http=None, timeout=30)`, defaulting `http` to `requests.Session()`, with `set_status(project, submission_id, status)`:
    - pre-checks;
    - PATCH with `json=`;
    - status-code mapping;
    - a `uid` check;
    - `timestamp` → ISO UTC seconds, falling back to now;
    - `by_whom` falling back to `session.username`.
  - Make T013 pass.
- [X] T019 [US2] In `src/evaluate_kobo_form_images/report.py`:
  - insert the three columns after `Kobo validation status` in `_SOURCE_COLUMNS`;
  - give `build_report` and `evaluation_row` an optional `status_changes: StatusChangeStore | None = None`;
  - write the effective label: parsed export label, unknown raw text kept, or the stored change;
  - write `Yes`, `kobo_user (evaluator)`, `changed_at` when a change exists.
  - Check that `report_import.REQUIRED_COLUMNS` does not need these columns.
  - Make T014 pass.
- [X] T020 [US2] In `src/evaluate_kobo_form_images/app.py`, part 1 (wiring):
  - in `main()`, create `StatusChangeStore(EVALUATIONS_DIR, form.file_name, scan_data_file)` next to the `EvaluationStore`, warning once per session if `load_error`;
  - add a factory `validation_client()` returning `KoboValidationClient(current_session())` (monkeypatchable in tests);
  - make `submission_status(submission)` return `status_store.effective_status(submission)` so the US1 filter and details use effective statuses;
  - resolve the project: `project_from_records(scan.records)`; if `None`, show `st.text_input("Kobo project", key="kobo_project", help=...)` in the account section and use `project_from_text`, showing errors as captions;
  - pass `status_changes=status_store` to the report export in `_export_block`.
- [X] T021 [US2] In `src/evaluate_kobo_form_images/app.py`, part 2: a `render_submission_panel(record, submissions, store, status_store, project)` below `render_details`, per [contracts/ui.md](./contracts/ui.md).
  - The header line shows the status, and "set in tool by … at …" when present.
  - The review line.
  - Three buttons, enabled per `allowed_statuses` and per the pre-checks (signed in, project, numeric id).
  - The disabled-reason captions.
  - A two-step confirmation using `st.session_state["pending_status"] = (submission_key, status)` with **Confirm** / **Cancel**.
  - On Confirm:
    1. call `validation_client().set_status(...)`;
    2. on success, `status_store.record(StatusChange(..., previous=current, evaluator=<evaluator name>))`, store a success message in session state and `st.rerun()`;
    3. on `StatusUpdateError`, show `st.error(message)`, calling `sign_out(EXPIRED_MESSAGE)` for `ACCESS_EXPIRED`;
    4. always clear `pending_status`.
  - Keep all logic calls in the modules. Make T015 pass.

**Checkpoint**: US1 + US2 fully functional with fake HTTP; the report shows effective statuses.

---

## Phase 5: User Story 3 - Download submission images to a local folder (Priority: P2)

**Goal**: Save original images of the current submission, or in bulk ("All images" / "Only Valid images"), into a chosen folder, traceably and without overwriting.

**Independent Test**:
1. Using a fake fetch, download one submission and then a bulk "Only Valid images" run into `tmp_path`.
2. Check the layout, the bytes, and the saved/skipped/failed counts.
3. Re-run and check that everything is skipped.

### Tests for User Story 3

- [X] T022 [P] [US3] Add tests to `tests/test_kobo_client.py` for `fetch_original`:
  - it returns the response bytes unchanged (non-JPEG bytes such as a PNG built with Pillow come back byte-identical);
  - it sends the `Authorization` header only to the session's own server;
  - nothing is written to the cache dir;
  - 401 → `ACCESS_EXPIRED`;
  - 404 → `NO_ACCESS`;
  - a connection error → `UNREACHABLE`;
  - unauthenticated 403 → `NOT_SIGNED_IN` (same mapping as `fetch`).
- [X] T023 [P] [US3] Create `tests/test_image_download.py` (see [contracts/download-layout.md](./contracts/download-layout.md)).
  - `safe_component`:
    - `'a<b>:c"d/e\\f|g?h*'` → `"a_b__c_d_e_f_g_h_"`;
    - control characters → `_`;
    - `"name. "` → `"name"`;
    - `"CON"` → `"CON_"`;
    - a 150-character `"x…x.jpg"` keeps `.jpg` and is ≤ 100 characters.
  - `plan_download`:
    - `ALL` includes every record;
    - `VALID_ONLY` includes only records with a `Valid` evaluation in an `EvaluationStore(tmp_path, ...)` (Invalid and unevaluated are excluded, whatever `validation_status`);
    - `CURRENT_SUBMISSION` includes only records of the given submission key.
  - Paths:
    - main sheet: `<form-slug>/<submission_id>/<question>__<file name>`;
    - repeat sheet: `…/<question>__r<row_index>__<file name>`;
    - no submission id: `uuid-<uuid>`;
    - empty file name → last URL segment, else `<key>.jpg`;
    - two items with the same path (case-insensitive) → the second gets `__<key[:8]>` before the extension;
    - the same input twice gives identical plans;
    - `plan.submissions` counts distinct submissions.
  - `check_destination`:
    - creates a missing nested folder;
    - raises `DownloadError` with a plain message for a path that is an existing file.
  - `run_download` with a fake `fetch`:
    - saves the exact bytes and reports `saved`;
    - a second run reports all `skipped`, with `fetch` not called;
    - a pre-existing different file at a target path is not overwritten and counts as skipped;
    - a fetch raising `ImageFetchError(NO_ACCESS, msg)` gives `failed == [(item, msg)]` while the others are still saved;
    - no `*.part-*` files remain after success or failure;
    - `progress` is called with `(done, total)` ending at `(n, n)`;
    - an `ACCESS_EXPIRED` failure stops the remaining items, which fail with the expired message.
- [X] T024 [P] [US3] Add AppTest tests to `tests/test_app_validation.py` for the sidebar expander `Download images`.
  - Not signed in: the buttons are disabled and the caption is `Sign in to Kobo to download images.`
  - Signed in, with `fetch_original` monkeypatched to return fixed bytes and the destination set to `tmp_path / "out"`:
    - `Download this submission` saves that submission's files and shows `Saved n, skipped 0 (already in the folder), failed 0.`
    - radio `Only Valid images` shows the caption `<n> submissions · <m> images` and then saves only Valid images.
  - Destination = an existing file → an error is shown and nothing is saved.

### Implementation for User Story 3

- [X] T025 [US3] Add `KoboImageClient.fetch_original(url) -> bytes` to `src/evaluate_kobo_form_images/kobo_client.py`:
  - same headers, exception and `_failure` mapping as `fetch`;
  - return `response.content` unchanged;
  - no cache, no `to_display_jpeg`.
  - Factor the shared request/error code into a private `_get(url)` used by both methods.
  - Make T022 pass.
- [X] T026 [US3] Create `src/evaluate_kobo_form_images/image_download.py` with:
  - `DownloadScope`;
  - `DownloadError(message)`;
  - `DownloadItem`, `DownloadPlan`, `DownloadResult`;
  - `safe_component` (reserved names `CON PRN AUX NUL COM1–COM9 LPT1–LPT9`, max 100 characters keeping the extension);
  - `plan_download(records, scope, store, destination, current_submission=None)`, which uses `validation.submission_key` and `evaluation._slug` for the form folder, and the naming and collision rules of the layout contract.
- [X] T027 [US3] In `src/evaluate_kobo_form_images/image_download.py`, implement `check_destination(path)`:
  - `mkdir(parents=True, exist_ok=True)`;
  - a write probe with a temporary file;
  - map `OSError` / not-a-directory to `DownloadError("The folder '<path>' cannot be used: <reason>.")`.

  Then implement `run_download(plan, fetch, progress=None, workers=4)`:
  - skip existing targets without calling `fetch`;
  - run a `ThreadPoolExecutor` for the rest;
  - for each item, create its parent dirs, write `<final>.part-<uuid4 hex>`, and `os.replace` it only if the final name does not exist (else unlink the temp file and count skipped);
  - unlink the temp file on any error;
  - collect `ImageFetchError` messages as failures;
  - on `ACCESS_EXPIRED`, cancel pending futures and mark them failed with `EXPIRED_MESSAGE`;
  - call `progress` from the calling thread as futures complete.
  - Make T023 pass.
- [X] T028 [US3] In `src/evaluate_kobo_form_images/app.py`, add `DOWNLOAD_DIR = Path(os.getenv("IMAGE_DOWNLOAD_DIR", "downloads"))` and `render_download_section(scan, store, current_submission_key)`: a sidebar expander `Download images` per [contracts/ui.md](./contracts/ui.md).
  - Destination text input.
  - `Download this submission` button.
  - Radio `Bulk download` (`All images` / `Only Valid images`) with the plan-count caption, and a `Download images` button.
  - Buttons disabled when not signed in.
  - `check_destination` errors shown as `st.error`.
  - `st.progress` driven by the `progress` callback.
  - The final summary (`st.success` or `st.warning`), plus an expander listing the failures.
  - On an expired-access failure, call `sign_out(EXPIRED_MESSAGE)`.
  - Make T024 pass.

**Checkpoint**: All three stories work independently; the full suite is green.

---

## Phase 6: Polish & Cross-Cutting Concerns

- [X] T029 [P] Update `README.md` (user guide):
  - a section **"Kobo validation status"**: filter, panel, the rule "Approved only when every image is Valid", Not approved / On hold / undo, confirmation, the required Kobo permission "Validate submissions", and the local record in `evaluations/validation/`;
  - a section **"Downloading images"**: current submission vs bulk "All images" / "Only Valid images", folder layout, never overwrites, re-runs skip existing files;
  - troubleshooting entries for the permission, wrong-server, project-not-identified and folder errors;
  - the configuration row `IMAGE_DOWNLOAD_DIR`;
  - the report columns.
- [X] T030 [P] Update `tests/test_release_to_main.py`: add `"downloads/a.jpg"` and `"evaluations/validation/form__data.json"` to `NOT_PUBLISHED`, and confirm the new `src/evaluate_kobo_form_images/*.py` modules are published (add `"src/evaluate_kobo_form_images/validation.py"` to `PUBLISHED`).
- [X] T031 Grep the new code and tests to confirm that no token, password or real field data appears in logs, files or fixtures, and that the session token is only sent as an `Authorization` header to `session.server` (Principle VI, FR-016).
- [X] T032 Run `make check`. Fix Ruff, format and `ty` findings:
  - `# noqa: RUF001` only for intentional emoji labels;
  - no blanket ignores.
- [ ] T033 Run the quickstart manual scenarios Q1–Q12 in [quickstart.md](./quickstart.md) against a Kobo **test** project (the user performs the real-server checks, especially Q4 and Q7). Record the results in the PR description, not in the repo.
- [X] T034 Mark all tasks `[X]` in `specs/006-kobo-validation-status/tasks.md` and confirm that `git status` shows nothing from `evaluations/`, `downloads/`, `data/` or `forms/`.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: no dependencies; T002–T004 run in parallel after T001.
- **Foundational (Phase 2)**: after Setup; blocks all stories.
- **US1 (Phase 3)**: after Foundational.
- **US2 (Phase 4)**: after Foundational. It reuses the US1 filter: T020 replaces the US1 status helper, so do US1 first.
- **US3 (Phase 5)**: after Foundational only (`submission_key`); independent of US1/US2 (its app.py tasks touch a separate sidebar section).
- **Polish (Phase 6)**: after the desired stories.

### Within Each User Story

- Tests ([P]) are written first and fail, then the implementation makes them pass.
- `validation.py` tasks (T016 → T017) come before `kobo_validation.py` (T018), which comes before app wiring (T020 → T021).
- `kobo_client.py` (T025) and `image_download.py` (T026 → T027) come before the app (T028).
- All `app.py` tasks (T011, T020, T021, T028) are sequential (same file).

### Parallel Opportunities

- Phase 1: T002, T003, T004.
- Phase 2: T005, T006, T007.
- US2 tests: T012, T013, T014, T015. T016/T017 (validation.py) and T018 (kobo_validation.py) and T019 (report.py) are in different files and can proceed in parallel once their tests exist.
- US3 tests: T022, T023, T024. T025 runs in parallel with T026.
- Polish: T029, T030.

## Parallel Example: User Story 2

```text
Task: "T012 tests for review_state / allowed_statuses / StatusChangeStore in tests/test_validation.py"
Task: "T013 tests for KoboValidationClient in tests/test_kobo_validation.py"
Task: "T014 report validation columns in tests/test_report.py"
Task: "T015 AppTest submission panel in tests/test_app_validation.py"
then
Task: "T016+T017 validation.py" | "T018 kobo_validation.py" | "T019 report.py"
```

## Parallel Example: User Story 3

```text
Task: "T022 fetch_original tests in tests/test_kobo_client.py"
Task: "T023 tests/test_image_download.py"
then
Task: "T025 kobo_client.fetch_original" | "T026–T027 image_download.py"
```

## Implementation Strategy

### MVP First (User Story 1 only)

1. Phase 1 + Phase 2.
2. Phase 3 (US1): a read-only filter. It is immediately useful and makes no Kobo writes.
3. **Stop and validate** with quickstart Q1–Q2.

### Incremental Delivery

1. US1, the filter (MVP).
2. US2, status changes. Validate against a Kobo test project (Q3–Q9) before merging; this is the only Kobo write.
3. US3, downloads (Q10–Q12).
4. Polish. Then open one PR into `develop` (no AI attribution); release to `main` later with `scripts/release_to_main.py`.
