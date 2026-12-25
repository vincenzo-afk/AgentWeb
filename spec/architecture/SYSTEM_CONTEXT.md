# System Context

## External actors

- **Developers/applications** — call the AgentWeb HTTP API, or use the Python package in their own process. There are no separate SDK packages ([docs/sdk](../../docs/sdk/index.md)).
- **AI agents** — use the MCP server, or agent-native primitives ([../module-specs/](../module-specs/) plan/execute/observe/diff/report).
- **Third-party websites** — the systems AgentWeb searches, crawls, browses, and extracts from. AgentWeb does not control these and must handle their unreliability gracefully (see [../resilience/FAILURE_MODES.md](../resilience/FAILURE_MODES.md)).
- **Search providers and public data services** — answer the queries ([../module-specs/SEARCH_SPEC.md](../module-specs/SEARCH_SPEC.md)). They have their own quotas and terms.
- **Webhook receivers** — customer-owned endpoints receiving monitor alerts (see [../../docs/api/webhooks.md](../../docs/api/webhooks.md)).

## System boundary

AgentWeb owns: API and MCP servers, orchestration, page access, memory/graph stores, ranking/synthesis, job scheduling, observability. AgentWeb does not own: the content or availability of third-party sites, or customer infrastructure receiving webhooks.

See [NETWORK_ARCHITECTURE.md](NETWORK_ARCHITECTURE.md) for the network-level view of this boundary.
