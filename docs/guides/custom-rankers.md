# Custom Rankers

A custom ranker changes the order of sources for your domain, for example to prefer regulators over forums. It is a Python plugin of the type `ranker` that runs on top of the [built-in ranking](../core/ranking.md). There is no ranking option in an HTTP request.

## Example

```python
from urllib.parse import urlparse

from agentweb import AgentWebEngine, Plugin

PREFERRED = {"docs.python.org", "peps.python.org"}
AVOIDED = {"random-forum.example.com"}


def adjust(context):
    host = urlparse(context["source"].url).hostname
    score = context["base_score"]
    if host in PREFERRED:
        return score + 0.2
    if host in AVOIDED:
        return score - 0.2
    return score


engine = AgentWebEngine()
engine.plugins.register(
    Plugin(
        name="python-primary-sources",
        version="1.0.0",
        org_id="development",
        type="ranker",
        match=lambda context: "python" in context["task_context"].lower(),
        hooks={"score_override": adjust},
    )
)

result = engine.solve("How do Python type parameter defaults work?", mode="focus")
for source in result.sources:
    print(source.cited, source.trust_score, source.url)
```

`match` must return `True` for the ranker to run. The hook receives:

| Key | Content |
|---|---|
| `source` | The source, with attributes such as `url`, `title`, `snippet`, `trust_score`, and `published_at`. |
| `task_context` | The task text. |
| `base_score` | The score so far. |
| `org_id` | The organization of the request. |

Return the new score as a number. AgentWeb limits it to the range 0 to 1 and leaves out sources below 0.25. Raising the score does not bring in a source that is much less relevant to the task than the best one.

## Rules

- `org_id` must equal the organization of the request. It is `development` without API keys, and `env` for a key from `AGENTWEB_API_KEY` unless `AGENTWEB_API_KEY_ORG` says otherwise.
- `match` and the hook each have 100 milliseconds. After an error or a timeout, the previous score stays.
- When several rankers match, they run in order of their names, each on the score of the one before.
- To use a ranker with the HTTP server, start it with `create_server()` and register on `server.engine.plugins`; see [Building Plugins](plugins.md).

## See the effect

The order of the cited sources shows the result. In the HTTP response, `selected_source_ids` in the `rank_sources` entry of `actions` gives the selection in ranked order. `trust_score` does not change; it describes the source itself, not its rank.

See [Source Trust Tuning](source-trust-tuning.md) for simpler options.
