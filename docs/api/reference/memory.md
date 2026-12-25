# `GET /memory/{target}`

Lists the stored snapshots of a page, oldest first. AgentWeb stores a snapshot when it reads a page for a monitor, a crawl, or a solve. Unchanged content is not stored again. The route requires `memory:read`.

`target` is the URL of the page, percent-encoded, exactly as it was stored.

## Request

```
GET /v1/memory/https%3A%2F%2Fexample.com%2Fproduct%2F123?limit=50
```

## Response

```json
{
  "org_id": "env",
  "target": "https://example.com/product/123",
  "snapshots": [
    {
      "org_id": "env",
      "target": "https://example.com/product/123",
      "content_hash": "f4fc5f0ba3d27a324f82fbb956c8012708dfb09ed8663a5b2041d04b51a025fb",
      "content": "Widget Shop\nThe Blue Widget costs $20.00 ...",
      "captured_at": "2026-07-29T08:00:00Z"
    }
  ],
  "next_cursor": null,
  "has_more": false
}
```

The items are also in `data`. A target without snapshots returns an empty list, not an error. See [pagination.md](../pagination.md) for `limit` and `cursor`.

## `GET /memory/{target}/diff`

Compares two snapshots of the same target. `from` and `to` are their full `content_hash` values, and both are required.

```
GET /v1/memory/https%3A%2F%2Fexample.com%2Fproduct%2F123/diff?from=f4fc5f0b...&to=4beb8f3f...
```

```json
{
  "org_id": "env",
  "target": "https://example.com/product/123",
  "from_hash": "f4fc5f0b...",
  "to_hash": "4beb8f3f...",
  "changed": true,
  "summary": "content changed",
  "changes": [
    "--- ",
    "+++ ",
    "@@ -1 +1 @@",
    "-The Blue Widget costs $20.00.",
    "+The Blue Widget costs $18.00."
  ]
}
```

`changes` holds up to 100 lines of a unified diff. `summary` is `content changed` or `no change`. An unknown hash returns `404`.

See [concepts/memory-model.md](../../concepts/memory-model.md) and [core/memory.md](../../core/memory.md).
