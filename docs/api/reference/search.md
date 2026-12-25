# `POST /search`

Searches and returns links with titles and snippets, without an answer. Most applications should prefer [`/solve`](solve.md).

## Request

```json
{
  "query": "vector database benchmarks",
  "source": "papers",
  "limit": 10,
  "freshness": "year"
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `query` | string | yes | Search query, up to 500 characters |
| `limit` | integer | no | Maximum number of results, default 10. At most 20 with `source` or `sites`, otherwise 100; larger values are lowered |
| `freshness` | string | no | `day`, `week`, `month`, `year`, or `any`; used by the sources that support it |
| `source` | string | no | `web`, `video`, `news`, `papers`, `code`, `discussion`, `documents`, `books`, or `archive` |
| `sites` | string[] | no | Up to 5 domains; works with `source` `web` (the default), `documents`, `news`, and `discussion` |

Without `source` and `sites`, the query goes to web search and several specialist sources at once, and the results are merged. Single web search providers return at most 20 results each, so you often get fewer than a large `limit`.

With `source` or `sites`, only that kind of source is searched, and the query may contain `site:example.com`, `(site:a.com OR site:b.com)`, and `filetype:pdf`. `web` and `papers` also find a paper by its DOI or arXiv ID.

## Response

```json
{
  "query": "vector database benchmarks",
  "results": [
    { "url": "https://...", "title": "...", "snippet": "...", "published_at": "2026-07-20" }
  ],
  "failures": { "arxiv": "TimeoutError" }
}
```

`published_at` is present only when the source gives a date, in the form the source uses. `failures` is present only with `source` or `sites`. It names each source that did not answer and why; `web` explains that general web search is limited. An empty `results` list with an entry in `failures` does not mean that nothing exists.

## Providers

Web search asks providers in this order and uses the first that answers: your JSON endpoint, SearXNG (`AGENTWEB_SEARXNG_URL`), Brave (`BRAVE_SEARCH_API_KEY`), Tavily (`TAVILY_API_KEY`), Exa (`EXA_API_KEY`), TinyFish (`TINYFISH_API_KEY`), then Tavily without a key. The last one has a small shared quota and often refuses; `AGENTWEB_KEYLESS_SEARCH=0` turns it off. When web search gives nothing, `source: "web"` falls back to Wikipedia and Hacker News, and to Stack Overflow for technical questions.

Identical questions are answered from memory for ten minutes, and a provider that refuses a request is not asked again until the time it gives has passed.

To use your own JSON endpoint, set `AGENTWEB_SEARCH_PROVIDER=json` and `AGENTWEB_SEARCH_ENDPOINT`. It receives `q`, `limit`, and optionally `freshness` as query parameters and returns either a result array or `{ "results": [...] }`; `AGENTWEB_SEARCH_API_KEY` is sent as a bearer token when present. Result dates are accepted from `published_at`, `published_date`, or `date`. Provider credentials and response bodies are never written to traces.
