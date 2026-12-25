# Rate Limits

See [docs/api/rate-limits.md](../../docs/api/rate-limits.md) for usage-facing documentation.

## Contract

- Each key has one token bucket with 100 tokens, refilled at 100 per minute.
- `/solve`, `/plan`, and `/execute` cost 2 tokens; every other authenticated request costs 1. The [mode](../../docs/concepts/retrieval-modes.md) does not change the cost.
- The bucket is checked before any work starts. Responses carry `X-RateLimit-Limit`, `X-RateLimit-Remaining`, and `X-RateLimit-Reset` (Unix time when the bucket is full). A `429` also carries `Retry-After`.
- Buckets are kept in the memory of the API process. They reset on restart and are not shared between API processes, also not in distributed queue mode.
- The MCP server has no request limit.

## Worker limits, per organization

| Bucket | Capacity | Refill |
|---|---|---|
| Monitor checks | 100 | 100 per hour |
| Workflow runs | 100 | 100 per hour |
| Webhook deliveries | 20 | 20 per minute |

With `AGENTWEB_DISTRIBUTED_QUEUE` these worker buckets, and one for each crawled host (60 tokens, 1 per second), are stored in PostgreSQL and shared.

A job that is refused by a limit waits and is tried again. This does not count as a failed attempt.
