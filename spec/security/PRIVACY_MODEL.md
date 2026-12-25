# Privacy Model

## Data categories
- Customer task descriptions — organization-scoped. The words of a task are sent as queries to the configured search providers and specialist sources, and to a reasoning model if one is configured.
- Snapshots/extracted content from third-party pages — organization-scoped.
- Graph entities/relations — organization-scoped. Nothing is shared between organizations.
- Execution traces — organization-scoped, retained per [../../docs/operations/data-retention.md](../../docs/operations/data-retention.md).
- Learning outcomes — strategy, mode, score, and duration only, without task text.

Work over the MCP server belongs to the one organization `development`, whoever calls it.

## Deletion
`DELETE /admin/data` deletes an organization's snapshots, traces, crawls, browser session states, graph, vectors, learning outcomes, and workflows. Monitors are deleted with `DELETE /observe/{id}`. AgentWeb makes no backups, so deletion does not reach copies of the database file that you made.

## Target, not implemented
Sharing graph entities between organizations in de-identified, aggregate form, *only* with explicit opt-in (see [../../docs/security/data-privacy.md](../../docs/security/data-privacy.md)). An organization's specific task history would never be exposed.
