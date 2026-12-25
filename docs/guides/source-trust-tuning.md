# Source Trust Tuning

Ways to change which sources AgentWeb uses. See the [Trust Model](../concepts/trust-model.md) for the background.

`trust_score` itself is a fixed rule based on the address and title of a page; for example, `.gov` and `.edu` sites score higher. It is one part of the ranking and cannot be configured.

## Options

| Goal | How |
|---|---|
| Never read a site | Set `AGENTWEB_BLOCKED_DOMAINS=example.com,example.org` before starting. Subdomains are included. |
| Search only certain sites | Pass `sites` to [`/search`](../api/reference/search.md). |
| Prefer or avoid domains | Register a [custom ranker](custom-rankers.md). |
| Prefer recent sources | Use a ranker that reads `published_at`, pass `freshness` to `/search`, or set it in the search step of a [skill](creating-skills.md). |
| Adjust pages of one site by words | Register a [connector](building-connectors.md) with `ranking_bias`. |

There is no ranking option in a `/solve` request.

## Inspect the current behavior

```python
from agentweb import AgentWebEngine

engine = AgentWebEngine()
result = engine.solve("What is the current stable version of PostgreSQL?", mode="focus")
for source in result.sources:
    print(source.cited, source.trust_score, source.url)
```

Change one thing at a time, then run the same representative tasks again and compare which sources are cited.
