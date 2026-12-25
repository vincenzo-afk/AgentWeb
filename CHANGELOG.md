# Changelog

All notable changes to AgentWeb are documented here. This project follows [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Changed
- Web search uses official APIs (Tavily, Brave, Exa, SearXNG, or a JSON endpoint) and no longer scrapes DuckDuckGo, Brave, or Bing result pages, which returned CAPTCHAs, HTTP 429, or unrelated results. Set one search key for dependable results.
- One research wave sends far fewer requests: specialised sources are asked once instead of once per query variant, identical questions are answered from memory, and a provider that refuses is left alone for the time it asks for.
- `flash`, `focus`, `dive`, and `monitor` use 1, 2, 4, and 2 query variants.
- `pypdf` is a new dependency.
- Sources are ranked by the words that set the question apart, sources far less relevant than the best one are left out, and one community site supplies at most two of the quoted sources.
- Quoted passages prefer statements over menus and reference lists, look for dates and numbers when the question asks for one, and include the matching row of a fact table.
- `focus` research quotes the best-voted Stack Overflow answers.
- Page text is the main content, one line per block and with code formatting kept. Menus, footers, and citation lists are left out. Existing monitors may report one change after the upgrade because of this.
- Pages are requested compressed, and up to 4 MB of HTML is read instead of 2 MB.
- A slow source no longer delays research once other sources have returned enough.
- Neighbouring citations of the same source are joined, and sources below the third are quoted briefly.
- A server that asks for a wait of more than five seconds is reported at once instead of delaying the whole answer.
- MCP tools return compact JSON within a character budget (`max_chars`). Research defaults to 8,000 characters, parallel research to 16,000 in total, and pages to 6,000. Full page text, link lists, and tables are no longer returned by default.
- `agentweb_extract_page`, `agentweb_crawl`, and `agentweb_browser_open` accept `query` and return only matching passages; long pages continue with `offset`/`next_offset`.
- `agentweb_list_monitors` is paginated and returns an object (`monitors`, `total`, `next_offset`) instead of a list.
- Research quotes the passage that matches the task instead of the first 240 characters of the page.
- `POST /solve`, `/execute`, and `/extract` accept an optional `max_chars`; responses without it are unchanged in shape.

### Security
- Revoking the last API key no longer opens the HTTP API (except `/admin/*`, which always needs a key) to everyone. Set `AGENTWEB_API_KEY` to get back in when all stored keys are revoked.
- The server refuses to start when `AGENTWEB_API_KEYS` is malformed. It used to ignore the setting and accept every request.
- Webhooks refuse private addresses when they connect, also behind public names and redirects.
- A new API key is no longer kept in readable form with its idempotency record. Repeating the request returns the key's details without the secret.
- `AGENTWEB_BLOCKED_DOMAINS` accepts spaces after commas. Domains after a space were not blocked before.
- Audit records and rate limits identify environment keys by a hash instead of their first eight characters.
- Public names that resolve to a private address are refused by the fetcher, the robots.txt reader, and both browsers. Only literal addresses were checked before.

### Fixed
- Every monitor compares a page with the version it saw last. Before, a second monitor, a crawl, or research on the same page could hide a change, and a page that returned to earlier text was reported as changed on every check.
- Monitor checks, webhooks, and workflow runs that wait for a rate limit no longer count as failed attempts. Five in a row used to stop a monitor for good.
- Workflow runs reach the shared PostgreSQL queue, and `migrate-import` accepts usage records.
- An idempotency key used again for another route or resource returns `409` instead of the earlier answer.
- A research run that fails leaves a trace, and the error names its `execution_id`.
- Prices are read correctly from text with several numbers. Text with different prices is returned as it is instead of as one wrong number.
- Only other sites count as corroboration when sources are ranked.
- Plain `POST /search` refuses empty queries and unknown `freshness` values.
- `register_skill` and `register_plugin` take effect in engines created afterwards.
- One version number, 0.13.0, is used everywhere.
- Text of rendered pages was cut to 2,000 characters, and a malformed URL in a page failed with a recursion error.
- Boiling-point questions were refused for every substance except water, and capital or population questions depended on word order.
- `flash` and `focus` research stops once three independent sites cover the question instead of searching again for a Wikipedia or GitHub page.
- Without a working search engine, research stops after two rounds and reports insufficient evidence when its sources do not cover the question.
- A malformed link no longer ends a crawl, a crawl continues when the start page redirects to another host name such as `www.`, and redirected pages are listed once.
- Text hidden by inline styles or the `hidden` attribute, and invisible characters, are not passed on. Pages use them to address AI agents.
- Pages that arrive slowly are cut off after 15 seconds, host names that do not exist are not retried, and unknown browser actions are refused before a browser starts.
- RSS and Atom feeds are read entry by entry, `<meta>` redirects of empty pages are followed, and byte order marks and stray zero bytes are handled.
- Mistyped questions keep the results that search engines find for the corrected spelling, and `C++`, `C#`, and `F#` count as words.
- Browser actions without a required selector are refused before a browser starts, and answers no longer repeat a long task in full.
- `agentweb_capabilities` says that web search is limited when no key is set, before the first search is refused.
- Files on GitHub are read without the menus around them, and URLs may omit `https://`.
- On Windows and macOS, the system checks certificates, so valid sites are no longer refused for a root certificate that Python does not know.
- A crawl says when `robots.txt` could not be read instead of calling the site blocked.
- `site:` also works in groups and for news and discussions, and `filetype:pdf` searches documents.
- Search understands `site:` in a query, DOIs, and arXiv numbers, accepts `*.example.com` and international domains as sites, and shortens long pasted error logs to the line that names the error.
- Without a web search engine, error messages are looked up on Stack Overflow, questions in other scripts on that language's Wikipedia (also German, French, Spanish, Portuguese, and Italian), and searches limited to Wikipedia, Stack Overflow, GitHub, or arXiv through those sites' own APIs.
- Cached results of a search limited to one site can no longer be returned for another site.
- On Render, or with `AGENTWEB_OBSCURA_AUTOINSTALL=1`, the MCP server installs a missing Obscura when it starts. `agentweb_capabilities` reports whether JavaScript pages and general web search work.
- The reason why page text is missing stays visible with a small `max_chars`, and research with a direct answer no longer searches on after nine seconds.
- Research waits for most of the pages it opens instead of for the slowest one.
- Reading a page without a description could take several seconds and block other requests.
- Population and currency questions use Wikidata's current value; numeric values were ignored before.
- Closing the HTTP server waits for running requests instead of abandoning them during a database write.
- Plain text and JSON no longer get a low confidence for lacking HTML fields.
- `agentweb_extract_page` with a small `max_chars` returns text instead of an error.
- Search queries no longer contain filler words ("key facts", "research", "round 2") that returned pages about the filler, and sources that do not match the task are dropped before ranking. Task words that no selected source mentions are listed in `evidence_gaps`.
- SQLite connections are closed after use; they leaked handles and locked database files on Windows.
- Each numbered claim cites its own source instead of every source.
- PDF, image, and other binary responses no longer return undecodable text.
- Compressed responses, unknown or `<meta>`-declared charsets, non-ASCII URLs, and interrupted transfers are handled by the fetcher.
- Sentence punctuation is no longer included in URLs found in a task.
- Media metadata and evidence segments are kept for pages without tables or entities.
- Results of browser `extract` actions are returned by the MCP tool, and Playwright's own Chromium is detected.
- `localhost` names are blocked like loopback addresses; a temporary robots.txt failure no longer blocks an origin until restart.
- Page graph ingestion uses one transaction instead of about 200.

### Added
- Obscura, a small headless browser, reads pages that need JavaScript: `python -m agentweb.obscura install`. Chromium is only needed for interactive sessions.
- `TINYFISH_API_KEY` adds TinyFish as a web search provider.
- Stack Overflow and Stack Exchange questions are read through their official API; `STACKEXCHANGE_API_KEY` raises its daily limit.
- `agentweb_search`, and `source`/`sites` on `POST /search`: web, video, news, papers, code, discussion, documents, books, or archive.
- PDF, Word, PowerPoint, Excel, OpenDocument, EPUB, and RTF reading, with page, slide, and sheet markers.
- YouTube search and readable video descriptions; Hacker News, PeerTube, GDELT, Crossref, Europe PMC, Internet Archive, and npm sources.
- Internet Archive copies of missing pages, browser rendering of pages that need JavaScript, and sitemap/`llms.txt` discovery when crawling with a `query`.
- Initial documentation suite covering vision, architecture, API reference, core systems, guides, research, operations, and security.
- MVP scope defined: single grounded-research endpoint (`/solve`), monitor mode for page/price changes, basic trust scoring, citation-backed output, lightweight memory reuse.

### Documentation
- All documentation was compared with the code and corrected. It no longer describes a hosted API, packaged clients, or billing, which do not exist.

## [0.0.1] - Initial concept
- Product vision and architecture drafted.
- Documentation structure established.
