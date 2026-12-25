# Cost Controls

AgentWeb itself is free, and there is no billing. What can cost money is your server and the search services whose keys you add.

## Limit the work

- **Mode:** use `flash` or `focus` where they are enough. `dive` can send 14 queries and read many pages. See [Retrieval Modes](../concepts/retrieval-modes.md).
- **Limits per call:** `max_rounds`, `max_concurrency`, and `evidence_target` in the MCP tools and in Python.
- **Response size:** `max_chars` limits what is returned, which saves tokens in the calling agent. It does not reduce the research itself.
- **Monitors:** choose `daily` or `hourly` where possible. An organization can run about 100 checks per hour. A check loads one page and uses no search service.
- **Idempotency keys:** a repeated request with the same [key](../api/idempotency.md) returns the first result instead of running again.
- **Search keys:** services are asked in a fixed order: your own JSON endpoint, SearXNG, Brave, Tavily, Exa, TinyFish, then keyless Tavily. The next one is asked only if the previous one fails or finds nothing. Your own [SearXNG](https://docs.searxng.org/) has no fee per request.

API keys cannot be limited to certain modes, and there are no budgets or alerts. Set spending limits at the search service.

## See what was used

`GET /v1/admin/usage?period=2026-12` returns the number of runs by mode and of monitor checks. `estimated_cost` is a fixed number per run (`flash` 0.01, `focus` 0.05, `dive` 0.20, monitor check 0.01). It is a rough weight, **not** money you owe, and does not know your search service's prices.

## When usage rises

1. Compare `requests_by_mode` with the previous month.
2. List monitors with `GET /v1/observe` and delete duplicates.
3. Look at `memory_reuse_rate` in `GET /v1/admin/metrics`: the share of URLs named in the last task that were reused.
4. Check for clients that repeat failed requests.
