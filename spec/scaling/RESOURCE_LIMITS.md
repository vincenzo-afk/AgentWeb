# Resource Limits

## Enforced

| Resource | Limit |
|---|---|
| Browser session time | 30 s per action, 90 s per session |
| Browser actions | 20 per session |
| Concurrent browser sessions | 2 per process by default (`AGENTWEB_BROWSER_WORKERS`, up to 16); shared by all organizations |
| Browser text and HTML | 500,000 and 2,000,000 characters |
| Obscura | 15 s per page, 256 MB of JavaScript memory |
| Page and document download | 4 MB and 25 MB |
| Document content | 500 pages, 30 s, 2,000,000 characters, 20,000 table rows |
| Crawl | 50 pages, depth 10 |
| Request body | 1,000,000 bytes |
| Requests | [../api/RATE_LIMITS.md](../api/RATE_LIMITS.md) |
| Research per mode | [../config/DEFAULTS.md](../config/DEFAULTS.md) |

These limits are in the modules themselves, so Python callers have them too, except for the request limits of the API.

## Targets, not implemented

| Resource | Limit | Rationale |
|---|---|---|
| Browser session memory | Capped per session | Bounds blast radius of a resource-heavy or adversarial page ([../../docs/security/sandboxing.md](../../docs/security/sandboxing.md)). Use a container limit today |
| Browser session CPU time | Capped, tied to [TIMEOUT_POLICY](../resilience/TIMEOUT_POLICY.md) | Prevents runaway JS execution from a malicious/inefficient page |
| Concurrent browser sessions per organization | Capped by plan tier | Prevents one organization from starving the shared worker pool. Plan tiers do not exist |
