# Event-Driven Internet

> **Status:** partly implemented. Today a monitor check can start a [workflow](../api/reference/workflows.md), which runs a research task, or send a webhook. Everything else on this page is direction, not a feature.

The long-term idea is to treat the internet as an event stream rather than only a searchable document collection. In this model, internet changes become triggers: a page changes, a product price drops, a visa slot appears, a repository releases a version, or a policy page is updated — AgentWeb detects the event, updates memory and graph state, triggers a workflow, and delivers the relevant outcome.

This shifts the platform from:

```
Ask -> Answer
```

into:

```
Internet changes -> detection -> graph update -> workflow trigger -> research -> notification -> downstream action
```

This event-oriented approach is a strong path toward category definition because it transforms web intelligence from reactive lookup into proactive infrastructure. It builds directly on the [Memory Model](memory-model.md) (for change detection) and the [Knowledge Model](knowledge-model.md) (for propagating what a change *means* across related entities).

## What works today

1. A [monitor](../core/monitoring.md) checks one URL every minute, hour, or day.
2. Each check produces `monitor.change_detected`, `monitor.no_change`, or `monitor.check_failed`.
3. An active workflow for that monitor and event queues a research task. A change can also send a signed webhook.

The worker (`agentweb --worker`) must be running. AgentWeb polls pages; it does not receive events from other services. See [getting-started/first-monitor.md](../getting-started/first-monitor.md) to try it.
