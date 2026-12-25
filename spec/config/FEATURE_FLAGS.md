# Feature Flags

There is no feature-flag system, and nothing can be switched per organization. What exists are environment variables that apply to a whole process ([ENVIRONMENT_VARIABLES.md](ENVIRONMENT_VARIABLES.md)):

| Switch | Purpose | Default |
|---|---|---|
| `AGENTWEB_MEMORY_REUSE_ENABLED` | Reuse of stored pages | on |
| `AGENTWEB_KEYLESS_SEARCH` | Shared keyless web search | on |
| `AGENTWEB_ARCHIVE_FALLBACK` | Internet Archive copies of missing pages | on |
| `AGENTWEB_OBSCURA` | Obscura for JavaScript pages | on when installed |
| `AGENTWEB_DISTRIBUTED_QUEUE` | PostgreSQL queue coordination | off |

## Planned flags that were not built

| Flag | Situation today |
|---|---|
| `graph_layer_enabled` | Not read by the code. The [graph](../module-specs/GRAPH_SPEC.md) is always on |
| `agent_apis_enabled` | Not read by the code. `plan`, `execute`, diff, and `report` are always on |
| `websocket_streaming_enabled` | Not read by the code. [WebSocket streaming](../api/WEBSOCKET_API.md) does not exist |
| `memory_reuse_enabled` | Built as `AGENTWEB_MEMORY_REUSE_ENABLED` |
| `custom_rankers_enabled` | Not read by the code. [Custom rankers](../../docs/guides/custom-rankers.md) are active when Python code registers them |
