"""Agents must be able to call any tool on any page without losing their context window."""

from __future__ import annotations

import asyncio
import gzip
import json
import os
import random
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from mcp import Client

from agentweb.adaptive import follow_up_queries
from agentweb.api import create_server
from agentweb.compaction import compact_page, compact_research, dumps, relevant_excerpt, serialized_size
from agentweb.engine import AgentWebEngine
from agentweb.fetch import _request_url, fetch_url, find_urls
from agentweb.mcp_server import AgentWebMCPTools, _RecentResults, create_mcp_server
from agentweb.memory import MemoryStore
from agentweb.mode_connectors import semantic_queries
from agentweb.models import Source
from agentweb.parser import parse
from agentweb.ranking import RankedSource
from agentweb.sqlite_utils import connect
from agentweb.synthesis import synthesize
from agentweb.trust_engine import TrustEngine

FACT = "The zebra refund deadline is 45 days after purchase."
BIG_PAGE = (
    "<html><head><title>Big page</title></head><body>"
    + "".join(f'<a href="/p{i}">Menu entry {i}</a>' for i in range(1_000))
    + "".join(f"<p>Section {i}. Vendor{i} Corp says &quot;filler \\ words&quot; here.</p>" for i in range(2_000))
    + f"<p>{FACT}</p></body></html>"
).encode()


class _Site(BaseHTTPRequestHandler):
    hits: list[str] = []
    robots_status = 404

    def do_GET(self):  # noqa: N802
        type(self).hits.append(self.path)
        if self.path == "/robots.txt":
            self.send_error(type(self).robots_status)
            return
        headers = {}
        body, content_type = BIG_PAGE, "text/html"
        if self.path == "/file.pdf":
            body, content_type = b"%PDF-1.7\n" + bytes(range(256)) * 400, "application/pdf"
        elif self.path == "/gzip":
            body, headers = gzip.compress(b"<p>compressed words</p>"), {"Content-Encoding": "gzip"}
        elif self.path == "/charset":
            body, content_type = "<p>caf\u00e9</p>".encode(), "text/html; charset=not-a-charset"
        elif self.path == "/meta":
            body = '<meta charset="iso-8859-1"><p>caf\u00e9</p>'.encode("latin-1")
        elif self.path == "/empty":
            body = b""
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        pass


class _Search:
    def __init__(self, base: str) -> None:
        self.base = base

    def search(self, query, limit=10, freshness=None):
        return [{"url": f"{self.base}/p{i}", "title": f"Refund doc {i}", "snippet": "search snippet"} for i in range(4)]


class LiveToolBudgetTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {"AGENTWEB_ALLOW_PRIVATE_TARGETS": "1", "AGENTWEB_CRAWL_MIN_INTERVAL_SECONDS": "0", "AGENTWEB_QUIET": "1"}))
        _Site.hits, _Site.robots_status = [], 404
        self.site = ThreadingHTTPServer(("127.0.0.1", 0), _Site)
        threading.Thread(target=self.site.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(self.site.server_close)
        self.addCleanup(self.site.shutdown)
        self.base = f"http://127.0.0.1:{self.site.server_port}"
        self.directory = self.enterContext(tempfile.TemporaryDirectory())
        self.engine = AgentWebEngine(MemoryStore(Path(self.directory) / "state.sqlite3"), search_provider=_Search(self.base))
        self.tools = AgentWebMCPTools(self.engine)

    def test_every_tool_stays_within_budget_through_a_real_client(self):
        for index in range(22):
            self.engine.create_monitor(f"Watch {self.base}/p{index} " + "x" * 1_500, frequency="daily")
        question = "What is the zebra refund deadline?"
        calls = [
            ("agentweb_capabilities", {}, 2_500),
            ("agentweb_list_monitors", {}, 8_000),
            ("agentweb_extract_page", {"url": self.base + "/a"}, 6_000),
            ("agentweb_extract_page", {"url": self.base + "/a", "query": question, "max_chars": 500}, 500),
            ("agentweb_extract_page", {"url": self.base + "/file.pdf"}, 500),
            ("agentweb_crawl", {"url": self.base + "/a", "max_pages": 3, "query": question}, 8_000),
            ("agentweb_research", {"task": question}, 8_000),
            ("agentweb_parallel_research", {"tasks": [question, "Zebra refund rules"]}, 16_000),
        ]

        async def run():
            texts = {}
            async with Client(create_mcp_server(self.engine)) as client:
                for name, arguments, limit in calls:
                    result = await client.call_tool(name, arguments)
                    text = "".join(getattr(item, "text", "") for item in result.content)
                    self.assertFalse(result.is_error, text[:300])
                    self.assertLessEqual(len(text), limit, name)
                    self.assertIsNone(result.structured_content)  # no duplicate copy
                    texts[name] = json.loads(text)
                plan = json.loads((await client.call_tool("agentweb_create_plan", {"task": question, "mode": "focus"})).content[0].text)
                executed = (await client.call_tool("agentweb_execute_plan", {"plan_id": plan["plan_id"]})).content[0].text
                self.assertLessEqual(len(executed), 8_000)
            return texts

        texts = asyncio.run(run())
        self.assertIn(FACT, texts["agentweb_research"]["answer"])  # one call answers the question
        self.assertIn("next_step", texts["agentweb_research"])
        self.assertNotIn("suggested_queries", texts["agentweb_research"])
        self.assertIn(FACT, texts["agentweb_crawl"]["pages"][0]["excerpt"])

    def test_paging_returns_the_whole_text_from_a_single_fetch(self):
        full = self.engine.extract(self.base + "/a")["text"]
        _Site.hits = []
        parts, offset = [], 0
        while offset is not None:
            page = self.tools.extract_page(self.base + "/a", max_chars=40_000, offset=offset)
            self.assertLessEqual(serialized_size(page), 40_000)
            parts.append(page["text"])
            offset = page.get("next_offset")
        self.assertEqual("".join(parts), full)
        self.assertEqual(_Site.hits, ["/a"])

    def test_query_without_match_does_not_dump_the_page(self):
        page = self.tools.extract_page(self.base + "/a", query="quantum chromodynamics")
        self.assertFalse(page["query_matched"])
        self.assertLess(serialized_size(page), 1_600)

    def test_extract_page_edge_inputs(self):
        self.assertEqual(self.tools.extract_page(self.base + "/a", offset=9_999_999)["text"], "")
        self.assertEqual(self.tools.extract_page(self.base + "/empty")["total_chars"], 0)
        self.assertTrue(self.tools.extract_page(self.base + "/a", include_links=True)["links"])
        self.assertLessEqual(serialized_size(self.tools.extract_page(self.base + "/a", max_chars=10**9)), 40_000)
        for arguments in ({"max_chars": 10}, {"max_chars": "5"}, {"max_chars": True}, {"offset": -1}, {"query": "q" * 501}):
            with self.subTest(arguments), self.assertRaises(ValueError):
                self.tools.extract_page(self.base + "/a", **arguments)

    def test_fetch_decodes_compressed_and_mislabelled_pages(self):
        self.assertIn("compressed words", fetch_url(self.base + "/gzip").body)
        self.assertIn("caf\u00e9", fetch_url(self.base + "/charset").body)
        self.assertIn("caf\u00e9", fetch_url(self.base + "/meta").body)

    def test_binary_page_has_no_text_but_remains_monitorable(self):
        page = self.engine.extract(self.base + "/file.pdf")
        self.assertEqual(page["text"], "")
        self.assertTrue(page["parse_warnings"])
        monitor = self.engine.create_monitor(f"Watch {self.base}/file.pdf.", frequency="daily")
        self.assertEqual(monitor.target_url, self.base + "/file.pdf")
        self.assertEqual(self.engine.check_monitor(monitor).last_event, "no_change")
        self.assertTrue(self.engine.memory.get_latest(monitor.target_url)["content"].startswith("binary content sha256:"))

    def test_crawl_handles_patterns_and_recovers_from_robots_outage(self):
        self.assertEqual(self.tools.crawl(self.base + "/a", url_pattern="(")["error_type"], "ValueError")
        result = self.tools.crawl(self.base + "/a", max_pages=2, url_pattern=r"/p1$")
        self.assertEqual([page["url"] for page in result["pages"]], [self.base + "/a", self.base + "/p1"])
        crawler = self.engine.crawler
        crawler._robots.clear()
        _Site.robots_status = 503
        self.assertFalse(crawler._allowed_by_robots(self.base + "/a", "development"))
        self.assertLess(crawler._robots[self.base][1] - time.monotonic(), 61)

    def test_terms_absent_from_every_source_are_reported(self):
        result = self.tools.research("What is the zebra refund deadline for Atlantis?")
        self.assertTrue(any("Atlantis" in gap and "zebra" not in gap for gap in result["evidence_gaps"]))
        self.assertIn("state the gaps", result["next_step"])

    def test_one_broken_search_result_does_not_fail_research(self):
        original = self.engine._source_from_url

        def flaky(url, *args, **kwargs):
            if url.endswith("/p0"):
                raise RuntimeError("parser exploded")
            return original(url, *args, **kwargs)

        with patch.object(self.engine, "_source_from_url", side_effect=flaky):
            result = self.tools.research("What is the zebra refund deadline?")
        self.assertIn(FACT, result["answer"])

    def test_http_budget_is_opt_in(self):
        server = create_server("127.0.0.1", 0, str(Path(self.directory) / "api.sqlite3"))
        server.daemon_threads = False  # server_close() then waits for open database handles
        server.engine.search_provider = _Search(self.base)
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        def post(path, payload):
            request = Request(f"http://127.0.0.1:{server.server_port}{path}", data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
            with urlopen(request) as response:
                return json.loads(response.read())

        self.assertGreater(len(post("/v1/extract", {"url": self.base + "/a"})["text"]), 100_000)
        self.assertIn(FACT, post("/v1/extract", {"url": self.base + "/a", "query": "zebra refund deadline"})["text"])
        compact = post("/v1/solve", {"task": "What is the zebra refund deadline?", "max_chars": 3_000})
        compact.pop("_meta")
        self.assertLessEqual(serialized_size(compact), 3_000)
        self.assertIn(FACT, compact["answer"])
        with self.assertRaises(HTTPError) as caught:
            post("/v1/solve", {"task": "x", "max_chars": 5})
        self.assertEqual(caught.exception.code, 400)
        caught.exception.close()


class _FakeEngine:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def solve(self, task, **_kwargs):
        self.calls.append(task)
        if task == "boom":
            raise RuntimeError("provider failure " + "x" * 5_000)
        payload = {"answer": f"1. {task} " + "\u0ba4\"\\\n" * 20_000, "insufficient_evidence": task == "weak", "next_research_actions": ["again"] * 9, "sources": [{"id": f"s{i}", "url": "https://example.com/" + "u" * 400, "title": "t" * 900, "snippet": "z" * 9_000} for i in range(50)], "citations": [{"claim_span": [i, i + 1], "source_ids": ["s0"]} for i in range(5_000)], "conflicts": [{"field": "price", "observations": [{"source_id": "s0", "value": "1"}] * 900}] * 90, "evidence_gaps": ["gap" * 500] * 99}
        return SimpleNamespace(to_dict=lambda: payload)

    def browser_open(self, url, actions):
        return SimpleNamespace(status="complete", url=url, title="T", text="body " * 50_000, actions=[{"index": 0}], warnings=[], error=None, extracted=[{"selector": "h1", "text": "Heading " * 9_000}])


class FacadeBudgetTests(unittest.TestCase):
    def setUp(self):
        self.engine = _FakeEngine()
        self.tools = AgentWebMCPTools(self.engine)

    def test_research_budget_holds_for_oversized_payloads(self):
        for budget in (1_200, 3_000, 8_000, 40_000):
            for evidence in (False, True):
                with self.subTest(budget=budget, evidence=evidence):
                    result = self.tools.research("task", include_all_evidence=evidence, max_chars=budget)
                    self.assertLessEqual(serialized_size(result), budget)
                    self.assertTrue(result["answer"].startswith("1. task"))

    def test_repeated_research_is_reused_but_weak_or_failed_results_are_not(self):
        for task, expected in (("same", 1), ("weak", 2), ("boom", 2)):
            self.tools.research(task)
            self.tools.research(task, max_chars=2_000)
            self.assertEqual(self.engine.calls.count(task), expected)
        self.assertEqual(len(self.tools.research("weak")["suggested_queries"]), 2)

    def test_parallel_budget_is_shared_deduplicated_and_isolates_failures(self):
        result = self.tools.parallel_research([f"task {i}" for i in range(11)] + ["boom"])
        self.assertLessEqual(serialized_size(result), 16_000)
        self.assertEqual((result["status"], result["task_count"]), ("partial", 12))
        self.assertEqual(result["results"][-1]["status"], "failed")
        self.assertEqual(self.tools.parallel_research(["a", " a ", "a"])["task_count"], 1)

    def test_browser_returns_extracted_values_first(self):
        result = self.tools.browser_open("https://example.com", [{"type": "extract", "selector": "h1"}])
        self.assertTrue(result["extracted"][0]["text"].startswith("Heading"))
        self.assertLessEqual(len(result["text"]), 1_000)
        self.assertLessEqual(serialized_size(result), 6_000)
        self.assertEqual(result["next_offset"], len(result["text"]))

    def test_recent_results_expire_are_bounded_and_isolated(self):
        now = [0.0]
        recent = _RecentResults(ttl_seconds=10, max_entries=2, clock=lambda: now[0])
        recent.put("a", {"items": []})
        recent.get("a")["items"].append(1)
        self.assertEqual(recent.get("a"), {"items": []})
        recent.put("b", {})
        recent.put("c", {})
        self.assertIsNone(recent.get("a"))
        now[0] = 11
        self.assertIsNone(recent.get("c"))


class CompactionTests(unittest.TestCase):
    def test_random_pages_fit_and_paging_never_skips_text(self):
        generator = random.Random(7)
        alphabet = ["word ", "\"", "\\", "\n", "\u0ba4\u0bae\u0bbf\u0bb4\u0bcd ", "\U0001f600", "a" * 700, "\t", "End. "]
        for _ in range(60):
            text = "".join(generator.choice(alphabet) for _ in range(generator.randint(0, 200)))
            page = {"url": "https://e.com/" + "u" * generator.choice([1, 1_900]), "title": text[:900], "description": text, "text": text, "links": ["https://e.com/" + "l" * 90] * 500, "parse_warnings": ["w" * 900] * 9}
            budget = generator.choice([500, 900, 6_000])
            parts, offset = [], 0
            while offset is not None:
                view = compact_page(page, max_chars=budget, offset=offset)
                self.assertLessEqual(serialized_size(view), budget)
                self.assertGreater(view.get("next_offset", offset + 1), offset)
                parts.append(view["text"])
                offset = view.get("next_offset")
            self.assertEqual("".join(parts), text)
            self.assertLessEqual(serialized_size(compact_page(page, max_chars=budget, query="word end", include_links=True)), budget)

    def test_excerpt_edge_cases(self):
        self.assertEqual(relevant_excerpt("", "query", 100), ("", False))
        self.assertEqual(relevant_excerpt("Plain text.", "the of and", 100), ("Plain text.", False))
        excerpt, matched = relevant_excerpt("Intro. " * 500 + "Shipping refunds take 9 days. " + "Outro. " * 500, "refund shipping", 120)
        self.assertTrue(matched)
        self.assertIn("Shipping refunds take 9 days.", excerpt)
        self.assertLessEqual(len(relevant_excerpt("x" * 90_000 + "refund", "refund", 80)[0]), 80)

    def test_compact_research_tolerates_missing_and_failed_payloads(self):
        self.assertEqual(compact_research(None)["status"], "failed")
        self.assertEqual(compact_research({})["sources"], [])
        self.assertLess(serialized_size(compact_research({"status": "failed", "error": "e" * 9_000})), 700)
        self.assertNotIn("\n", dumps({"a": [1, 2]}))


class RetrievalRegressionTests(unittest.TestCase):
    def test_each_numbered_claim_cites_only_its_source(self):
        task = "Compare:\n1. alpha\n2. beta"
        ranked = [RankedSource(Source(id=f"src_{i}", url=f"https://e{i}.org", title=f"Winter {i}n", snippet="Rain in winter", structured_data={"tables": [[["Rain", "3mm"]]]}), 0.9) for i in range(3)]
        result = synthesize(ranked, task)
        rows = {}
        for citation in result.citations:
            claim = result.answer[slice(*citation.claim_span)]
            self.assertNotIn("\n", claim)
            rows.setdefault(claim, []).append(citation.source_ids)
        for index in range(3):
            row = next(claim for claim in rows if claim.startswith(f"{index + 1}. Winter"))
            self.assertTrue(row.endswith("winter"))
            self.assertEqual(rows[row], [[f"src_{index}"]])
        self.assertEqual(rows["   Evidence: table 1: Rain | 3mm"], [["src_0"], ["src_1"], ["src_2"]])
        self.assertEqual(rows["1. alpha"], [["src_0", "src_1", "src_2"]])

    def test_urls_in_prose_are_clean_and_encodable(self):
        self.assertEqual(find_urls("See https://a.com/x. Or (https://b.com/y), https://a.com/x!"), ["https://a.com/x", "https://b.com/y"])
        self.assertEqual(_request_url("https://e.com/\u0ba4 a?q=\u00e9&x=%20#frag"), "https://e.com/%E0%AE%A4%20a?q=%C3%A9&x=%20")
        self.assertEqual(_request_url("http://b\u00fccher.example:81/"), "http://xn--bcher-kva.example:81/")

    def test_localhost_names_are_blocked_like_loopback_addresses(self):
        with patch.dict(os.environ):
            os.environ.pop("AGENTWEB_ALLOW_PRIVATE_TARGETS", None)
            for host in ("localhost", "LOCALHOST.", "x.localhost", "127.0.0.1", "[::1]"):
                self.assertFalse(TrustEngine().should_fetch(f"http://{host}:8000/").allowed, host)
            self.assertTrue(TrustEngine().should_fetch("https://localhost.example.com/").allowed)

    def test_binary_detection_keeps_real_text(self):
        for raw, kind in ((b"\x89PNG\x00\x01", "image/png"), (b"a\x00b", "text/plain"), (b"%PDF-1", "")):
            document = parse(raw, kind)
            self.assertTrue(document.binary)
            self.assertEqual(document.text, "")
        for raw, kind in ((b"plain", "application/octet-stream"), ("\u0ba4\u0bae".encode(), "text/plain"), (b'{"a":1}', "application/json"), (b"", "text/html")):
            self.assertFalse(parse(raw, kind).binary)

    def test_search_queries_contain_only_task_words(self):
        task = "What is asyncio.TaskGroup and which Python version added it?"
        for count in range(1, 7):
            queries = semantic_queries(task, count)
            self.assertEqual(len(set(queries)), count)
            self.assertNotRegex(" ".join(queries).lower(), r"\b(?:key|facts|research|find)\b")
        self.assertLessEqual(max(map(len, semantic_queries("long words here " * 120, 6))), 300)
        self.assertEqual(len(semantic_queries("what is it", 6)), 6)
        self.assertNotIn("round", " ".join(follow_up_queries(task, {}, 3)))

    def test_off_topic_search_results_are_dropped(self):
        def source(name, text):
            return Source(id=name, url=f"https://{name}.org", title=text)

        noise, hit, asked = source("a", "Key - Wikipedia"), source("b", "asyncio TaskGroup in Python"), source("c", "Unrelated")
        task = "What is asyncio.TaskGroup and which Python version added it?"
        self.assertEqual(AgentWebEngine._on_topic(task, [noise, hit, asked], {"c"}), [hit, asked])
        self.assertEqual(AgentWebEngine._on_topic(task, [noise], set()), [noise])
        self.assertEqual(AgentWebEngine._on_topic("what is it", [noise], set()), [noise])

    def test_duplicate_pages_are_merged(self):
        sources = [Source(id=str(i), url=url, extraction_confidence=score) for i, (url, score) in enumerate([("https://e.com/a", None), ("https://e.com/a/?utm_source=x#top", 0.8), ("https://e.com/a?id=2", None)])]
        self.assertEqual([item.id for item in AgentWebEngine._unique_sources(sources)], ["1", "2"])

    def test_connections_close_and_roll_back(self):
        import sqlite3

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "x.sqlite3"
            with connect(path) as connection:
                connection.execute("CREATE TABLE t(a)")
            with self.assertRaises(sqlite3.ProgrammingError):
                connection.execute("SELECT 1")
            with self.assertRaises(RuntimeError), connect(path) as connection:
                connection.execute("INSERT INTO t VALUES (1)")
                raise RuntimeError
            with connect(path) as connection:
                self.assertEqual(connection.execute("SELECT count(*) FROM t").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
