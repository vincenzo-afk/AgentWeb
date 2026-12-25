# Execution Graphs

An **execution graph** is the stored record of a run: its steps in order, with their component, status, timing, and short redacted summaries.

What is recorded:

- **Research runs** (`/solve`, `/execute`): planning, every page read or reused from memory, ranking, and synthesis.
- **Browser sessions** opened directly: one step.
- **Monitors**: the latest creation or check, stored under the monitor's ID.

Searches, graph queries, and the reasons for stopping are not in the stored record. They are in the `/solve` response itself, under `actions`, `research_trace`, and `selection_logic`; keep the response if you need them later. Direct calls to `/search`, `/extract`, and `/crawl` do not create a record (crawls have [their own history](../api/reference/crawl.md)).

```bash
curl -s http://127.0.0.1:8000/v1/report/exec_0123456789abcdef
curl -s http://127.0.0.1:8000/v1/report/exec_0123456789abcdef/replay
```

The first call returns `execution_id`, `org_id`, `created_at`, `status`, and `spans`. The second returns the same record as ordered `nodes` and `edges` with durations. A replay only reads the stored record: it fetches no URL, opens no browser, and has no side effect.

Use the record to debug a run or to show later what was done. It is not a full copy of the evidence, and it is deleted after its [retention period](../operations/data-retention.md) when cleanup runs.

See [getting-started/debugging-basics.md](../getting-started/debugging-basics.md) for a walkthrough, and [core/observability.md](../core/observability.md) for the implementation.
