# Security Policy

## Reporting a vulnerability

Please do not open a public issue for a security vulnerability. Use GitHub's private vulnerability-reporting workflow from the repository **Security** tab when it is available. If that workflow is unavailable, contact the repository owner through [vincenzo-afk's GitHub profile](https://github.com/vincenzo-afk) and request a private reporting channel.

Include a concise description, impact, reproduction steps, affected commit or file, and any safe proof of concept. Remove API keys, cookies, access tokens, private URLs, and private page contents from the report.

## Supported versions

The current `main` branch and the latest tagged release, when one exists, are the supported targets for security fixes. Older revisions may require an upgrade before a fix can be applied.

## Security-sensitive areas

AgentWeb fetches URLs given by its callers, so these areas matter most:

- **Private networks:** private and local addresses are refused by default, also when a public name resolves to one. `AGENTWEB_ALLOW_PRIVATE_TARGETS` turns this off and is meant only for tests.
- **Untrusted content:** pages, documents, and browser output come from strangers and may contain instructions aimed at AI agents. Hidden text is removed, but treat every result as data.
- **Access:** the HTTP API accepts every request except `/admin/*` until the first key is created or set. After that it stays closed, even when every stored key is revoked; set `AGENTWEB_API_KEY` to get back in. The MCP server has no access control of its own, so keep it on localhost or behind a proxy that checks access.
- **Browser sessions:** stored credentials and session states are encrypted with `AGENTWEB_BROWSER_CREDENTIAL_KEY` and bound to one organization; session states are also bound to one origin.
- **Webhooks:** change alerts are signed with HMAC-SHA256. Receivers should check the signature and timestamp.
- **Local files:** the SQLite database holds page snapshots, traces, and hashed keys. Restrict who can read it.

See the [security documentation](docs/security/index.md) for details.

## Disclosure

Please allow maintainers reasonable time to investigate and address a report before public disclosure. Do not test against systems or data that you do not own or have permission to access.
