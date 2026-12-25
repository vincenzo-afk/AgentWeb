# Storage

AgentWeb stores everything in one SQLite file. Choose it with `--data`; the default is `agentweb.sqlite3` in the current folder. Every record belongs to an organization, and reads, changes, and deletions are limited to it.

| Data | Used by | Notes |
|---|---|---|
| Snapshots | [Memory](memory.md) | Text of pages, stored once per different text |
| Crawl runs and pages | [Crawl API](../api/reference/crawl.md) | Deleted together |
| Monitors, jobs, webhook deliveries | [Monitoring](monitoring.md), [Jobs](jobs.md) | |
| Graph and vectors | [Knowledge Graph](knowledge-graph.md), [Vector Store](vector-store.md) | Queries go up to three steps |
| Execution traces | [Observability](observability.md) | |
| Workflows and their runs | [Workflows API](../api/reference/workflows.md) | |
| Learning outcomes | [Learning API](../api/reference/learning.md) | No task text |
| API keys, audit events, usage counts | [Admin API](../api/reference/admin.md) | Keys are stored as hashes |
| Browser credentials and session states | [Browser API](../api/reference/browser.md) | Encrypted |
| Idempotency records and metrics | [Idempotency](../api/idempotency.md), [Metrics](../operations/monitoring-stack.md) | |

Plans, recent MCP results, search results, skills, connectors, and plugins are kept only in the memory of the process and are lost when it stops.

Put the file on a disk that survives restarts. On hosts with temporary disks, such as the free Render plan with the supplied `render.yaml`, all data is lost on every restart.

## PostgreSQL

PostgreSQL is optional and does **not** replace the SQLite file. With `AGENTWEB_DISTRIBUTED_QUEUE=1` it holds the shared job queue, job and crawl limits, and metrics. All other data stays in SQLite. `AGENTWEB_ENV=staging` or `production` requires a PostgreSQL `DATABASE_URL` for the HTTP server and the worker, even when the shared queue is off.

There is no separate snapshot store, graph server, or vector server to connect. See [security/data-privacy.md](../security/data-privacy.md) and [operations/data-retention.md](../operations/data-retention.md).
