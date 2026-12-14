<!--
Sync Impact Report
- Version: 2.0.0 → 2.1.0 (2026-12-14)
- Added principle: IX. Confirmed, Minimal Kobo Writes (MINOR: the app may change a
  submission's Kobo validation status, feature 006)
- Modified: IV module list (+ validation, kobo_validation, image_download); Technology &
  Data Constraints (validation-status write); Governance (I–IX)
- Previous: 1.1.0 → 2.0.0 (2026-11-19) Principle III redefined (feature 005)
- Principles defined: I–IX
- Templates requiring updates: none (plan/spec/tasks templates read this file as-is)
- Follow-up TODOs: none
-->

# Evaluate Kobo Form Images Constitution

> This is the Spec Kit view of the project's governing rules. The **authoritative, detailed
> source of truth is [`/CONSTITUTION.md`](../../CONSTITUTION.md)** (stack, architecture,
> structure, decision log). Both files MUST stay consistent; any amendment updates both in
> the same commit.

## Core Principles

### I. Human Judgment, Full Traceability

The app supports human evaluators; it never auto-classifies images. Every evaluation MUST be
traceable to its source: form file and title, data file, data sheet, Excel row, submission
ID/UUID, repeat index, question name/label/group, image file name and image URL. Records are
identified by a stable key so work can be resumed.

### II. No Image Silently Dropped

Every `<header>_URL` column of a Kobo export MUST produce image records. Columns are matched
to form questions by XML name, then by any label (all languages, markup/case/spacing/group
prefix insensitive, duplicates resolved in form order). Unmatched columns are still listed and
flagged as unmapped.

### III. Controlled Evaluation Vocabulary

An evaluation is **Valid** or **Invalid** (closed list). Invalid requires at least one reason;
comments are optional free text. The four **default reasons** `Low lighting`,
`Too bright / overexposed`, `Out of focus / blurry`, `Invalid image content` are fixed, always
listed first and cannot be renamed or hidden. Evaluators MAY add **custom reasons** that
follow the name rules (1–60 characters, no `;`, no control characters, unique ignoring case
and spacing). Custom reasons are local data (git-ignored `evaluations/custom_reasons.json`),
shared by all forms of the installation, never deleted (only hidden), and get their own
report columns. Changing the defaults or the verdicts is a constitutional (MAJOR) change.

### IV. Logic Outside the UI

Business logic lives in tested modules (`xlsform`, `kobo_export`, `kobo_client`,
`evaluation`, `reasons`, `report`, `report_import`, `validation`, `kobo_validation`,
`image_download`). `app.py` (Streamlit) only orchestrates widgets and calls them.

### V. Test-Backed Quality Gates (NON-NEGOTIABLE)

`make check` (Ruff lint + format, `ty` type check, pytest) MUST pass before every commit and
in CI. New behavior ships with pytest tests following Arrange-Act-Assert, using **synthetic**
fixtures only. Pre-commit hooks are never skipped.

### VI. Data Protection

Field data never enters Git: Kobo forms, exports, evaluation files, Excel reports, downloaded
images and Kobo API tokens are git-ignored. Specs, plans, tasks and tests MUST NOT embed real
farmer/enumerator data or tokens.

### VII. English Only

UI, code, identifiers, comments, docs, specs, plans, tasks, reports and commit messages are
written in English.

### VIII. Human Authorship Only

Only human maintainers appear as contributors. Commits and PRs MUST NOT include
`Co-Authored-By:` trailers for AI assistants or bots, "Generated with ..." footers, or bot
identities. Dependabot and any bot that commits or opens PRs stay disabled; CI never commits.

### IX. Confirmed, Minimal Kobo Writes

The only write the app makes to Kobo is a submission's **validation status** (`Approved`,
`Not approved`, `On hold`), one submission per explicitly confirmed action, with the
signed-in account's host-scoped key. No other submission data is ever changed. `Approved`
requires every image of the submission to be evaluated `Valid`. Each change is recorded
locally (git-ignored) with the Kobo user, the evaluator and the UTC time.

## Technology & Data Constraints

- Python 3.13+, src-layout package `evaluate_kobo_form_images`, build backend `uv_build`.
- Dependencies and environments only through `uv` (`uv add`); `pip` and `requirements.txt`
  are forbidden; `uv.lock` is committed. The project always uses its own `.venv`.
- UI: Streamlit. Excel I/O: openpyxl. HTTP/images: requests + Pillow. Config: `.env`.
- Kobo attachments are private: downloads use `Authorization: Token <KOBO_API_TOKEN>`.
- Kobo validation statuses are changed via
  `PATCH /api/v2/assets/<uid>/data/<id>/validation_status/` (Principle IX only).
- Downloaded original images go to a git-ignored folder (default `downloads/`) and are never
  overwritten.
- Inputs are Kobo XLSForm `.xlsx` files and Kobo `.xlsx` data exports (any header mode).

## Development Workflow

1. Spec-driven flow for new features: `/speckit-specify` → (`/speckit-clarify`) →
   `/speckit-plan` → `/speckit-tasks` → (`/speckit-analyze`) → `/speckit-implement`.
   Feature artifacts live in `specs/NNN-feature-name/`.
2. Work on a branch created from `develop` (`feat/…`, `fix/…`, `docs/…`, or Spec Kit
   `NNN-feature-name`), Conventional Commits in imperative mood, PR into `develop` with green
   CI, Squash & Merge. `main` is user-only and receives allowlisted releases only
   (`scripts/release_to_main.py`, see `/DEVELOPMENT.md`).
3. Any architectural, technology or process change updates `/CONSTITUTION.md` (and this
   file when principles are affected) in the same commit.

## Governance

This constitution and `/CONSTITUTION.md` supersede other practices. Plans MUST pass a
Constitution Check against Principles I–IX; violations require explicit justification in the
plan's Complexity Tracking. Amendments: document the change and rationale in the
`/CONSTITUTION.md` decision log, bump this version (MAJOR: principle removed/redefined;
MINOR: principle/section added; PATCH: clarification), and update both files together.

**Version**: 2.1.0 | **Ratified**: 2026-11-12 | **Last Amended**: 2026-12-14
