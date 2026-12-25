# Error Codes

See [docs/api/errors.md](../../docs/api/errors.md) for the prose reference.

| HTTP | `type` | Retryable? |
|---|---|---|
| 400 | `invalid_request` | No — fix the request |
| 401 | `authentication_error` | No — fix credentials |
| 403 | `permission_error` | No — insufficient scope |
| 404 | `not_found` | No |
| 409 | `conflict` | No — the idempotency key was used with a different request, or that request is still running |
| 429 | `rate_limit_error` | Yes — after `Retry-After` seconds; `X-RateLimit-Reset` is the time when the bucket is full again |
| 500 | `internal_error` | Yes — with backoff |
| 502 | `upstream_error` | Usually — the target page, not AgentWeb, is likely at fault; a policy refusal on `/extract` also has this type and does not change on retry |
| 502 | `browser_action_error` | Sometimes — a page or session failed; refused addresses also have this type |
| 502 | `timeout_error` | Yes — the browser took too long |
| 503 | `browser_unavailable` | After the operator installs or configures the browser, or when a worker is free |

The error body is `{"error": {"type", "message", "request_id"}}`; it does not say whether a retry helps. `GET /health` answers `503` with its normal body (`"status": "degraded"`) when a store fails.

## Client guidance
Only 429, 500, 502, and 503 should be retried automatically; all others indicate a request that needs to change before retrying. See [../resilience/RETRY_POLICY.md](../resilience/RETRY_POLICY.md) for backoff parameters.
