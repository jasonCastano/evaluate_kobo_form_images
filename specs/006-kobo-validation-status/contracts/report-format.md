# Contract: report format changes (extends 002 / 005)

`Evaluations` sheet:

| Column | Change |
|--------|--------|
| `Kobo validation status` | Now the **effective** status label: `Approved`, `Not approved`, `On hold`, empty, or the raw unknown export value. |
| `Validation set in tool` | **New**, right after `Kobo validation status`: `Yes` when the status was changed from the tool, else empty. |
| `Validation set by` | **New**: `<kobo_user>` plus ` (<evaluator>)` when an evaluator name was given; else empty. |
| `Validation set at (UTC)` | **New**: `changed_at` of the change; else empty. |

All other columns, sheets and their order are unchanged. Report import (`report_import.py`)
reads columns by name and ignores these columns; importing never changes validation statuses.

`build_report(..., status_changes: StatusChangeStore | None = None)` — when `None`, the three
new columns are present but empty and `Kobo validation status` is the parsed export label.
