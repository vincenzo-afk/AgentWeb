# Logging

## Levels
`debug` (local/dev only), `info` (normal operation events), `warn` (degraded-but-handled, e.g., a fallback engaged), `error` (failed operation requiring attention). The `LOG_LEVEL` environment variable sets the minimum emitted severity and defaults to `info`; values outside these four levels fail fast during server construction.

The HTTP server writes one JSON line per request to standard error: `info` for success, `warn` for 4xx, `error` for 5xx. `AGENTWEB_QUIET=1` turns this off. The worker and the MCP server do not write these records.

## Required fields
Every log line includes `request_id` where applicable, `component`, `timestamp`, and `level`, so logs can be matched with error responses. The log does not contain `execution_id`; match it with a run's [execution trace](TRACING.md) by time.

## What must never be logged
API keys, webhook signing secrets, customer-supplied browser-workflow credentials, or full page content bodies (log a content hash/reference instead) — per [../decisions/INVARIANTS.md](../decisions/INVARIANTS.md) item 6.

## Retention
AgentWeb does not store or delete logs; the process manager does. Retain them per operational need (typically shorter than [execution trace retention](../../docs/operations/data-retention.md)), since traces are the durable, structured record for a given run.
