# Using Browser Workflows

For pages that need interaction, such as forms or content behind a click, use the [browser endpoint](../api/reference/browser.md) directly, or let the [Router](../core/router.md) open the browser during `/solve`.

## Install a browser

| Need | Install |
|---|---|
| Only read pages that need JavaScript | `python -m agentweb.obscura install` |
| Actions, stored sessions, or credentials | From the checkout: `python -m pip install ".[browser]"`, then `python -m playwright install chromium` |

For a page that only needs JavaScript, `/extract` is enough: it renders the page in Obscura when the static page has almost no text.

## Automatic escalation through solve

When the task contains a URL and a word such as "render", "click", "form", "login", or "browser", `/solve` opens the URL in the isolated browser. Other tasks with a URL read the page without one. Send this body to `POST /v1/solve`:

```json
{
  "task": "Render and summarize https://docs.python.org/3/",
  "inputs": {
    "actions": [
      { "type": "wait_for", "selector": "h1" },
      { "type": "extract", "selector": "h1" }
    ]
  }
}
```

The solve response records the browser stage in its bounded `actions` summary. If `inputs` includes `credential_id` or `session_state_id`, only the opaque reference is forwarded; the engine resolves it with the same tenant and origin checks as the direct browser endpoint. Invalid references fail closed.

## Direct control example

```bash
curl http://127.0.0.1:8000/v1/browser/sessions \
  -H "Content-Type: application/json" \
  -d '{
    "url": "https://docs.python.org/3/",
    "actions": [
      {"type": "wait_for", "selector": "h1"},
      {"type": "extract", "selector": "h1"}
    ]
  }'
```

The extracted text is in `extracted`, and the text of the whole page is in `text`. If an action fails, `status` is `partial` and `error` says why; the remaining actions are skipped. A request can hold up to 20 actions:

| `type` | Fields |
|---|---|
| `click` | `selector` |
| `type` | `selector`, `text` |
| `wait_for` | `selector`, optional `state` (default `visible`) |
| `scroll` | `selector`, or `amount` in pixels (default 700) |
| `extract` | optional `selector` (default `body`), optional `attribute` |
| `fill_credential` | `selector`, `field` (`username` or `secret`); needs `credential_id` in the request |

A selector must match exactly one element; otherwise the action fails.

Chromium loads only resources from the same origin as the page. A page that depends on scripts from another domain may stay incomplete.

## Reusing authorized authentication state

This needs an API key with the `admin:*` scope, and `AGENTWEB_BROWSER_CREDENTIAL_KEY` set for the server. Create the encryption key with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.

An authorized operator can first create encrypted Playwright-compatible storage state through `POST /v1/admin/browser-session-states`. The endpoint accepts a label, one absolute HTTP(S) origin, and a state object containing cookies and/or origin local storage, but returns only non-secret metadata. A later browser request may supply the returned opaque ID:

```json
{
  "url": "https://example.com/account",
  "session_state_id": "bstate_abc123",
  "actions": [
    { "type": "wait_for", "selector": ".account-menu" },
    { "type": "extract", "selector": ".account-menu" }
  ]
}
```

State is decrypted only for the authenticated organization and the same normalized origin. Revoked, malformed, oversized, cross-tenant, and cross-origin state is rejected; session tokens are never returned in browser results, traces, or metadata listings. Use `DELETE /v1/admin/browser-session-states/{id}` to revoke one state, or `DELETE /v1/admin/data` with `kind: "session_states"` to remove all state for the organization.

## Best practices

- Prefer `wait_for` over fixed delays; pages render at variable speed.
- Keep action sequences minimal — each additional step adds latency and a potential failure point.
- [Monitors](building-monitors.md) do not use a browser. To watch content that needs interaction, call the browser endpoint from your own scheduler. To reuse a sequence of actions, put it in a [connector](building-connectors.md).
- AgentWeb does not solve CAPTCHAs or MFA prompts.

See [core/browser-engine.md](../core/browser-engine.md) for the underlying sandboxing model.
