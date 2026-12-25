# `POST /search`

Low-level primitive: fast retrieval of web results, links, summaries, and candidate sources. Use directly when you need raw search results without synthesis; most applications should prefer [`/solve`](solve.md).

## Request

```json
{
  "query": "cheapest RTX 6090 India",
  "limit": 10,
  "freshness": "month"
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `query` | string | yes | Search query |
| `limit` | integer | no | Max results (default 10, max 50) |
| `freshness` | string | no | `day`, `week`, `month`, `year`, `any`; forwarded to configured providers when supported |
| `source` | string | no | `web`, `video`, `news`, `papers`, `code`, `discussion`, `documents`, `books`, or `archive` |
| `sites` | string[] | no | Up to 5 domains; only with `source` `web` or `documents` |

With `source` or `sites`, `limit` is at most 20 and the response also has `failures`, an object that names each source that did not answer and why.

## Response

```json
{
  "results": [
    { "url": "https://...", "title": "...", "snippet": "...", "published_at": "2026-07-20T00:00:00Z" }
  ]
}
```

Web search asks providers in this order and uses the first that answers: the JSON endpoint, SearXNG (`AGENTWEB_SEARXNG_URL`), Brave (`BRAVE_SEARCH_API_KEY`), Tavily (`TAVILY_API_KEY`), Exa (`EXA_API_KEY`), TinyFish (`TINYFISH_API_KEY`), then Tavily without a key. Identical questions are answered from memory for ten minutes, and a provider that refuses a request is not asked again until the time it gives has passed.

To use your own JSON endpoint, set `AGENTWEB_SEARCH_PROVIDER=json` and `AGENTWEB_SEARCH_ENDPOINT`. It returns either a result array or `{ "results": [...] }`; `AGENTWEB_SEARCH_API_KEY` is resolved through the external secret boundary when present. Result dates are accepted from `published_at`, `published_date`, or `date`. Provider credentials and response bodies are never written to traces.
