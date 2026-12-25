# Changelog

All notable changes to AgentWeb are documented here. This project follows [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Changed
- MCP tools return compact JSON within a character budget (`max_chars`). Research defaults to 8,000 characters, parallel research to 16,000 in total, and pages to 6,000. Full page text, link lists, and tables are no longer returned by default.
- `agentweb_extract_page`, `agentweb_crawl`, and `agentweb_browser_open` accept `query` and return only matching passages; long pages continue with `offset`/`next_offset`.
- `agentweb_list_monitors` is paginated and returns an object (`monitors`, `total`, `next_offset`) instead of a list.
- Research quotes the passage that matches the task instead of the first 240 characters of the page.
- `POST /solve`, `/execute`, and `/extract` accept an optional `max_chars`; responses without it are unchanged in shape.

### Fixed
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
- Initial documentation suite covering vision, architecture, API reference, core systems, guides, research, operations, and security.
- MVP scope defined: single grounded-research endpoint (`internet.solve`), monitor mode for page/price changes, basic trust scoring, citation-backed output, lightweight memory reuse.

### Planned
- Knowledge graph layer (entity linking across sources)
- Agent-native APIs (`plan`, `execute`, `observe`, `diff`, `report`)
- Internet Skills library (reusable task templates)
- Execution graph inspector for debugging and audit

## [0.0.1] - Initial concept
- Product vision and architecture drafted.
- Documentation structure established.
