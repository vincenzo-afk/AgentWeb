# Requests

Send JSON objects of at most 1,000,000 bytes with `Content-Type: application/json`. The server itself speaks plain HTTP; put it behind a reverse proxy that provides HTTPS before you expose it to a network.

## Common fields

| Field | Type | Description |
|---|---|---|
| `task` | string | What you want to know or watch, 1 to 2,000 characters; used by `/solve`, `/plan`, and `/observe` |
| `mode` | string | Optional retrieval mode of `/solve` and `/plan`: `flash`, `focus`, `dive`, or `monitor`. To watch a page repeatedly, use `/observe` instead |
| `inputs` | object | Optional browser actions or graph filters; see [reference/solve.md](reference/solve.md) |
| `max_chars` | integer | Optional size limit of the response for `/solve`, `/execute`, and `/extract`, from 1,200 to 40,000 |
| `webhook_url` | string | Optional address for change alerts; only `/observe` reads it |
| `idempotency_key` | string | Optional key to safely retry a request; see [idempotency.md](idempotency.md) |

Unknown top-level fields are ignored without an error, so check the spelling of optional fields.

## Example

```json
{
  "task": "What changed in the latest stable Python release?",
  "mode": "dive"
}
```

See individual endpoint pages under [reference/](reference/search.md) for endpoint-specific fields.
