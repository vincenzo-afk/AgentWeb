# Rate Limits

Each API key can make 100 requests in a burst; the allowance refills by 100 per minute. `/solve`, `/plan`, and `/execute` cost 2, every other route costs 1. The retrieval mode makes no difference, and `/health` is not limited. The counters are kept in memory for each server process, so they start again after a restart.

Every response to a request that was let through or was refused by the limit carries:

```
X-RateLimit-Limit: 100
X-RateLimit-Remaining: 82
X-RateLimit-Reset: 1735660800
```

`X-RateLimit-Reset` is the Unix time at which the full allowance is available again.

Above the limit, requests return `429 rate_limit_error` with a `Retry-After` header. Wait that many seconds before you retry.

The worker has separate limits for each organization: up to 100 scheduled monitor checks per hour, 100 workflow runs per hour, and 20 webhook deliveries per minute. See [reference/monitor.md](reference/monitor.md).
