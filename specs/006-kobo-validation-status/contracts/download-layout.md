# Contract: image download layout

```text
<destination>/
└── <form-slug>/                       # slug of the form file stem (as EvaluationStore)
    └── <submission-folder>/           # submission_id, else "uuid-<submission_uuid>", else "record-<record key>"
        └── <question>[__r<repeat index>]__<original file name>
```

- `<question>` = question name; `__r<n>` is added only for records from repeat-group sheets
  (non-empty `row_index` on a sheet other than the first).
- `<original file name>` = `ImageRecord.image_file_name`; if empty, the last path segment of
  the image URL; if still empty, `<record key>.jpg`.
- Every path component is sanitized: characters `<>:"/\|?*` and control characters → `_`;
  trailing dots/spaces removed; Windows reserved names (`CON`, `NUL`, `COM1`, ...) get a `_`
  suffix; each component capped at 100 characters (extension kept).
- If two items of one plan get the same relative path (case-insensitive), the later ones get
  `__<record key[:8]>` before the extension. Planning is deterministic, so a re-run produces the
  same names.
- Writing: download to `<final>.part-<random hex>` in the same folder, then rename to the final
  name **only if it does not exist**; otherwise delete the temp file and count `SKIPPED`.
  An existing final file is `SKIPPED` without any request to Kobo. Files are never overwritten
  or deleted; on failure the temp file is removed.
- Bytes are saved exactly as served by Kobo (original file, no conversion).

## Summary shown after a run

`Saved N, skipped M (already in the folder), failed K.` followed, when K > 0, by a list
`<relative path>: <reason message>` (reason messages from `FetchFailure`, e.g. "Your account
does not have access to this image (or it no longer exists in Kobo).").
