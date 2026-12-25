# Timeout Policy

| Operation | Limit |
|---|---|
| Your JSON search endpoint | 10 s, configurable from 1 to 30 s |
| Specialist search source | 8 s; slow sources are left out after about 2.5 s when others have answered |
| Page fetch | 10 s per network operation, 15 s in total |
| Document download (PDF, Office) | 45 s more |
| Reading a document | 30 s |
| Obscura page | 15 s |
| Single browser action (click/wait/extract) | 30 s |
| Full browser session | 90 s; the worker process is replaced after 120 s |
| Plugin hook | 0.1 s |
| Secret command | 5 s |
| Reasoning model | 12 s, configurable from 2 to 30 s |
| Webhook delivery attempt | 10 s |
| Scheduler lease | 120 s |

## Research budgets

| Mode | Searching stops after | Latency target |
|---|---|---|
| `flash` | 35 s | 2 s |
| `focus` | 75 s | 8 s |
| `dive` | 120 s | 60 s |

The budget is checked between search rounds, so a run can take longer. There is no hard limit for a whole request; set a client timeout above the budget. The latency targets are goals, not measured values ([../testing/PERFORMANCE_TARGETS.md](../testing/PERFORMANCE_TARGETS.md)). Asynchronous delivery of `dive` results is not implemented.

Fetch timeouts trigger the [RETRY_POLICY.md](RETRY_POLICY.md) path, not immediate failure, except where retries are exhausted.
