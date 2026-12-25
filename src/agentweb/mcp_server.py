"""Model-agnostic MCP server exposing AgentWeb's bounded public capabilities.

Every tool result is serialized compactly and kept within ``max_chars`` so that
a single call cannot exhaust the calling agent's context window.
"""
from __future__ import annotations

import argparse
import re
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from typing import Literal

from mcp.server import MCPServer

from .compaction import MAX_RESPONSE_CHARS, MIN_RESPONSE_CHARS, attach_text, bounded_int, clip, compact_page, compact_research, dumps, fit, relevant_excerpt, take_within
from .engine import AgentWebEngine
from .memory import MemoryStore
from .obscura import describe as describe_obscura, install_in_background

ResearchMode = Literal["flash", "focus", "dive", "monitor"]
SearchSource = Literal["web", "video", "news", "papers", "code", "discussion", "documents", "books", "archive"]
Freshness = Literal["day", "week", "month", "year"]
MonitorFrequency = Literal["minutely", "hourly", "daily"]

RESEARCH_CHARS = 8_000
EVIDENCE_CHARS = 24_000
PARALLEL_CHARS = 16_000
PAGE_CHARS = 6_000
PASSAGE_CHARS = 3_000
_MIN_RESEARCH_CHARS = 1_200
_RETRYABLE = re.compile(r"timed? ?out|temporar|HTTP Error (?:408|425|429|5\d\d)", re.I)


def _bounded_text(value: str, *, field: str, maximum: int) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be text")
    normalized = value.strip()
    if not normalized or len(normalized) > maximum:
        raise ValueError(f"{field} must contain between 1 and {maximum} characters")
    return normalized


def _web_url(url: str) -> str:
    """Accept an address as people write it, without its scheme."""
    text = _bounded_text(url, field="url", maximum=2_048)
    return "https://" + text if re.match(r"[\w-]+(?:\.[\w-]+)*\.[^\W\d_]{2,}(?::\d+)?(?:[/?#]|$)", text) else text


def _optional_query(query: str | None) -> str | None:
    if query is None or (isinstance(query, str) and not query.strip()):
        return None
    return _bounded_text(query, field="query", maximum=500)


def search_text(query: str, maximum: int = 500) -> str:
    """Shorten a long pasted query; in an error log, the line naming the error says the most."""
    text = _bounded_text(query, field="query", maximum=20_000)
    if len(text) <= maximum:
        return text
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    errors = [line for line in lines if re.search(r"\b\w*(?:Error|Exception)\b\s*:|\berror\b\s*[:\[]", line)]
    text = errors[-1] if errors and len(lines) > 1 else text
    return text if len(text) <= maximum else text[:maximum].rsplit(None, 1)[0]


def normalize_sites(sites: list[str] | None) -> tuple[str, ...]:
    if not sites:
        return ()
    if not isinstance(sites, list) or len(sites) > 5:
        raise ValueError("sites must contain at most 5 domains")
    hosts = []
    for site in sites:
        host = str(site).strip().lower().removeprefix("https://").removeprefix("http://").split("/", 1)[0].split(":", 1)[0].removeprefix("*.").removeprefix("www.").rstrip(".")
        if not host.isascii():
            try:
                host = host.encode("idna").decode("ascii")
            except UnicodeError:
                pass  # refused below
        if not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", host):
            raise ValueError(f"not a domain: {clip(site, 80)}")
        hosts.append(host)
    return tuple(dict.fromkeys(hosts))


def _failure(error: Exception, **context: object) -> dict:
    message = clip(str(error) or type(error).__name__, 500)
    retryable = isinstance(error, TimeoutError) or type(error).__name__ == "BrowserTimeoutError" or bool(_RETRYABLE.search(message))
    return {"status": "failed", **context, "error": message, "error_type": type(error).__name__, "retryable": retryable}


_compact_research_response = compact_research


class _RecentResults:
    """Short-lived results so paging or raising a budget does not repeat the retrieval."""

    def __init__(self, ttl_seconds: float = 300.0, max_entries: int = 16, clock=time.monotonic) -> None:
        self.ttl_seconds = ttl_seconds
        self.max_entries = max_entries
        self._clock = clock
        self._entries: OrderedDict[str, tuple[float, dict]] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: str) -> dict | None:
        with self._lock:
            entry = self._entries.get(key)
            if entry is None or entry[0] <= self._clock():
                self._entries.pop(key, None)
                return None
            return deepcopy(entry[1])

    def put(self, key: str, value: dict) -> None:
        with self._lock:
            self._entries[key] = (self._clock() + self.ttl_seconds, deepcopy(value))
            self._entries.move_to_end(key)
            while len(self._entries) > self.max_entries:
                self._entries.popitem(last=False)


class AgentWebMCPTools:
    """MCP tool facade with bounded inputs and outputs and no credential/session exposure."""

    def __init__(self, engine: AgentWebEngine) -> None:
        self.engine = engine
        self._recent = _RecentResults()

    def capabilities(self) -> dict:
        router = getattr(self.engine, "model_router", None)
        describe_web = getattr(getattr(self.engine, "search_provider", None), "describe_web", None)
        return {
            "modes": {
                "flash": "fast answer without page fetches",
                "focus": "default: multi-source grounded answer",
                "dive": "deep research across technical, academic, and discussion sources",
                "monitor": "public-source discovery for change tracking",
            },
            "response_budgets": {"unit": "characters (about 4 per token)", "research": RESEARCH_CHARS, "research_with_evidence": EVIDENCE_CHARS, "parallel_total": PARALLEL_CHARS, "page": PAGE_CHARS, "maximum": MAX_RESPONSE_CHARS},
            "parallel_research": {"max_tasks": 12, "max_concurrency": 8},
            "always_on_branches": ["github_api", "reddit_json"],
            "public_branches": ["general_web_search", "official_documentation", "github_api", "reddit_json", "duckduckgo_instant_answer", "wikidata", "wikipedia_api", "quick_fact_apis", "stack_exchange_network", "academic_apis", "arxiv", "pubmed_eutilities", "openreview_net", "dbpedia_sparql", "wayback_cdx", "open_library", "project_gutenberg", "youtube", "hacker_news", "gdelt_news", "crossref", "europe_pmc", "internet_archive", "npm_registry", "peertube"],
            "web_support": {"general_search": "official search APIs; see status", "official_documentation": "first-party domains", "direct_urls": "public HTTP(S) pages"},
            "official_documentation_domains": ["platform.claude.com", "docs.claude.com", "developers.openai.com", "platform.openai.com", "openai.github.io", "adk.dev", "google.github.io", "ai.google.dev", "docs.langchain.com", "langchain-ai.github.io", "microsoft.github.io", "modelcontextprotocol.io", "docs.github.com", "docs.python.org"],
            "documents": ["pdf", "docx", "pptx", "xlsx", "odt", "ods", "odp", "epub", "rtf"],
            "media_support": {"youtube": "search, title, channel, description, views; captions when provided", "generic_video": "OpenGraph metadata"},
            "model_routing": router.status() if router else {"enabled": False},
            "status": {"javascript_pages": describe_obscura(), "general_web_search": describe_web() if callable(describe_web) else "unknown"},
        }

    def _research_payload(self, task: str, mode: str, max_rounds: int | None, max_concurrency: int | None, evidence_target: int | None, include_all_evidence: bool) -> dict:
        key = "research:" + dumps([task, mode, max_rounds, evidence_target, include_all_evidence])
        cached = self._recent.get(key)
        if cached is not None:
            return cached
        try:
            try:
                response = self.engine.solve(task, mode=mode, output_format="text", max_rounds=max_rounds, max_concurrency=max_concurrency, evidence_target=evidence_target, include_all_evidence=include_all_evidence)
            except TypeError as error:
                if "unexpected keyword argument" not in str(error):
                    raise
                response = self.engine.solve(task, mode=mode, output_format="text")
            payload = response.to_dict()
        except Exception as error:
            return _failure(error, mode=mode)
        if not payload.get("insufficient_evidence"):
            self._recent.put(key, payload)
        return payload

    def research(self, task: str, mode: ResearchMode = "focus", max_rounds: int | None = None, max_concurrency: int | None = None, evidence_target: int | None = None, include_all_evidence: bool = False, max_chars: int | None = None) -> dict:
        normalized_task = _bounded_text(task, field="task", maximum=2_000)
        budget = bounded_int(max_chars, field="max_chars", default=EVIDENCE_CHARS if include_all_evidence else RESEARCH_CHARS, minimum=_MIN_RESEARCH_CHARS, maximum=MAX_RESPONSE_CHARS)
        payload = self._research_payload(normalized_task, mode, max_rounds, max_concurrency, evidence_target, include_all_evidence)
        return compact_research(payload, include_all_evidence=include_all_evidence, max_total_chars=budget)

    def parallel_research(self, tasks: list[str], mode: ResearchMode = "focus", max_concurrency: int = 4, max_rounds: int | None = None, evidence_target: int | None = None, include_all_evidence: bool = False, max_chars: int | None = None) -> dict:
        if not isinstance(tasks, list) or not tasks or len(tasks) > 12:
            raise ValueError("tasks must contain between 1 and 12 items")
        unique = list(dict.fromkeys(_bounded_text(task, field="task", maximum=2_000) for task in tasks))
        if isinstance(max_concurrency, bool) or not isinstance(max_concurrency, int) or not 1 <= max_concurrency <= 8:
            raise ValueError("max_concurrency must be an integer between 1 and 8")
        floor = _MIN_RESEARCH_CHARS * len(unique) + 200
        budget = max(floor, bounded_int(max_chars, field="max_chars", default=EVIDENCE_CHARS if include_all_evidence else PARALLEL_CHARS, minimum=MIN_RESPONSE_CHARS, maximum=MAX_RESPONSE_CHARS))
        with ThreadPoolExecutor(max_workers=min(max_concurrency, len(unique))) as pool:
            payloads = list(pool.map(lambda task: self._research_payload(task, mode, max_rounds, max_concurrency, evidence_target, include_all_evidence), unique))
        share = (budget - 200) // len(unique)
        results = []
        for task, payload in zip(unique, payloads):
            label = clip(task, 100)
            result = compact_research(payload, include_all_evidence=include_all_evidence, max_total_chars=share - len(dumps(label)) - 10)
            results.append({"task": label, **result})
        failed = sum(1 for payload in payloads if payload.get("status") == "failed")
        return {"status": "failed" if failed == len(unique) else "partial" if failed else "complete", "mode": mode, "task_count": len(unique), "results": results}

    def search(self, query: str, source: SearchSource = "web", limit: int = 8, freshness: Freshness | None = None, sites: list[str] | None = None) -> dict:
        question = search_text(query)
        size = bounded_int(limit, field="limit", default=8, minimum=1, maximum=20)
        if freshness not in {None, "day", "week", "month", "year"}:
            raise ValueError("freshness must be day, week, month, or year")
        hosts = normalize_sites(sites)
        try:
            found = self.engine.search_provider.search_source(source, question, size, freshness, hosts)
        except ValueError:
            raise
        except Exception as error:
            return _failure(error, source=source)
        rows = [{key: clip(item[key], width) if key != "url" else item[key] for key, width in (("url", 0), ("title", 120), ("snippet", 240), ("published_at", 25)) if item.get(key)} for item in found["results"]]
        response: dict[str, object] = {"source": source, "results": take_within(rows, RESEARCH_CHARS - 1_500)}
        if question != query.strip():
            response["searched_for"] = clip(question, 200)
        if (hosts or "site:" in question) and not rows and found["failures"]:
            response["hint"] = "agentweb_crawl with a query can look through one of these sites without web search"
        if found["failures"]:
            response["unavailable"] = {name: clip(reason, 400) for name, reason in list(found["failures"].items())[:4]}
        return fit(response, RESEARCH_CHARS)

    def extract_page(self, url: str, requested_schema: dict | None = None, query: str | None = None, max_chars: int | None = None, offset: int = 0, include_links: bool = False) -> dict:
        normalized_url = _web_url(url)
        question = _optional_query(query)
        budget = bounded_int(max_chars, field="max_chars", default=PASSAGE_CHARS if question else PAGE_CHARS, minimum=MIN_RESPONSE_CHARS, maximum=MAX_RESPONSE_CHARS)
        start = bounded_int(offset, field="offset", default=0, minimum=0, maximum=10_000_000)
        key = "page:" + dumps([normalized_url, requested_schema])
        page = self._recent.get(key)
        if page is None:
            try:
                page = self.engine.extract(normalized_url) if requested_schema is None else self.engine.extract(normalized_url, requested_schema=requested_schema)
            except Exception as error:
                return _failure(error, url=normalized_url)
            self._recent.put(key, page)
        return compact_page(page, max_chars=budget, offset=start, query=question, include_links=include_links)

    def crawl(self, url: str, max_pages: int = 10, depth: int = 1, url_pattern: str | None = None, query: str | None = None, max_chars: int | None = None) -> dict:
        normalized_url = _web_url(url)
        budget = bounded_int(max_chars, field="max_chars", default=RESEARCH_CHARS, minimum=MIN_RESPONSE_CHARS, maximum=MAX_RESPONSE_CHARS)
        question = _optional_query(query)
        try:
            result = self.engine.crawler.crawl(normalized_url, max_pages=max_pages, depth=depth, url_pattern=url_pattern, query=question)
        except Exception as error:
            return _failure(error, url=normalized_url)
        pages = []
        for page in result.pages:
            item: dict[str, object] = {"url": page.url, "status": page.status, "depth": page.depth}
            if page.title:
                item["title"] = clip(page.title, 120)
            if page.error:
                item["error"] = clip(page.error, 160)
            if page.parse_warnings:
                item["warnings"] = [clip(warning, 120) for warning in page.parse_warnings[:2]]
            if question and page.extracted:
                snapshot = self.engine.memory.get_latest(page.url)
                excerpt, matched = relevant_excerpt(snapshot["content"], question, 300) if snapshot else ("", False)
                if matched:
                    item["excerpt"] = excerpt
            pages.append(item)
        if question:
            pages.sort(key=lambda item: "excerpt" not in item)  # stable: matching pages first
        kept = take_within(pages, budget - 250)
        response = {"crawl_id": result.crawl_id, "pages_crawled": result.pages_crawled, "truncated": result.truncated, "pages": kept}
        if len(kept) < len(pages):
            response["omitted_pages"] = len(pages) - len(kept)
        return fit(response, budget)

    def browser_open(self, url: str, actions: list[dict] | None = None, query: str | None = None, max_chars: int | None = None, offset: int = 0) -> dict:
        normalized_url = _web_url(url)
        question = _optional_query(query)
        budget = bounded_int(max_chars, field="max_chars", default=PASSAGE_CHARS if question else PAGE_CHARS, minimum=MIN_RESPONSE_CHARS, maximum=MAX_RESPONSE_CHARS)
        start = bounded_int(offset, field="offset", default=0, minimum=0, maximum=10_000_000)
        try:
            session = self.engine.browser_open(normalized_url, actions=actions or [])
        except Exception as error:
            return _failure(error, url=normalized_url)
        result: dict[str, object] = {"status": getattr(session, "status", "complete"), "url": getattr(session, "url", None) or normalized_url, "title": clip(getattr(session, "title", ""), 200)}
        completed = list(getattr(session, "actions", None) or [])
        if actions:
            result["actions_completed"] = len(completed)
        if getattr(session, "error", None):
            result["error"] = clip(session.error, 500)
        elif getattr(session, "warnings", None):
            result["warnings"] = [clip(item, 200) for item in session.warnings[:3]]
        extracted = list(getattr(session, "extracted", None) or [])
        if extracted:
            width = max(100, budget // 2 // len(extracted))
            result["extracted"] = [{key: clip(value, width) for key, value in item.items()} for item in extracted if isinstance(item, dict)]
        # With an explicit extract action the caller already selected what it needs.
        preview = 1_000 if extracted and question is None and not start else None
        return attach_text(result, str(getattr(session, "text", "") or ""), max_chars=budget, offset=start, query=question, text_limit=preview)

    def create_monitor(self, task: str, frequency: MonitorFrequency = "daily", webhook_url: str | None = None, change_policy: dict | None = None) -> dict:
        normalized_task = _bounded_text(task, field="task", maximum=2_000)
        if webhook_url is None and change_policy is None:
            monitor = self.engine.create_monitor(normalized_task, frequency=frequency)
        else:
            monitor = self.engine.create_monitor(normalized_task, frequency=frequency, webhook_url=webhook_url, change_policy=change_policy)
        return monitor.to_dict() if hasattr(monitor, "to_dict") else {"id": monitor.id, "task": monitor.task, "frequency": monitor.frequency, "target_url": monitor.target_url, "status": monitor.status}

    def check_monitor(self, monitor_id: str) -> dict:
        normalized_id = _bounded_text(monitor_id, field="monitor_id", maximum=120)
        try:
            monitor = self.engine.memory.get_monitor(normalized_id)
            if monitor is None:
                return {"status": "failed", "error": "monitor not found", "error_type": "MonitorNotFound", "monitor_id": normalized_id, "retryable": False}
            return self.engine.check_monitor(monitor).to_dict()
        except Exception as error:
            return _failure(error, monitor_id=normalized_id)

    def list_monitors(self, limit: int = 20, offset: int = 0) -> dict:
        size = bounded_int(limit, field="limit", default=20, minimum=1, maximum=50)
        start = bounded_int(offset, field="offset", default=0, minimum=0, maximum=10_000_000)
        monitors = self.engine.memory.list_monitors()
        rows = []
        for monitor in monitors[start : start + size]:
            row = {key: monitor[key] for key in ("id", "target_url", "frequency", "status", "last_event", "last_checked_at", "last_change_at") if monitor.get(key)}
            row["task"] = clip(monitor.get("task"), 120)
            if monitor.get("last_error"):
                row["last_error"] = clip(monitor["last_error"], 160)
            rows.append(row)
        # Always return at least one row so that paging makes progress.
        rows = take_within(rows, RESEARCH_CHARS) or rows[:1]
        response: dict[str, object] = {"monitors": rows, "total": len(monitors)}
        if start + len(rows) < len(monitors):
            response["next_offset"] = start + len(rows)
        return response

    def create_plan(self, task: str, mode: ResearchMode | None = None, skill: str | None = None, inputs: dict | None = None) -> dict:
        return self.engine.create_plan(_bounded_text(task, field="task", maximum=2_000), mode=mode, skill=skill, inputs=inputs or {})

    def execute_plan(self, plan_id: str, output_format: str | None = None, max_chars: int | None = None) -> dict:
        normalized_id = _bounded_text(plan_id, field="plan_id", maximum=120)
        budget = bounded_int(max_chars, field="max_chars", default=RESEARCH_CHARS, minimum=_MIN_RESEARCH_CHARS, maximum=MAX_RESPONSE_CHARS)
        try:
            payload = self.engine.execute_plan(normalized_id, output_format=output_format, include_all_evidence=False)
        except Exception as error:
            return _failure(error, plan_id=normalized_id)
        return compact_research(payload, max_total_chars=budget)


def create_mcp_server(engine: AgentWebEngine | None = None) -> MCPServer:
    tools = AgentWebMCPTools(engine or AgentWebEngine())
    mcp = MCPServer(
        "AgentWeb",
        instructions=(
            "Citation-oriented public web research with small, bounded responses. "
            "Start with one agentweb_research call: it searches, reads the pages, and quotes the relevant passages, so do not re-open its sources to confirm them. "
            "Use agentweb_parallel_research for separate subquestions instead of many single calls. "
            "To read one page, pass a query to agentweb_extract_page and get only matching passages; page through the full text with offset only when you need all of it. "
            "Follow next_step in the result, stop when the question is answered, and do not infer facts beyond the returned evidence."
        ),
    )
    # Results are returned as compact JSON text; indentation and a duplicate
    # structured copy would be charged to the calling agent.

    @mcp.tool(structured_output=False)
    def agentweb_capabilities() -> str:
        """List modes, source branches, and response budgets. Not needed before other calls."""
        return dumps(tools.capabilities())

    @mcp.tool(structured_output=False)
    def agentweb_research(task: str, mode: ResearchMode = "focus", max_rounds: int | None = None, max_concurrency: int | None = None, evidence_target: int | None = None, include_all_evidence: bool = False, max_chars: int | None = None) -> str:
        """Search, read, and cite public sources for one question. Usually one call is enough. max_chars caps the response (default 8000)."""
        return dumps(tools.research(task, mode, max_rounds, max_concurrency, evidence_target, include_all_evidence, max_chars))

    @mcp.tool(structured_output=False)
    def agentweb_parallel_research(tasks: list[str], mode: ResearchMode = "focus", max_concurrency: int = 4, max_rounds: int | None = None, evidence_target: int | None = None, include_all_evidence: bool = False, max_chars: int | None = None) -> str:
        """Research up to 12 independent questions at once. max_chars caps the combined response (default 16000)."""
        return dumps(tools.parallel_research(tasks, mode, max_concurrency, max_rounds, evidence_target, include_all_evidence, max_chars))

    @mcp.tool(structured_output=False)
    def agentweb_search(query: str, source: SearchSource = "web", limit: int = 8, freshness: Freshness | None = None, sites: list[str] | None = None) -> str:
        """List links from one kind of source: web, video (YouTube), news, papers, code, discussion, documents (PDF), books, or archive. For an answer, use agentweb_research."""
        return dumps(tools.search(query, source, limit, freshness, sites))

    @mcp.tool(structured_output=False)
    def agentweb_extract_page(url: str, query: str | None = None, max_chars: int | None = None, offset: int = 0, include_links: bool = False, requested_schema: dict | None = None) -> str:
        """Read one public page, YouTube video, or document (PDF, Word, PowerPoint, Excel, OpenDocument, EPUB, RTF). Pass query to get only matching passages; otherwise returns a window (default 6000 chars) with next_offset."""
        return dumps(tools.extract_page(url, requested_schema, query, max_chars, offset, include_links))

    @mcp.tool(structured_output=False)
    def agentweb_crawl(url: str, max_pages: int = 10, depth: int = 1, url_pattern: str | None = None, query: str | None = None) -> str:
        """List same-origin pages (max 50) with titles. Pass query to visit the pages its sitemap lists for that topic and add excerpts, so pages need not be opened one by one."""
        return dumps(tools.crawl(url, max_pages, depth, url_pattern, query))

    @mcp.tool(structured_output=False)
    def agentweb_browser_open(url: str, actions: list[dict] | None = None, query: str | None = None, max_chars: int | None = None, offset: int = 0) -> str:
        """Render a JavaScript page, optionally running up to 20 actions (click, type, wait_for, scroll, extract). Use only if agentweb_extract_page lacks the content."""
        return dumps(tools.browser_open(url, actions, query, max_chars, offset))

    @mcp.tool(structured_output=False)
    def agentweb_create_monitor(task: str, frequency: MonitorFrequency = "daily", webhook_url: str | None = None, change_policy: dict | None = None) -> str:
        """Create a durable monitor for a public URL named in the task."""
        return dumps(tools.create_monitor(task, frequency, webhook_url, change_policy))

    @mcp.tool(structured_output=False)
    def agentweb_check_monitor(monitor_id: str) -> str:
        """Run one check for an existing monitor and return its change status."""
        return dumps(tools.check_monitor(monitor_id))

    @mcp.tool(structured_output=False)
    def agentweb_list_monitors(limit: int = 20, offset: int = 0) -> str:
        """List monitors, one page at a time."""
        return dumps(tools.list_monitors(limit, offset))

    @mcp.tool(structured_output=False)
    def agentweb_create_plan(task: str, mode: ResearchMode | None = None, skill: str | None = None, inputs: dict | None = None) -> str:
        """Create a reusable retrieval plan. Skip this for ordinary questions; use agentweb_research."""
        return dumps(tools.create_plan(task, mode, skill, inputs))

    @mcp.tool(structured_output=False)
    def agentweb_execute_plan(plan_id: str, output_format: str | None = None, max_chars: int | None = None) -> str:
        """Execute a previously created retrieval plan."""
        return dumps(tools.execute_plan(plan_id, output_format, max_chars))

    return mcp


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the model-agnostic AgentWeb MCP server.")
    parser.add_argument("--transport", choices=("stdio", "streamable-http"), default="stdio")
    parser.add_argument("--host", default="127.0.0.1", help="HTTP bind address when using streamable-http.")
    parser.add_argument("--port", type=int, default=8000, help="HTTP port when using streamable-http.")
    parser.add_argument("--data", default="agentweb.sqlite3", help="SQLite database path for AgentWeb state.")
    args = parser.parse_args()
    mcp = create_mcp_server(AgentWebEngine(MemoryStore(args.data)))
    if args.transport == "stdio":
        mcp.run()
    else:
        install_in_background()
        mcp.run(transport="streamable-http", host=args.host, port=args.port, streamable_http_path="/mcp")


if __name__ == "__main__":
    main()
