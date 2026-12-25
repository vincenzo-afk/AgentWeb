# Circuit Breakers

## Implemented: search cool-down

A web search provider that refuses a request is left out for a while: for the time it names in `Retry-After` (between 30 seconds and 1 hour), otherwise 5 minutes after `429` or `503` and 30 minutes after other refusals. The next provider is asked instead. Specialist sources have a similar cool-down. The state is kept in the process. After the time has passed, the provider is simply asked again.

The rest of this page is a **design that is not implemented**. Today every fetch is tried on its own, with the limits of [TIMEOUT_POLICY.md](TIMEOUT_POLICY.md) and [RETRY_POLICY.md](RETRY_POLICY.md).

## Design: per-target-domain breaker
If a specific domain returns errors/timeouts above a threshold rate within a rolling window, temporarily stop sending new requests to that domain (returning a fast `upstream_error` instead of attempting and timing out) and periodically probe to detect recovery. This would protect both AgentWeb's own resource usage and avoid adding load to an already-struggling third-party site.

## Design: per-execution-primitive breaker
If Browser session failures spike system-wide (e.g., due to a sandboxing infrastructure issue), a breaker could temporarily use static fetches only, degrading quality for JS-heavy pages rather than failing those requests outright — see [FALLBACKS.md](FALLBACKS.md).

## Design: recovery
Breakers use a half-open probe pattern: after a cooldown period, a limited number of requests are allowed through to test recovery before fully closing the breaker.
