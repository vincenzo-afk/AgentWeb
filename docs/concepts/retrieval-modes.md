# Retrieval Modes

A mode sets how much work AgentWeb may do for a task. All numbers are upper limits: the research stops as soon as the evidence is good enough.

| Mode | Use it for | Rounds | Queries | Candidate pages | Target sources | Minimum evidence score | Search time | Parallel requests |
|---|---|---|---|---|---|---|---|---|
| **flash** | Quick answers | 2 | 4 | 24 | 2 | 0.45 | 35 s | 4 |
| **focus** | Most questions | 3 | 8 | 60 | 5 | 0.58 | 75 s | 6 |
| **dive** | Comparisons and deep research | 5 | 14 | 120 | 8 | 0.66 | 120 s | 8 |
| **monitor** | Finding sources for change tracking | 3 | 8 | 60 | 5 | 0.55 | 75 s | 6 |

The time limit is checked between rounds, so a run can take a little longer.

## What happens in a round

1. AgentWeb searches. `flash` uses fewer kinds of sources than `dive`.
2. It opens the best results: none in `flash`, up to 5 in `focus` and `monitor`, up to 8 in `dive`. `flash` works from search snippets. A slow page keeps its search snippet. For comparisons of software frameworks, up to 15 pages are opened (not in `flash`).
3. It checks the evidence. If something is missing, it searches again with other words. If general web search is not working, it stops after the second round.

URLs written in your task are read in every mode: up to 5, or up to 8 in `dive`. `stop_reason` and `research_trace` in the response say why the research ended.

## How many sources are quoted

An answer quotes up to 10 sources. With `include_all_evidence` set to `false` (the default in the MCP tools and when you send `max_chars`), the limits are 2 for `flash`, 6 for `focus` and `monitor`, and 10 for `dive`.

## Choosing a mode

If you leave `mode` out of an HTTP request, the planner chooses `dive` for comparisons, history or trend questions, and tasks with words such as "latest" or "current", and otherwise `focus`. It never chooses `flash` by itself. The MCP tools use `focus` by default.

```bash
curl -s http://127.0.0.1:8000/v1/solve \
  -H "Content-Type: application/json" \
  -d '{"task": "What is the capital of Australia?", "mode": "flash"}'
```

With `agentweb_research` and in Python you can also change the limits: `max_rounds` (at most 6), `max_concurrency` (at most 8), and `evidence_target` (at most 12).

## `monitor` mode is not a monitor

`mode: "monitor"` runs one research task with the limits above. To check a page again and again, create a monitor with [`POST /v1/observe`](../api/reference/monitor.md); it has no mode.

See [api/reference/solve.md](../api/reference/solve.md) for all request fields.
