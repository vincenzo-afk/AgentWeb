# Security

- [Threat Model](threat-model.md) — risks, protections, and what is not covered
- [Secrets Management](secrets-management.md) — API keys and other secrets
- [Data Privacy](data-privacy.md) — what is stored and what is sent to others
- [Sandboxing](sandboxing.md) — how browsers are isolated
- [Compliance Notes](compliance-notes.md)

The most important points before you make an installation reachable for others:

- **The MCP server over `streamable-http` has no authentication.** Anyone who can reach `/mcp` can use every tool. Keep it on `127.0.0.1`, or put a proxy with a login in front of it.
- **The HTTP API is open until a key exists.** Without a key every route except `/admin` works without a login. Set `AGENTWEB_API_KEY` first.
- Neither server offers HTTPS. Use a proxy that does.

See also [Trust and Safety](../core/trust-and-safety.md). To report a vulnerability, see [SECURITY.md](../../SECURITY.md).
