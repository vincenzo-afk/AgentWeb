# `POST /crawl`

Reads the pages of one site by following its links, breadth first. The request returns when the crawl is finished. The run and its page metadata are stored for the organization, so you can look at them later.

## Request

```json
{
  "start_url": "https://docs.example.com",
  "max_pages": 50,
  "depth": 3,
  "url_pattern": "^https://docs\\.example\\.com/.*",
  "idempotency_key": "docs-crawl-2026-08-24"
}
```

Only `start_url` is required. `max_pages` defaults to 50 and is at most 50; `depth` defaults to 2 and is at most 10. Larger values are lowered. `url_pattern` is a regular expression that linked pages must match; the start page is always read.

The crawler stays on the host of the start page, or on the host it redirects to. It follows `robots.txt`; when that file cannot be read, the host is not crawled. Pages that were refused or failed are listed with `extracted: false` and an `error`. The crawler waits at least 0.1 seconds between requests to one host; `AGENTWEB_CRAWL_MIN_INTERVAL_SECONDS` changes this. When explicit PostgreSQL distributed coordination is enabled, each organization and target host also consumes a shared token-bucket bucket named `crawl:<host>` so concurrent workers do not bypass the crawl throttle.

## Response

```json
{
  "crawl_id": "crawl_797e74f667f04d32",
  "pages": [
    {
      "url": "https://docs.example.com/intro",
      "status": 200,
      "extracted": true,
      "depth": 0,
      "error": null,
      "content_hash": "…",
      "content_type": "text/html",
      "title": "Introduction",
      "parse_warnings": []
    }
  ],
  "pages_crawled": 42,
  "truncated": false
}
```

The response contains metadata only; read the text with [`/memory/{target}`](memory.md) or [`/extract`](extract.md). `truncated` is `true` when pages were left because of `max_pages`. Successful pages are also stored as immutable content snapshots with bounded parser projections, allowing later memory and extraction workflows to reuse the captured content. Errors are redacted before persistence and response serialization.

## Crawl history

`GET /crawl` lists the authenticated organization’s recent crawl runs with cursor pagination. `GET /crawl/{crawl_id}` returns one run and its page metadata; the pages are in `pages` and again in `data`. A run contains its start URL, bounds, optional URL pattern, status (`running`, `completed`, `failed`, or `rate_limited`), page count, truncation flag, and timestamps. A page record contains URL, HTTP status, depth, extraction status, content hash, content type, title, parse warnings, and a redacted error when applicable.

Crawl history is tenant-scoped: another organization receives an empty list or a nondisclosing not-found response. Administrative data deletion accepts `kind: "crawls"` and removes the organization’s crawl runs and page metadata without affecting other tenants.

See [extract.md](extract.md) to turn crawled pages into structured data, and [core/router.md](../../core/router.md) for how the platform decides when crawling (versus search or a single browse) is the right strategy.
