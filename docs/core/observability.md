# Observability

Every research run stores an [execution graph](../concepts/execution-graphs.md). This page covers traces, metrics, and logs.

## Components

- **Trace collection** — planning, each page read or reused, ranking, and synthesis are stored with timing and short redacted summaries. Search rounds and graph queries are only in the `/solve` response.
- **Report** — the stored steps are available from [`/report/{execution_id}`](../api/reference/agents.md).
- **Historical replay projection** — the read-only [`/report/{execution_id}/replay`](../api/reference/agents.md) route converts a tenant-authorized persisted trace into ordered nodes and edges with sanitized summaries and timing. It explicitly performs no network re-execution and no side effects.
- **Metrics** — request counts, request time, errors, memory reuse, and queue state, from [`/admin/metrics`](../api/reference/admin.md). See [operations/monitoring-stack.md](../operations/monitoring-stack.md).
- **Structured logging** — the API emits one bounded JSON record per request with a UTC timestamp, level, component, request correlation ID, method, redacted target, and status code. `AGENTWEB_QUIET=1` turns request logs off, and `LOG_LEVEL` (`debug`, `info`, `warn`, `error`) sets the lowest level that is written. Logs go to standard error. The MCP server does not write these request logs.

## Logging safety

Log records are diagnostic summaries, not a content store. URL credentials and credential-like query values are redacted, common token/password/secret representations are removed, and sensitive extra fields such as request bodies, cookies, credentials, and page content are dropped. Full page bodies must never be passed to the logger; use a content hash or reference when a diagnostic needs to identify a payload.

## Retention

Execution graph retention follows [operations/data-retention.md](../operations/data-retention.md); longer retention supports audit/replay use cases described in [guides/enterprise-rollout.md](../guides/enterprise-rollout.md).
