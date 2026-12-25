"""Parse raw HTTP content into a small intermediate representation."""

from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser

from .documents import extract_document


@dataclass
class ParsedDocument:
    content_type: str
    title: str = ""
    text: str = ""
    links: list[str] = field(default_factory=list)
    tables: list[list[list[str]]] = field(default_factory=list)
    entities: list[str] = field(default_factory=list)
    data: object | None = None
    media: dict[str, object] | None = None
    parse_warnings: list[str] = field(default_factory=list)
    binary: bool = False


_BLOCKS = frozenset("address article blockquote body br dd details div dl dt fieldset figcaption figure footer form h1 h2 h3 h4 h5 h6 header hr li main nav ol p pre section summary table tbody tfoot thead tr ul".split())
_VOID = frozenset("area base br col embed hr img input link meta source track wbr".split())
_FURNITURE_TAGS = frozenset({"nav", "footer", "aside", "template", "dialog"})
_FURNITURE_ROLES = frozenset({"navigation", "banner", "contentinfo", "search", "complementary", "dialog"})
_FURNITURE_CLASSES = frozenset({"navbox", "mw-editsection", "catlinks", "reflist", "mw-references-wrap", "reference", "toc", "mw-jump-link", "breadcrumb", "breadcrumbs", "skip-link", "sidebar", "cookie-banner", "vector-dropdown", "vector-menu", "vector-page-toolbar"})
_CODE_SPACE = "\ue000"  # stands for a space inside <pre> until whitespace is tidied


class _Region:
    """Track one kind of element from its start tag to the matching end tag."""

    def __init__(self) -> None:
        self.tag: str | None = None
        self.depth = 0

    def start(self, tag: str, opens: bool) -> None:
        if tag in _VOID:
            return
        if self.tag is None:
            if opens:
                self.tag, self.depth = tag, 1
        elif tag == self.tag:
            self.depth += 1

    def end(self, tag: str) -> None:
        if tag == self.tag:
            self.depth -= 1
            if self.depth == 0:
                self.tag = None


def _tidy(parts: list[str]) -> str:
    text = re.sub(r"[^\S\n]+", " ", "".join(parts))
    return re.sub(r" ?\n[ \n]*", "\n", text).replace(_CODE_SPACE, " ").strip()


class _HTMLCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title_parts: list[str] = []
        self.text_parts: list[str] = []
        self.links: list[str] = []
        self.tables: list[list[list[str]]] = []
        self._current_table: list[list[str]] | None = None
        self._current_row: list[str] | None = None
        self._current_cell: list[str] | None = None
        self._in_title = False
        self._skip_depth = 0
        self._main_parts: list[str] = []
        self._article_parts: list[str] = []
        self._body_parts: list[str] = []
        self._furniture, self._main, self._article, self._pre = _Region(), _Region(), _Region(), _Region()

    def _emit(self, data: str) -> None:
        self.text_parts.append(data)
        if self._furniture.tag is None:
            self._body_parts.append(data)
            if self._main.tag is not None:
                self._main_parts.append(data)
            if self._article.tag is not None:
                self._article_parts.append(data)

    def readable_text(self) -> str:
        """Return the main content, or more of the page when it is not marked up clearly."""
        everything = _tidy(self.text_parts)
        for parts, share in ((self._main_parts, 0.1), (self._article_parts, 0.3), (self._body_parts, 0.1)):
            text = _tidy(parts)
            if len(text) >= 200 and len(text) >= share * len(everything):
                return text
        return everything

    def _start_regions(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        role = (values.get("role") or "").lower()
        inside = self._main.tag is not None or self._article.tag is not None
        self._furniture.start(tag, tag not in {"html", "body", "main"} and (
            tag in _FURNITURE_TAGS or (tag == "header" and not inside) or role in _FURNITURE_ROLES or "hidden" in values
            or not _FURNITURE_CLASSES.isdisjoint((values.get("class") or "").lower().split())
        ))
        self._main.start(tag, tag == "main" or role == "main")
        self._article.start(tag, tag == "article")
        self._pre.start(tag, tag == "pre")
        if tag in _BLOCKS:
            self._emit(" " if self._current_cell is not None else "\n")
        elif tag in {"td", "th", "button", "option", "label"}:
            self._emit(" ")

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._start_regions(tag, attrs)
        if tag in {"script", "style", "noscript", "svg"}:
            self._skip_depth += 1
        if tag == "title":
            self._in_title = True
        if tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.links.append(href)
        if tag == "table" and self._current_table is None:
            self._current_table = []
        elif tag == "tr" and self._current_table is not None and self._current_row is None:
            self._current_row = []
        elif tag in {"td", "th"} and self._current_row is not None and self._current_cell is None:
            self._current_cell = []

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript", "svg"} and self._skip_depth:
            self._skip_depth -= 1
        if tag == "title":
            self._in_title = False
        if tag in {"td", "th"} and self._current_cell is not None and self._current_row is not None:
            self._current_row.append(re.sub(r"\s+", " ", " ".join(self._current_cell)).strip())
            self._current_cell = None
        elif tag == "tr" and self._current_row is not None and self._current_table is not None:
            if self._current_row:
                self._current_table.append(self._current_row)
            self._current_row = None
        elif tag == "table" and self._current_table is not None:
            if self._current_row:
                self._current_table.append(self._current_row)
            if self._current_table:
                self.tables.append(self._current_table)
            self._current_table = None
        if tag in _BLOCKS:
            self._emit(" " if self._current_cell is not None else "\n")
        for region in (self._furniture, self._main, self._article, self._pre):
            region.end(tag)

    def handle_data(self, data: str) -> None:
        if self._skip_depth:
            return
        if self._in_title:
            self.title_parts.append(data)
        else:
            self._emit(re.sub(r"[ \t\u00a0]", _CODE_SPACE, data) if self._pre.tag else re.sub(r"\s+", " ", data))
        if self._current_cell is not None:
            self._current_cell.append(data)


def _balanced_json_after(source: str, marker: str) -> object | None:
    start = source.find(marker)
    if start < 0:
        return None
    opening = source.find("{", start)
    if opening < 0:
        return None
    depth = 0
    in_string = False
    escaped = False
    for index in range(opening, min(len(source), opening + 5_000_000)):
        char = source[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(source[opening:index + 1])
                except json.JSONDecodeError:
                    return None
    return None


def extract_media_metadata(source: str) -> dict[str, object] | None:
    """Extract public media metadata and caption-track URLs from HTML pages."""
    media: dict[str, object] = {}
    meta_patterns = {
        "title": r'(?is)<meta[^>]+property=["\']og:title["\'][^>]+content=["\'](.*?)["\']',
        "description": r'(?is)<meta[^>]+property=["\']og:description["\'][^>]+content=["\'](.*?)["\']',
        "thumbnail_url": r'(?is)<meta[^>]+property=["\']og:image["\'][^>]+content=["\'](.*?)["\']',
        "video_url": r'(?is)<meta[^>]+property=["\']og:video:url["\'][^>]+content=["\'](.*?)["\']',
    }
    for field_name, pattern in meta_patterns.items():
        match = re.search(pattern, source)
        if match:
            media[field_name] = html.unescape(match.group(1)).strip()
    player = _balanced_json_after(source, "ytInitialPlayerResponse")
    if isinstance(player, dict):
        details = player.get("videoDetails") if isinstance(player.get("videoDetails"), dict) else {}
        microformat_root = player.get("microformat") if isinstance(player.get("microformat"), dict) else {}
        microformat = microformat_root.get("playerMicroformatRenderer") if isinstance(microformat_root.get("playerMicroformatRenderer"), dict) else {}
        for key in ("videoId", "title", "shortDescription", "author", "channelId", "lengthSeconds", "viewCount", "keywords"):
            if details.get(key) is not None:
                media[key] = details[key]
        for key in ("publishDate", "uploadDate", "category", "isFamilySafe", "availableCountries"):
            if microformat.get(key) is not None:
                media[key] = microformat[key]
        captions = player.get("captions") if isinstance(player.get("captions"), dict) else {}
        renderer = captions.get("playerCaptionsTracklistRenderer") if isinstance(captions.get("playerCaptionsTracklistRenderer"), dict) else {}
        tracks = []
        for track in renderer.get("captionTracks", []) if isinstance(renderer.get("captionTracks"), list) else []:
            if isinstance(track, dict) and isinstance(track.get("baseUrl"), str):
                tracks.append({"base_url": html.unescape(track["baseUrl"]), "language_code": track.get("languageCode"), "name": track.get("name")})
        if tracks:
            media["caption_tracks"] = tracks[:10]
    return media or None


def media_text(media: dict[str, object]) -> str:
    """Describe a video in text; the watch page itself contains only menus."""
    lines = [str(media.get("title") or "")]
    seconds = str(media.get("lengthSeconds") or "")
    facts = [
        ("Channel", media.get("author") or media.get("author_name")),
        ("Published", str(media.get("publishDate") or "")[:10]),
        ("Duration", f"{int(seconds) // 60}:{int(seconds) % 60:02d}" if seconds.isdigit() else ""),
        ("Views", media.get("viewCount")),
    ]
    lines.append("; ".join(f"{name}: {value}" for name, value in facts if value))
    description = media.get("shortDescription") or media.get("description")
    if description:
        lines.append(f"Description: {description}")
    return "\n".join(line for line in lines if line)


def extract_caption_text(source: str) -> str:
    """Convert YouTube timed-text XML into readable transcript text."""
    values = []
    for match in re.finditer(r"(?is)<text[^>]*>(.*?)</text>", source):
        value = re.sub(r"<[^>]+>", " ", match.group(1))
        value = html.unescape(value).strip()
        if value:
            values.append(value)
    return re.sub(r"\s+", " ", " ".join(values)).strip()[:200_000]


_BINARY_TYPES = ("image/", "audio/", "video/", "font/", "application/pdf", "application/zip", "application/gzip", "application/octet-stream", "application/x-", "application/vnd.openxmlformats", "application/vnd.ms-", "application/msword")
_TEXTUAL_APPLICATION_TYPES = {"application/x-javascript", "application/x-yaml", "application/x-ndjson", "application/x-httpd-php", "application/x-sh"}


def _is_binary(raw: bytes, decoded: str, content_type: str) -> bool:
    """Detect payloads whose decoded form would only be unreadable noise."""
    if content_type.startswith("image/svg") or content_type in _TEXTUAL_APPLICATION_TYPES:
        return False
    sample = decoded[:4_000]
    noisy = "\x00" in sample or sample.count("\ufffd") > len(sample) * 0.1
    if content_type == "application/octet-stream":
        return noisy  # servers often send plain text with this fallback type
    return raw.startswith(b"%PDF") or content_type.startswith(_BINARY_TYPES) or noisy


def parse(raw: bytes, content_type: str) -> ParsedDocument:
    """Parse raw bytes; malformed or unsupported content returns warnings, not exceptions."""
    normalized_type = (content_type or "").lower().split(";", 1)[0].strip()
    decoded = raw.decode("utf-8", errors="replace")
    document = extract_document(raw, normalized_type)
    if document is not None:
        return ParsedDocument(content_type=document.content_type, title=document.title, text=document.text, parse_warnings=document.warnings, binary=not document.text)
    if _is_binary(raw, decoded, normalized_type):
        return ParsedDocument(
            content_type=normalized_type or "application/octet-stream",
            binary=True,
            parse_warnings=["binary content has no readable text"],
        )
    media = extract_media_metadata(decoded)
    if normalized_type in {"application/json", "application/ld+json"} or decoded.lstrip().startswith(("{", "[")):
        try:
            return ParsedDocument(content_type="application/json", data=json.loads(decoded), text=decoded, media=media)
        except json.JSONDecodeError as error:
            return ParsedDocument(
                content_type=normalized_type or "application/json",
                text=decoded,
                media=media,
                parse_warnings=[f"malformed JSON: {error.msg}"],
            )
    if normalized_type in {"text/html", "application/xhtml+xml"} or re.search(r"<html|<body|<title", decoded, re.I):
        collector = _HTMLCollector()
        try:
            collector.feed(decoded)
        except Exception as error:  # HTMLParser can stop on malformed input.
            return ParsedDocument(
                content_type=normalized_type or "text/html",
                text=re.sub(r"\s+", " ", decoded).strip(),
                parse_warnings=[f"malformed HTML: {error}"],
            )
        collector.close()
        text = collector.readable_text()
        entities = []
        for match in re.finditer(r"\b(?:[A-Z][A-Za-z0-9&.-]*)(?: (?:[A-Z][A-Za-z0-9&.-]*)){0,1}\b", text):
            value = match.group(0).strip(".,:;!?()")
            if len(value) > 1 and value not in {"The", "This", "That", "AgentWeb"}:
                entities.append(value)
        return ParsedDocument(
            content_type=normalized_type or "text/html",
            title=re.sub(r"\s+", " ", " ".join(collector.title_parts)).strip(),
            text=text,
            links=list(dict.fromkeys(collector.links)),
            tables=collector.tables,
            entities=list(dict.fromkeys(entities)),
            media=media,
        )
    return ParsedDocument(content_type=normalized_type or "text/plain", text=decoded, media=media)
