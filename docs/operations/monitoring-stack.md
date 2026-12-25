# Monitoring Stack

How to watch AgentWeb itself. (For watching web pages, see [Monitoring](../core/monitoring.md).) AgentWeb has no dashboard and sends no alerts; it offers a health check, metrics as JSON, and logs that your own tools can read.

## Health check

`GET /v1/health` needs no key. It returns `200` with `status: ok`, or `503` with `status: degraded` if a part fails. The parts are memory, metrics, audit storage, and the optional queue, each `ok`, `failed`, or `disabled`. It returns no addresses, secrets, paths, or error details. It does not test web search, the browser, or whether a worker is running.

The MCP server has no such route. The tool `agentweb_capabilities` reports under `status` whether JavaScript pages and general web search work.

## Metrics

`GET /v1/admin/metrics` needs a key with `admin:*` and returns the numbers of that key's organization:

| Name | Meaning |
|---|---|
| `request_count` | Requests by route |
| `request_latency` | Number and total seconds by route; divide them for the average. There are no percentiles |
| `error_count` | Errors by route and [error type](../api/errors.md) |
| `memory_reuse_rate` | Share of URLs named in the last task that came from memory |
| `cost_per_run` | A fixed weight per mode, not real cost |
| `queue_pending`, `queue_due`, `queue_leased`, `queue_dead_letter`, `queue_cancelled` | Jobs by status |

Counters are totals, so compare two readings. The format is JSON, not Prometheus.

## Logs

The HTTP server writes one JSON line per request to standard error, with time, level, request ID, method, address, and status. Secrets in addresses are removed. Use `LOG_LEVEL` to write less and `AGENTWEB_QUIET=1` to turn it off.

## What to alert on

- `/v1/health` does not return 200.
- `queue_due` keeps growing: the worker is not running or cannot keep up.
- `queue_dead_letter` rises: a monitor, webhook, or workflow gave up.
- `error_count` rises faster than usual.

See [runbooks.md](runbooks.md) for what to do.

## Where metrics are stored

In the SQLite file. With `AGENTWEB_DISTRIBUTED_QUEUE=1` and a PostgreSQL `DATABASE_URL`, they are in the PostgreSQL table `metric_points`, shared by all processes. AgentWeb does not start in this mode without a PostgreSQL URL.
