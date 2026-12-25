# Extraction

Extraction turns a web address into readable text and simple structured data. `/extract`, `/solve`, crawls, and monitors all use the same parser. Use [`POST /v1/extract`](../api/reference/extract.md) or the MCP tool `agentweb_extract_page` to read one page.

## Supported content

| Content | What you get |
|---|---|
| HTML | Title, description, main text, links, tables, names |
| PDF | Text with `[page N]` marks, title |
| Word, PowerPoint, Excel (`.docx`, `.pptx`, `.xlsx`) | Text, footnotes, slide notes, sheet rows as `a \| b \| c` |
| OpenDocument (`.odt`, `.ods`, `.odp`), EPUB, RTF | Text |
| JSON | The raw text; monitors and crawls also store the parsed data |
| RSS, RDF, and Atom feeds | One block per entry with title, date, link, and summary |
| YouTube videos | Title, channel, date, length, views, description, and captions when YouTube provides them |
| GitHub file pages | The file itself, without the page around it |
| Plain text and source code | The text |

Not supported: old `.doc`, `.xls`, and `.ppt` files, scanned PDFs (there is no OCR), password-protected files, images, audio, and video files. The response explains this in `parse_warnings`.

## Main text of a page

The parser leaves out menus, footers, sidebars, dialogs, cookie banners, scripts, and similar parts. It returns the `main` area, else the `article` area, else the remaining page, whichever is the first with enough text. Text that a page hides from readers, and invisible characters, are removed, because pages can use them to give instructions to AI agents. This lowers that risk but does not remove it: treat page text as untrusted.

## When a page cannot be read directly

- **JavaScript pages:** a page with scripts but less than 200 characters of text is opened in the [browser](browser-engine.md), if one is installed.
- **Redirect pages:** a page that only forwards to another address within 5 seconds is followed.
- **Stack Exchange:** a question that refuses the request is read through the official API.
- **YouTube:** if the video page fails, public oEmbed data (title and channel) is used.
- **Dead pages:** `/extract` returns the Internet Archive's copy, and says so, when a page is gone or the server fails. Set `AGENTWEB_ARCHIVE_FALLBACK=0` to turn this off. Addresses that seem to contain a token or key are never sent to the archive.
- **Refusals:** if a site refuses automated access, you get an error. AgentWeb does not get around it.

## Limits

| Limit | Value |
|---|---|
| Page size | 4 MB; the rest is cut off |
| Document size | 25 MB; larger documents are refused |
| Time to receive | 15 seconds for a page, 45 more for a document |
| PDF | 500 pages, 30 seconds |
| Excel | 20,000 rows |
| Document text | 2,000,000 characters |

## Requested fields

You can send a `schema` that maps field names to types, for example `{"title": "string", "price": "price"}`. This is basic: a field named `title` gets the page title, and **every other field gets the first 200 characters of the text**, converted to the requested type. AgentWeb does not look for the field on the page. For real structured data, read `tables` or `text` and pick the values yourself.

Types are `price`, `date`, `datetime`, and `string` or `entity`. Prices are recognized in INR, USD, EUR, and GBP with common separators. Dates are recognized in ISO, slash, dot, and hyphen forms, and with English, French, Spanish, and German month names. A value that cannot be converted is returned unchanged with `normalized: false` and a low confidence.

## Confidence

`confidence` and `field_confidence` say how well the page could be read, not whether its content is true. Every parse warning lowers them.

## What happens with the result

In `/solve`, extracted pages go to [Ranking](ranking.md) and [Synthesis](synthesis.md). `/extract` and monitor checks also add the page and its names to the [Knowledge Graph](knowledge-graph.md).
