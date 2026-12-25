# Request Flow

## `solve` request, step by step

1. API tier authenticates the request and validates the schema ([../api/REQUEST_SCHEMA.md](../api/REQUEST_SCHEMA.md)).
2. Planner classifies the task and produces a plan ([../module-specs/PLANNER_SPEC.md](../module-specs/PLANNER_SPEC.md)).
3. Router maps plan steps to concrete tool calls ([../module-specs/ROUTER_SPEC.md](../module-specs/ROUTER_SPEC.md)).
4. The engine reads the pages named in the task and searches, in parallel threads where independent. It repeats the search while evidence is missing ([../module-specs/SEARCH_SPEC.md](../module-specs/SEARCH_SPEC.md)).
5. Memory is checked for a fresh snapshot before a page named in the task is fetched ([../module-specs/MEMORY_SPEC.md](../module-specs/MEMORY_SPEC.md)).
6. Ranking scores gathered evidence ([../module-specs/RANKING_SPEC.md](../module-specs/RANKING_SPEC.md)).
7. Synthesis produces the cited answer ([../module-specs/SYNTHESIS_SPEC.md](../module-specs/SYNTHESIS_SPEC.md)).
8. The engine persists the execution trace, usage, and learning outcome, and the API returns the response ([../observability/TRACING.md](../observability/TRACING.md)).

See [DATA_FLOW.md](DATA_FLOW.md) for what data moves at each step and [CONTROL_FLOW.md](CONTROL_FLOW.md) for branching/error paths.
