# AgentWeb Documentation

AgentWeb searches the web, reads pages, and returns answers with sources. You run it yourself, as an MCP server for AI agents, as an HTTP API, or as a Python library.

## Start here

- [Getting Started](getting-started/index.md): [Installation](getting-started/installation.md), [Quickstart](getting-started/quickstart.md), [First Query](getting-started/first-query.md), [First Monitor](getting-started/first-monitor.md)
- [Connect an AI agent (MCP)](guides/mcp.md)
- [Run your own server](../selfhosting.md)
- [FAQ](../FAQ.md) and [Glossary](../GLOSSARY.md)

## All sections

| Section | What you find |
|---|---|
| [Getting Started](getting-started/index.md) | Install, set a key, first query, first monitor, debugging |
| [Concepts](concepts/index.md) | The ideas: modes, trust, memory, graph, skills |
| [Guides](guides/index.md) | Step-by-step help for one task |
| [API Reference](api/index.md) | Every HTTP route, with requests, responses, and errors |
| [Client examples](sdk/index.md) | Calling AgentWeb from Python, JavaScript, or curl |
| [Core Systems](core/index.md) | How each part works inside |
| [Operations](operations/index.md) | Monitoring, backups, cleanup, runbooks |
| [Security](security/index.md) | Risks, secrets, privacy, browser isolation |
| [Research](research/index.md) | Strategy and background, not product description |

## Often needed

- [Retrieval modes and their limits](concepts/retrieval-modes.md)
- [What can be read: web pages, PDF, Office, YouTube, feeds](core/extraction.md)
- [Pages that need JavaScript](core/browser-engine.md)
- [Trust scores](concepts/trust-model.md) and [ranking](core/ranking.md)
- [`/solve`](api/reference/solve.md), [`/search`](api/reference/search.md), [`/extract`](api/reference/extract.md), [monitors](api/reference/monitor.md)
- [Authentication](api/authentication.md), [errors](api/errors.md), and [webhooks](api/webhooks.md)
- [Which addresses AgentWeb refuses](core/trust-and-safety.md)
- [What is stored and sent to others](security/data-privacy.md)
- [Background jobs and the worker](core/jobs.md)
- [Browser workflows](guides/using-browser-workflows.md), [plugins](guides/plugins.md), and [deployments](guides/deployments.md)

## About the project

- [Architecture](architecture.md) — how a request flows through the system
- [Roadmap](roadmap.md) — what is done and what is not
- [Product Requirements](product-requirements.md) and [Design Principles](design-principles.md)
- [Terminology](terminology.md) — words used in requests and responses
- [Vision](vision.md) — long-term goals
- [WebSocket streaming](architecture/websocket-streaming.md) — a design that is **not implemented**
- [Capabilities](Capabilities.md) — an old planning record, kept for history
