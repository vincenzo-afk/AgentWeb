# Retry Policy

| Work | Attempts | Delay |
|---|---|---|
| Fetching a page | 3 | 0.5 s, then doubled, at most 30 s; `Retry-After` is followed up to 5 s, a longer one ends the attempts |
| Scheduler jobs | 5 (cleanup and workflow runs 3) | 0.5 s, then doubled, at most 30 s |
| Webhook delivery | 5 | 5 min, 30 min, 2 h, 12 h |
| Browser action | 2 | none |

The delays have no jitter. Adding it is a target for deployments with many workers.

## What's retried when fetching
- Network errors and timeouts
- Status 408, 425, 429, and 5xx

Other 4xx answers are not retried.

## What clients should retry
- `rate_limit_error` (429) after `Retry-After` seconds
- `upstream_error`, `timeout_error`, `browser_unavailable`, `internal_error`, with an increasing delay
- Not `invalid_request` (400), `authentication_error` (401), `permission_error` (403), or `not_found` (404): they won't succeed without a change

Use an idempotency key where the endpoint supports one ([../api/REST_API.md](../api/REST_API.md)).

## Webhook delivery
The longer schedule exists because receiving endpoints may be down for longer stretches than a page (see [../module-specs/ALERTING_SPEC.md](../module-specs/ALERTING_SPEC.md)). The last attempt is made about 14.5 hours after the first.
