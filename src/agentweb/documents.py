"""Text extraction for PDF, Office, OpenDocument, EPUB, and RTF files.

PDF uses the pure-Python ``pypdf`` package; the other formats are ZIP or text
containers that the standard library can read. Files come from the open web,
so sizes, page counts, and time are bounded.
"""

from __future__ import annotations

import io
import posixpath
import re
import time
import zipfile
from dataclasses import dataclass, field
from urllib.parse import unquote, urlparse
from xml.etree import ElementTree

MAX_TEXT_CHARS = 2_000_000
MAX_PAGES = 500
MAX_SECONDS = 30.0
_MAX_MEMBER_BYTES = 40_000_000
_MAX_ROWS = 20_000
_OLE = b"\xd0\xcf\x11\xe0"
_EXTENSIONS = (".pdf", ".docx", ".pptx", ".xlsx", ".odt", ".ods", ".odp", ".epub", ".rtf", ".doc", ".xls", ".ppt")
_TYPES = ("application/pdf", "application/vnd.openxmlformats", "application/vnd.oasis.opendocument", "application/epub", "application/rtf", "text/rtf", "application/msword", "application/vnd.ms-")


@dataclass
class DocumentText:
    kind: str
    content_type: str
    text: str = ""
    title: str = ""
    warnings: list[str] = field(default_factory=list)


class _Unreadable(ValueError):
    pass


def looks_like_document(content_type: str, head: bytes, url: str = "") -> bool:
    if head.startswith((b"%PDF", b"{\\rtf", b"PK\x03\x04", _OLE)):
        return True
    if content_type.startswith(_TYPES):
        return True
    generic = content_type in {"", "application/octet-stream", "application/zip", "binary/octet-stream"}
    return generic and urlparse(url).path.lower().endswith(_EXTENSIONS)


def _tidy(text: str) -> str:
    text = re.sub(r"(?<=\w)-\n(?=[a-z])", "", text)  # words hyphenated at a line end
    text = re.sub(r"[ \t\u00a0]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\u2029", text).replace("\n", " ").replace("\u2029", "\n")
    return re.sub(r" {2,}", " ", text).strip()


def _pdf(raw: bytes) -> DocumentText:
    document = DocumentText("pdf", "application/pdf")
    try:
        from pypdf import PdfReader
    except ImportError:
        document.warnings.append("PDF text needs the pypdf package: pip install pypdf")
        return document
    deadline = time.monotonic() + MAX_SECONDS
    try:
        reader = PdfReader(io.BytesIO(raw), strict=False)
        if reader.is_encrypted and not reader.decrypt(""):
            document.warnings.append("PDF is password protected")
            return document
        total = len(reader.pages)
        document.title = str((reader.metadata or {}).get("/Title") or "").strip()
    except Exception as error:
        document.warnings.append(f"PDF could not be read: {type(error).__name__}")
        return document
    parts: list[str] = []
    size = failed = 0
    for index in range(total):
        if index >= MAX_PAGES or time.monotonic() > deadline or size > MAX_TEXT_CHARS:
            document.warnings.append(f"only the first {index} of {total} pages were read")
            break
        try:
            text = _tidy(reader.pages[index].extract_text() or "")
        except Exception:
            failed += 1
            continue
        if text:
            parts.append(f"[page {index + 1}] {text}")
            size += len(text)
    if failed:
        document.warnings.append(f"{failed} page(s) could not be decoded")
    if not parts:
        document.warnings.append("PDF has no text layer; it is probably scanned and would need OCR")
    document.text = "\n".join(parts)
    return document


class _Archive:
    def __init__(self, raw: bytes) -> None:
        try:
            self._zip = zipfile.ZipFile(io.BytesIO(raw))
        except (zipfile.BadZipFile, ValueError, OSError) as error:
            raise _Unreadable("damaged or incomplete file") from error
        self.names = self._zip.namelist()
        self._left = 2 * _MAX_MEMBER_BYTES

    def read(self, name: str) -> bytes:
        try:
            with self._zip.open(name) as member:
                data = member.read(min(_MAX_MEMBER_BYTES, self._left) + 1)
        except (KeyError, RuntimeError, OSError, zipfile.BadZipFile, NotImplementedError, EOFError) as error:
            raise _Unreadable("damaged, encrypted, or incomplete file") from error
        except Exception as error:  # zlib.error has no public base class here
            raise _Unreadable("damaged file") from error
        # The declared size is not trusted, so the decompressed bytes are counted.
        if len(data) > min(_MAX_MEMBER_BYTES, self._left):
            raise _Unreadable("file expands beyond the safety limit")
        self._left -= len(data)
        return data

    def xml(self, name: str) -> ElementTree.Element:
        data = self.read(name)
        if b"<!DOCTYPE" in data[:2_000] or b"<!ENTITY" in data:
            raise _Unreadable("XML entity declarations are not accepted")
        try:
            return ElementTree.fromstring(data)
        except ElementTree.ParseError as error:
            raise _Unreadable("damaged XML") from error


def _local(element: ElementTree.Element) -> str:
    return element.tag.rsplit("}", 1)[-1] if isinstance(element.tag, str) else ""


def _inline(element: ElementTree.Element) -> str:
    """Collect the text runs of one OOXML paragraph."""
    parts = []
    for node in element.iter():
        name = _local(node)
        if name == "t":
            parts.append(node.text or "")
        elif name in {"tab", "br", "cr"}:
            parts.append(" ")
    return "".join(parts).strip()


def _blocks(element: ElementTree.Element, lines: list[str]) -> None:
    """Walk OOXML or ODF content, keeping each table row on one line."""
    for child in element:
        name = _local(child)
        if name in {"p", "h"}:
            text = _inline(child) if any(_local(node) == "t" for node in child.iter()) else " ".join("".join(child.itertext()).split())
            if text:
                lines.append(text)
        elif name in {"tr", "table-row"}:
            cells = []
            for cell in child:
                if _local(cell) in {"tc", "table-cell"}:
                    inner: list[str] = []
                    _blocks(cell, inner)
                    cells.append(" ".join(inner))
            if any(cells):
                lines.append(" | ".join(cells))
        elif name not in {"sectPr", "pPr"}:
            _blocks(child, lines)


def _numbered(names: list[str], pattern: str) -> list[tuple[int, str]]:
    return sorted((int(match.group(1)), name) for name in names if (match := re.fullmatch(pattern, name)))


def _column(reference: str) -> int:
    """Return the zero-based column of a cell reference such as ``C7``."""
    number = 0
    for letter in re.match(r"[A-Z]{0,3}", reference).group():  # type: ignore[union-attr]
        number = number * 26 + ord(letter) - 64
    return max(0, number - 1)


def _spreadsheet(archive: _Archive, warnings: list[str]) -> str:
    shared: list[str] = []
    if "xl/sharedStrings.xml" in archive.names:
        shared = [_inline(item) for item in archive.xml("xl/sharedStrings.xml") if _local(item) == "si"]
    targets = {}
    if "xl/_rels/workbook.xml.rels" in archive.names:
        targets = {node.get("Id"): posixpath.normpath(posixpath.join("/xl", node.get("Target") or "")).lstrip("/") for node in archive.xml("xl/_rels/workbook.xml.rels")}
    sheets = []
    for node in archive.xml("xl/workbook.xml").iter():
        if _local(node) == "sheet":
            relation = next((value for key, value in node.attrib.items() if key.endswith("}id")), None)
            sheets.append((str(node.get("name")), targets.get(relation, f"xl/worksheets/sheet{len(sheets) + 1}.xml")))
    lines: list[str] = []
    for title, name in sheets:
        if name not in archive.names:
            continue
        lines.append(f"[sheet {title}]")
        for row in (node for node in archive.xml(name).iter() if _local(node) == "row"):
            if len(lines) >= _MAX_ROWS:
                warnings.append(f"only the first {_MAX_ROWS} rows were read")
                return "\n".join(lines)
            cells = []
            for cell in row:
                value = next((node.text or "" for node in cell if _local(node) == "v"), "")
                if cell.get("t") == "s":
                    value = shared[int(value)] if value.isdigit() and int(value) < len(shared) else ""
                elif cell.get("t") == "inlineStr":
                    value = _inline(cell)
                # Empty cells are left out of the file; pad so columns stay aligned.
                column = _column(cell.get("r") or "")
                cells.extend([""] * (min(column, 200) - len(cells)))
                cells.append(value)
            if any(cells):
                lines.append(" | ".join(cells))
    return "\n".join(lines)


def _epub(archive: _Archive) -> str:
    from .fetch import html_to_text

    container = archive.xml("META-INF/container.xml")
    package = next((node.get("full-path") for node in container.iter() if _local(node) == "rootfile"), None)
    if not package:
        raise _Unreadable("EPUB has no package file")
    root = archive.xml(package)
    items = {node.get("id"): node.get("href") for node in root.iter() if _local(node) == "item"}
    chapters = []
    for node in root.iter():
        href = items.get(node.get("idref")) if _local(node) == "itemref" else None
        if href:
            name = posixpath.normpath(posixpath.join(posixpath.dirname(package), unquote(href)))
            if name in archive.names:
                chapters.append(html_to_text(archive.read(name).decode("utf-8", errors="replace")))
    return "\n".join(chapter for chapter in chapters if chapter)


def _rtf(raw: bytes) -> str:
    text = raw.decode("latin-1")
    text = re.sub(r"\{\\(?:\*|fonttbl|colortbl|stylesheet|info|pict)(?:[^{}]|\{[^{}]*\})*\}", "", text)
    text = re.sub(r"\\u(-?\d{1,6})\??", lambda match: chr(int(match.group(1)) % 65_536), text)
    text = re.sub(r"\\'([0-9a-fA-F]{2})", lambda match: bytes.fromhex(match.group(1)).decode("cp1252", errors="replace"), text)
    text = re.sub(r"\\(?:par|line|page)\b ?", "\n", text)
    text = re.sub(r"\\[a-zA-Z]+-?\d* ?|[{}]", "", text)
    text = text.encode("utf-16", "surrogatepass").decode("utf-16", errors="replace")
    return re.sub(r"[ \t]+", " ", re.sub(r"\s*\n\s*", "\n", text)).strip()


def _archive_document(raw: bytes) -> DocumentText | None:
    archive = _Archive(raw)
    names = set(archive.names)
    warnings: list[str] = []
    lines: list[str] = []
    office = "application/vnd.openxmlformats-officedocument."
    if "word/document.xml" in names:
        kind, content_type = "docx", office + "wordprocessingml.document"
        _blocks(archive.xml("word/document.xml"), lines)
        for name in sorted(names & {"word/footnotes.xml", "word/endnotes.xml"}):
            _blocks(archive.xml(name), lines)
        text = "\n".join(lines)
    elif "ppt/presentation.xml" in names:
        kind, content_type = "pptx", office + "presentationml.presentation"
        for folder, label in (("slides/slide", "slide"), ("notesSlides/notesSlide", "notes")):
            for number, name in _numbered(archive.names, rf"ppt/{folder}(\d+)\.xml"):
                slide: list[str] = []
                _blocks(archive.xml(name), slide)
                if slide:
                    lines.append(f"[{label} {number}] " + "\n".join(slide))
        text = "\n".join(lines)
    elif "xl/workbook.xml" in names:
        kind, content_type = "xlsx", office + "spreadsheetml.sheet"
        text = _spreadsheet(archive, warnings)
    elif "META-INF/container.xml" in names and "mimetype" in names and b"epub" in archive.read("mimetype"):
        kind, content_type, text = "epub", "application/epub+zip", _epub(archive)
    elif "content.xml" in names and "mimetype" in names:
        kind, content_type = "opendocument", archive.read("mimetype").decode("ascii", errors="replace").strip()
        _blocks(archive.xml("content.xml"), lines)
        text = "\n".join(lines)
    else:
        return None
    title = ""
    if "docProps/core.xml" in names:
        try:
            title = next(((node.text or "").strip() for node in archive.xml("docProps/core.xml") if _local(node) == "title"), "")
        except _Unreadable:  # the text is already read; only the title is lost
            pass
    return DocumentText(kind, content_type, text, title, warnings)


def extract_document(raw: bytes, content_type: str = "") -> DocumentText | None:
    """Return the document's text, or None when the bytes are not a known document."""
    try:
        if raw.startswith(b"%PDF") or content_type == "application/pdf":
            document: DocumentText | None = _pdf(raw)
        elif raw.startswith(b"{\\rtf"):
            document = DocumentText("rtf", "application/rtf", _rtf(raw))
        elif raw.startswith(b"PK\x03\x04"):
            document = _archive_document(raw)
        elif raw.startswith(_OLE):
            document = DocumentText("office-legacy", content_type or "application/msword", warnings=["legacy .doc, .xls, and .ppt files are not supported; look for a PDF or .docx version"])
        else:
            return None
    except (_Unreadable, RecursionError) as error:
        return DocumentText("unreadable", content_type or "application/octet-stream", warnings=[f"document could not be read: {error}"])
    if document is not None and len(document.text) > MAX_TEXT_CHARS:
        document.text = document.text[:MAX_TEXT_CHARS]
        document.warnings.append("document text was truncated")
    return document
