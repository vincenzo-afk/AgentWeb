# Network Architecture

## What exists

- The HTTP API and the MCP server listen on `127.0.0.1:8000` by default and have no TLS. Use a reverse proxy with TLS for access from other machines. The MCP server also needs authentication there, because it has none ([../security/SECURITY_MODEL.md](../security/SECURITY_MODEL.md)).
- The same process reads the internet and sends webhooks. AgentWeb refuses private, loopback, and link-local addresses for both.
- Outgoing connections go to the pages of a task, the configured search providers, the specialist sources ([../module-specs/SEARCH_SPEC.md](../module-specs/SEARCH_SPEC.md)), the Internet Archive, an optional reasoning model, and webhook receivers.

## Target network zones, not implemented

- **Public ingress** — API tier only, TLS-terminated, authenticated.
- **Internal service mesh** — API tier, orchestration tier, and stores communicate over an internal network, not publicly reachable.
- **Egress zone (execution workers)** — Search/Crawl/Browser/Extract workers are the only components permitted outbound access to the open internet, since they're the components that must reach third-party sites. This isolates the blast radius of any compromise via a malicious page — see [../security/SECURITY_MODEL.md](../security/SECURITY_MODEL.md) and [../../docs/security/sandboxing.md](../../docs/security/sandboxing.md).
- **Webhook egress** — a separate, rate-limited egress path for delivering signed webhook payloads to customer endpoints ([../../docs/api/webhooks.md](../../docs/api/webhooks.md)).

In the target, no component outside the egress zone has direct outbound internet access; this constraint should be enforced at the network policy level, not just by convention.
