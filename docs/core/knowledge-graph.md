# Knowledge Graph (Core Implementation)

Implements the model in [concepts/knowledge-model.md](../concepts/knowledge-model.md). Entities and relations are stored in the SQLite file and belong to one organization.

## How it is filled

- `/extract` and monitor checks add a `Page` entity, up to 50 `Mention` entities (capitalized names in the text), and `mentions` relations.
- `POST /v1/graph/entities` and `POST /v1/graph/relations` add whatever you send.
- `/solve` and crawls do not add anything.

An entity with the same type and name is updated instead of added again. A very similar name of the same type (vector similarity of at least 0.90) is treated as the same entity; see [Vector Store](vector-store.md).

## Confidence

A relation keeps its highest stored confidence. When you query, each further source adds 0.05 (at most 0.25), and old relations lose up to 20 percent over a year. The result is never above 0.99. These numbers are not calibrated: use them to sort, not as probabilities.

## Queries

`GET /v1/graph/query` accepts `entity_type`, `related_to` (an ID or a name), `relation`, `depth` (1 to 3), `limit`, and `cursor`. A `graph_query` in `/solve` adds the result to the evidence. See [api/reference/graph.md](../api/reference/graph.md).

## Not available

There is no automatic detection of relations such as "competes with", no filter by date or funding, and no external graph database.
