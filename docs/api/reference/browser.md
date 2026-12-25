# `POST /browser/sessions`

Low-level primitive: opens a rendered browser session for interaction, navigation, and extraction on JavaScript-heavy or flow-dependent pages where a static fetch is insufficient.

## Request

```json
{
  "url": "https://example.com/product/123",
  "credential_id": "cred_9f45c7e8b0b94414",
  "session_state_id": "bstate_ae3ea7b574c9445d",
  "actions": [
    { "type": "click", "selector": "#accept-cookies" },
    { "type": "wait_for", "selector": ".price" },
    { "type": "fill_credential", "selector": "#username", "field": "username" },
    { "type": "fill_credential", "selector": "#password", "field": "secret" },
    { "type": "extract", "selector": ".price" }
  ]
}
```

Only `url` is required. At most 20 actions are allowed; they run in order.

| Action | Fields | Effect |
|---|---|---|
| `click` | `selector` | Click the element |
| `type` | `selector`, `text` | Replace the value of an input field |
| `wait_for` | `selector`, optional `state` (`visible` by default, `attached`, `detached`, `hidden`) | Wait for the element |
| `scroll` | `selector`, or `amount` in pixels (700 by default) | Scroll to the element or down the page |
| `extract` | optional `selector` (`body` by default) and `attribute` | Add the element's text, and the attribute's `value`, to `extracted` |
| `fill_credential` | `selector`, `field` (`username` or `secret`) | Fill a field from the stored credential; needs `credential_id` |

## Response

```json
{
  "session_id": "sess_e8b48965364d4d7d",
  "url": "https://example.com/product/123",
  "status": "complete",
  "actions": [
    { "index": 0, "type": "click", "status": "complete" },
    { "index": 1, "type": "wait_for", "status": "complete" },
    { "index": 2, "type": "fill_credential", "status": "complete" },
    { "index": 3, "type": "fill_credential", "status": "complete" },
    { "index": 4, "type": "extract", "status": "complete" }
  ],
  "extracted": [ { "selector": ".price", "text": "₹42,999" } ],
  "title": "Product",
  "text": "Product ₹42,999",
  "html": "<html>...</html>",
  "warnings": []
}
```

`error` is present only when an action or the page failed. The session ends with the request; `session_id` cannot be used to continue it.

## How pages are opened

Without actions, credential, and session state, the page is read with [Obscura](https://github.com/h4ckf0r0day/obscura) when it is installed (`python -m agentweb.obscura install`). Everything else needs the `browser` extra and a Chromium browser, for example from `playwright install chromium` or at the path in `AGENTWEB_CHROMIUM_PATH`. If no suitable browser is available, the route returns `503 browser_unavailable`.

Every Chromium request creates a fresh browser context and, by default, runs through a bounded spawned browser-worker process pool. Worker processes are created lazily, capped at eight, recycled after a bounded number of tasks, and terminated on session timeout or explicit engine shutdown. `AGENTWEB_BROWSER_PROCESS_WORKERS=0` disables process dispatch and retains the direct in-process execution path; the default is one worker process.

Each Chromium session is isolated per request, loads HTTP(S) resources only from the page's own origin, and does not accept raw credentials in action payloads. A page that needs scripts from another host can therefore look incomplete. Administrators create credentials through `POST /admin/browser-credentials` with `label`, `username`, and `secret`; the secret is encrypted at rest with the provider-backed `AGENTWEB_BROWSER_CREDENTIAL_KEY`, and responses expose only an opaque ID and non-secret metadata. A browser request may supply that `credential_id` and use `fill_credential` actions with `field: "username"` or `field: "secret"`.

Authorized operators can create reusable encrypted Playwright-compatible storage state through `POST /admin/browser-session-states` with `label`, an absolute HTTP(S) `origin`, and a JSON `state` containing cookies and/or origin storage. The response and `GET /admin/browser-session-states` expose only `id`, label, normalized origin, timestamps, and revocation metadata; cookie values, local-storage values, and session tokens are never returned. Supply the resulting `session_state_id` to `/browser/sessions` only for the same origin. State is resolved only for the authenticated organization, and cross-origin or revoked references are rejected. Use `DELETE /admin/browser-session-states/{id}` to revoke state. `DELETE /admin/data` accepts `kind: "session_states"` for organization-wide cleanup.

Supported action types are `click`, `type`, `wait_for`, `scroll`, `extract`, and `fill_credential`. Individual actions are limited to 30 seconds and the full session to 90 seconds. A failed action is retried once. If it fails again, the remaining actions are skipped and the response has `status: "partial"` with the results so far. An unknown action type or a missing `selector` returns `400` before the browser starts. Worker-process timeouts remain retryable browser errors, and typed availability/action errors are preserved across the process boundary. Credential values and injected session-state values are scrubbed from browser output, errors, and persisted traces. Session state is encrypted at rest and is not returned by browser responses.

Use `GET /admin/browser-credentials` to list safe metadata and `DELETE /admin/browser-credentials/{id}` to revoke a credential. Use `GET /admin/browser-session-states` to list safe session-state metadata and `DELETE /admin/browser-session-states/{id}` to revoke state. The `admin:*` scope is required for credential and session-state lifecycle operations, while browser execution still requires `browser:execute`. Browser sessions are sandboxed per request; see [security/sandboxing.md](../../security/sandboxing.md) and [core/browser-engine.md](../../core/browser-engine.md).
