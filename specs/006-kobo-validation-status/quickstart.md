# Quickstart: validate feature 006

Prerequisites: `make dev` done; a Kobo test project **you own** (not field data) with an
image question and ≥ 3 submissions, exported to `.xlsx` ("XML values and headers") into
`data/`, its XLSForm in `forms/`; a Kobo account with "Validate submissions" permission and a
second account without it. Never commit these files.

## Automated

```bash
make check        # Ruff, format, ty, pytest (synthetic fixtures + fake HTTP only)
```

Expected: all tests pass, including `tests/test_validation.py`, `tests/test_kobo_validation.py`,
`tests/test_image_download.py`, `tests/test_app_validation.py` and the updated report tests.

## Manual (make run)

| # | Scenario | Expected |
|---|----------|----------|
| Q1 | In Kobo set submission A = Approved, B = On hold, leave C empty; export; load in the app; filter "Pending approval", then "Approved" | Pending shows only images of B and C; Approved only A; counters match (US1). |
| Q2 | Load an export without the validation column (remove it in a copy) | Info message; all images listed as pending (FR-004). |
| Q3 | On C, evaluate one image Invalid | "Approve in Kobo" disabled with the Invalid caption; Not approved / On hold enabled (Q1 = A). |
| Q4 | On C, evaluate all images Valid, Approve → Confirm | Success message; Kobo web Data table shows C Approved (SC-003); filter counts update. |
| Q5 | Restart the app with the same files | C still Approved, "set in tool by ..." shown (FR-009). |
| Q6 | Set C to On hold → Confirm | Kobo shows On hold (undo of an approval). |
| Q7 | Sign in with the account without permission; try a change | Permission message; nothing changes in Kobo or the app. |
| Q8 | Disconnect the network; try a change | "cannot be reached" message; status unchanged. |
| Q9 | Export the report | `Kobo validation status` shows effective statuses; the three new columns filled for C. |
| Q10 | Download this submission to an empty folder | Original files (same size as in Kobo) under `<form>/<submission id>/`; summary "Saved n". |
| Q11 | Bulk "Only Valid images", then "All images" to the same folder | First saves only Valid images; second saves the rest and skips existing ones; nothing overwritten (SC-005). |
| Q12 | Destination = a path to an existing file / a read-only location | Error message; nothing downloaded. |

After Q1–Q12 delete the test downloads; keep `evaluations/` and `downloads/` out of Git
(`git status` shows nothing from them).
