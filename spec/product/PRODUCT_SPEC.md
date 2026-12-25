# Product Spec

## What AgentWeb is

An API, an MCP server, and a Python package that accept a described intent and return a grounded, cited outcome, choosing internally among search, crawl, browser, extract, memory, graph, and monitor capabilities. See [docs/architecture.md](../../docs/architecture.md) for the execution pipeline.

## Primary surfaces

- `POST /solve`, or `AgentWebEngine().solve(task)` in Python — one-shot grounded research
- `POST /observe` — recurring monitoring with change alerts
- Low-level primitives (`/search`, `/crawl`, `/browser/sessions`, `/extract`) for advanced/manual control
- Agent-native primitives (`/plan`, `/execute`, `/memory/.../diff`, `/report`) — see [module-specs](../module-specs/) for internals
- 12 MCP tools for AI assistants (`agentweb-mcp`)

## Core guarantees

- Every synthesized answer includes citations (see [docs/api/citations.md](../../docs/api/citations.md))
- Every completed run produces an execution graph that can be read again (see [ARCHITECTURE/EXECUTION_GRAPH.md](../architecture/EXECUTION_GRAPH.md))
- Pages named in a task are reused from memory while they are fresh

## Full requirements

See [BUSINESS_REQUIREMENTS.md](BUSINESS_REQUIREMENTS.md) and [docs/product-requirements.md](../../docs/product-requirements.md).
