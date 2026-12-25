# Router

The router turns the planner's steps into concrete tool calls: search, browser, extract, rank, and synthesize. A `crawl` step is accepted, but `/solve` does not run it; use [`/crawl`](../api/reference/crawl.md). Monitors do not go through the router.

## Responsibilities

- Map plan steps to concrete tool calls
- Split a list of URLs into one call per URL
- Add settings from matching connectors and plugins

It does not choose the sources or the depth. The [planner](planner.md) decides between a direct fetch and a [browser session](browser-engine.md), and the [mode](../concepts/retrieval-modes.md) sets the limits. No site connectors are built in.

## Current local implementation

The local implementation exposes a deterministic `Router.route(plan)` contract returning serializable `ToolCall` objects. It expands URL lists into individual extraction or browser calls, at most 5 per step, and maps the reusable aliases `search_each_item`, `extract_price_and_specs`, `rank_sources`, and `synthesize_comparison` to the corresponding local primitives. Matching registered connectors enrich URL calls with a connector name, extraction hints, optional default browser actions, and ranking bias; the longest matching URL/domain pattern wins. Browser calls preserve only the caller’s bounded action list and opaque `credential_id` or `session_state_id` references for the engine’s existing tenant/origin checks. Unsupported step types fail closed with a validation error.

## Design notes

The router is deliberately separate from the planner so that routing strategy (which sources/tools to prefer) can evolve independently of task classification logic. This also makes it possible to swap or extend connectors (see [guides/building-connectors.md](../guides/building-connectors.md)) without touching planning logic.
