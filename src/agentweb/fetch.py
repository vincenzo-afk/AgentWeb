"""Network and HTML helpers for the free local MVP."""

from __future__ import annotations

import html
import re
import socket
import sys
import ssl
import time
import zlib
from dataclasses import dataclass
from http.client import HTTPConnection, HTTPException, HTTPSConnection, InvalidURL
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urljoin, urlparse, urlunparse
from urllib.request import HTTPHandler, HTTPRedirectHandler, HTTPSHandler, Request, build_opener

from .documents import looks_like_document
from .trust_engine import TrustEngine, public_addresses
from .version import __version__


MAX_BYTES = 4_000_000
PAGE_SECONDS = 15.0  # what arrived of a page by then is used
DOCUMENT_SECONDS = 45.0
MAX_DOCUMENT_BYTES = 25_000_000


@dataclass
class FetchResult:
    url: str
    status: int
    content_type: str
    body: str
    error: str | None = None
    raw: bytes = b""  # set for documents, which are not web text
    blocked: bool = False  # True when our own safety policy refused the target

    @property
    def content(self) -> bytes:
        return self.raw or self.body.encode("utf-8")


USER_AGENT = f"AgentWeb/{__version__} (+https://github.com/vincenzo-afk/AgentWeb)"


def validate_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("url must be an absolute http or https URL")
    if parsed.username is not None or parsed.password is not None or "@" in parsed.netloc:
        raise ValueError("URL credentials are not accepted")
    try:
        _ = parsed.port
    except ValueError as error:
        raise ValueError("URL port is invalid") from error
    return url


_TRAILING_PUNCTUATION = ".,;:!?'\"*"


def find_urls(text: str) -> list[str]:
    """Find URLs in prose without the punctuation that ends the sentence."""
    urls = (match.rstrip(_TRAILING_PUNCTUATION) for match in re.findall(r"https?://[^\s)\]>]+", text))
    return list(dict.fromkeys(url for url in urls if urlparse(url).netloc))


class _RejectedTarget(URLError):
    """A redirect was refused by policy, so retrying cannot help."""


def _request_url(url: str) -> str:
    """Percent-encode spaces and non-ASCII characters that ``urllib`` cannot send."""
    parsed = urlparse(url)
    netloc = parsed.netloc
    if not netloc.isascii():
        host = (parsed.hostname or "").encode("idna").decode("ascii")
        netloc = f"{host}:{parsed.port}" if parsed.port else host
    safe = "%/:=&?~+!$,;'@()*[]|"
    return urlunparse((parsed.scheme, netloc, quote(parsed.path, safe=safe), quote(parsed.params, safe=safe), quote(parsed.query, safe=safe), ""))


def _decompress(raw: bytes, encoding: str | None, limit: int) -> bytes:
    if (encoding or "").strip().lower() in {"gzip", "x-gzip", "deflate"}:
        for window in (47, -15):
            try:
                return zlib.decompressobj(window).decompress(raw, limit)
            except zlib.error:
                continue
    return raw


def _read_within(response, limit: int, seconds: float) -> tuple[bytes, bool]:
    """Read up to ``limit`` bytes; the socket timeout alone lets a server drip data forever."""
    deadline = time.monotonic() + seconds
    chunks: list[bytes] = []
    size = 0
    read = getattr(response, "read1", None) or response.read
    while size < limit:
        chunk = read(min(65_536, limit - size))
        if not chunk:
            break
        chunks.append(chunk)
        size += len(chunk)
        if time.monotonic() > deadline:
            return b"".join(chunks), False
    return b"".join(chunks), True


def _decode_body(raw: bytes, encoding: str | None, charset: str | None) -> str:
    raw = _decompress(raw, encoding, MAX_BYTES)
    for mark, name in ((b"\xef\xbb\xbf", "utf-8"), (b"\xff\xfe", "utf-16-le"), (b"\xfe\xff", "utf-16-be")):
        if raw.startswith(mark):  # a byte order mark is more reliable than any header
            return raw[len(mark):].decode(name, errors="replace")
    if not charset:
        declared = re.search(rb"<meta[^>]+charset=[\"']?([A-Za-z0-9_-]+)", raw[:4_096], re.I)
        charset = declared.group(1).decode("ascii") if declared else "utf-8"
    try:
        return raw.decode(charset, errors="replace")
    except LookupError:  # servers sometimes announce charsets that do not exist
        return raw.decode("utf-8", errors="replace")


def _connect_publicly(address, timeout=None, source_address=None):
    """Connect to exactly the addresses that were checked, so a name cannot change in between."""
    try:
        targets = public_addresses(*address)
    except PermissionError as error:
        raise _RejectedTarget(str(error)) from error
    for position, target in enumerate(targets):
        try:
            return socket.create_connection(target[:2], timeout, source_address)
        except OSError:
            if position == len(targets) - 1:
                raise
    raise OSError("host has no address")


class _PublicHTTPConnection(HTTPConnection):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._create_connection = _connect_publicly


def _system_certificates() -> ssl.SSLContext | None:
    """Let Windows and macOS check certificates themselves.

    They fetch root certificates when first needed, which Python does not
    notice, so it refuses valid sites. None keeps Python's own check.
    """
    if sys.platform not in {"win32", "darwin"}:
        return None
    try:
        import truststore
    except ImportError:
        return None
    return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)


class _PublicHTTPSConnection(HTTPSConnection):
    def __init__(self, *args, **kwargs) -> None:
        if kwargs.get("context") is None and (context := _system_certificates()) is not None:
            kwargs["context"] = context
        super().__init__(*args, **kwargs)
        self._create_connection = _connect_publicly


class _PublicHTTPHandler(HTTPHandler):
    def http_open(self, req):
        # With a proxy the connection goes to the operator's proxy, which may be internal.
        return super().http_open(req) if req.has_proxy() else self.do_open(_PublicHTTPConnection, req)


class _PublicHTTPSHandler(HTTPSHandler):
    def https_open(self, req):
        return super().https_open(req) if req.has_proxy() or req._tunnel_host else self.do_open(_PublicHTTPSConnection, req)


def github_raw_url(url: str) -> str | None:
    """Return the address of the file itself for a file page on GitHub."""
    parsed = urlparse(url)
    match = re.fullmatch(r"/([^/]+)/([^/]+)/blob/([^/]+/.+)", parsed.path)
    if (parsed.hostname or "").lower() not in {"github.com", "www.github.com"} or not match:
        return None
    return "https://raw.githubusercontent.com/" + "/".join(match.groups())


def public_opener(trust_engine: TrustEngine):
    """An opener that refuses private addresses, also behind public names and redirects."""
    return build_opener(_SafeRedirectHandler(trust_engine), _PublicHTTPHandler, _PublicHTTPSHandler)


class _SafeRedirectHandler(HTTPRedirectHandler):
    def __init__(self, trust_engine: TrustEngine) -> None:
        super().__init__()
        self.trust_engine = trust_engine

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urljoin(req.full_url, newurl)
        decision = self.trust_engine.should_fetch(target)
        if not decision.allowed:
            raise _RejectedTarget(decision.reason or "redirect target rejected by trust engine")
        return super().redirect_request(req, fp, code, msg, headers, target)


def fetch_url(url: str, timeout: float = 10.0, trust_engine: TrustEngine | None = None, max_attempts: int = 3) -> FetchResult:
    validate_url(url)
    trust_engine = trust_engine or TrustEngine()
    decision = trust_engine.should_fetch(url)
    if not decision.allowed:
        raise ValueError(decision.reason or "URL rejected by trust engine")
    request = Request(
        _request_url(url),
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.1",
            "Accept-Encoding": "gzip",
        },
    )
    opener = public_opener(trust_engine)
    attempts = max(1, min(int(max_attempts), 3))
    last_error: Exception | None = None
    last_status = 0
    for attempt in range(1, attempts + 1):
        try:
            with opener.open(request, timeout=timeout) as response:
                final_decision = trust_engine.should_fetch(response.geturl())
                if not final_decision.allowed:
                    raise _RejectedTarget(final_decision.reason or "final URL rejected by trust engine")
                raw, _ = _read_within(response, MAX_BYTES + 1, PAGE_SECONDS)
                content_type = response.headers.get_content_type() if response.headers.get("Content-Type") else ""
                encoding = response.headers.get("Content-Encoding")
                if looks_like_document(content_type, _decompress(raw, encoding, 8)[:8], response.geturl()):
                    # A truncated document cannot be opened at all, so it gets more room and time.
                    rest, finished = _read_within(response, MAX_DOCUMENT_BYTES + 1 - len(raw), DOCUMENT_SECONDS)
                    raw += rest
                    if not finished:
                        return FetchResult(url=response.geturl(), status=response.status, content_type=content_type, body="", error=f"document did not arrive within {int(PAGE_SECONDS + DOCUMENT_SECONDS)} seconds")
                    if encoding:
                        raw = _decompress(raw, encoding, MAX_DOCUMENT_BYTES + 1)
                    if len(raw) > MAX_DOCUMENT_BYTES:
                        return FetchResult(url=response.geturl(), status=response.status, content_type=content_type, body="", error=f"document is larger than {MAX_DOCUMENT_BYTES // 1_000_000} MB")
                    return FetchResult(url=response.geturl(), status=response.status, content_type=content_type, body="", raw=raw)
                if len(raw) > MAX_BYTES:
                    raw = raw[:MAX_BYTES]
                return FetchResult(
                    url=response.geturl(),
                    status=response.status,
                    content_type=response.headers.get_content_type(),
                    body=_decode_body(raw, response.headers.get("Content-Encoding"), response.headers.get_content_charset()),
                )
        except HTTPError as error:
            last_error = error
            last_status = error.code
            retryable = error.code in {408, 425, 429, 500, 502, 503, 504}
            if not retryable or attempt >= attempts:
                break
            retry_after = error.headers.get("Retry-After") if error.headers else None
            try:
                delay = max(0.0, min(float(retry_after), 30.0)) if retry_after else min(0.5 * (2 ** (attempt - 1)), 30.0)
            except (TypeError, ValueError):
                delay = min(0.5 * (2 ** (attempt - 1)), 30.0)
            if retry_after and delay > 5.0:  # report it now; the caller has other sources
                break
            time.sleep(delay)
        except (HTTPException, URLError, TimeoutError, ValueError, OSError) as error:
            if isinstance(getattr(error, "reason", None), _RejectedTarget):  # urllib wraps what connecting raised
                error = error.reason
            last_error = error
            reason = getattr(error, "reason", None)
            if isinstance(reason, socket.gaierror) and reason.errno != socket.EAI_AGAIN:
                last_error = OSError("the host name does not exist or could not be resolved")
                break
            if attempt >= attempts or isinstance(error, (_RejectedTarget, InvalidURL, ValueError)):
                break
            time.sleep(min(0.5 * (2 ** (attempt - 1)), 30.0))
    return FetchResult(url=url, status=last_status, content_type="", body="", error=str(last_error) if last_error else "fetch failed", blocked=isinstance(last_error, _RejectedTarget))


def html_to_text(source: str) -> str:
    without_blocks = re.sub(r"(?is)<(script|style|noscript|svg).*?>.*?</\1>", " ", source)
    without_tags = re.sub(r"(?s)<[^>]+>", " ", without_blocks)
    text = html.unescape(without_tags)
    return re.sub(r"\s+", " ", text).strip()


def refresh_target(source: str, base: str) -> str | None:
    """Return where a page without content of its own sends browsers, if it does."""
    for tag in re.findall(r"(?i)<meta\b[^>]{0,2000}>", source[:20_000]):
        attributes = {name.lower(): first or second or bare for name, first, second, bare in re.findall(r"""([\w:-]+)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+))""", tag)}
        target = re.match(r"""(?i)\s*(\d+)(?:\.\d*)?\s*[;,]\s*url\s*=\s*["']?([^"']+)""", html.unescape(attributes.get("content", "")))
        if attributes.get("http-equiv", "").lower() == "refresh" and target and int(target.group(1)) <= 5:
            try:
                url = urljoin(base, target.group(2).strip())
            except ValueError:
                return None
            return url if url != base else None
    return None


def extract_metadata(source: str) -> tuple[str, str]:
    title_match = re.search(r"(?is)<title[^>]*>(.{0,2000}?)</title>", source)
    title = html_to_text(title_match.group(1)) if title_match else ""
    description = ""
    # Each tag is read on its own: one expression over the whole page needed
    # seconds of backtracking on pages without a description.
    for tag in re.findall(r"(?i)<meta\b[^>]{0,5000}>", source):
        attributes = {name.lower(): first or second for name, first, second in re.findall(r"""([\w:-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')""", tag)}
        if attributes.get("name", "").lower() == "description" and attributes.get("content"):
            description = html.unescape(attributes["content"]).strip()
            break
    return title, description
