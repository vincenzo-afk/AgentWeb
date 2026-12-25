# Queue Spec

## Purpose

Backs asynchronous [Jobs](../../docs/core/jobs.md) in the table `scheduler_jobs`. A separate process, `agentweb --worker`, executes them one at a time; the API process does not.

| Job type | Priority | Attempts |
|---|---|---|
| `monitor_check` | 30 `minutely`, 20 `hourly`, 10 `daily` | 5 |
| `webhook_delivery` | 5 | 5 |
| `workflow_run` | 4 | 3 |
| `retention_gc` | 1 | 3 |

`solve` never runs as a job of its own, also not in `dive` mode; only workflow runs execute research in the worker. Graph updates happen while a page is read.

## Model

At-least-once delivery. A worker claims the due job with the highest priority for 120 seconds with a lease token; an expired lease is claimed again. Handlers must tolerate being run more than once: `webhook_delivery` checks whether an attempt already succeeded, and `retention_gc` is safe to repeat because deletion of expired records is monotonic. There is one retention job per organization; scheduling it again replaces the pending one. It carries bounded retention windows and an optional target organization.

With `AGENTWEB_DISTRIBUTED_QUEUE`, PostgreSQL owns jobs and leases (`FOR UPDATE SKIP LOCKED`).

## Retries and dead letters

A failed job is retried after 0.5 seconds, doubling up to 30 seconds; webhook deliveries wait longer ([../resilience/RETRY_POLICY.md](../resilience/RETRY_POLICY.md)). After the last attempt the job gets the status `dead_letter` and stays in the table. The number of such jobs is visible as `queue_dead_letter` in `GET /admin/metrics`. There is no command that runs them again.

A page that cannot be reached is not a failed job: the check records `check_failed` and the monitor is scheduled as usual.
