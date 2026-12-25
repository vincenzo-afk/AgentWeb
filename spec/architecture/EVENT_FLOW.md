# Event Flow

## Monitor / async event path

```
Worker claims a due monitor_check job (or a client calls GET /observe/{id})
   → Monitor: check the address, fetch the page without a browser
   → [not reachable] → event check_failed
   → Graph: update the page and its mentions
   → Memory: hash + compare to last snapshot, apply the change policy
   → [no change] → event no_change
   → [change detected] → event change_detected, webhook_delivery job if a webhook_url is set
   → Workflows: queue a workflow_run job for each active workflow of this monitor and event
   → Usage and execution trace are recorded
```

Webhooks are sent only for `change_detected`; workflows can use all three events.

This is the current building block toward the full [event-driven internet model](../../docs/concepts/event-driven-internet.md). See [../module-specs/MONITOR_SPEC.md](../module-specs/MONITOR_SPEC.md) and [../module-specs/ALERTING_SPEC.md](../module-specs/ALERTING_SPEC.md) for module-level detail.
