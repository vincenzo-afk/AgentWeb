# Frequently Asked Questions

**What is AgentWeb?**
An Internet Intelligence Platform that turns a described goal (an "intent") into a grounded, cited outcome, by automatically choosing and orchestrating search, browsing, extraction, memory reuse, and monitoring behind one API.

**How is this different from a search API?**
Search APIs return links or snippets. AgentWeb decides *how* to satisfy a task — which may involve searching, browsing dynamic pages, extracting structured data, comparing multiple sources, and/or setting up ongoing monitoring — and returns a synthesized, cited result along with the evidence path.

**How is this different from a browser automation tool?**
Browser automation is one layer inside AgentWeb (see [Browser](docs/core/browser-engine.md)), not the whole product. AgentWeb combines it with search, memory, extraction, ranking, and synthesis so you don't have to hand-write orchestration logic.

**Do I have to choose search vs. crawl vs. browser myself?**
No — that's the point. You describe the task to `agentweb_research` (MCP) or `POST /v1/solve` (HTTP), and AgentWeb chooses the strategy. Advanced users can use lower-level primitives directly when they need explicit control.

**What are retrieval modes?**
Flash, Focus, Dive, and Monitor represent increasing depth (and cost) of retrieval. See [retrieval-modes.md](docs/concepts/retrieval-modes.md).

**How does monitoring work?**
Each check fetches the page and compares it with the stored snapshot. Scheduled checks need the worker (`agentweb --worker`) to be running. A detected change can trigger a signed webhook or a workflow. See [Monitor API](docs/api/reference/monitor.md).

**How do citations work?**
Every synthesized answer includes source attribution, and the platform can expose the execution path (which sources were selected and why) for inspection. See [citations.md](docs/api/citations.md) and [explainability.md](docs/concepts/explainability.md).

**Is there a knowledge graph?**
Yes, a first version. Pages and the names they mention are linked in a local graph that you can query and extend; see [graph.md](docs/api/reference/graph.md).

**Can AI agents use AgentWeb directly?**
Yes, through the MCP server, which offers 12 tools with size-limited answers. See the [MCP guide](docs/guides/mcp.md). The same functions are available over HTTP; see [agents.md](docs/concepts/agents.md).

**Do I need an API key?**
No key is needed to start. General web search is limited without one, so add one key (Tavily, Brave, Exa, or TinyFish) or your own SearXNG server for dependable results.

**Is there a hosted version, or a package on PyPI or npm?**
No. Install AgentWeb from this repository. The `agentweb` package on PyPI is an unrelated project.

**Why was a page not read?**
It may need a login, block programs, or need JavaScript while no browser is installed. AgentWeb does not bypass CAPTCHAs or bot protection. The response says what went wrong.

**What works today, and what is planned?**
See the [implementation status](spec/build-plan/IMPLEMENTATION_STATUS.md) and the [roadmap](docs/roadmap.md).
