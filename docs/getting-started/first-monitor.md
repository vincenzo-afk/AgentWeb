# Your First Monitor

`POST /v1/observe` creates a recurring check of one page. The task must contain the address of the page; a monitor does not search for one.

```bash
curl http://127.0.0.1:8000/v1/observe \
  -H "Content-Type: application/json" \
  -d '{"task": "Watch https://www.python.org/downloads/ for changes", "frequency": "daily"}'
```

`frequency` is `minutely`, `hourly` (the default), or `daily`. The response contains the monitor `id`.

## Run the worker

The HTTP server does not run the checks. Start the worker as a second process with the same `--data` file:

```bash
agentweb --worker --data agentweb.sqlite3
```

To check one monitor immediately, request it by its `id`. This request performs a real check and returns the updated monitor:

```bash
curl http://127.0.0.1:8000/v1/observe/mon_REPLACE_WITH_ID
```

`last_event` is `no_change`, `change_detected`, or `check_failed`; after a failure, `last_error` says why. The first successful check only stores a copy to compare with, so it reports `no_change`.

## Receive an alert

Add `"webhook_url": "https://myapp.example.com/webhooks/agentweb"` to the request. AgentWeb sends alerts only when `WEBHOOK_SIGNING_KEY` is set for both the server and the worker, and the worker delivers them. [Building Monitors](../guides/building-monitors.md) shows a receiver that verifies the signature.

## What happens internally

At each check AgentWeb reads the page, stores a snapshot in the **memory layer**, and compares it with the previous one. When the change counts under the monitor's policy, AgentWeb queues the webhook and starts any [workflow](../api/reference/workflows.md) attached to the monitor. See [concepts/event-driven-internet.md](../concepts/event-driven-internet.md).

## Common monitor targets

- Documentation and release notes (see [examples/docs-watcher](../../examples/docs-watcher))
- Slot and availability pages (see [examples/visa-slot-tracker](../../examples/visa-slot-tracker))
- Competitor pages (see [examples/monitoring-agent](../../examples/monitoring-agent))

Monitors read the page without a browser, so they do not see content that only JavaScript adds.

See [api/reference/monitor.md](../api/reference/monitor.md) for all fields, and [guides/building-monitors.md](../guides/building-monitors.md) for a deeper walkthrough.
