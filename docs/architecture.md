# Architecture

AgentWeb is one Python package. Three entry points use the same engine (`AgentWebEngine`):

- the MCP server (`agentweb-mcp`),
- the HTTP API (`agentweb`),
- your own Python code.

A separate worker (`agentweb --worker`) runs monitors, webhooks, workflows, and cleanup. All of them store data in one SQLite file.

## What happens in a research request

1. **Plan.** The [planner](core/planner.md) chooses a mode, a skill if one fits, and the steps. It uses fixed rules, not a language model.
2. **Route.** The [router](core/router.md) turns the steps into tool calls.
3. **Read named pages.** URLs in the task are taken from [memory](core/memory.md) if they are fresh, otherwise fetched or opened in a [browser](core/browser-engine.md).
4. **Search in rounds.** AgentWeb asks search services and official APIs, reads the best pages, and checks the evidence. It searches again until the evidence is sufficient or a [limit of the mode](concepts/retrieval-modes.md) is reached.
5. **Rank.** Sources are [scored and selected](core/ranking.md).
6. **Synthesize.** The [answer](core/synthesis.md) quotes the selected passages, with citations.
7. **Record.** The steps are stored as a [trace](core/observability.md).

```
Task -> Planner -> Router -> named URLs (memory, fetch, or browser)
                                  |
                                  v
                    +--> search -> read pages -> enough evidence? --no--+
                    |                               |                   |
                    +-------------------------------|-------------------+
                                                   yes
                                                    v
                              Ranking -> Synthesis -> Answer + sources + trace
```

The safety checks for addresses run before every fetch; see [Trust and Safety](core/trust-and-safety.md).

## Memory

The text of every page read for research is stored as a snapshot with a hash. Snapshots save a fetch when a task names a recently read URL, and let monitors detect changes. See [concepts/memory-model.md](concepts/memory-model.md).

## Knowledge graph

`/extract` and monitor checks store pages and the names on them. Other entities and relations are added through the API. A research request uses the graph only if it contains a `graph_query`. See [concepts/knowledge-model.md](concepts/knowledge-model.md).

## Monitors and workflows

The worker checks each monitored page on its schedule and compares it with the last snapshot. A result can send a signed webhook or start a workflow, which runs a new research task. See [core/monitoring.md](core/monitoring.md) and [core/jobs.md](core/jobs.md).

## Storage

SQLite holds all data. PostgreSQL is optional, for a shared job queue, limits, and metrics. See [core/storage.md](core/storage.md).

## Not implemented

- [WebSocket streaming](architecture/websocket-streaming.md) is a design only.
- The wider [event-driven model](concepts/event-driven-internet.md) is a long-term direction.
- The planner does not learn from earlier runs.
