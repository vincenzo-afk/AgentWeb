# Product Requirements

This document summarizes the functional requirements behind the AgentWeb platform, organized by capability layer. Unless a line says otherwise, the requirement is implemented; the linked pages describe the exact limits. It is the product-facing counterpart to [architecture.md](architecture.md) (which describes internal design) and [core/index.md](core/index.md) (which describes implementation).

## Functional requirements by layer

### Search
- Fast retrieval of web results, links, summaries, and candidate sources.
- Used when a task mainly requires discovery or fast answer generation.

### Crawl
- Structured traversal of websites, documentation collections, resource hubs, or content trees.
- Up to 50 pages of one site per crawl. Recurring crawls are not implemented.

### Browser
- Rendering, interaction, navigation, and extraction from JavaScript-heavy or flow-dependent pages.
- Required for modern sites where static fetches are insufficient.

### Extract
- Turn web pages, PDF, Office files, feeds, and videos into text, metadata, tables, names, and links. See [core/extraction.md](core/extraction.md).
- Finding the value of a requested field on the page is not implemented.

### Monitor
- Ongoing observation of single web pages, such as product, policy, documentation, or release pages. Monitoring a topic or entity is not implemented.
- Produces alerts or triggers downstream workflows on change.

### Memory
- Store prior snapshots, hashes, extracted states, and historical versions.
- Avoid redundant work; support change comparison.

### Graph
- Connect entities, organizations, products, events, releases, pages, and relationships into a queryable structure.
- Support questions over up to three relations. Questions about dates are not implemented.

### Synthesis
- Produce grounded outputs: quoted passages with citations, comparisons, timelines, structured JSON. AgentWeb does not write free text or summaries itself.

## Non-functional requirements

- **Explainability** — every result must be able to expose its evidence path (sources, selection rationale, actions taken, changes detected).
- **Cost efficiency** — URLs named in a task are reused from memory while they are fresh. Pages found by search are fetched each time.
- **Latency tiers** — retrieval modes (Flash/Focus/Dive/Monitor) must offer a legible speed/depth/cost tradeoff.
- **Auditability** — the stored steps of a run can be read again for debugging and review; nothing is executed again.
- **Extensibility** — the platform must support custom connectors, rankers, and reusable "skills" without core changes.

## MVP requirements

See [roadmap.md](roadmap.md) Phase 0 for the minimal requirement set: one grounded-research endpoint, basic trust scoring, citation-backed output, page/price monitoring, and lightweight memory reuse.

## Beyond the MVP

These were first planned for later phases and now exist in a first version:

- [Knowledge graph](core/knowledge-graph.md) with queries over up to three relations
- [Plan and execute](api/reference/agents.md) for agents, and an [MCP server](guides/mcp.md)
- [Workflows](api/reference/workflows.md) started by monitor results

## Out of scope today

- Automatic detection of relations between companies, products, or people
- Learning better plans from earlier runs
- Streaming results over WebSocket ([design only](architecture/websocket-streaming.md))
- A hosted service, dashboards, billing, and published client libraries
- Solving CAPTCHAs or getting around access restrictions
