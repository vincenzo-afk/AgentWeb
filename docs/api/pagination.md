# Pagination

These endpoints use cursor-based pagination: `/observe`, `/crawl`, `/memory/{target}`, `/workflows`, `/graph/query`, `/admin/keys`, `/admin/browser-credentials`, `/admin/browser-session-states`, and `/admin/audit`. `/workflows/runs` and `/learning/summary` accept only `limit` and have no further pages.

```json
{
  "data": [ /* ... */ ],
  "next_cursor": "eyJvZmZzZXQiOjUwfQ",
  "has_more": true
}
```

`limit` is from 1 through 100 and defaults to 50. The items are in `data`, and again under the name of the resource, such as `monitors`. On the last page, `next_cursor` is `null` and `has_more` is `false`. Request the next page with:

```
GET /v1/observe?cursor=eyJvZmZzZXQiOjUwfQ
```

Repeat the same `limit` and filters with each cursor, for example `GET /v1/graph/query?limit=25&entity_type=Company&cursor=eyJvZmZzZXQiOjI1fQ`. `/graph/query` returns `nodes` and `edges` instead of `data`; its pages count edges, and each page includes the nodes at both ends. Cursors are opaque; do not construct or modify them manually.

A cursor marks a position in the list, not an item. If items are added or deleted while you page, an item can appear twice or be missed.
