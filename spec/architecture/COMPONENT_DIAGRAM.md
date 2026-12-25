# Component Diagram

```
                 ┌─────────────┐
   Client ──────▶│  API Tier   │
                 └──────┬──────┘
                        ▼
                 ┌─────────────┐
                 │   Planner   │
                 └──────┬──────┘
                        ▼
                 ┌─────────────┐
                 │   Router    │
                 └──────┬──────┘
        ┌───────────────┼───────────────┬─────────────┐
        ▼               ▼               ▼             ▼
   ┌─────────┐    ┌───────────┐   ┌───────────┐  ┌───────────┐
   │ Search  │    │  Crawler  │   │  Browser  │  │  Extract  │
   └────┬────┘    └─────┬─────┘   └─────┬─────┘  └─────┬─────┘
        └───────────────┴───────────────┴──────────────┘
                        ▼
                 ┌─────────────┐
                 │   Memory    │
                 └──────┬──────┘
                        ▼
                 ┌─────────────┐
                 │    Graph    │
                 └──────┬──────┘
                        ▼
                 ┌─────────────┐
                 │   Ranking   │
                 └──────┬──────┘
                        ▼
                 ┌─────────────┐
                 │  Synthesis  │
                 └──────┬──────┘
                        ▼
                     Response
```

The boxes are modules of one process, not services. The diagram shows the logical order; the real calls differ in places: `solve` asks Memory before it fetches a page, and Synthesis uses the graph only when the request has a `graph_query`.

Each box corresponds to a module documented in [../module-specs/](../module-specs/). See [DEPENDENCY_GRAPH.md](DEPENDENCY_GRAPH.md) for the underlying build/runtime dependency relationships.
