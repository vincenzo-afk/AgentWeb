# Security Model

## Zones and isolation
AgentWeb is one Python program that both accepts requests and reads the internet. It does not separate network zones itself; the zones in [../architecture/NETWORK_ARCHITECTURE.md](../architecture/NETWORK_ARCHITECTURE.md) are a target for operators. The program refuses private and loopback addresses for pages ([../module-specs/TRUST_ENGINE_SPEC.md](../module-specs/TRUST_ENGINE_SPEC.md)). Restrict outgoing traffic in your network as well.

Both servers listen on `127.0.0.1` by default and speak plain HTTP. Put a proxy with TLS in front before you open them to others.

## AuthN/AuthZ
- **HTTP API:** bearer API keys with scope-based authorization, enforced before orchestration begins. While no key is configured, everyone who reaches the server has access, except to `/admin/*`. See [../api/AUTHENTICATION.md](../api/AUTHENTICATION.md) and [../api/AUTHORIZATION.md](../api/AUTHORIZATION.md).
- **MCP server:** no authentication, no scopes, and no request limit. Over `stdio` only the program that started it can use it. Over `streamable-http` anyone who reaches the port can use all tools, read the monitors and memory of the organization `development`, and make the server fetch pages. Bind it to loopback or put an authenticating proxy in front.

## Browser sandboxing
Fresh context per session, time limits, and same-origin requests in Chromium. Memory and CPU limits must come from the container or operating system. See [../../docs/security/sandboxing.md](../../docs/security/sandboxing.md) and [../module-specs/BROWSER_SPEC.md](../module-specs/BROWSER_SPEC.md).

## Data protection
Organizational isolation of snapshot/graph/trace data; there is no sharing between organizations. The database file is not encrypted, except for stored browser credentials and session states. See [PRIVACY_MODEL.md](PRIVACY_MODEL.md).

## Known gaps
- Plugins and connectors run in the server process without a sandbox. Register only code you have reviewed.
- Rate limits are kept per process.

## Full threat enumeration
See [../../docs/security/threat-model.md](../../docs/security/threat-model.md).
