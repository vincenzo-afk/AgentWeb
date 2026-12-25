# Metrics

## Metrics emitted

| Metric | Type | Labels | Purpose |
|---|---|---|---|
| `request_count` | Counter | `endpoint`, `org_id` | Volume tracking |
| `request_latency` | Observation (count and sum) | `endpoint`, `org_id` | Average latency |
| `error_count` | Counter | `type`, `endpoint`, `org_id` | Errors by `error.type` |
| `memory_reuse_rate` | Gauge | `org_id` | Share of named pages reused in the last run; see [../../docs/research/economic-model.md](../../docs/research/economic-model.md) |
| `cost_per_run` | Observation (count and sum) | `mode`, `org_id` | Fixed estimate per mode (0.01, 0.05, 0.20; monitor 0.05), not measured cost |
| `queue_<status>`, `queue_due` | Gauge, computed when read | — | Jobs by status and jobs that are due, see [../data/QUEUE_SPEC.md](../data/QUEUE_SPEC.md) |

Observations hold a count and a sum, so percentiles cannot be computed. `endpoint` is the request path as sent, including IDs. Requests without a valid key are counted outside any organization and do not appear in the API.

`GET /admin/metrics` returns JSON; there is no Prometheus endpoint.

## Storage

Points are persisted in the local SQLite store through `MetricStore`, so a process restart does not erase them. `/admin/metrics` filters to the requesting organization and never exposes another organization’s labeled values or global process aggregates; global points are available only from an explicitly unscoped internal snapshot. `agentweb gc --metric-days N` removes expired metric points; the cleanup operation supports an optional organization filter and reports its deletion count. When `AGENTWEB_DISTRIBUTED_QUEUE=1` is enabled with a PostgreSQL `DATABASE_URL`, metric counters, observations, and gauges use the shared `metric_points` table through the same bounded coordinator as queue leases and rate limits. The default development path remains durable SQLite, and enabling distributed queue coordination does not imply full business-record runtime cutover.

## Planned, not emitted

- Latency histograms and a mode label on requests, needed to validate [../testing/PERFORMANCE_TARGETS.md](../testing/PERFORMANCE_TARGETS.md)
- `job_queue_depth` by job type
- `browser_session_success_rate`
- Measured cost per run
