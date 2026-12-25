# Tracing

## Purpose
Backs the [execution graph](../architecture/EXECUTION_GRAPH.md) concept: planner decision, tool calls, memory lookups, ranking, and synthesis are captured as spans within a run's trace.

## Trace schema
```
ExecutionTrace {
  execution_id
  org_id
  created_at
  status
  spans: [{ component, operation, start_time, end_time, input_summary, output_summary, status }]
}
```
The plan, the sources, and their trust scores are not part of the stored trace. They are in the `/solve` response (`plan`, `sources`, `selection_logic`, `actions`); save it if you need them later.

## What is traced

| Work | Trace |
|---|---|
| Completed `solve`, `execute`, and workflow runs | one trace per run |
| Browser sessions | one trace per session |
| Monitor checks | under the monitor's ID; each check replaces the one before |
| `solve` runs that end with an error | the steps so far and a last span with the error; status `failed` |
| `/search`, `/extract`, `/crawl` | none; crawls have their own history |

## Retrieval
`GET /report/{execution_id}` returns the trace, and `GET /report/{execution_id}/replay` returns the same spans as nodes and edges, without running anything again — see [../../docs/api/reference/agents.md](../../docs/api/reference/agents.md) and [../../docs/getting-started/debugging-basics.md](../../docs/getting-started/debugging-basics.md).

## Constraint
Span `input_summary`/`output_summary` must never include full secret values or full raw page content bodies — summarize/hash instead, per [LOGGING.md](LOGGING.md)'s "never log" rule.
