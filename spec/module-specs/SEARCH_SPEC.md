# Search Spec

## Purpose
Fast retrieval of links/snippets/candidate sources. See [docs/api/reference/search.md](../../docs/api/reference/search.md) for the public API contract.

## Interface
```
search(query: string, limit: int = 10, freshness?: string, provider?, *, mode = "focus", query_count?) -> SearchResult[]
```

## Web search providers

`src/agentweb/web_search.py` asks these in order and uses the first that answers. Each needs its own setting ([../config/ENVIRONMENT_VARIABLES.md](../config/ENVIRONMENT_VARIABLES.md)), except the last:

1. Your JSON endpoint (`AGENTWEB_SEARCH_PROVIDER=json`)
2. SearXNG
3. Brave Search API
4. Tavily
5. Exa
6. TinyFish
7. Tavily without a key, a shared service with a small quota (`AGENTWEB_KEYLESS_SEARCH=0` turns it off)

A provider that refuses is left out for 30 seconds to 1 hour. Answers are cached for 10 minutes. AgentWeb does not scrape the result pages of search engines.

## Specialist sources

`src/agentweb/mode_connectors.py` asks free public interfaces at the same time as the web search:

| Mode | Sources |
|---|---|
| all | official documentation, GitHub, DuckDuckGo Instant Answer, Wikidata, quick-fact services, YouTube |
| `flash` | plus Reddit |
| `focus` | plus Wikipedia, Reddit, Stack Exchange |
| `dive` | as `focus`, plus Hacker News, OpenAlex and other academic interfaces, arXiv, PubMed, Crossref, Europe PMC, OpenReview, DBpedia, Project Gutenberg |
| `monitor` | as `focus`, plus the Internet Archive index |

A source has 8 seconds; slow ones are left out once others have answered. A failure of one source never fails the search.

## Adaptive research

`solve` repeats the search with new queries while the evidence is not sufficient, within the budget of the mode (`src/agentweb/adaptive.py`, `src/agentweb/quality.py`; numbers in [../config/DEFAULTS.md](../config/DEFAULTS.md)). `flash` uses snippets only; the other modes also read the best pages. If a reasoning model is configured, it may suggest further queries (`src/agentweb/model_router.py`); it never writes answers.

## Behavior
- Returns URL, title, snippet, and published date where available.
- Does not render pages — see [BROWSER_SPEC.md](BROWSER_SPEC.md) for that.
- When no web provider is available, the specialist sources still answer, and the response says that web search was limited.

## Performance target
p95 latency target: see [../testing/PERFORMANCE_TARGETS.md](../testing/PERFORMANCE_TARGETS.md) (`flash` mode budget). Not measured in CI.
