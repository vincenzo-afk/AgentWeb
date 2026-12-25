# Browser Spec

## Purpose

Rendered, interactive page access for JS-heavy or flow-dependent pages. See [docs/core/browser-engine.md](../../docs/core/browser-engine.md).

## Interface

```text
browser.open(url: string, actions: Action[], credential?: object, storage_state?: object) -> BrowserSession
```

The engine method `browser_open(url, actions, org_id, credential_id, session_state_id)` resolves the stored credential and session state first. `BrowserSession` has `session_id`, `url`, `status` (`complete`, `partial`, or `failed`), `actions`, `extracted`, `title`, `text`, `html`, `warnings`, and `error`. Actions are `click`, `type`, `wait_for`, `scroll`, `extract`, and `fill_credential`, at most 20 per session.

## Two browsers

- **Obscura** renders pages that are only read: no actions, no credential, no session state. It is a separate program, pinned to one version and checksum, that AgentWeb starts per page with a 15-second limit, without cookies. Install it with `python -m agentweb.obscura install`.
- **Chromium through Playwright** does everything else, and also reads pages when Obscura is missing or fails.

Authenticated flows use a tenant-scoped opaque `credential_id` created through the admin credential endpoint. The credential secret is encrypted at rest with the provider-backed `AGENTWEB_BROWSER_CREDENTIAL_KEY`, resolved only for the isolated session, and scrubbed from output, traces, and errors. The only credential action is `fill_credential`, with `field` set to `username` or `secret`; raw credential values are rejected in actions.

## Process isolation

Each Chromium session is dispatched through a bounded, lazily created spawned worker process by default. The process pool is capped at eight workers and recycles workers after a bounded task count. A worker timeout terminates and replaces the pool, returning a retryable browser timeout. Typed `BrowserUnavailableError` and `BrowserActionError` outcomes are preserved across the worker boundary. `AGENTWEB_BROWSER_PROCESS_WORKERS=0` explicitly selects the direct in-process path for constrained local environments. No cookies, browser storage, credentials, or authenticated session state are persisted between requests.

## Escalation criteria

- A page read by `/extract` or as evidence has less than 200 characters of text, a body of more than 1,500 characters, and contains scripts. The page is then rendered; if that fails, the static text is kept.
- The task asks for rendering or interaction and names an absolute URL. The planner then creates a `browser` step.
- The caller uses `POST /browser/sessions`.

A [Connector](CONNECTOR_SPEC.md) can supply the actions for a browser step, but it cannot turn a static fetch into a browser step. Monitor checks and the crawler never render pages.

## Sandboxing requirements

Each session gets a fresh browser context, 30 seconds per action, and 90 seconds in total. In Chromium, network egress is restricted to same-origin resources of the session target. Obscura may load resources of other public origins, but refuses private addresses. AgentWeb sets no memory or CPU limit on Chromium; use container limits for that. See [../security/SECURITY_MODEL.md](../security/SECURITY_MODEL.md) and [docs/security/sandboxing.md](../../docs/security/sandboxing.md).

Authorized operators may create encrypted Playwright-compatible storage state through the tenant-scoped session-state lifecycle endpoints. Each state is bound to one normalized HTTP(S) origin, stored with the provider-backed Fernet key, and exposed only through metadata. Browser execution may supply an opaque `session_state_id` for the same organization and origin; revoked, cross-tenant, cross-origin, malformed, and oversized states are rejected. Cookies, local storage, and session tokens never appear in browser results, traces, audit metadata, or list responses. `DELETE /admin/data` supports `kind: session_states` for organization cleanup.

## Failure modes

Selector not found / timeout → retry per [../resilience/TIMEOUT_POLICY.md](../resilience/TIMEOUT_POLICY.md); surface partial results if some actions succeeded. A failed browser step inside `solve` is recorded as a failed action and the run continues without that page; with a credential or session state it ends the request with an error. Session-state decryption or browser-context failures remain typed browser errors and do not fall back to an unauthenticated context. A worker-process failure remains retryable, while CAPTCHA/MFA automation remains a non-goal.
