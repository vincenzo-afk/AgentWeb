# ER Diagram

## Knowledge graph entity-relationship model

As stored by `src/agentweb/graph.py`:

```
graph_entities (id, org_id, entity_type, name, name_normalized, attributes_json,
                confidence, source_ids_json, created_at, updated_at)
   unique (org_id, entity_type, name_normalized)

graph_relations (id, org_id, from_id, to_id, relation, confidence, source_ids_json,
                 observations, created_at, updated_at)
   unique (org_id, from_id, to_id, relation)
```

- Types are free text, up to 120 characters. Pages that `/extract` and monitors read create the type `Page` with relations `mentions` to entities of type `Mention`. All other types come from callers of `/graph/entities` and `/graph/relations`.
- Provenance is a list of up to 50 source IDs on each row. There are no separate tables for sources.
- Both ends of a relation must exist in the same organization.

## Target

Every entity and relation should trace to at least one source, because this makes graph results explainable ([docs/concepts/explainability.md](../../docs/concepts/explainability.md)). Automatic ingestion always records one; the write API accepts records without `source_ids`. A fixed vocabulary (company, person, product, funding event, competitor, founder and so on) and typed extraction of such relations are not implemented.

See [../module-specs/GRAPH_SPEC.md](../module-specs/GRAPH_SPEC.md) for the query interface over this model.
