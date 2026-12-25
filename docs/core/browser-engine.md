# Browser Engine

The browser layer enables rendering, interaction, navigation, and extraction from JavaScript-heavy or user-flow-dependent pages, where static fetches are insufficient. It never solves CAPTCHAs or gets around bot protection.

## Capabilities

- Full page rendering with JavaScript execution.
- Multi-step flows on one site, with up to 20 actions: `click`, `type`, `wait_for`, `scroll`, `fill_credential`, and `extract`.
- Page text and HTML that feed into [Extraction](extraction.md). There are no screenshots.
- A bounded, lazily created spawned process pool for browser work, with worker recycling and explicit shutdown.

## Two browsers

- **Obscura** reads pages: any request without actions, credentials, or stored session state. Each page runs in its own short-lived process with a minimal environment and a 256 MB JavaScript heap limit.
  Install it with `python -m agentweb.obscura install`. On Render, or with `AGENTWEB_OBSCURA_AUTOINSTALL=1`, the MCP server's HTTP transport installs a missing Obscura in the background when it starts. The release is pinned and checked against its SHA-256 checksum. `agentweb_capabilities` reports the result under `status.javascript_pages`.
- **Chromium**, through Playwright (the `browser` extra), runs everything interactive, and reads pages when Obscura is not installed or fails on one.

An address refused by policy, or a page that reached the time limit, is not retried in the other browser. Obscura gets 15 seconds for a page; if the page is still almost empty, it is loaded once more with a longer wait. In Chromium an action may take 30 seconds and a session 90 seconds.

## Isolation

Each browser session creates a fresh context and executes in a bounded browser-worker process. The process boundary limits browser-runtime failures and prevents browser state from leaking between requests. HTTP(S) egress is restricted to the target origin and same-origin resources by default in Chromium. Obscura also loads public third-party resources, because most pages cannot render without them; it runs without credentials and refuses private addresses, including public names that resolve to one. See [security/sandboxing.md](../security/sandboxing.md) for the isolation model and [security/threat-model.md](../security/threat-model.md) for the risks this mitigates, including arbitrary third-party JavaScript execution.

Credentials are resolved only for the isolated session through an opaque tenant-scoped credential reference. Raw credential values are rejected in action payloads, and credential material is scrubbed from output, errors, and persisted traces. By default, cookies and browser storage are discarded with the fresh context. An authorized operator may explicitly create encrypted, origin-bound Playwright storage state through the session-state admin endpoints and supply its opaque `session_state_id` to a later request; state is resolved only for the same organization and origin and is never included in results.

## Process-pool configuration

The default `AGENTWEB_BROWSER_PROCESS_WORKERS=1` setting uses one spawned browser worker. The value is bounded to eight. Set it to `0` to use the direct in-process path for constrained local environments. The existing `AGENTWEB_BROWSER_WORKERS` semaphore continues to bound concurrent API requests independently of process count. Worker processes are created lazily, recycled after a bounded task count, terminated on session timeout, and closed when the engine is explicitly shut down.

## When the router chooses browser vs. static fetch

`/extract`, and pages named in a task, use the browser by themselves when a page has scripts but almost no text. Search results and monitor checks do not.

The [Router](router.md) prefers a static fetch when possible because it is cheaper and faster. The local planner escalates a bounded URL step to a browser when the task explicitly contains rendering or interaction intent such as `render`, `javascript`, `click`, `login`, `form`, `pagination`, or `browser`; ordinary direct-URL tasks continue to use static extraction. Optional `inputs.actions` are passed through only as the existing bounded browser actions. Optional `inputs.credential_id` and `inputs.session_state_id` remain opaque references resolved through the organization/origin checks already used by the direct browser endpoint. Invalid references fail closed and never fall back to an unauthenticated browser context. See [guides/using-browser-workflows.md](../guides/using-browser-workflows.md).
