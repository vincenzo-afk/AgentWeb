# Deployments

How to fit AgentWeb into your application. For the installation of a server, see [selfhosting.md](../../selfhosting.md).

## Call it from your backend

Run AgentWeb next to your backend and call its HTTP API from there, never from client-side code, so that the API key stays secret. See [security/secrets-management.md](../security/secrets-management.md).

The server speaks plain HTTP and listens on `127.0.0.1` by default. Before other machines can reach it, configure an API key and put an HTTPS reverse proxy in front.

A Python application can also use `AgentWebEngine` in its own process; see [Python](../sdk/python.md).

## Long-running requests

`/solve` and `/execute` keep the connection open until the answer is ready, in every mode. There is no webhook for a finished task. Allow about three minutes in your client and in any proxy, and call AgentWeb from a background job if your users should not wait.

Send an `Idempotency-Key` header with a request that you may repeat. A repeated `/solve` then returns the stored answer; see [api/idempotency.md](../api/idempotency.md).

Webhooks exist for monitors only. See [api/webhooks.md](../api/webhooks.md).

## Processes

| Process | Command |
|---|---|
| HTTP API | `agentweb --data agentweb.sqlite3` |
| Monitors, webhooks, and workflows | `agentweb --worker --data agentweb.sqlite3` |
| MCP server | `agentweb-mcp`; see the [MCP guide](mcp.md) |

They share one SQLite file, so run them on the same machine. [`deploy/agentweb-scheduler.service`](../../deploy/agentweb-scheduler.service) is a systemd template for the worker.

## Scaling considerations

- Combine related lookups into one task where possible, instead of many narrow calls.
- Watch the [rate limits](../api/rate-limits.md) and wait after a `429` response. Limits are counted in each process.
- Plans from `/plan` are kept in the memory of one process, so `/execute` must reach the same process.
- For many monitors, review [operations/cost-controls.md](../operations/cost-controls.md).

## Environments

There are no test keys and no billing. Use a separate server and data file for staging and CI. With `AGENTWEB_ENV=staging` or `production`, AgentWeb refuses secrets from the environment and needs an external provider; see [Local Development](../getting-started/local-development.md#external-secrets-and-postgresql-migration).
