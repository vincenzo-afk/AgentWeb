# Installation

You run AgentWeb yourself. There is no hosted API and no client package for npm or PyPI. Do not run `pip install agentweb`: that name on PyPI belongs to an unrelated project.

You need Python 3.11 or newer and Git.

```bash
git clone https://github.com/vincenzo-afk/AgentWeb
cd AgentWeb
python -m pip install .
```

To install without keeping a checkout:

```bash
python -m pip install "git+https://github.com/vincenzo-afk/AgentWeb"
```

This installs two commands and the `agentweb` Python module:

| Command | Purpose |
|---|---|
| `agentweb` | HTTP API server, monitor worker, and maintenance commands. |
| `agentweb-mcp` | MCP server for Claude and other MCP hosts. See the [MCP guide](../guides/mcp.md). |

## Check the installation

Start the server. It listens on `http://127.0.0.1:8000` and keeps its data in `agentweb.sqlite3` in the current directory:

```bash
agentweb
```

In a second terminal:

```bash
curl http://127.0.0.1:8000/v1/health
```

The response contains `"status": "ok"`.

The `curl` samples in these pages use Bash quoting. On Windows, run them in Git Bash.

## Optional parts

- **Dependable web search.** Set `TAVILY_API_KEY`, `BRAVE_SEARCH_API_KEY`, `EXA_API_KEY`, `TINYFISH_API_KEY`, or `AGENTWEB_SEARXNG_URL` before starting the server. Without one, general web search uses a keyless service with a small quota.
- **Pages that need JavaScript.** Run `python -m agentweb.obscura install`.
- **Clicking and typing in pages.** From the checkout, run `python -m pip install ".[browser]"` and then `python -m playwright install chromium`.

To change the code or run the tests, see [Local Development](local-development.md). To call the API from your own language, see [Calling the API](../sdk/index.md).

Next: [Auth Setup](auth-setup.md).
