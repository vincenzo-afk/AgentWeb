# Graph Spec

## Purpose
Store and query entities/relationships extracted across runs. See [docs/core/knowledge-graph.md](../../docs/core/knowledge-graph.md) and [docs/api/reference/graph.md](../../docs/api/reference/graph.md).

## Interface
```
upsert_entity(entity: Entity, org_id) -> Entity
upsert_relation(from_id, to_id, relation: string, confidence: float, org_id, source_ids?) -> Relation
query(entity_type?, related_to?: id or name, relation?, org_id, limit, depth: 1-3, cursor) -> GraphResult
```

## Data model
SQLite tables, not a graph database. Pages that are extracted or monitored add `Page` and `Mention` entities joined by `mentions`; a mention is a capitalized phrase of the page, so many are noise. Other types and relations must be written through the API.

See [../data/ER_DIAGRAM.md](../data/ER_DIAGRAM.md) for the entity-relationship schema.

## Confidence and corroboration
Edge confidence in query results increases with independent-source corroboration and recency; single-source, stale edges are down-weighted in query results but not deleted, preserving historical traceability.

## Status
Implemented as an initial bounded local-first Phase 2 slice. Tenant-scoped storage, provenance, corroboration-aware confidence, bounded multi-hop queries, name anchors, graph-assisted solve context, ingestion, and cursor pagination are covered by runtime tests. Calibrated graph quality and general availability remain evaluation/deployment work (see [docs/roadmap.md](../../docs/roadmap.md) Phase 2). A query reads all relations of the organization into memory, so it suits small graphs.
