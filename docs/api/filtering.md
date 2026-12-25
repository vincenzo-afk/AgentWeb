# Filtering

Two endpoints accept filters as query parameters:

```
GET /v1/graph/query?entity_type=Company&related_to=Acme
GET /v1/admin/audit?action=api_key.created&since=2026-01-01T00:00:00Z
```

| Endpoint | Param | Description |
|---|---|---|
| `/graph/query` | `entity_type` | Edges with at least one end of this type; matches the exact spelling |
| `/graph/query` | `related_to` | Entity ID or name; upper and lower case are the same for names |
| `/graph/query` | `relation` | Relation name; matches the exact spelling |
| `/graph/query` | `depth` | 1 to 3 hops from `related_to` |
| `/admin/audit` | `action`, `actor`, `target` | Exact values |
| `/admin/audit` | `since`, `until` | Unix timestamps or ISO-8601 times, both inclusive |

`GET /admin/usage` also accepts `period=YYYY-MM`. The lists of monitors, crawls, workflows, keys, and snapshots have no filters; unknown query parameters are ignored.

Text filters must contain between 1 and 200 characters. Combine filters with `&`; a result must match all of them. See [reference/graph.md](reference/graph.md) and [reference/admin.md](reference/admin.md).
