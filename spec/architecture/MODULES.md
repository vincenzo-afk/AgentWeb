# Modules

| Module | Spec | Owns |
|---|---|---|
| Planner | [module-specs/PLANNER_SPEC.md](../module-specs/PLANNER_SPEC.md) | Task classification, plan generation |
| Router | [module-specs/ROUTER_SPEC.md](../module-specs/ROUTER_SPEC.md) | Tool calls for a plan, connector overrides |
| Search | [module-specs/SEARCH_SPEC.md](../module-specs/SEARCH_SPEC.md) | Web search providers, specialist sources, adaptive rounds |
| Crawler | [module-specs/CRAWLER_SPEC.md](../module-specs/CRAWLER_SPEC.md) | Multi-page traversal |
| Browser | [module-specs/BROWSER_SPEC.md](../module-specs/BROWSER_SPEC.md) | Rendered session execution |
| Extractor | [module-specs/EXTRACTOR_SPEC.md](../module-specs/EXTRACTOR_SPEC.md) | Structured data extraction |
| Parser | [module-specs/PARSER_SPEC.md](../module-specs/PARSER_SPEC.md) | Raw content parsing (HTML, JSON, feeds, text, PDF and Office documents) |
| Normalizer | [module-specs/NORMALIZER_SPEC.md](../module-specs/NORMALIZER_SPEC.md) | Canonicalizing extracted fields |
| Monitor | [module-specs/MONITOR_SPEC.md](../module-specs/MONITOR_SPEC.md) | Scheduled checks, change detection |
| Scheduler | [data/QUEUE_SPEC.md](../data/QUEUE_SPEC.md) | Durable job claims, retries, and worker execution |
| Memory | [module-specs/MEMORY_SPEC.md](../module-specs/MEMORY_SPEC.md) | Snapshot/hash/diff/reuse |
| Graph | [module-specs/GRAPH_SPEC.md](../module-specs/GRAPH_SPEC.md) | Entity/relationship storage and query |
| Ranking | [module-specs/RANKING_SPEC.md](../module-specs/RANKING_SPEC.md) | Source scoring |
| Trust Engine | [module-specs/TRUST_ENGINE_SPEC.md](../module-specs/TRUST_ENGINE_SPEC.md) | Platform-level trust/safety gating |
| Synthesis | [module-specs/SYNTHESIS_SPEC.md](../module-specs/SYNTHESIS_SPEC.md) | Answer assembly with citations |
| Alerting | [module-specs/ALERTING_SPEC.md](../module-specs/ALERTING_SPEC.md) | Webhook delivery |
| Connector | [module-specs/CONNECTOR_SPEC.md](../module-specs/CONNECTOR_SPEC.md) | Site-specific extraction/interaction logic |
| Skills | [module-specs/SKILLS_SPEC.md](../module-specs/SKILLS_SPEC.md) | Reusable strategy templates |

Further parts without a spec of their own: the MCP server (`mcp_server.py`), size-limited responses (`compaction.py`), workflows (`workflows.py`), learning outcomes (`learning.py`), plugins ([../extensibility/PLUGIN_SYSTEM.md](../extensibility/PLUGIN_SYSTEM.md)), and secrets (`secrets.py`). [../standards/CODE_STRUCTURE.md](../standards/CODE_STRUCTURE.md) lists the source files.
