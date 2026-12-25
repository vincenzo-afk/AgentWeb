# Knowledge Model

The knowledge graph stores things (entities) and the connections between them (relations). It lets you ask what is connected to what, instead of only searching for words.

How it is filled:

- **Automatically**, but simply. Reading a page with `/extract` or checking a monitor stores a `Page` entity, up to 50 names found on the page as `Mention` entities, and `mentions` relations between them. Names are capitalized words, not verified companies or people. Research with `/solve` and crawls do not add anything.
- **By you.** `POST /v1/graph/entities` and `POST /v1/graph/relations` store any types you need, such as `Company` and `competes_with`.

Questions such as "which companies compete with X" therefore work only for relations that you stored. AgentWeb does not infer them from pages.

You can walk one to three steps from an entity, and pass a graph query to `/solve` so that the result is included as evidence.

See [core/knowledge-graph.md](../core/knowledge-graph.md) for the implementation, [api/reference/graph.md](../api/reference/graph.md) for the routes, and [guides/graph-powered-research.md](../guides/graph-powered-research.md) for usage.
