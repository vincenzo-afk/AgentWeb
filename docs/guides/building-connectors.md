# Building Connectors

A connector adds knowledge of one site or page family to AgentWeb's [Router](../core/router.md). It can name fields to report, supply browser actions, and adjust the ranking of pages from that site.

## Register a connector

```python
from agentweb import AgentWebEngine, Connector

engine = AgentWebEngine()
engine.connectors.register(
    Connector(
        name="python-downloads",
        pattern="https://www.python.org/downloads",
        extraction_hints={"title": "string"},
        interaction_script=[{"type": "wait_for", "selector": "h1"}],
        ranking_bias={"boost": ["release"], "penalize": ["sponsored"]},
    )
)

result = engine.solve("Summarize https://www.python.org/downloads/", mode="flash")
print(result.sources[0].structured_data["connector_fields"])
```

The pattern is a complete URL prefix or a hostname. A hostname also matches its subdomains. When several connectors match, the longest pattern wins; ties are resolved by name. Duplicate names are rejected.

| Field | Effect |
|---|---|
| `extraction_hints` | Maps field names to a type such as `string`, `price`, or `date`. The result appears in `structured_data.connector_fields` of the source. `title` holds the page title; every other field is read from the first 200 characters of the page text. It does not locate fields elsewhere on the page. |
| `interaction_script` | Up to 20 browser actions, used only when the page is opened in the browser and the caller supplied no actions. |
| `ranking_bias` | Each `boost` or `penalize` term found in the title, snippet, or URL changes the score by 0.05, by at most 0.15 in each direction. |

## When a connector applies

Connectors apply to page addresses written in the task of a `solve` or plan, up to five per step. They do not apply to pages found by search, or to `/extract`, `/crawl`, `/browser/sessions`, and monitors. A page reused from a recent snapshot has no `connector_fields`; set `AGENTWEB_MEMORY_REUSE_ENABLED=0` to always read it again.

Without a matching connector, routing works as usual.

## Use it with the HTTP server

Connectors live in the memory of one process. The `agentweb` command cannot load them, so start the server from your own Python file and register them first:

```python
from agentweb import Connector, create_server

server = create_server(port=8000)
server.engine.connectors.register(Connector(name="python-docs", pattern="docs.python.org", ranking_bias={"boost": ["reference"]}))
server.serve_forever()
```

Keep patterns narrow. Never put credentials in actions; use a [stored session state](using-browser-workflows.md#reusing-authorized-authentication-state) instead. The browser isolation and trust policy still apply.
