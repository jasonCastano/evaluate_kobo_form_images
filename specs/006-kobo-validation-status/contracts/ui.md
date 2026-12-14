# Contract: UI (Streamlit, `app.py`)

All texts in English. Logic is delegated to `validation`, `kobo_validation`, `image_download`.

## Filters row

Adds a **"Kobo validation"** selectbox (`All`, `Approved`, `Pending approval`; key
`filter_validation`) next to the existing filters. Records pass if their submission's
effective status matches. Under the filters: caption
`<n> submissions · <m> images match the filters.`
If `scan.has_validation_column` is `False`: info
"This export has no validation status column; all submissions are treated as pending."

## Submission panel (below the image details)

```text
Submission <id> · Kobo validation: <Approved|Not approved|On hold|No status>  [· set in tool by <user> at <time>]
Review: <done>/<total> images evaluated · <k> Invalid
[✅ Approve in Kobo] [⛔ Not approved] [⏸ On hold]      # only allowed_statuses(...) are enabled
```

- When Approved is not allowed, a caption explains: "<u> image(s) of this submission are not
  evaluated yet." and/or "Approval needs every image Valid; Invalid: <question labels>."
- Clicking a status button stores a pending choice; a confirmation box appears:
  "Set submission <id> to **<status>** in Kobo project <asset uid>?" with
  **Confirm** and **Cancel**. Only Confirm sends the request.
- Success: `st.success("Submission <id> set to <status> in Kobo.")`, store updated, rerun.
- Failure: `st.error(<StatusUpdateError.message>)`; `ACCESS_EXPIRED` signs out (as images do).
- Not signed in / wrong server / no project / no submission id: buttons disabled with the
  matching message as caption.
- If the project cannot be derived from the export, a sidebar text input **"Kobo project"**
  (link or uid) appears in the account section.

## Download section (sidebar expander "Download images")

- Text input **"Destination folder"** (default `IMAGE_DOWNLOAD_DIR` or `downloads`).
- Button **"Download this submission"** (current submission).
- Radio **"Bulk download"**: `All images` / `Only Valid images`, caption
  `<n> submissions · <m> images`, button **"Download images"**.
- Not signed in → buttons disabled, caption "Sign in to Kobo to download images."
- During a run: `st.progress` with `Downloading <i> of <n>...`; at the end the summary from
  [download-layout.md](./download-layout.md) (`st.success` if no failures, else `st.warning`
  plus an expander with the failures).
- Invalid destination → `st.error(<DownloadError.message>)`, nothing downloaded.

## Report

Export passes the `StatusChangeStore` to `build_report` (see report-format contract).
