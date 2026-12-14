# Contract: Kobo validation status API (outgoing)

Used by `kobo_validation.KoboValidationClient`. Tests use a fake HTTP object; no real server.

## Request

```text
PATCH {server}/api/v2/assets/{asset_uid}/data/{submission_id}/validation_status/
Authorization: Token {api_key}          # only if server == session.server (host-scoped)
Content-Type: application/json
Accept: application/json

{"validation_status.uid": "validation_status_approved" | "validation_status_not_approved" | "validation_status_on_hold"}
```

- `server` must equal the signed-in session's server; otherwise no request is sent and the
  error is `WRONG_SERVER` ("This project is on <label>. Sign in to that server to change its
  validation status.").
- `submission_id` must be all digits; otherwise `NO_SUBMISSION_ID`, no request.
- Timeout: 30 s (same as `kobo_auth.TIMEOUT_SECONDS`).

## Success

HTTP 200 with JSON containing at least `uid`; the change is applied only if
`uid == requested code`. Optional `by_whom` (str) and `timestamp` (int, epoch seconds) are
used for `StatusChange.kobo_user` / `changed_at` when present.

## Failures → `StatusUpdateError(kind, message)`

| Condition | kind | Message (English, plain) |
|-----------|------|--------------------------|
| Not signed in | `NOT_SIGNED_IN` | "Sign in to your Kobo account to change validation statuses." |
| 401 | `ACCESS_EXPIRED` | "Your Kobo access expired or was revoked. Please sign in again." (UI signs out, as for images) |
| 403 | `NO_PERMISSION` | "Your Kobo account cannot validate submissions of this project. Ask the project owner for the 'Validate submissions' permission." |
| 404 | `NOT_FOUND` | "Kobo could not find submission <id> in this project (it may have been deleted, or the project is not shared with you)." |
| 400 / other 4xx | `REJECTED` | "Kobo rejected the change (HTTP <code>)." |
| 5xx, timeout, connection error | `UNREACHABLE` | "Kobo (<label>) cannot be reached. The status was not changed; check your connection and retry." |
| 200 but `uid` ≠ requested / not JSON | `UNEXPECTED` | "Kobo answered unexpectedly; the status may not have changed. Check it in Kobo and retry." |
| Pre-checks above | `WRONG_SERVER`, `NO_SUBMISSION_ID`, `NO_PROJECT` | see above / "This export does not identify the Kobo project. Paste the project link in 'Kobo project'." |

In every failure case nothing is written to the `StatusChangeStore`.

## Asset uid from links

`asset_uid_from_url(url) -> str | None` matches `/api/v2/assets/(?P<uid>[A-Za-z0-9]+)/`
in the URL path. `project_from_text` accepts a full project URL
(`https://<server>/#/forms/<uid>/...` or any URL containing `/assets/<uid>/`) or a bare uid
(then the server of the export's image links, or the signed-in server, is used).
