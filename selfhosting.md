# AgentWeb self-hosting and credentialed integrations

This file lists the outside services you can connect to AgentWeb, and those that are deliberately left out.

## Supported

| Service | Setting |
|---|---|
| Your own SearXNG server | `AGENTWEB_SEARXNG_URL`; enable `json` in its `search.formats` |
| Your own JSON search endpoint | `AGENTWEB_SEARCH_PROVIDER=json`, `AGENTWEB_SEARCH_ENDPOINT`, and optionally `AGENTWEB_SEARCH_API_KEY` |
| Brave, Tavily, Exa, TinyFish | `BRAVE_SEARCH_API_KEY`, `TAVILY_API_KEY`, `EXA_API_KEY`, `TINYFISH_API_KEY`; one is enough |
| YouTube Data API | `YOUTUBE_API_KEY` |
| Stack Exchange, higher daily limit | `STACKEXCHANGE_API_KEY` |
| Obscura, for JavaScript pages | `python -m agentweb.obscura install` |
| PostgreSQL, for the shared job queue and migration | `DATABASE_URL` and the `postgres` extra |

## Self-hosted services intentionally left alone

| Capability | Why it is excluded from the default path | Expected integration point |
|---|---|---|
| Qdrant | Requires a separately hosted vector database and persistence policy. | Replace or augment the local `VectorStore`. |
| Trafilatura | Listed as an Oracle/self-hosted extraction dependency in the supplied map. | Add as a reader fallback behind the fetch/extraction interface. |
| Firecrawl | Self-hosted reader/crawl service. | Add as a bulk reader fallback for Dive. |
| Crawlee | Self-hosted crawl runtime. | Add beside the existing bounded crawler for JS-aware crawls. |
| changedetection.io | Requires a continuously running monitoring service. | Use as the primary scheduled diff engine for Monitor. |
| RSSHub | Requires a self-hosted feed adapter service. | Add as a feed discovery source for Monitor. |
| miniflux | Requires an operator-managed feed reader. | Add as a persistent feed source for Monitor. |
| Hookdeck | Self-hosted webhook relay. | Add as the relay alternative to the direct webhook sender. |

## Credentialed or restricted integrations intentionally left alone

| Capability | Credential or operational requirement |
|---|---|
| Authenticated GitHub API | AgentWeb uses the public GitHub API and reads no GitHub token. |
| PRAW | Requires a registered Reddit application. Reddit usually refuses anonymous access, so AgentWeb finds discussions through web search. |
| CORE API | Requires a CORE API key. The default academic path uses OpenAlex, Semantic Scholar, arXiv, and PubMed public endpoints. |
| Shodan | Requires an API key and should only be enabled for explicitly authorized infrastructure-intelligence workflows. |
| Diffbot NLP | Requires a Diffbot token and a paid/free-tier quota decision. |
| Optional model-assisted routing | Requires an operator-managed OpenAI-compatible `/chat/completions` endpoint and API key. Set `AGENTWEB_REASONING_ENDPOINT`, `AGENTWEB_REASONING_API_KEY`, `AGENTWEB_REASONING_MODEL`, and optionally `AGENTWEB_REASONING_TIMEOUT_SECONDS`; it is disabled when these are absent. |
| Parallel Search MCP | Requires a configured remote MCP connector or hosted endpoint. The default path does not invent credentials or a connector URL. |
| Binance WebSocket | Requires an external streaming connection and a deployment that can keep a worker alive. |
| CoinCap WebSocket | Requires a persistent streaming worker. |
| Hacker News Firebase realtime | Requires a persistent stream worker rather than a request-scoped call. |
| Stack Overflow realtime stream | Requires a persistent stream worker. |
| Mastodon public streaming | Requires an instance-specific persistent SSE connection. |
| OpenSky Network | Public polling is supported only as a deployment-specific worker because the unauthenticated quota is limited. |
| mitmproxy | Requires a separately operated interception process and explicit network-traffic policy. |
| Browser automation alternates | Puppeteer, Selenium, Browser-use, and Mechanize are not added as parallel runtime dependencies; the existing isolated browser adapter remains the default. |
| ScrapeGraphAI, Scrapling, MediaCrawler | These require additional runtimes, operational controls, or site-specific policies and are not default dependencies. |
| Apache Tika, Camelot, Apache Nutch, StormCrawler, Heritrix, Netpeak Spider | These are deployment-level document or archival crawl dependencies and remain operator choices. |

## Manual or local-only tools not wired into the request path

The following tools are intentionally documented rather than exposed as live MCP connectors because they are normally run by a human in a desktop or browser-extension context:

- Instant Data Scraper
- Web Scraper.io
- Xenu's Link Sleuth
- Quora Spaces access, which is opportunistic and terms-of-service fragile

## What works without any of these

The default MCP server exposes Flash, Focus, Dive, and Monitor behavior; semantic query fan-out; concurrent public-source branches; GitHub repository search; Reddit; keyless Tavily search; DuckDuckGo Instant Answers; Crossref; Europe PMC; GDELT; Hacker News search; PeerTube; Internet Archive; npm; YouTube video pages; Wikidata; Wikipedia; REST Countries; Open-Meteo; Hacker News top stories; Open Library; Stack Exchange; OpenAlex; Semantic Scholar; arXiv; PubMed; Project Gutenberg; bounded public-page extraction; same-origin crawling; browser escalation; planning; durable monitors; and monitor checks.

To add one of the excluded integrations, implement it behind the existing provider, reader, crawler, stream, or monitor interfaces and keep its credentials in deployment environment variables or an external secret manager. Do not place credentials in source code, MCP arguments, logs, traces, plans, or committed configuration.

The original planning inventory is kept in [`AgentWeb-mode-tool-map.md`](AgentWeb-mode-tool-map.md).
