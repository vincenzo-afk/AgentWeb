# Monitoring

A monitor checks one web page again and again and reports when it changes. It can send a webhook or start a [workflow](../api/reference/workflows.md).

Before you start:

- The task must contain the full address of the page, such as `Watch https://example.com/pricing for price changes`. Without an address every check fails. A topic or company name cannot be monitored.
- A worker must be running (`agentweb --worker`), with the same `--data` file. Without one, a monitor is only checked when you ask for it with `GET /v1/observe/{id}` or `agentweb_check_monitor`.
- Checks read the page directly. Pages that need JavaScript are not rendered.

## Lifecycle

1. A monitor is created via [`/observe`](../api/reference/monitor.md) with a task description, optional frequency, and optional change policy.
2. The worker checks the page and stores its text as a [snapshot](memory.md). The first check has nothing to compare with and reports `no_change`.
3. The parser produces a bounded projection containing `title`, `text`, `links`, `tables`, `entities`, and JSON `data` when available.
4. The new text is compared with the latest snapshot. Without a policy, the words of the task decide: tasks about prices compare prices, tasks about availability compare stock words, and all others compare the whole text. A `structured_field` policy can traverse a bounded dotted path such as `data.price` or `tables.0.1.1`.
5. If a meaningful change is detected according to the policy, the monitor shows `change_detected`, and a [webhook](../api/webhooks.md) is queued if you gave a `webhook_url`. Webhooks need the `WEBHOOK_SIGNING_KEY` secret; without it the delivery is marked `blocked`.

## Structured-field policies

Structured-field monitoring is deterministic and local-first. It does not implement arbitrary JSONPath, browser-only DOM state, or fields that only exist after scripts run. A policy names one field and an expected type:

```json
{
  "kind": "structured_field",
  "field_path": "data.price",
  "expected_type": "price",
  "absolute_delta": 5,
  "ignore_whitespace": true
}
```

The path is bounded to the parser projection and supports dictionary keys plus numeric list indexes. `string` values can ignore whitespace; `entity`, `price`, and `date` values use the deterministic locale-aware normalizer. Price fields may use absolute and/or relative thresholds. Missing fields are stable when absent in both snapshots, while either presence transition is meaningful.

The projection is persisted with the snapshot only as an internal comparison input. The established snapshot listing and content diff interfaces remain unchanged, and no credentials or signing secrets are persisted in the projection. A fetch or trust failure records `check_failed`, never a successful `no_change` result.

## Frequency and cost

The frequency is `minutely`, `hourly`, or `daily`. The HTTP API uses `hourly` by default, the MCP tool `daily`. An organization can run about 100 checks per hour; see [Jobs](jobs.md) and [operations/cost-controls.md](../operations/cost-controls.md).

## What a check compares

A check compares the page with the version that this monitor saw last. The first check only records the page. Several monitors can watch one page, and a page that returns to an earlier text counts as one change. See [Memory](memory.md).

## Relationship to the event-driven model

Monitoring is the current building block toward the longer-term [event-driven internet model](../concepts/event-driven-internet.md), A workflow can already run a research task after a check; richer chains are not implemented.
