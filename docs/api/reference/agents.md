# Agent APIs

Endpoints that let an agent create a plan, have it checked, run it, and read what happened.

## `POST /plan`

Produces a plan without executing it, for inspection or approval before running. The route requires `solve:execute`. Plans are held in a bounded, tenant-namespaced in-memory store for 15 minutes; task text and inputs are not returned or written to disk.

```json
{
  "task": "Research and compare three competitors, then draft a summary",
  "mode": "dive",
  "skill": "comparison"
}
```

`task` is required; `mode`, `skill`, and `inputs` have the same meaning as in [solve.md](solve.md). The response contains `plan_id`, a sanitized `plan` summary, `created_at`, `expires_at`, and `reusable: true`. The summary describes intent, mode, skill, step types, and routed tools without returning task parameters, credentials, cookies, or raw page content.

## `POST /execute`

Executes a previously produced and inspected plan for the same organization. Execution reuses the stored plan object rather than generating a new plan, so approval and execution remain correlated. The route requires `solve:execute` and supports `Idempotency-Key` or `idempotency_key`.

```json
{ "plan_id": "plan_c3fd41af94ea4d2c", "output_format": "comparison", "max_chars": 6000 }
```

`plan_id` is required. `output_format`, `max_chars`, and `include_all_evidence` work as in [solve.md](solve.md). A plan can be executed several times until it expires; restarting the server removes all plans.

An unknown, expired, or cross-organization plan returns the same `400` error, `plan not found or expired`. Browser actions still apply the existing isolation, origin, credential-reference, and session-state checks at execution time. A successful response is the regular grounded solve response plus the approved `plan_id`.

## Watching and comparing

Use [`/observe`](monitor.md) to watch a page repeatedly and [`/memory/{target}/diff`](memory.md) to compare two stored snapshots.

## `GET /report/{execution_id}`

Returns the stored trace of a run (see [execution graphs](../../concepts/execution-graphs.md)). The route requires `memory:read`. Pass the `execution_id` of a solve, or a monitor ID for that monitor's latest check.

```json
{
  "execution_id": "exec_ec51026287484835",
  "org_id": "env",
  "created_at": 1798206378.48,
  "status": "complete",
  "spans": [
    {
      "component": "planner",
      "operation": "plan",
      "start_time": 1798206378.35,
      "end_time": 1798206378.35,
      "status": "complete",
      "input_summary": "task received",
      "output_summary": "intent=lookup; skill=price_lookup; steps=4"
    }
  ]
}
```

## `GET /report/{execution_id}/replay`

Returns a read-only historical projection of the persisted redacted trace. The projection contains ordered `nodes`, edges, timing, sanitized input/output summaries, and explicit `network_reexecuted: false` and `side_effects: false` flags. It never re-fetches a URL, opens a browser, sends a webhook, mutates memory, or performs another side effect. The route uses the same organization-scoped `memory:read` authorization and nondisclosing lookup behavior as the normal report route.


See [concepts/agents.md](../../concepts/agents.md) for the design rationale.
