from __future__ import annotations

import html
import os
import re
import threading
import time
import urllib.robotparser
import urllib.request
import uuid
from collections import deque
from dataclasses import asdict, dataclass, field
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urldefrag, urljoin, urlparse

from .compaction import matched_terms, query_terms
from .errors import RateLimitError
from .fetch import fetch_url, html_to_text, public_opener
from .memory import MemoryStore
from .parser import ParsedDocument, parse
from .redaction import redact_text
from .trust_engine import TrustEngine


@dataclass
class CrawledPage:
    url: str
    status: int
    extracted: bool
    depth: int
    error: str | None = None
    content_hash: str | None = None
    content_type: str | None = None
    title: str | None = None
    parse_warnings: list[str] = field(default_factory=list)


@dataclass
class CrawlResult:
    pages: list[CrawledPage]
    pages_crawled: int
    truncated: bool
    crawl_id: str | None = None

    def to_dict(self) -> dict:
        return {
            "crawl_id": self.crawl_id,
            "pages": [asdict(page) for page in self.pages],
            "pages_crawled": self.pages_crawled,
            "truncated": self.truncated,
        }


def _host(url: str) -> str | None:
    try:
        return urlparse(url).netloc
    except ValueError:
        return None


class Crawler:
    """Run bounded same-origin breadth-first crawls with durable local history."""

    def __init__(
        self,
        trust_engine: TrustEngine | None = None,
        user_agent: str = "AgentWeb/0.2",
        rate_limit_interval: float | None = None,
        *,
        memory: MemoryStore | None = None,
        coordinator: Any | None = None,
        shared_capacity: float = 60.0,
        shared_refill_per_second: float = 1.0,
    ) -> None:
        self.trust_engine = trust_engine or TrustEngine()
        self.user_agent = user_agent
        self.memory = memory
        self.coordinator = coordinator
        configured_interval = os.getenv("AGENTWEB_CRAWL_MIN_INTERVAL_SECONDS", "0.1")
        try:
            interval = float(configured_interval) if rate_limit_interval is None else float(rate_limit_interval)
        except (TypeError, ValueError):
            interval = 0.1
        self.rate_limit_interval = max(0.0, interval)
        self.shared_capacity = max(1.0, float(shared_capacity))
        self.shared_refill_per_second = max(0.0, float(shared_refill_per_second))
        self._last_request_at: dict[str, float] = {}
        self._rate_lock = threading.Lock()
        self._robots: dict[str, tuple[urllib.robotparser.RobotFileParser | bool, float]] = {}
        self._robots_lock = threading.Lock()
        self._robots_problems: dict[str, str] = {}

    def _allowed_by_robots(self, url: str, org_id: str) -> bool:
        parsed = urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        with self._robots_lock:
            entry = self._robots.get(origin)
        cached = entry[0] if entry is not None and entry[1] > time.monotonic() else None
        if cached is None:
            robots_url = f"{origin}/robots.txt"
            self._respect_rate_limit(robots_url, org_id)
            parser = urllib.robotparser.RobotFileParser(robots_url)
            lifetime = 3_600.0
            problem = ""
            try:
                opener = public_opener(self.trust_engine)
                request = urllib.request.Request(robots_url, headers={"User-Agent": self.user_agent})
                with opener.open(request, timeout=10.0) as response:
                    parser.parse(response.read(500_000).decode("utf-8", errors="replace").splitlines())
                cached = parser
            except HTTPError as error:
                # A missing robots file is equivalent to no published policy;
                # other HTTP failures fail closed to avoid bypassing policy.
                cached = 400 <= error.code < 500 and error.code not in {401, 403, 429}
                problem = "" if cached else f"HTTP {error.code}"
                lifetime = 3_600.0 if cached else 60.0
            except Exception as error:
                cached = False
                problem = redact_text(str(getattr(error, "reason", None) or error or type(error).__name__))[:80]
                lifetime = 60.0  # a transient outage must not block the origin forever
            with self._robots_lock:
                self._robots[origin] = (cached, time.monotonic() + lifetime)
                self._robots_problems[origin] = problem
        return cached if isinstance(cached, bool) else cached.can_fetch(self.user_agent, url)

    def _robots_refusal(self, url: str) -> str:
        parsed = urlparse(url)
        problem = self._robots_problems.get(f"{parsed.scheme}://{parsed.netloc}")
        return f"not crawled: robots.txt could not be read ({problem})" if problem else "blocked by robots.txt"

    def _respect_rate_limit(self, url: str, org_id: str) -> None:
        host = urlparse(url).netloc.lower()
        if self.coordinator is not None:
            self.coordinator.consume_rate_limit(
                org_id,
                f"crawl:{host}",
                1.0,
                self.shared_capacity,
                self.shared_refill_per_second,
            )
        if self.rate_limit_interval <= 0:
            return
        with self._rate_lock:
            now = time.monotonic()
            previous = self._last_request_at.get(host)
            if previous is not None:
                time.sleep(max(0.0, previous + self.rate_limit_interval - now))
            self._last_request_at[host] = time.monotonic()

    @staticmethod
    def _projection(parsed: ParsedDocument, content: str) -> dict[str, object]:
        return {
            "title": parsed.title,
            "text": content,
            "links": list(parsed.links[:100]),
            "tables": [table[:20] for table in parsed.tables[:10]],
            "entities": list(parsed.entities[:50]),
            "data": parsed.data,
        }

    @staticmethod
    def _captured_at() -> str:
        from datetime import datetime, timezone

        return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    def _record_page(
        self,
        crawl_id: str,
        org_id: str,
        page: CrawledPage,
        *,
        content: str | None = None,
        parsed: ParsedDocument | None = None,
    ) -> None:
        if self.memory is None:
            return
        if content is not None and parsed is not None:
            snapshot = self.memory.snapshot(
                page.url,
                content,
                self._captured_at(),
                org_id,
                self._projection(parsed, content),
            )
            page.content_hash = snapshot["content_hash"]
        self.memory.save_crawl_page(crawl_id, org_id, asdict(page))

    def discover(self, start_url: str, query: str, limit: int) -> list[str]:
        """Find pages about ``query`` in the site's own sitemaps and llms.txt."""
        parsed = urlparse(start_url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        folder = origin + parsed.path.rsplit("/", 1)[0]  # a project site can live in a folder
        terms = query_terms(query)
        entries: dict[str, str] = {}
        pending = deque([f"{origin}/robots.txt", *(f"{base}/{name}" for base in dict.fromkeys((folder, origin)) for name in ("llms.txt", "sitemap.xml"))])
        visited: set[str] = set()
        while pending and len(visited) < 7:
            index = pending.popleft()
            if index in visited or not self.trust_engine.should_fetch(index).allowed:
                continue
            visited.add(index)
            result = fetch_url(index, timeout=8.0, trust_engine=self.trust_engine, max_attempts=1)
            if result.error or not result.body:
                continue
            if index.endswith("/robots.txt"):
                pending.extend(re.findall(r"(?im)^sitemap:\s*(https?://\S+)", result.body)[:3])
                continue
            for label, url in re.findall(r"\[([^\]\n]{1,200})\]\((https?://[^)\s]+)\)", result.body):
                entries.setdefault(url, label)
            nested = "<sitemapindex" in result.body[:2_000]
            locations = [html.unescape(url.strip()) for url in re.findall(r"<loc>([^<]+)</loc>", result.body)]
            if nested:
                locations.sort(key=lambda url: -matched_terms(terms, url))
                pending.extend(locations[:3])
            else:
                for url in locations:
                    entries.setdefault(url, "")
        scored = [(matched_terms(terms, f"{label} {url}"), url) for url, label in entries.items() if _host(url) == parsed.netloc]
        scored = [item for item in scored if item[0] > 0]
        scored.sort(key=lambda item: (-item[0], len(item[1])))
        return [url for _, url in scored[: max(0, limit)]]

    def crawl(
        self,
        start_url: str,
        max_pages: int = 50,
        depth: int = 2,
        url_pattern: str | None = None,
        org_id: str = "development",
        query: str | None = None,
    ) -> CrawlResult:
        decision = self.trust_engine.should_fetch(start_url)
        if not decision.allowed:
            raise ValueError(decision.reason or "start URL rejected by trust engine")
        max_pages = max(1, min(int(max_pages), 50))
        depth = max(0, min(int(depth), 10))
        try:
            pattern = re.compile(url_pattern) if url_pattern else None
        except re.error as error:
            raise ValueError(f"url_pattern is not a valid regular expression: {error}") from error
        crawl_id = "crawl_" + uuid.uuid4().hex[:16]
        if self.memory is not None:
            self.memory.create_crawl(crawl_id, org_id, start_url, max_pages, depth, url_pattern)
        queue: deque[tuple[str, int]] = deque([(start_url, 0)])
        if query and max_pages > 1 and depth > 0:
            queue.extend((url, 1) for url in self.discover(start_url, query, max_pages - 1))
        terms = query_terms(query) if query else set()
        seen: set[str] = set()
        hosts = {_host(start_url)}
        pages: list[CrawledPage] = []
        truncated = False
        status = "completed"
        try:
            while queue and len(pages) < max_pages:
                url, current_depth = queue.popleft()
                url = urldefrag(url)[0]
                if url in seen:
                    continue
                seen.add(url)
                if pattern and current_depth > 0 and not pattern.search(url):
                    continue
                if not self._allowed_by_robots(url, org_id):
                    page = CrawledPage(url, 0, False, current_depth, self._robots_refusal(url))
                    pages.append(page)
                    self._record_page(crawl_id, org_id, page)
                    continue
                self._respect_rate_limit(url, org_id)
                result = fetch_url(url, trust_engine=self.trust_engine)
                if result.error:
                    page = CrawledPage(url, result.status, False, current_depth, redact_text(result.error))
                    pages.append(page)
                    self._record_page(crawl_id, org_id, page)
                    continue
                final_url = urldefrag(result.url)[0]
                if final_url != url and final_url in seen:  # redirected to a page that was already read
                    continue
                seen.add(final_url)
                if current_depth == 0:  # "example.com" often continues as "www.example.com"
                    hosts.add(_host(result.url))
                parsed = parse(result.content, result.content_type)
                content = parsed.text or ("" if parsed.binary else html_to_text(result.body))
                page = CrawledPage(
                    result.url,
                    result.status,
                    True,
                    current_depth,
                    content_type=parsed.content_type,
                    title=parsed.title or None,
                    parse_warnings=list(parsed.parse_warnings),
                )
                pages.append(page)
                self._record_page(crawl_id, org_id, page, content=content, parsed=parsed)
                if current_depth >= depth:
                    continue
                following: list[tuple[str, int]] = []
                for link in parsed.links:
                    try:
                        child = urldefrag(urljoin(result.url, link))[0]
                    except ValueError:  # one malformed link must not end the crawl
                        continue
                    if child.startswith(("http://", "https://")) and _host(child) in hosts and child not in seen:
                        following.append((child, current_depth + 1))
                # With a question, linked pages about it are read before the rest.
                relevant = [item for item in following if terms and matched_terms(terms, urlparse(item[0]).path)]
                queue.extendleft(reversed(relevant))
                queue.extend(item for item in following if item not in relevant)
            if queue:
                truncated = True
            return CrawlResult(pages=pages, pages_crawled=len(pages), truncated=truncated, crawl_id=crawl_id)
        except RateLimitError:
            status = "rate_limited"
            raise
        except Exception:
            status = "failed"
            raise
        finally:
            if self.memory is not None:
                self.memory.complete_crawl(crawl_id, org_id, len(pages), truncated, status)
