# Contract: status changes file

Path: `<EVALUATIONS_DIR>/validation/<form-slug>__<data-slug>.json` (git-ignored through
`/evaluations/`). One file per *(form, data export)* pair; slugs as in `EvaluationStore`.

```json
{
  "version": 1,
  "form_file": "my_form.xlsx",
  "data_file": "my_export.xlsx",
  "updated_at": "2026-12-14T15:02:11+00:00",
  "changes": [
    {
      "submission_id": "123456789",
      "asset_uid": "aBcDeF123",
      "server": "https://kf.kobotoolbox.org",
      "status": "Approved",
      "previous": "",
      "kobo_user": "reviewer1",
      "evaluator": "Ana",
      "changed_at": "2026-12-14T15:02:11+00:00"
    }
  ]
}
```

Rules:
- `status` ∈ {`Approved`, `Not approved`, `On hold`}; `previous` may also be `""` (no status).
- At most one entry per `submission_id` (the latest change replaces the earlier one).
- Written atomically (temp file + replace), UTF-8, `ensure_ascii=False`, indent 2.
- Never contains API keys or passwords.
- Unknown keys are ignored; an unreadable file or unknown `version` → empty store with
  `load_error`; preserved and renamed `.unreadable-<YYYYMMDD-HHMMSS>` on the next write.
- Not included in reports import/merge and not touched by `rename_reason_in_stores` (sub-folder).
