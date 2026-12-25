# Extractor Spec

## Purpose
Turn raw page content into structured data. See [docs/core/extraction.md](../../docs/core/extraction.md) and [docs/api/reference/extract.md](../../docs/api/reference/extract.md).

## Interface
```
AgentWebEngine.extract(url: string, requested_schema?: object, org_id: string) -> object
```
There is no separate extractor module; the method is in `src/agentweb/engine.py`.

## Behavior
- Fetches the address, parses it ([PARSER_SPEC.md](PARSER_SPEC.md)), and returns title, text, links, tables, entities, data of JSON pages, warnings, trust score, confidence with reasons, and source spans.
- Renders the page with a [browser](BROWSER_SPEC.md) when the static text is nearly empty and the page has scripts.
- YouTube pages add captions when the site offers them, and title and author from oEmbed. Reddit pages are answered from search.
- A page that is gone or whose server fails is read from the Internet Archive when a copy exists; the result says so. `AGENTWEB_ARCHIVE_FALLBACK=0` turns this off.
- Adds the page and the entities it mentions to the [graph](GRAPH_SPEC.md). It does not store a snapshot.
- `query`, `offset`, `max_chars`, and `include_links` select and limit what is returned.

## Schema
`schema` maps field names to `string`, `price`, `date`, `datetime`, or `entity`. The value of a field named `title` is the page title. Every other field takes its raw value from the start of the page text and passes it to the [Normalizer](NORMALIZER_SPEC.md). The code does not look for the field's meaning on the page, so check `field_confidence` before you use a value. Finding fields by their meaning is a target, not implemented.

## Confidence scoring
Each field has a confidence score, and the page has one overall score that [RANKING_SPEC.md](RANKING_SPEC.md) uses with a weight of 0.05.
