"""Bugs found while the documentation was compared with the code."""

import json
import os
import sqlite3
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import agentweb
from agentweb.alerting import send_webhook
from agentweb.api import create_server
from agentweb.auth import Authenticator
from agentweb.engine import AgentWebEngine
from agentweb.errors import RateLimitError
from agentweb.fetch import FetchResult
from agentweb.memory import MemoryStore
from agentweb.migrations import RELATIONAL_TABLES, _prepare_row, export_sqlite_relational
from agentweb.models import Source
from agentweb.normalizer import normalize
from agentweb.plugins import Plugin, PluginRegistry, register_plugin
from agentweb.ranking import rank
from agentweb.rdbms import PostgresDistributedQueue
from agentweb.secrets import MappingSecretProvider
from agentweb.skills import Skill, built_in_skill_registry, register_skill


class TemporaryDatabase(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "agentweb.sqlite3"


class WebhookTargetTests(unittest.TestCase):
    def setUp(self) -> None:
        received = self.received = []

        class Receiver(BaseHTTPRequestHandler):
            def do_POST(self) -> None:  # noqa: N802
                received.append(self.rfile.read(int(self.headers["Content-Length"])))
                self.send_response(200)
                self.end_headers()

            def log_message(self, *args) -> None:
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Receiver)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.port = server.server_port

    def test_private_addresses_are_refused_also_behind_public_names(self) -> None:
        private = [(2, 1, 6, "", ("127.0.0.1", self.port))]
        with patch.dict(os.environ, {"AGENTWEB_ALLOW_PRIVATE_TARGETS": ""}), patch("socket.getaddrinfo", return_value=private):
            for host in ("127.0.0.1", "hooks.example.com"):
                with self.subTest(host):
                    result = send_webhook(f"http://{host}:{self.port}/", {"a": 1}, "secret", max_attempts=1)
                    self.assertFalse(result.delivered)
                    self.assertIn("private", result.error)
        self.assertEqual(self.received, [])

    def test_allowed_targets_still_receive_alerts(self) -> None:
        with patch.dict(os.environ, {"AGENTWEB_ALLOW_PRIVATE_TARGETS": "1"}):
            self.assertTrue(send_webhook(f"http://127.0.0.1:{self.port}/", {"a": 1}, "secret", max_attempts=1).delivered)
        self.assertEqual(self.received, [b'{"a":1}'])


class MonitorTests(TemporaryDatabase):
    def test_page_that_returns_to_earlier_text_is_reported_once(self) -> None:
        engine = AgentWebEngine(MemoryStore(self.path))
        monitor = engine.create_monitor("Watch https://example.com/page")
        events = []
        for body in ("one", "two", "one", "one", "two", "two"):
            page = FetchResult(url="https://example.com/page", status=200, content_type="text/plain", body=body, raw=body.encode())
            with patch("agentweb.engine.fetch_url", return_value=page):
                events.append(engine.check_monitor(monitor).last_event)
        self.assertEqual(events[1:], ["change_detected", "change_detected", "no_change", "change_detected", "no_change"])
        snapshots = engine.memory.list_snapshots("https://example.com/page")
        self.assertEqual([item["content"] for item in snapshots], ["one", "two"])

    def test_other_readers_do_not_hide_a_change(self) -> None:
        engine = AgentWebEngine(MemoryStore(self.path))
        first, second = (engine.create_monitor("Watch https://example.com/page") for _ in range(2))

        def check(body: str) -> list[str]:
            page = FetchResult(url="https://example.com/page", status=200, content_type="text/plain", body=body)
            with patch("agentweb.engine.fetch_url", return_value=page):
                return [engine.check_monitor(engine.memory.get_monitor(item.id)).last_event for item in (first, second)]

        self.assertEqual(check("one"), ["no_change", "no_change"])
        engine.memory.snapshot("https://example.com/page", "two", "2026-01-01T00:00:00Z")  # a crawl read it first
        self.assertEqual(check("two"), ["change_detected", "change_detected"])
        self.assertEqual(check("two"), ["no_change", "no_change"])

    def test_monitor_from_an_older_database_keeps_its_comparison(self) -> None:
        engine = AgentWebEngine(MemoryStore(self.path))
        monitor = engine.create_monitor("Watch https://example.com/page")
        engine.memory.snapshot("https://example.com/page", "one", "2026-01-01T00:00:00Z")
        monitor.last_checked_at = "2026-01-01T00:00:00Z"
        page = FetchResult(url="https://example.com/page", status=200, content_type="text/plain", body="two")
        with patch("agentweb.engine.fetch_url", return_value=page):
            self.assertEqual(engine.check_monitor(monitor).last_event, "change_detected")

    def test_waiting_for_a_rate_limit_does_not_end_a_monitor(self) -> None:
        store = MemoryStore(self.path)
        engine = AgentWebEngine(store)
        engine.create_monitor("Watch https://example.com/page")
        now = 4_000_000_000.0
        with patch.object(engine.scheduler, "_check_limit", side_effect=RateLimitError("later", retry_after=10)):
            statuses = [engine.scheduler.run_once(now + 20 * step)["status"] for step in range(8)]
        self.assertEqual(set(statuses), {"pending"})
        with patch.object(engine.scheduler, "checker", side_effect=OSError("down")):
            statuses = [engine.scheduler.run_once(now + 1000 + 100 * step)["status"] for step in range(5)]
        self.assertEqual(statuses, ["pending"] * 4 + ["dead_letter"])


class MigrationTests(TemporaryDatabase):
    def test_usage_records_can_be_imported(self) -> None:
        MemoryStore(self.path).record_usage("org-a", "focus")
        output = self.path.parent / "export"
        export_sqlite_relational(self.path, output)
        row = json.loads((output / "usage_records.jsonl").read_text(encoding="utf-8"))
        prepared = dict(zip(RELATIONAL_TABLES["usage_records"], _prepare_row("usage_records", row), strict=True))
        self.assertRegex(prepared["id"], r"^usage_[0-9a-f]{32}$")
        self.assertEqual(prepared["id"], _prepare_row("usage_records", row)[0])
        self.assertNotEqual(prepared["id"], _prepare_row("usage_records", {**row, "mode": "dive"})[0])
        with self.assertRaisesRegex(ValueError, "missing required columns"):
            _prepare_row("usage_records", {**row, "period": None})


class DistributedWorkflowTests(TemporaryDatabase):
    def create_run(self, coordinator) -> tuple[AgentWebEngine, list]:
        engine = AgentWebEngine(MemoryStore(self.path), queue_coordinator=coordinator)
        monitor = engine.create_monitor("Watch https://example.com/page", org_id="org-a")
        engine.workflows.create(org_id="org-a", name="follow up", monitor_id=monitor.id, task_template="Summarize {target}", event="monitor.change_detected")
        engine.workflows.trigger_for_monitor(monitor.id, "org-a", "monitor.change_detected", {"target": "https://example.com/page"})
        return engine, engine.workflows.list_runs("org-a")

    def test_runs_reach_the_shared_queue(self) -> None:
        coordinator = Mock(spec=PostgresDistributedQueue)
        _, runs = self.create_run(coordinator)
        _job, org_id, run_id, _workflow, values = coordinator.enqueue_workflow_run.call_args.args
        self.assertEqual((org_id, run_id), ("org-a", runs[0]["id"]))
        self.assertEqual(values["target"], "https://example.com/page")
        self.assertEqual(runs[0]["status"], "queued")

    def test_unreachable_queue_is_recorded(self) -> None:
        coordinator = Mock(spec=PostgresDistributedQueue)
        coordinator.enqueue_workflow_run.side_effect = OSError("queue is down")
        engine, runs = self.create_run(coordinator)
        self.assertEqual(runs[0]["status"], "failed")
        with sqlite3.connect(engine.memory.path) as connection:
            pending = connection.execute("SELECT COUNT(*) FROM scheduler_jobs WHERE job_type='workflow_run' AND status='pending'").fetchone()[0]
        connection.close()
        self.assertEqual(pending, 0)


class IdempotencyTests(TemporaryDatabase):
    def setUp(self) -> None:
        super().setUp()
        with patch.dict(os.environ, {"AGENTWEB_QUIET": "1"}):
            self.server = create_server("127.0.0.1", 0, self.path)
        self.secret = self.server.authenticator.key_store.create_key("org-a", ["admin:*"])["secret"]
        environment = patch.dict(os.environ, {"AGENTWEB_QUIET": "1"})
        environment.start()
        self.addCleanup(environment.stop)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def call(self, method: str, path: str, payload: dict | None = None, key: str | None = None) -> tuple[int, dict]:
        headers = {"Authorization": f"Bearer {self.secret}", "Content-Type": "application/json"}
        if key:
            headers["Idempotency-Key"] = key
        data = None if payload is None else json.dumps(payload).encode()
        try:
            with urlopen(Request(f"http://127.0.0.1:{self.server.server_port}/v1{path}", data=data, method=method, headers=headers)) as response:
                return response.status, json.loads(response.read() or b"{}")
        except HTTPError as error:
            with error:
                return error.code, json.loads(error.read())

    def test_new_keys_are_not_stored_readably(self) -> None:
        status, created = self.call("POST", "/admin/keys", {"scopes": ["search:read"]}, "new-key")
        self.assertEqual(status, 201)
        _, replayed = self.call("POST", "/admin/keys", {"scopes": ["search:read"]}, "new-key")
        self.assertEqual(replayed["id"], created["id"])
        self.assertNotIn("secret", replayed)
        for file in self.path.parent.iterdir():
            self.assertNotIn(created["secret"].encode(), file.read_bytes())

    def test_one_key_does_not_answer_for_another_resource(self) -> None:
        first, second = (self.call("POST", "/admin/keys", {"scopes": ["search:read"]})[1]["id"] for _ in range(2))
        self.assertEqual(self.call("DELETE", f"/admin/keys/{first}", key="remove")[0], 204)
        self.assertEqual(self.call("DELETE", f"/admin/keys/{first}", key="remove")[0], 204)
        self.assertEqual(self.call("DELETE", f"/admin/keys/{second}", key="remove")[0], 409)

    def test_plain_search_checks_its_input(self) -> None:
        for payload in ({"query": "  "}, {"query": 5}, {"query": "python", "freshness": "decade"}):
            with self.subTest(payload):
                self.assertEqual(self.call("POST", "/search", payload)[0], 400)


class SmallerBugTests(TemporaryDatabase):
    def test_failed_research_leaves_a_trace(self) -> None:
        engine = AgentWebEngine(MemoryStore(self.path))
        with patch("agentweb.engine.synthesize", side_effect=OSError("disk is full")), patch.object(engine.search_provider, "search_many", return_value=[], create=True):
            with self.assertRaises(OSError) as caught:
                engine.solve("What is the tallest tower?", mode="flash")
        trace = engine.traces.get(caught.exception.execution_id)
        self.assertEqual(trace["status"], "failed")
        self.assertIn("disk is full", trace["spans"][-1]["output_summary"])

    def test_error_response_names_the_failed_run(self) -> None:
        with patch.dict(os.environ, {"AGENTWEB_QUIET": "1"}):
            server = create_server("127.0.0.1", 0, self.path)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            failure = KeyError("broken")
            failure.execution_id = "exec_1"
            with patch.object(AgentWebEngine, "solve", side_effect=failure), self.assertRaises(HTTPError) as caught:
                urlopen(Request(f"http://127.0.0.1:{server.server_port}/v1/solve", data=b'{"task": "x"}', headers={"Content-Type": "application/json"}))
            with caught.exception as response:
                self.assertEqual(json.loads(response.read())["error"]["execution_id"], "exec_1")

    def test_blocked_domains_may_be_separated_by_spaces(self) -> None:
        with patch.dict(os.environ, {"AGENTWEB_BLOCKED_DOMAINS": "a.example, b.example ,"}):
            engine = AgentWebEngine(MemoryStore(self.path))
        for host, allowed in (("a.example", False), ("www.b.example", False), ("c.example", True)):
            self.assertEqual(engine.trust_engine.should_fetch(f"https://{host}/").allowed, allowed)

    def test_startup_registrations_reach_new_engines_only(self) -> None:
        skill = Skill(name="tower-facts", description="tower facts", input_schema={}, plan_template=[{"type": "search"}], keywords=("tower",))
        plugin = Plugin(name="towers", version="1", org_id="org-a", type="ranker", match=lambda context: True, hooks={"score_override": lambda context: 1.0})
        with patch("agentweb.skills._DEFAULT_REGISTRY", built_in_skill_registry()), patch("agentweb.plugins._DEFAULT_REGISTRY", PluginRegistry()):
            register_skill(skill)
            register_plugin(plugin)
            engine = AgentWebEngine(MemoryStore(self.path))
        self.assertIsNotNone(engine.planner.skills.get("tower-facts"))
        self.assertIsNotNone(engine.plugins.get("org-a", "towers"))
        self.assertIsNone(AgentWebEngine(MemoryStore(self.path)).planner.skills.get("tower-facts"))

    def test_environment_keys_are_told_apart(self) -> None:
        provider = MappingSecretProvider({"AGENTWEB_API_KEYS": '{"company-a": ["search:read"], "company-b": ["search:read"]}'})
        authenticator = Authenticator(self.path, provider)
        names = {authenticator.authenticate(f"Bearer company-{letter}", "search:read").key_id for letter in "ab"}
        self.assertEqual(len(names), 2)
        self.assertNotIn("company", "".join(names))

    def test_prices_in_text_with_several_numbers(self) -> None:
        for text, value, currency in (
            ("Widget $20.00 in stock, now $20.00", 20, "USD"), ("3 items for $15.50", 15.5, "USD"), ("Rs. 500", 500, "INR"),
            ("1 234,56 €", 1234.56, "EUR"), ("₹42,999", 42999, "INR"), ("(1,234.50)", -1234.5, None), ("-20 EUR for 2", -20, "EUR"),
        ):
            with self.subTest(text):
                field = normalize(text, "price")
                self.assertEqual((field.normalized, field.value, field.currency), (True, value, currency))
        for text in ("was $25.00, now $20.00", "$20-$30", "$20 - 30", "call 555 1234 ext 9"):
            with self.subTest(text):
                field = normalize(text, "price")
                self.assertEqual((field.normalized, field.value), (False, text))

    def test_only_other_sites_corroborate(self) -> None:
        def source(number: int, host: str, snippet: str) -> Source:
            return Source(id=str(number), url=f"https://{host}/{number}", title="Tower", snippet=snippet, trust_score=0.5)

        text = "Tower height measures 330 metres including antennas"
        def score(*others: Source) -> float:
            return next(item.score for item in rank([source(0, "a.example", text), *others], "tower") if item.source.id == "0")

        alone = score(source(1, "c.example", "Completely different subject about gardening"))
        self.assertAlmostEqual(score(source(1, "a.example", text)), alone, places=6)
        self.assertAlmostEqual(score(source(1, "www.a.example", text)), alone, places=6)
        self.assertGreater(score(source(1, "b.example", text)), alone)

    def test_one_version_everywhere(self) -> None:
        from agentweb import api, fetch, web_search

        self.assertIn(agentweb.__version__, api.AgentWebHandler.server_version)
        for value in (fetch.USER_AGENT, web_search.USER_AGENT):
            self.assertIn(f"AgentWeb/{agentweb.__version__}", value)


if __name__ == "__main__":
    unittest.main()
