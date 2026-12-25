# Auth Setup

AgentWeb uses API keys that you create on your own server.

**Without any key, the server accepts every request.** This is local development mode. It suits a server on `127.0.0.1`. Configure a key before other machines can reach the server.

## 1. Set the first key

Choose a long random value and set it in the environment of the server:

```bash
export AGENTWEB_API_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
agentweb
```

This key has every scope. Its organization is `env`, unless you set `AGENTWEB_API_KEY_ORG`. Requests without a valid key now receive `401`.

The environment is accepted as a source of secrets only in development. With `AGENTWEB_ENV` set to `staging` or `production`, configure an external provider; see [security/secrets-management.md](../security/secrets-management.md).

## 2. Send the key

Pass it in the `Authorization: Bearer` header. Set the same `AGENTWEB_API_KEY` value in the terminal of the client:

```bash
curl http://127.0.0.1:8000/v1/observe \
  -H "Authorization: Bearer $AGENTWEB_API_KEY"
```

```python
import json
import os
from urllib.request import Request, urlopen

request = Request(
    "http://127.0.0.1:8000/v1/observe",
    headers={"Authorization": "Bearer " + os.environ["AGENTWEB_API_KEY"]},
)
with urlopen(request, timeout=30) as response:
    print(json.load(response)["monitors"])
```

## 3. Create a limited key for each client

Give each client only the scopes it needs:

```bash
curl http://127.0.0.1:8000/v1/admin/keys \
  -H "Authorization: Bearer $AGENTWEB_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"scopes": ["solve:execute", "search:read", "extract:read"]}'
```

The response contains the new key in `secret`; it starts with `sk-live-`. It is shown only once, because the server stores only a PBKDF2-derived hash. The key belongs to the organization of the key that created it.

Use `GET /v1/admin/keys` to list redacted keys, `DELETE /v1/admin/keys/{id}` to revoke one, and `GET /v1/admin/audit` to review key lifecycle events. After the first key was created, the server always requires one, even if you revoke them all. Setting `AGENTWEB_API_KEY` and restarting restores your access. All of these need a key with the `admin:*` scope. See [api/authentication.md](../api/authentication.md) for the scopes.

Next: [Quickstart](quickstart.md).
