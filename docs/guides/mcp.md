# AgentWeb MCP Server

`agentweb-mcp` offers AgentWeb's research tools to Claude and other MCP hosts. The host supplies the language model; AgentWeb supplies the evidence. No model-provider key is needed.

## Tools

| Tool | Purpose | Main arguments and limits |
|---|---|---|
| `agentweb_capabilities` | Lists modes, sources, and response sizes. `status` tells whether JavaScript pages and general web search work. | None. |
| `agentweb_research` | Searches, reads, and cites sources for one question. | `task` up to 2,000 characters; `mode`; `max_rounds` (up to 6); `max_concurrency` (up to 8); `evidence_target`; `include_all_evidence`; `max_chars` (default 8,000). |
| `agentweb_parallel_research` | Researches separate questions at once. | `tasks`, up to 12; otherwise as above. `max_chars` covers all answers together (default 16,000). |
| `agentweb_search` | Lists links without reading the pages. | `source`: `web`, `video`, `news`, `papers`, `code`, `discussion`, `documents`, `books`, or `archive`. `limit` 1–20 (default 8); `freshness`: `day`, `week`, `month`, or `year`; `sites`. |
| `agentweb_extract_page` | Reads one public page, YouTube video, or document (PDF, Office, OpenDocument, EPUB, RTF). | `query` returns only matching passages; `offset` continues a long text; `include_links`; `requested_schema`; `max_chars` (default 6,000, or 3,000 with `query`). |
| `agentweb_crawl` | Lists pages of one site, with titles. | `max_pages` (default 10, at most 50); `depth` (default 1); `url_pattern`; `query` adds matching excerpts. |
| `agentweb_browser_open` | Renders a page in a browser and can interact with it. | Up to 20 `actions`; `query`, `max_chars`, and `offset` as for `agentweb_extract_page`. |
| `agentweb_create_monitor` | Creates a recurring check of the page named in `task`. | `frequency`: `minutely`, `hourly`, or `daily` (default); optional `webhook_url` and `change_policy`. |
| `agentweb_check_monitor` | Checks one monitor now. | `monitor_id`. |
| `agentweb_list_monitors` | Lists monitors. | `limit` (default 20, at most 50); `offset`. |
| `agentweb_create_plan` | Prepares a research plan to run later. | `task`; `mode`; `skill`; `inputs`. The plan expires after 15 minutes. |
| `agentweb_execute_plan` | Runs a prepared plan. | `plan_id`; `output_format`; `max_chars` (default 8,000). |

`max_chars` accepts at most 40,000 characters. `sites` takes up to five domains and works with the sources `web`, `documents`, `news`, and `discussion`. When a source did not answer, `agentweb_search` names it in `unavailable`.

Tools accept no API keys, passwords, or stored browser sessions. Addresses are checked by AgentWeb's trust policy, and private addresses are refused.

## Local use with Claude Desktop

Install AgentWeb as described in [Installation](../getting-started/installation.md), then add this entry to `claude_desktop_config.json` and restart Claude Desktop:

```json
{
  "mcpServers": {
    "agentweb": {
      "command": "agentweb-mcp",
      "args": ["--data", "/absolute/path/to/agentweb.sqlite3"]
    }
  }
}
```

If Claude Desktop does not find `agentweb-mcp`, use the absolute path of the command. To set a search key, add an `env` object next to `args`, for example `"env": {"TAVILY_API_KEY": "..."}`.

The server runs through `stdio`. It opens no port and needs no key, because Claude Desktop starts the process on the same machine.

## Remote endpoint over HTTP

```bash
agentweb-mcp --transport streamable-http --host 127.0.0.1 --port 8000 --data agentweb.sqlite3
```

The endpoint is `http://127.0.0.1:8000/mcp`.

> **The MCP server has no authentication.** It does not check `AGENTWEB_API_KEY` or any other key. Everyone who can reach the endpoint can use every tool, including creating monitors with webhooks. Keep it on `127.0.0.1`, or put it behind a reverse proxy that authenticates each request.

Claude custom connectors connect from Anthropic's cloud, so they cannot reach a `localhost` address. They need a public HTTPS address, which means a proxy that provides both HTTPS and authentication. For a first test, use the local configuration above.

The HTTP transport installs Obscura, the browser for JavaScript pages, in the background when `AGENTWEB_OBSCURA_AUTOINSTALL=1` is set, and by default on Render. Otherwise, run `python -m agentweb.obscura install` once.

## Monitors need the worker

`agentweb_create_monitor` stores the monitor, but the MCP server does not run scheduled checks. Run `agentweb --worker --data <the same file>` as a separate process, or call `agentweb_check_monitor`. Webhooks also need `WEBHOOK_SIGNING_KEY`; see [Building Monitors](building-monitors.md).

## Add skills, connectors, or plugins

Start the server from your own Python file to register extensions first:

```python
from agentweb import AgentWebEngine, Connector
from agentweb.mcp_server import create_mcp_server

engine = AgentWebEngine()
engine.connectors.register(Connector(name="python-docs", pattern="docs.python.org", ranking_bias={"boost": ["reference"]}))
create_mcp_server(engine).run()
```

See [Building Connectors](building-connectors.md), [Creating Skills](creating-skills.md), and [Building Plugins](plugins.md).

## Verification

From the checkout, run the MCP tests:

```bash
python -m unittest discover -s tests -p "test_mcp*.py"
```

The [MCP Python SDK documentation](https://py.sdk.modelcontextprotocol.io/run/) describes the transports.
