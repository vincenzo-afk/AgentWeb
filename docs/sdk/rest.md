# REST

Any language with an HTTP client can call AgentWeb. The base URL is the address of your own server, by default `http://127.0.0.1:8000/v1`.

```bash
curl http://127.0.0.1:8000/v1/solve \
  -H "Authorization: Bearer $AGENTWEB_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"task": "What changed in Python 3.13?", "max_chars": 8000}'
```

Without a configured key, the server ignores the `Authorization` header. The built-in server speaks plain HTTP; put an HTTPS reverse proxy in front of it before you use it across a network.

See [api/index.md](../api/index.md) for the endpoints, [api/authentication.md](../api/authentication.md) for keys and scopes, and [openapi/openapi.yaml](../../openapi/openapi.yaml) for an OpenAPI description that you can give to a code generator.
