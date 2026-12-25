# Defaults

| Setting | Default |
|---|---|
| HTTP address | `127.0.0.1:8000` |
| Database file | `agentweb.sqlite3` in the current folder |
| Research mode (when unspecified) | HTTP and Python: chosen by the planner, `dive` for comparisons, history, and "latest" questions, otherwise `focus`. MCP: `focus` |
| Monitor frequency (when unspecified) | HTTP and Python: `hourly`. MCP: `daily` |
| Search result limit | HTTP 10; MCP 8 (maximum 20) |
| Crawl max pages | HTTP 50; MCP 10 (maximum 50) |
| Crawl depth | HTTP 2; MCP 1 (maximum 10) |
| Response size | HTTP: unlimited unless `max_chars` is set. MCP: 8,000 characters for research, 16,000 for parallel research, 6,000 for a page |
| Snapshot reuse freshness window | 15 minutes to 7 days, by the words of the task; see [../module-specs/MEMORY_SPEC.md](../module-specs/MEMORY_SPEC.md) |
| Plan lifetime | 15 minutes, at most 256 plans, lost on restart |
| Idempotency record lifetime | 24 hours |
| Webhook attempts | 5 (see [../resilience/RETRY_POLICY.md](../resilience/RETRY_POLICY.md)) |
| Browser action timeout | 30s per action (see [../resilience/TIMEOUT_POLICY.md](../resilience/TIMEOUT_POLICY.md)) |
| Page and document size | 4 MB and 25 MB |
| Snapshot retention | 90 days |
| Crawl history retention | 90 days |
| Execution trace retention | 30 days |
| Metric retention | 30 days |
| Audit event retention | 730 days |

Retention windows are the defaults of `agentweb gc`. Nothing is deleted until that command runs, or until a cleanup scheduled with `agentweb gc --schedule` is executed by the worker.

## Research budgets

| Mode | Rounds | Queries | Candidate pages | Target sources | Minimum evidence score | Seconds | Concurrency |
|---|---|---|---|---|---|---|---|
| `flash` | 2 | 4 | 24 | 2 | 0.45 | 35 | 4 |
| `focus` | 3 | 8 | 60 | 5 | 0.58 | 75 | 6 |
| `dive` | 5 | 14 | 120 | 8 | 0.66 | 120 | 8 |
| `monitor` | 3 | 8 | 60 | 5 | 0.55 | 75 | 6 |

These are upper limits from `src/agentweb/adaptive.py`. Searching stops earlier when the evidence is sufficient. The time is checked between rounds, so a round that has started can exceed it.
