# Event-driven workflows

AgentWeb can execute a bounded grounded-research task when a meaningful monitor event occurs. This is an opt-in trigger beyond webhook delivery: the workflow records a durable `workflow_run` queue job, the supervised worker renders the user-supplied task template, calls the normal `/solve` path, and records the resulting execution ID or failure status.

## Register a workflow

```http
POST /v1/workflows
Content-Type: application/json
Idempotency-Key: workflow-setup-001

{
  "name": "Summarize product changes",
  "monitor_id": "mon_123",
  "event": "monitor.change_detected",
  "task_template": "Summarize the latest changes at {target}; previous snapshot {from_hash}, current snapshot {to_hash}.",
  "mode": "focus"
}
```

`name` (up to 120 characters), `monitor_id`, and `task_template` are required, and the monitor must exist. `mode` defaults to `focus`. The response has status `201`.

Workflow definitions are tenant-scoped and require `workflow:manage`. Supported events are `monitor.change_detected`, `monitor.no_change`, and `monitor.check_failed`; the default is `monitor.change_detected`. Monitor checks emit matching events, while webhook delivery remains change-only. 
The task template is bounded to 2,000 characters. Every event supplies `{event}`, `{monitor_id}`, `{target}`, and `{timestamp}`. `monitor.change_detected` and `monitor.no_change` add `{from_hash}` and `{to_hash}`; `monitor.check_failed` adds `{error}` instead. A run fails when the template uses a value that its event does not supply. The first check of a monitor counts as `monitor.no_change`.

## Pause and resume

```http
POST /v1/workflows/pause
Content-Type: application/json
Idempotency-Key: workflow-pause-001

{"workflow_id": "wf_123"}
```

Use `POST /v1/workflows/resume` with the same payload to reactivate a paused definition, with a different idempotency key: the same key would return the stored answer of the pause request. An unknown `workflow_id` returns `400`. Paused workflows retain their definitions and historical runs but do not create new jobs for matching monitor events. Both controls require `workflow:manage` and are idempotent when an `Idempotency-Key` is supplied.

## Inspect definitions and runs

```http
GET /v1/workflows?limit=50
GET /v1/workflows/runs?limit=50
```

`/workflows` has further pages through `cursor`; `/workflows/runs` returns only the latest runs, up to 100.

Runs are stored with `queued`, `running`, `succeeded`, or `failed` status. The run record contains the opaque solve execution ID when available and a bounded error string on failure. Raw page content, credentials, and rendered task inputs are not included in run records. Queue jobs use the existing scheduler lease, retry, rate-limit, and dead-letter behavior.

The current worker is local-first and supervised through `agentweb --worker`; the same queue contract can be backed by the explicitly enabled distributed coordinator. Pause and resume are available through the authenticated workflow controls. Richer event sources, external workflow integrations, and production load evaluation remain future deployment work.
