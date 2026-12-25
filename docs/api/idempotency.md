# Idempotency

An idempotency key lets you retry a request without doing the work twice. Send it in the `Idempotency-Key` header, or as `idempotency_key` in the JSON body. If both are present, the body field is used. A key has 1 to 128 characters and belongs to your organization.

These routes accept a key:

- `POST` on `/solve`, `/execute`, `/observe`, `/crawl`, `/graph/entities`, `/graph/relations`, `/workflows`, `/workflows/pause`, `/workflows/resume`, `/learning/outcomes`, `/admin/keys`, `/admin/browser-credentials`, and `/admin/browser-session-states`
- every `DELETE` route; only `DELETE /admin/data` reads a body, so use the header for the others

`/plan`, `/search`, `/extract`, and `/browser/sessions` ignore it.

```http
Idempotency-Key: client-generated-uuid
```

```json
{
  "task": "...",
  "idempotency_key": "client-generated-uuid"
}
```

Reusing the key with the same payload returns the original status and body, with a new `request_id`. The key field itself is not part of the comparison. Reusing the key with a different payload returns `409 conflict`, and so does a retry while the first request is still running. A request that fails releases its key, so you can retry it.

The method and path are part of the comparison: using a key again for another route or resource returns `409 conflict`. Use a new key for each operation.

Keys are kept for 24 hours (see [operations/data-retention.md](../operations/data-retention.md)). The secret of a new API key is not stored, so repeating `POST /admin/keys` with the same key returns the key's details without `secret`. If you missed the first response, revoke that key and create another.
