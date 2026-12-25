# Runbooks

What to do when something goes wrong. The numbers come from `GET /v1/admin/metrics`; see [monitoring-stack.md](monitoring-stack.md).

## Many errors on `/solve`

1. Look at `error_count` by type and at the error message.
2. `rate_limit_error`: the client sends too much. Each key can use 100 points, refilled at 100 per minute; `/solve` uses 2.
3. `internal_error`: the response hides details. Check the log around the `request_id`, recent changes, free disk space, and access to the database file.

## Answers are weak or say that evidence is missing

1. Read `evidence_gaps` and `stop_reason` in the response.
2. If they say that general web search is limited, no search service answered. Without a key only a small shared quota is used. Set `BRAVE_SEARCH_API_KEY`, `TAVILY_API_KEY`, `EXA_API_KEY`, `TINYFISH_API_KEY`, or `AGENTWEB_SEARXNG_URL`, and restart.
3. Try `dive`, or put the address of a good source into the task.

## Monitor checks do not run

1. Is the worker running (`agentweb --worker`), with the same `--data` file as the server? This is the usual cause.
2. List the monitors with `GET /v1/observe` and look at `last_checked_at`, `last_event`, and `last_error`. `GET /v1/observe/{id}` does more: it runs a check now.
3. `monitor task does not include a direct URL`: create the monitor again with the full address.
4. `queue_dead_letter` above zero: the job gave up. Delete the monitor and create it again.
5. More than about 100 checks per hour: use longer intervals.

## A monitor reports a change on every check

The page may contain something that always changes, such as a time. Use a `change_policy`, for example for one field.

## Webhooks do not arrive

1. Look at `last_delivery_status` and `last_delivery_error` of the monitor.
2. `blocked`: `WEBHOOK_SIGNING_KEY` is not set.
3. `retrying`: the receiver did not answer with 2xx. The next attempts follow after 5 minutes, 30 minutes, 2 hours, and 12 hours.
4. `dead_letter`: all 5 attempts failed. This change is not sent again.

## Workflow runs stay `queued`

Check that a worker is running. With `AGENTWEB_DISTRIBUTED_QUEUE=1` workflow runs do not start; see [Jobs](../core/jobs.md).

## Browser pages fail

1. Run `python -m agentweb.obscura status`. Install Obscura with `python -m agentweb.obscura install`.
2. Pages with actions need Chromium: install the `browser` extra and run `playwright install chromium`.
3. `browser worker pool is at capacity`: raise `AGENTWEB_BROWSER_WORKERS` if there is enough memory.
4. Only one site fails: it may have changed, or it refuses automated access. Use another source.

## The server does not start in staging or production

`AGENTWEB_ENV=staging` or `production` needs `AGENTWEB_SECRET_PROVIDER=command`, `AGENTWEB_SECRET_COMMAND`, and a PostgreSQL `DATABASE_URL` from that command. See [secrets-management.md](../security/secrets-management.md).

## Usage rises

See [cost-controls.md](cost-controls.md).
