# Implementation Plan: Kobo Validation Status, Approval and Image Download

**Branch**: `006-kobo-validation-status` | **Date**: 2026-12-14 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/006-kobo-validation-status/spec.md`

## Summary

Let evaluators filter submissions by their Kobo validation status (All / Approved / Pending
approval), change a submission's status in Kobo from the tool (Approved only when every image
of the submission is Valid; Not approved and On hold at any time; each change confirmed), and
download the original images to a local folder (current submission, or bulk with "All images"
/ "Only Valid images").

Technically:
- A new `validation.py` parses export statuses, groups image records into submissions, derives
  the review state and the allowed statuses, and persists changes made from the tool in
  `evaluations/validation/<form>__<data>.json`.
- A new `kobo_validation.py` sends `PATCH .../data/<id>/validation_status/` with the signed-in,
  host-scoped API key and maps errors to plain-English messages.
- A new `image_download.py` plans deterministic, traceable file paths and saves originals
  (fetched with a new `KoboImageClient.fetch_original`) without ever overwriting.
- The report shows the effective status plus who changed it.
- The UI gains a validation filter, a submission panel with confirmed status buttons, and a
  "Download images" sidebar section.
- The constitution gains Principle IX (confirmed, minimal Kobo writes), going from 2.0.0 to
  2.1.0.

## Technical Context

**Language/Version**: Python 3.13

**Primary Dependencies**: Streamlit 1.67, requests, Pillow, openpyxl (all existing); no new
dependencies

**Storage**: local files:
- new `evaluations/validation/<form>__<data>.json` (status changes)
- original images under a user-chosen folder (default `downloads/`, git-ignored)
- existing autosave and reason catalogue unchanged

**Testing**: pytest with synthetic exports, a fake HTTP object for GET/PATCH, `tmp_path` for
downloads, and `streamlit.testing.v1.AppTest` for UI; `make check`

**Target Platform**: local Streamlit app on Windows / macOS / Linux (Windows path rules
enforced for file names)

**Project Type**: single-package desktop-style web app (src-layout)

**Performance Goals**:
- Filter recomputation < 1 s for 5,000 images.
- A status change takes one HTTP round trip (< 3 s typical).
- Downloads run 4 in parallel; 100 submissions (~300 images) are limited only by network speed.

**Constraints**:
- Never write to Kobo except a validation status, and only after confirmation.
- Never overwrite or partially write files.
- The API key is only sent to its own server and never written to disk.
- English UI.

**Scale/Scope**: one evaluator per installation; 3 user stories (2×P1, P2); 3 new modules, 4
changed modules

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Status | Notes |
|-----------|--------|-------|
| I. Human Judgment, Full Traceability | ✅ | Status changes are human, confirmed, and recorded with Kobo user, evaluator and time. Downloads keep form / submission / question in the path. |
| II. No Image Silently Dropped | ✅ | Unknown or absent status means pending, so images are still shown. The validation filter only narrows the view. |
| III. Controlled Evaluation Vocabulary | ✅ | Verdicts and reasons are unchanged. "Only Valid images" uses the existing verdict. |
| IV. Logic Outside the UI | ✅ | Rules (allowed statuses, review state, path planning, API errors) live in the new modules. `app.py` only orchestrates. |
| V. Test-Backed Quality Gates | ✅ | New tests per module plus AppTest. There are no network calls in tests. |
| VI. Data Protection | ✅ | `downloads/` is git-ignored and `evaluations/` already is. Tokens stay in memory and are host-scoped. No real data in tests. |
| VII. English Only | ✅ | UI, docs and messages are in English. |
| VIII. Human Authorship Only | ✅ | No attribution in commits or PRs. |
| **Scope rule** `CONSTITUTION.md` §1 "does not … change validation statuses" | ⚠️ → amended | Justified in Complexity Tracking. The amendment (new Principle IX, MINOR 2.1.0) ships in the same PR (R10). |

**Post-design re-check (after Phase 1)**: still passes. The design changes only the validation
status (contract `kobo-validation-api.md`), one submission per confirmed action. No other Kobo
endpoint is written to.

## Project Structure

### Documentation (this feature)

```text
specs/006-kobo-validation-status/
├── spec.md · plan.md · research.md · data-model.md · quickstart.md
├── checklists/requirements.md
├── contracts/
│   ├── kobo-validation-api.md
│   ├── status-changes-file.md
│   ├── download-layout.md
│   ├── report-format.md
│   ├── python-api.md
│   └── ui.md
└── tasks.md            # /speckit-tasks
```

### Source Code (repository root)

```text
src/evaluate_kobo_form_images/
├── validation.py        # NEW: ValidationStatus, submissions, review state, allowed statuses, StatusChangeStore
├── kobo_validation.py   # NEW: KoboProject, asset uid parsing, KoboValidationClient (PATCH status)
├── image_download.py    # NEW: DownloadScope, plan_download, check_destination, run_download
├── kobo_client.py       # + fetch_original()
├── kobo_export.py       # + ExportScan.has_validation_column
├── report.py            # effective status + 3 validation columns
└── app.py               # validation filter, submission panel, download section, wiring

tests/
├── fake_http.py                # + patch() support for the fake HTTP object
├── test_validation.py          # NEW
├── test_kobo_validation.py     # NEW (fake PATCH)
├── test_image_download.py      # NEW (tmp_path, fake fetch)
├── test_app_validation.py      # NEW (AppTest)
├── test_kobo_client.py         # + fetch_original
├── test_kobo_export.py         # + has_validation_column
└── test_report.py              # + validation columns

.gitignore, .env.example        # /downloads/, IMAGE_DOWNLOAD_DIR
README.md                       # user guide: filter, statuses, downloads, permission
CONSTITUTION.md, .specify/memory/constitution.md   # Principle IX, scope, modules, decision log
```

**Structure Decision**: keep the existing single src-layout package; one new module per
concern (status rules / Kobo write API / downloads), mirroring `reasons.py`,
`kobo_client.py`, `report.py`.

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| Writing to Kobo, which `CONSTITUTION.md` §1 Non-purpose currently forbids | The user explicitly asked to approve submissions in the Kobo project from the tool (US2). | Keeping the tool read-only and asking users to approve in the Kobo web page defeats the main goal of the request. Risk is contained by Principle IX: only the validation status, one submission per confirmed action, host-scoped key, and full local record. |
