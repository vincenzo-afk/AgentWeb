# Threat Model

| Risk | Protection | What remains |
|---|---|---|
| **Strangers use your server** | API keys with scopes for the HTTP API | The MCP server over `streamable-http` has **no authentication**, and the HTTP API is open until a key exists. Use a proxy with a login, or keep the servers on `127.0.0.1` |
| **Requests into your internal network** | Private addresses are refused, also when a public name or a redirect leads to them; checked at [connection time](../core/trust-and-safety.md) | Chromium looks up the name again itself. Block internal networks outside AgentWeb too |
| **Harmful pages and documents** | Time and size limits, separate browser processes; scripts run only in the browser | A browser has the rights of the AgentWeb user; see [Sandboxing](sandboxing.md) |
| **Instructions to AI agents on a page** | Hidden text and invisible characters are removed | Visible text stays. The calling agent must treat page text as data, not as orders |
| **False information** | Citations, trust scores, and evidence checks | Trust scores judge the address, not the truth; see [Trust Model](../concepts/trust-model.md) |
| **Leaked keys** | Keys stored as hashes, scopes, revocation, redacted logs | See [Secrets Management](secrets-management.md) |
| **Forged webhooks** | Signature with a time stamp | The receiver must check both; see [api/webhooks.md](../api/webhooks.md) |
| **Mixing data of organizations** | Every read, change, and job is limited to its organization | All data is in one file. Users of the MCP server share one organization |
| **Too many requests to other sites** | The crawler follows `robots.txt` and waits between requests; limits per task and page | Other requests are not limited per site |
| **Overload of your server** | 100 points per key, refilled at 100 per minute; request bodies up to 1 MB | The limit is per process and does not cover the MCP server |

## Plugins

Connectors, skills, and rankers in Python run with all rights of AgentWeb. Use only code that you have reviewed.

## Out of scope

AgentWeb does not check the security of the sites it reads, and it does not secure your server, proxy, or backups.
