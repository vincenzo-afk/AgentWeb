# Errors

Errors follow a consistent JSON shape with a standard HTTP status code:

```json
{
  "error": {
    "type": "invalid_request",
    "message": "task must contain between 1 and 2000 characters",
    "request_id": "req_4f1c2a9be07d4e35"
  }
}
```

## Error types

| HTTP status | `type` | Meaning |
|---|---|---|
| 400 | `invalid_request` | A field is missing or malformed, or a plan, workflow, credential, or session state named in the body does not exist |
| 401 | `authentication_error` | Missing or invalid API key |
| 403 | `permission_error` | The key lacks the scope for this operation |
| 404 | `not_found` | The route, or the resource named in the path, doesn't exist |
| 409 | `conflict` | Idempotency key reused with a different payload, or its first request is still running |
| 429 | `rate_limit_error` | Too many requests; see [rate-limits.md](rate-limits.md) |
| 500 | `internal_error` | Unexpected server-side failure |
| 502 | `upstream_error` | A page could not be fetched, or its address is not allowed |
| 502 | `browser_action_error` | The browser failed, or its address is not allowed |
| 502 | `timeout_error` | A browser session took too long |
| 503 | `browser_unavailable` | No browser is installed, all are busy, or the key that encrypts browser credentials is missing |

`429`, `502`, and `503` can succeed later, but not when the message says that an address or a site refuses the request. A failed request does not use up its idempotency key.

Methods other than `GET`, `POST`, `DELETE`, and `OPTIONS` return `501` with an HTML body.

`request_id` also appears in the `X-Request-ID` header and in the server log. Include it when you report a problem.

If a research run fails after it started, the error also has an `execution_id`. `GET /v1/report/{execution_id}` then shows how far the run came.
