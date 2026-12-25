# Jobs

Jobs are stored tasks that run later or repeatedly. Research with `/solve` is not a job: it runs while the caller waits.

**Jobs only run while a worker is running.** The HTTP API and the MCP server do not run them:

```bash
agentweb --worker --data agentweb.sqlite3
```

Use the same `--data` file as the server. `--once` runs one due job and exits; `--poll` sets the seconds between checks.

| Job type | Created by | Purpose | Attempts |
|---|---|---|---|
| `monitor_check` | Creating a monitor | Checks the page, then plans the next check | 5 |
| `webhook_delivery` | A detected change on a monitor with a `webhook_url` | Sends the signed webhook | 5 |
| `workflow_run` | A monitor event that matches an active workflow | Runs the workflow's research task | 3 |
| `retention_gc` | `agentweb gc --schedule` | Deletes expired data once; schedule it again for the next run | 3 |

## Failures

- A page that cannot be fetched is a normal result (`check_failed`), and the monitor continues with its next check.
- Other errors are tried again after 0.5 seconds, then twice as long each time. Webhooks are tried again after 5 minutes, 30 minutes, 2 hours, and 12 hours.
- After the last attempt a job becomes `dead_letter` and does not run again. For a monitor this means it stops; create it again.
- A worker holds a job for 120 seconds. If the worker dies, another one takes the job after that.

## Limits per organization

About 100 monitor checks per hour, 100 workflow runs per hour, and 20 webhooks per minute. One `minutely` monitor uses 60 of the 100 checks per hour. A job over the limit waits, and each refusal counts as an attempt.

The number of jobs by status is in `GET /v1/admin/metrics` as `queue_pending`, `queue_due`, `queue_dead_letter`, and so on.

## Shared PostgreSQL queue

With `AGENTWEB_DISTRIBUTED_QUEUE=1` and a PostgreSQL `DATABASE_URL`, several workers can share one queue for monitor checks, webhooks, cleanup, and workflow runs. Monitors, snapshots, and workflows stay in the SQLite file, so every worker needs access to the same file.
