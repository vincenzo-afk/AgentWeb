# API Reference

AgentWeb exposes a REST API organized around the outcome-first model described in [concepts/outcomes-over-tools.md](../concepts/outcomes-over-tools.md). You run the server yourself; its default base URL is `http://127.0.0.1:8000/v1`. There is no hosted API and no client package: call it with any HTTP client.

## Primary endpoints

| Endpoint | Purpose |
|---|---|
| [`solve`](reference/solve.md) | One-shot grounded research/synthesis |
| [`observe`](reference/monitor.md) | Recurring monitoring with change alerts |
| [`search`](reference/search.md) | Low-level search primitive |
| [`crawl`](reference/crawl.md) | Low-level crawl of one site |
| [`browser`](reference/browser.md) | Low-level browser session primitive |
| [`extract`](reference/extract.md) | Low-level structured extraction primitive |
| [`memory`](reference/memory.md) | Direct access to stored snapshots/diffs |
| [`graph`](reference/graph.md) | Direct access to the knowledge graph |
| [`agents`](reference/agents.md) | Plan, execute, and report routes for agents |
| [`workflows`](reference/workflows.md) | Research tasks started by monitor events |
| [`learning`](reference/learning.md) | Outcome feedback and summaries |
| [`admin`](reference/admin.md) | Keys, browser credentials, audit, usage, and data deletion |

## Cross-cutting topics

- [Authentication](authentication.md)
- [Versioning](versioning.md)
- [Endpoints overview](endpoints.md)
- [Requests](requests.md)
- [Responses](responses.md)
- [Errors](errors.md)
- [Rate limits](rate-limits.md)
- [Webhooks](webhooks.md)
- [Idempotency](idempotency.md)
- [Pagination](pagination.md)
- [Filtering](filtering.md)
- [Citations](citations.md)
- [Examples](examples.md)

For a machine-readable spec, see [openapi/openapi.yaml](../../openapi/openapi.yaml).
