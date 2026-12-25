"""Obscura rendering, private-address protection, and the behaviour around both."""

import hashlib
import io
import os
import socket
import subprocess
import tarfile
import tempfile
import threading
import time
import unittest
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import Mock, patch

from agentweb import obscura
from agentweb.adaptive import ResearchPolicy, evidence_state, should_continue
from agentweb.browser import BrowserEngine, BrowserPolicyError, BrowserSession
from agentweb.compaction import compact_page
from agentweb.engine import AgentWebEngine
from agentweb.errors import BrowserActionError, BrowserTimeoutError, BrowserUnavailableError
from agentweb.fetch import FetchResult, fetch_url
from agentweb.memory import MemoryStore
from agentweb.mode_connectors import BranchSearchProvider, stack_exchange_page
from agentweb.models import Source
from agentweb.redaction import redact_text, redact_url
from agentweb.trust_engine import is_private_address
from agentweb.web_search import TinyFishProvider, build_web_chain

SHELL = "<html><head><title>App</title></head><body><div id='root'></div><script>" + "/* bundle */" * 200 + "document.getElementById('root').innerHTML='<main><p>'+'Rendered by a script. '.repeat(20)+'</p></main>'</script></body></html>"
PAGES = {
    "/app": SHELL,
    "/late": "<html><body><p id='a'></p><script>setTimeout(()=>{document.getElementById('a').textContent='Arrived late. '.repeat(30)},1500)</script></body></html>",
    "/file": "<html><body><p id='a'>none</p><script>fetch('file:///etc/passwd').then(r=>r.text()).then(t=>{document.getElementById('a').textContent='LEAK'+t.length}).catch(()=>{document.getElementById('a').textContent='refused'})</script></body></html>",
    "/loop": "<html><body><script>while(true){}</script></body></html>",
}


class Pages(BaseHTTPRequestHandler):
    agents: list[str] = []

    def do_GET(self):
        self.agents.append(self.headers.get("User-Agent", ""))
        body = PAGES.get(self.path, "").encode()
        self.send_response(200 if body else 404)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class LocalPages(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {"AGENTWEB_ALLOW_PRIVATE_TARGETS": "1", "AGENTWEB_QUIET": "1"}))
        server = ThreadingHTTPServer(("127.0.0.1", 0), Pages)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{server.server_port}"


@unittest.skipUnless(obscura.find_obscura(), "Obscura is not installed")
class ObscuraTests(LocalPages):
    def test_extract_reads_a_page_built_by_a_script(self):
        with tempfile.TemporaryDirectory() as folder:
            engine = AgentWebEngine(MemoryStore(Path(folder) / "a.sqlite3"))
            page = engine.extract(self.base + "/app")
        self.assertIn("Rendered by a script.", page["text"])
        self.assertNotIn("bundle", page["text"])
        self.assertTrue(any("rendered in a browser" in warning for warning in page["parse_warnings"]))

    def test_requests_name_agentweb(self):
        Pages.agents.clear()
        obscura.render_page(obscura.find_obscura(), self.base + "/app")
        self.assertTrue(Pages.agents and all(agent.startswith("AgentWeb/") for agent in Pages.agents), Pages.agents)

    def test_content_that_arrives_late_is_read(self):
        self.assertIn("Arrived late.", obscura.render_page(obscura.find_obscura(), self.base + "/late")["html"])

    def test_page_cannot_read_local_files(self):
        self.assertNotRegex(obscura.render_page(obscura.find_obscura(), self.base + "/file")["html"], r"LEAK\d")

    def test_endless_script_is_stopped(self):
        started = time.monotonic()
        with self.assertRaises((BrowserTimeoutError, BrowserActionError)):
            obscura.render_page(obscura.find_obscura(), self.base + "/loop", timeout=2)
        self.assertLess(time.monotonic() - started, 13)

    def test_private_address_is_refused_by_obscura_itself(self):
        with patch.dict(os.environ, {"AGENTWEB_ALLOW_PRIVATE_TARGETS": "0"}), self.assertRaises(BrowserActionError):
            obscura.render_page(obscura.find_obscura(), self.base + "/app")


class BrowserChoiceTests(LocalPages):
    def setUp(self):
        super().setUp()
        self.engine = BrowserEngine(process_workers=0)
        self.chromium = self.enterContext(patch.object(BrowserEngine, "_open_with_chromium", return_value=BrowserSession("s", self.base, "complete", text="chromium")))

    def test_reading_uses_obscura_and_interaction_uses_chromium(self):
        page = {"url": self.base + "/app", "title": "T", "html": "<main><p>" + "long text " * 1_000 + "</p></main>"}
        with patch("agentweb.obscura.find_obscura", return_value="obscura"), patch("agentweb.obscura.render_page", return_value=page) as render:
            self.assertGreater(len(self.engine.open(self.base + "/app").text), 9_000)
            self.chromium.assert_not_called()
            for options in ({"actions": [{"type": "extract"}]}, {"credential": {"username": "u", "secret": "s"}}, {"storage_state": {}}):
                self.assertEqual(self.engine.open(self.base + "/app", **options).text, "chromium")
            render.assert_called_once()

    def test_failure_falls_back_and_keeps_the_first_error_without_chromium(self):
        with patch("agentweb.obscura.find_obscura", return_value="obscura"), patch("agentweb.obscura.render_page", side_effect=BrowserActionError("not readable")):
            self.assertEqual(self.engine.open(self.base).text, "chromium")
            self.chromium.side_effect = BrowserUnavailableError("none")
            with self.assertRaisesRegex(BrowserActionError, "not readable"):
                self.engine.open(self.base)

    def test_timeout_is_not_repeated_in_chromium(self):
        with patch("agentweb.obscura.find_obscura", return_value="obscura"), patch("agentweb.obscura.render_page", side_effect=BrowserTimeoutError("too slow")), self.assertRaises(BrowserTimeoutError):
            self.engine.open(self.base)
        self.chromium.assert_not_called()

    def test_forbidden_final_address_is_not_retried(self):
        page = {"url": "file:///etc/passwd", "title": "", "html": "x"}
        with patch("agentweb.obscura.find_obscura", return_value="obscura"), patch("agentweb.obscura.render_page", return_value=page), self.assertRaises(BrowserPolicyError):
            self.engine.open(self.base)
        self.chromium.assert_not_called()

    def test_program_gets_no_secrets(self):
        with patch.dict(os.environ, {"TAVILY_API_KEY": "hidden", "AGENTWEB_API_KEY": "hidden"}), patch("agentweb.obscura.subprocess.run", return_value=subprocess.CompletedProcess([], 0, b'{"url":"https://a.example/","html":"x","size":900}', b"")) as run:
            obscura.render_page("obscura", "https://a.example/")
        self.assertNotIn("hidden", run.call_args.kwargs["env"].values())
        self.assertNotIn("--stealth", run.call_args.args[0])


class InstallTests(unittest.TestCase):
    def archive(self, name: str) -> bytes:
        buffer = io.BytesIO()
        files = {"obscura.exe" if os.name == "nt" else "obscura": b"program", "../escape": b"bad", "notes.txt": b"other"}
        if name.endswith(".zip"):
            with zipfile.ZipFile(buffer, "w") as archive:
                for path, content in files.items():
                    archive.writestr(path, content)
        else:
            with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
                for path, content in files.items():
                    entry = tarfile.TarInfo(path)
                    entry.size = len(content)
                    archive.addfile(entry, io.BytesIO(content))
        return buffer.getvalue()

    def test_only_a_verified_program_is_installed(self):
        name = "x.zip" if os.name == "nt" else "x.tar.gz"
        content = self.archive(name)
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "obscura"
            self.enterContext(patch.object(obscura, "_open_release", side_effect=lambda url: io.BytesIO(content)))
            with patch.object(obscura, "_build", return_value=(name, "0" * 64)), self.assertRaisesRegex(RuntimeError, "checksum"):
                obscura.install(target)
            self.assertFalse(target.exists())
            with patch.object(obscura, "_build", return_value=(name, hashlib.sha256(content).hexdigest())):
                executable = obscura.install(target)
            self.assertEqual(executable.read_bytes(), b"program")
            self.assertEqual([path.name for path in Path(folder).rglob("*") if path.is_file()], [executable.name])

    def test_hosted_server_installs_a_missing_program_in_the_background(self):
        with tempfile.TemporaryDirectory() as folder:
            program = Path(folder) / "program"
            program.write_bytes(b"x")
            self.enterContext(patch.object(obscura, "_runtime_executable", None))
            self.enterContext(patch.object(obscura, "_install_problem", None))
            self.enterContext(patch.object(obscura, "install_directory", return_value=Path(folder) / "none"))
            self.enterContext(patch.object(obscura.shutil, "which", return_value=None))
            self.enterContext(patch.dict(os.environ, {"RENDER": "", "AGENTWEB_OBSCURA_AUTOINSTALL": "0", "AGENTWEB_OBSCURA_PATH": ""}))
            with patch.object(obscura, "install") as install:
                self.assertIsNone(obscura.install_in_background())
                os.environ.pop("AGENTWEB_OBSCURA_AUTOINSTALL")
                self.assertIsNone(obscura.install_in_background())
                install.assert_not_called()
                self.assertEqual(obscura.describe(), "not installed")
                os.environ["RENDER"] = "true"
                install.side_effect = OSError("no network")
                obscura.install_in_background().join(10)
                self.assertIn("no network", obscura.describe())
                install.side_effect = [PermissionError("read-only"), program]
                obscura.install_in_background().join(10)
                self.assertEqual((obscura.find_obscura(), obscura.describe()), (str(program), "available"))
                self.assertIsNone(obscura.install_in_background())

    def test_can_be_turned_off(self):
        with patch.dict(os.environ, {"AGENTWEB_OBSCURA": "0"}):
            self.assertIsNone(obscura.find_obscura())


class PrivateAddressTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {"AGENTWEB_ALLOW_PRIVATE_TARGETS": "0"}))
        self.enterContext(patch("agentweb.trust_engine.socket.getaddrinfo", return_value=[(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 80))]))

    def test_public_name_of_a_private_address_is_refused_once(self):
        with patch("agentweb.fetch.socket.create_connection") as connect:
            for scheme in ("http", "https"):
                result = fetch_url(f"{scheme}://public-name.example/")
                self.assertTrue(result.blocked, result.error)
                self.assertIn("private", result.error)
        connect.assert_not_called()

    def test_browsers_do_not_start(self):
        with patch.object(BrowserEngine, "_open_with_chromium") as chromium, patch("agentweb.obscura.render_page") as render, self.assertRaises(BrowserPolicyError):
            BrowserEngine(process_workers=0).open("http://public-name.example/")
        chromium.assert_not_called()
        render.assert_not_called()

    def test_address_classes(self):
        for address in ("127.0.0.1", "10.1.2.3", "169.254.169.254", "100.100.100.200", "0.0.0.0", "::1", "fe80::1%eth0", "::ffff:10.0.0.1", "224.0.0.1"):
            self.assertTrue(is_private_address(address), address)
        for address in ("8.8.8.8", "2606:4700::1111"):
            self.assertFalse(is_private_address(address), address)


class RedactionTests(unittest.TestCase):
    def test_malformed_url_does_not_recurse(self):
        self.assertIn("http://[bad", redact_text("see http://[bad now"))
        self.assertNotIn("hunter2", redact_url("http://[bad?password=hunter2"))

    def test_page_text_is_not_shortened_but_secrets_are_removed(self):
        text = "word " * 1_000 + "password=hunter2"
        cleaned = BrowserEngine._scrub(text, {"username": "word-user", "secret": "s3cret"})
        self.assertGreater(len(cleaned), 4_900)
        self.assertNotIn("hunter2", cleaned)
        self.assertEqual(len(redact_text(text)), 2_000)


class PageFetchTests(unittest.TestCase):
    def test_slow_page_keeps_its_snippet(self):
        release = threading.Event()
        self.addCleanup(release.set)
        sources = [Source(id=str(number), url=f"https://{number}.example/", title="", snippet="s", trust_score=0.5) for number in range(5)]

        def fetch(source):
            if source.id == "2":
                release.wait(20)
            return source, source

        started = time.monotonic()
        results = AgentWebEngine._fetch_most(fetch, sources, 5, patience_seconds=0.2)
        self.assertLess(time.monotonic() - started, 5)
        self.assertEqual([source.id for source, _ in results], ["0", "1", "2", "3", "4"])
        self.assertIsNone(results[2][1])
        self.assertEqual(sum(fetched is not None for _, fetched in results), 4)

    def test_refused_pages_do_not_prolong_the_wait_and_slow_ones_have_a_limit(self):
        release = threading.Event()
        self.addCleanup(release.set)
        sources = [Source(id=str(number), url=f"https://{number}.example/", title="", snippet="s", trust_score=0.5) for number in range(3)]
        started = time.monotonic()
        results = AgentWebEngine._fetch_most(lambda item: (item, None) if item.id != "0" else (release.wait(20), (item, item))[1], sources, 3, patience_seconds=0.1, limit_seconds=15)
        self.assertEqual([fetched for _, fetched in results], [None] * 3)
        AgentWebEngine._fetch_most(lambda item: (release.wait(20), (item, item))[1], sources, 3, patience_seconds=0.1, limit_seconds=0.3)
        self.assertLess(time.monotonic() - started, 8)

    def test_waits_while_most_pages_are_missing(self):
        source = Source(id="1", url="https://1.example/", title="", snippet="s", trust_score=0.5)
        results = AgentWebEngine._fetch_most(lambda item: (time.sleep(0.4), (item, item))[1], [source], 1, patience_seconds=0.05)
        self.assertIsNotNone(results[0][1])


class SearchPatienceTests(unittest.TestCase):
    def search(self, web_results: int) -> tuple[float, int]:
        release = threading.Event()
        self.addCleanup(release.set)

        class Primary:
            def search(self, query, limit, freshness=None):
                return [{"url": f"https://{number}.example/", "title": "t", "snippet": "s"} for number in range(web_results)]

        class Slow:
            name = "slow_source"

            def search(self, query, limit=5, freshness=None):
                release.wait(1.5)
                return [{"url": "https://slow.example/", "title": "t", "snippet": "s"}]

        provider = BranchSearchProvider(Primary(), {"focus": [Slow()]})
        provider.patience_seconds = 0.2
        started = time.monotonic()
        found = provider.search_many(["q"], "focus", limit=10)
        return time.monotonic() - started, len(found)

    def test_web_results_end_the_wait_for_slow_sources(self):
        elapsed, found = self.search(5)
        self.assertLess(elapsed, 1.4)
        self.assertEqual(found, 5)

    def test_few_web_results_wait_for_the_other_sources(self):
        self.assertEqual(self.search(2)[1], 3)


class StackExchangePageTests(unittest.TestCase):
    QUESTION = {"items": [{"question_id": 5, "title": "Why &lt;b&gt; tags?", "score": 7, "answer_count": 1, "body": "<p>I wonder.</p>", "owner": {"display_name": "Ann"}}]}
    ANSWERS = {"items": [{"question_id": 5, "score": 9, "is_accepted": True, "body": "<p>Because.</p><pre><code>if x:\n    go()</code></pre>", "owner": {"display_name": "Bo"}}]}

    def test_refused_question_is_read_through_the_api(self):
        refused = FetchResult(url="u", status=403, content_type="", body="", error="HTTP Error 403: Forbidden")
        with tempfile.TemporaryDirectory() as folder:
            engine = AgentWebEngine(MemoryStore(Path(folder) / "a.sqlite3"))
            with patch("agentweb.engine.fetch_url", return_value=refused), patch("agentweb.mode_connectors._json_get", side_effect=[self.QUESTION, self.ANSWERS]) as get:
                page = engine.extract("https://unix.stackexchange.com/questions/5/why")
        self.assertIn("site=unix", get.call_args.args[0])
        self.assertEqual(page["title"], "Why <b> tags?")
        self.assertIn("Answer by Bo, score 9, accepted", page["text"])
        self.assertIn("if x:\n    go()", page["text"])

    def test_other_pages_and_api_failures_keep_the_refusal(self):
        with patch("agentweb.mode_connectors._json_get") as get:
            for url in ("https://stackoverflow.com/tags", "https://example.com/questions/5", "https://notstackoverflow.com/questions/5"):
                self.assertIsNone(stack_exchange_page(url), url)
        get.assert_not_called()
        refused = FetchResult(url="u", status=403, content_type="", body="", error="HTTP Error 403: Forbidden")
        with tempfile.TemporaryDirectory() as folder:
            engine = AgentWebEngine(MemoryStore(Path(folder) / "a.sqlite3"))
            with patch("agentweb.engine.fetch_url", return_value=refused), patch("agentweb.mode_connectors._json_get", side_effect=OSError("down")), self.assertRaisesRegex(RuntimeError, "403"):
                engine.extract("https://stackoverflow.com/questions/5")


class SmallBudgetTests(unittest.TestCase):
    def test_reason_for_missing_text_survives_a_small_budget(self):
        page = {"url": "https://a.example/" + "x" * 80, "status": 200, "title": "T", "parse_warnings": ["page needs JavaScript and could not be rendered: " + "y" * 150], "text": "Menu"}
        result = compact_page(page, max_chars=500)
        self.assertIn("needs JavaScript", result["parse_warnings"][0])
        self.assertEqual(result["text"], "Menu")


class RedditTests(unittest.TestCase):
    def test_reddit_points_to_search_without_waiting_for_a_browser(self):
        shell = b"<html><title>Reddit</title><script>" + b"x" * 2_000 + b"</script><body></body></html>"
        for status, body, error in ((200, shell, None), (403, b"", "HTTP 403")):
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
                engine = AgentWebEngine(MemoryStore(str(Path(folder) / "a.db")))
                engine.browser = Mock()
                url = "https://www.reddit.com/r/Python/"
                result = FetchResult(url, status, "text/html", body.decode(), error)
                with patch.object(engine, "_fetch_page", return_value=result):
                    if error:
                        with self.assertRaisesRegex(RuntimeError, "agentweb_search with sites"):
                            engine.extract(url)
                    else:
                        self.assertIn("agentweb_search with sites", " ".join(engine.extract(url)["parse_warnings"]))
                engine.browser.open.assert_not_called()
        self.assertFalse(AgentWebEngine._is_reddit("https://notreddit.com/"))


class ServerStatusTests(unittest.TestCase):
    def test_capabilities_report_what_the_server_lacks(self):
        from types import SimpleNamespace

        from agentweb.mcp_server import AgentWebMCPTools
        from agentweb.web_search import KEYLESS_NOTE, TavilyProvider, WebSearchChain
        for keys, expected in (([None], KEYLESS_NOTE), (["key"], "available"), (["key", None], "available")):
            chain = WebSearchChain([TavilyProvider(key) if key else TavilyProvider() for key in keys])
            engine = SimpleNamespace(search_provider=BranchSearchProvider(chain))
            with patch("agentweb.mcp_server.describe_obscura", return_value="not installed"):
                status = AgentWebMCPTools(engine).capabilities()["status"]
            self.assertEqual(status, {"javascript_pages": "not installed", "general_web_search": expected})


class StopRuleTests(unittest.TestCase):
    def test_a_direct_answer_ends_a_long_search(self):
        state = {"source_count": 3, "direct_host_count": 1, "missing_families": ["knowledge"], "score": 0.3}
        for elapsed, expected in ((3, True), (10, False)):
            self.assertEqual(should_continue(ResearchPolicy.for_mode("focus"), state, round_number=1, elapsed_seconds=elapsed, tried_queries=1)[0], expected)

    def test_independent_direct_answers_end_the_search(self):
        def state(hosts, task="What is the maximum size of a DynamoDB item?"):
            return evidence_state(task, [Source(id=host, url=f"https://{host}/x", title="DynamoDB item size", snippet="The maximum size of an item is 400 KB.", trust_score=0.5) for host in hosts])

        for mode, hosts, expected in (("focus", ["a.example", "b.example", "c.example"], False), ("focus", ["a.example", "www.a.example", "b.example"], True), ("dive", ["a.example", "b.example", "c.example"], True)):
            self.assertEqual(should_continue(ResearchPolicy.for_mode(mode), state(hosts), round_number=1, elapsed_seconds=1, tried_queries=1)[0], expected, (mode, hosts))


class MissingSearchEngineTests(unittest.TestCase):
    def solve(self, status, snippet):
        class Provider:
            calls = 0

            def search_many(self, queries, mode, limit=10, freshness=None):
                Provider.calls += 1
                return [{"url": f"https://{Provider.calls}.invalid/python", "title": "Python", "snippet": snippet}]

            def web_status(self):
                return status

        with tempfile.TemporaryDirectory() as folder, patch("agentweb.engine.fetch_url", return_value=FetchResult(url="u", status=404, content_type="", body="", error="gone")):
            engine = AgentWebEngine(MemoryStore(Path(folder) / "a.sqlite3"))
            engine.search_provider = Provider()
            return engine.solve("Which Python version removed distutils?", mode="focus")

    def test_unrelated_sources_are_not_presented_as_an_answer(self):
        response = self.solve("general web search is limited", "Python for S60 was a version for phones.")
        self.assertTrue(response.insufficient_evidence)
        self.assertIn("probably do not answer", response.answer)
        self.assertEqual(response.stop_reason, "general_web_search_unavailable")
        self.assertEqual(len(response.research_trace["waves"]), 2)

    def test_answers_and_working_search_are_unchanged(self):
        response = self.solve("general web search is limited", "Python version 3.12 removed distutils.")
        self.assertFalse(response.insufficient_evidence)
        self.assertIn("Check that these sources", response.answer)
        self.assertNotIn("web search was unavailable", self.solve(None, "Python for S60 was a version for phones.").answer)


class TinyFishTests(unittest.TestCase):
    def test_request_and_rows(self):
        reply = {"results": [{"url": "https://a.example/x", "title": "A", "snippet": "text", "date": "2026-01-02"}, {"title": "no address"}]}
        with patch("agentweb.web_search._request_json", return_value=reply) as request:
            rows = TinyFishProvider("key").search("q w", 5, "week", ("a.example", "b.example"))
        self.assertEqual(rows, [{"url": "https://a.example/x", "title": "A", "snippet": "text", "published_at": "2026-01-02"}])
        self.assertIn("include_domains=a.example%2Cb.example", request.call_args.args[1])
        self.assertIn("recency_minutes=10080", request.call_args.args[1])
        self.assertEqual(request.call_args.kwargs["headers"], {"X-API-Key": "key"})

    def test_key_enables_the_provider(self):
        class Secrets:
            def get(self, name, required=False):
                return "k" if name == "TINYFISH_API_KEY" else None

        with patch.dict(os.environ, {"AGENTWEB_KEYLESS_SEARCH": "0", "AGENTWEB_SEARXNG_URL": ""}):
            self.assertEqual([provider.name for provider in build_web_chain(Secrets()).providers], ["tinyfish"])


if __name__ == "__main__":
    unittest.main()
