# Versioning

The API is versioned via the URL path:

```
http://127.0.0.1:8000/v1/...
```

The runtime accepts the documented `/v1/...` path prefix for every public API route. Bare paths such as `/solve` and `/observe` remain available as a local-compatibility bridge, but their responses include `Deprecation: true`; new clients should use `/v1`. Unsupported future major prefixes such as `/v2/...` are not routed to v1 handlers.

## Policy

AgentWeb is alpha software. The policy below is the intention for `v1`, not a guarantee.

- Breaking changes are only introduced in a new major version (`v2`, etc.).
- Additive changes (new optional fields, new endpoints) may appear within `v1` without a version bump. Successful JSON responses include a `_meta` object and `X-AgentWeb-API-Version: v1`.
- Deprecated routes carry a `Deprecation` response header before removal. The current bare-path compatibility bridge is marked with `Deprecation: true` and is not the canonical public form.

## Client packages

There is no published client package with its own version. See [sdk/index.md](../sdk/index.md) for the ways to call AgentWeb.

See [CHANGELOG.md](../../CHANGELOG.md) for release history.
