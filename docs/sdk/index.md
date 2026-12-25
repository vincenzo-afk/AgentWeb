# Calling AgentWeb from Your Code

There is no packaged SDK. AgentWeb has no npm package and no Python client class, and the `agentweb` project on PyPI is unrelated. You do not need one: the API takes and returns JSON over HTTP, so any HTTP client works.

- [JavaScript / TypeScript](javascript.md): `fetch`
- [Python](python.md): the standard library, or the engine itself without a server
- [REST](rest.md): `curl` and other languages
- [Types](types.md): request and response shapes

For an AI agent, the [MCP server](../guides/mcp.md) is usually the simpler choice.

The samples assume a local server started with `agentweb`; see [Installation](../getting-started/installation.md). [Versioning](../api/versioning.md) describes how the `/v1` API changes.
