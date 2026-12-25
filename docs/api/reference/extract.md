# `POST /extract`

Reads one page or document and returns its text, links, tables, and entities. It reads HTML, PDF, Word, PowerPoint, and Excel files, JSON, plain text, feeds, and YouTube pages.

## Request

```json
{
  "url": "https://example.com/product/123",
  "query": "price and delivery time",
  "max_chars": 4000
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `url` | string | yes | Absolute `http` or `https` address |
| `schema` | object | no | Fields to normalize; see [below](#schema) |
| `query` | string | no | Return only the passages that match, up to 500 characters |
| `max_chars` | integer | no | Return a compact response of about this size, 1,200 to 40,000; larger values are lowered |
| `offset` | integer | no | Continue a long text at this position |
| `include_links` | boolean | no | Include `links` in a compact response |

## Response

Without `query`, `max_chars`, and `offset`, the whole page is returned:

```json
{
  "url": "https://example.com/product/123",
  "status": 200,
  "title": "Widget Shop",
  "description": "A small shop",
  "text": "Widget Shop\nThe Blue Widget costs $20.00 and is in stock. ...",
  "links": ["/about.html"],
  "tables": [[["Item", "Price"], ["Blue Widget", "$20.00"]]],
  "entities": ["Widget Shop", "Blue Widget", "Lisbon"],
  "source_spans": [{ "field": "title", "source": "title", "span": [0, 11], "value": "Widget Shop" }],
  "parse_warnings": [],
  "field_confidence": { "title": 0.95, "description": 0.85, "text": 0.85, "links": 0.85 },
  "confidence": 0.88,
  "confidence_reasons": ["main text extracted"],
  "trust_score": 0.6,
  "graph_ingestion": { "pages": 1, "entities": 9, "relations": 9 }
}
```

`links` holds the addresses as they stand in the page, so they can be relative. `media` is added for videos. The page and its entities are also added to the [knowledge graph](graph.md); `graph_ingestion` counts them.

The confidence values come from simple signals, such as whether main text was found and how many warnings there were. They do not say that the content is correct. `parse_warnings` explains missing text, a page that needed a browser, or an archived copy that was used because the live page was unavailable.

### Compact response

With `query`, `max_chars`, or `offset`, the response has `url`, `status`, `title`, `confidence`, `trust_score`, `link_count`, `total_chars`, and `text`, and leaves out tables, entities, and spans. Without `max_chars`, the limit is 6,000 characters.

- With `query`, `text` holds the matching passages and `query_matched` is `true`. When nothing matches, it is `false` and you get the beginning of the page.
- Without `query`, `text` is one window of the page. If more follows, send `next_offset` as `offset` in the next request.

## Schema

`schema` maps field names to a type: `price`, `date`, `datetime`, `entity`, or `string`. The result is in `data`:

```json
{
  "title": {
    "value": "Widget Shop",
    "expected_type": "entity",
    "normalized": true,
    "raw": "Widget Shop",
    "currency": null,
    "confidence": 0.85,
    "source_span": { "source": "title", "span": [0, 11], "value": "Widget Shop" }
  }
}
```

This does not search the page for your fields. The field `title` reads the page title; every other field reads the first 200 characters of the text. A `price` on a page with several numbers can therefore be wrong even with a high `confidence`. Read `tables`, or use `query`, to find a specific value. Other type names return the raw text with `normalized: false`.

## Errors

A page that cannot be fetched, or whose address is not allowed, returns `502 upstream_error`. Private addresses are refused by default. See [errors.md](../errors.md).
