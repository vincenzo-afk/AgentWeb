# Knowledge graph

AgentWeb exposes a tenant-scoped knowledge graph for storing normalized entities and relationships observed across independent sources. Graph writes require `graph:write`; reads require `graph:read`. Every response includes the standard `_meta` object on canonical `/v1` paths.

## Upsert an entity

```http
POST /v1/graph/entities
Content-Type: application/json

{
  "type": "Company",
  "name": "Acme",
  "attributes": {"sector": "manufacturing"},
  "confidence": 0.8,
  "source_ids": ["src_abc"]
}
```

Entities are deduplicated within an organization by case-insensitive `(type, name)`. The type must match exactly. Later observations merge attributes and source IDs and keep the higher confidence. An entity with a very similar name and the same type is also merged into the existing one. Only `type` and `name` are required; `confidence` defaults to 0.5. A new or merged entity is returned with status `201`.

## Upsert a relation

```http
POST /v1/graph/relations
Content-Type: application/json

{
  "from_id": "ent_company",
  "to_id": "ent_product",
  "relation": "produces",
  "confidence": 0.75,
  "source_ids": ["src_abc", "src_xyz"]
}
```

Both routes accept an `Idempotency-Key` header. Both entities must already exist in your organization. Relation observations are merged by `(from_id, to_id, relation)` and retain an observation count and independent source IDs.

## Query the graph

```http
GET /v1/graph/query?entity_type=Company&related_to=Acme&relation=produces&depth=2&limit=50
```

All query parameters are optional. `related_to` accepts either an entity ID or an exact case-insensitive entity name. `entity_type` and `relation` match the exact spelling. `depth` is 1 to 3 hops from `related_to` and defaults to 1; without `related_to` it has no effect. `limit` counts edges, from 1 to 100, and defaults to 50. Results contain endpoint nodes and matching edges. Edge confidence is adjusted upward for independent source corroboration and gently discounted as an edge becomes stale; historical edges are retained rather than deleted.

```json
{
  "nodes": [
    {
      "id": "ent_company",
      "org_id": "env",
      "type": "Company",
      "name": "Acme",
      "attributes": {"sector": "manufacturing"},
      "confidence": 0.8,
      "source_ids": ["src_abc"],
      "created_at": "2026-07-31T12:00:00Z",
      "updated_at": "2026-07-31T12:00:00Z"
    }
  ],
  "edges": [
    {
      "id": "rel_123",
      "from": "ent_company",
      "to": "ent_product",
      "relation": "produces",
      "confidence": 0.8,
      "source_ids": ["src_abc", "src_xyz"],
      "observations": 2,
      "created_at": "2026-07-31T12:00:00Z",
      "updated_at": "2026-07-31T12:00:00Z"
    }
  ],
  "next_cursor": null,
  "has_more": false
}
```

The example shows one of the two nodes. When no edge matches, the entities that match `entity_type` or `related_to` are returned without edges. See [pagination.md](../pagination.md) for further pages.

See [concepts/knowledge-model.md](../../concepts/knowledge-model.md), [core/knowledge-graph.md](../../core/knowledge-graph.md), and [guides/graph-powered-research.md](../../guides/graph-powered-research.md).
