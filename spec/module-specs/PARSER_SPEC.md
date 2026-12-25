# Parser Spec

## Purpose
Convert raw fetched content into a parsed intermediate representation for [EXTRACTOR_SPEC.md](EXTRACTOR_SPEC.md), research, monitors, and the crawler.

## Interface
```
parse(raw: bytes, content_type: string) -> ParsedDocument
ParsedDocument { content_type, title, text, links, tables, entities, data, media, parse_warnings, binary }
```

## Supported formats
- HTML → main text, links, tables, and media; no DOM tree is returned
- JSON → text plus the value in `data`
- RSS, RDF, and Atom feeds → text of the entries
- Plain text → text
- Documents (`src/agentweb/documents.py`) → text and tables: PDF, DOCX, PPTX, XLSX, ODT, ODS, ODP, EPUB, and RTF

PDF text comes from `pypdf`. Scanned pages have no text, because there is no OCR. Layout such as columns and headings is not reported.

`entities` are capitalized phrases found by a regular expression.

## Limits
500 pages, 30 seconds, 2,000,000 characters, and 20,000 table rows for one document; 40 MB for one file inside an archive format. A cut document has a warning.

## Failure modes
Malformed content → a `ParsedDocument` with what could be read and a `parse_warnings` list, rather than failing the whole extraction. Images and other binary files → `binary: true`, no text, and a warning.
