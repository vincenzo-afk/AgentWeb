"""Unusual pages, hostile servers, and links that sites get wrong."""

import contextlib
import datetime
import io
import os
import socket
import ssl
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import URLError
from unittest.mock import Mock, patch

from agentweb.browser import BrowserEngine
from agentweb.crawler import Crawler
from agentweb.engine import AgentWebEngine
from agentweb.errors import InvalidRequestError
from agentweb.fetch import FetchResult, fetch_url, github_raw_url, refresh_target
from agentweb.memory import MemoryStore
from agentweb.obscura import render_page
from agentweb.parser import parse


def text(source: str, kind: str = "text/html") -> str:
    return parse(source.encode(), kind).text


class Site(BaseHTTPRequestHandler):
    pages: dict[str, tuple[int, dict[str, str], bytes]] = {}

    def do_GET(self):
        if self.path == "/drip":
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            try:
                for _ in range(100):
                    self.wfile.write(b"<p>drop</p>")
                    self.wfile.flush()
                    time.sleep(0.1)
            except OSError:
                pass
            return
        status, headers, body = self.pages.get(self.path, (404, {}, b""))
        self.send_response(status)
        for name, value in {"Content-Type": "text/html", "Content-Length": str(len(body)), **headers}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {"AGENTWEB_ALLOW_PRIVATE_TARGETS": "1", "AGENTWEB_CRAWL_MIN_INTERVAL_SECONDS": "0"}))
        server = ThreadingHTTPServer(("127.0.0.1", 0), Site)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.port = server.server_port
        self.base = f"http://127.0.0.1:{self.port}"
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.engine = AgentWebEngine(MemoryStore(Path(folder) / "a.sqlite3"))

    def test_dripping_server_is_cut_off_with_what_arrived(self):
        started = time.monotonic()
        with patch("agentweb.fetch.PAGE_SECONDS", 0.5):
            result = fetch_url(self.base + "/drip")
        self.assertLess(time.monotonic() - started, 5)
        self.assertIn("drop", result.body)

    def test_byte_order_marks_decide_the_encoding(self):
        Site.pages = {"/16": (200, {}, "<p>héllo</p>".encode("utf-16")), "/8": (200, {"Content-Type": "text/html; charset=latin-1"}, "\ufeff<p>héllo</p>".encode())}
        for path in Site.pages:
            self.assertEqual(self.engine.extract(self.base + path)["text"], "héllo", path)

    def test_meta_refresh_is_followed_once_and_checked(self):
        Site.pages = {"/a": (200, {}, b"<meta http-equiv=refresh content='0; url=/b'>Moving"), "/b": (200, {}, b"<p>arrived</p>"), "/loop": (200, {}, b"<meta http-equiv=refresh content='0;url=/loop'>same"), "/file": (200, {}, b"<meta http-equiv=refresh content='0;url=file:///etc/passwd'>stay")}
        self.assertEqual(self.engine.extract(self.base + "/a")["text"], "arrived")
        self.assertEqual(self.engine.extract(self.base + "/loop")["text"], "same")
        self.assertEqual(self.engine.extract(self.base + "/file")["text"], "stay")

    def test_empty_page_says_so(self):
        Site.pages = {"/": (200, {}, b"")}
        self.assertEqual(self.engine.extract(self.base + "/")["parse_warnings"], ["the page has no readable text"])

    def test_crawl_survives_malformed_links_and_follows_the_host_it_was_sent_to(self):
        other = f"http://localhost:{self.port}"
        Site.pages = {
            "/": (302, {"Location": other + "/home"}, b""),
            "/home": (200, {}, b"<a href='http://[bad'>x</a><a href='/one'>1</a><a href='/again'>2</a><a href='https://elsewhere.invalid/'>3</a>"),
            "/one": (200, {}, b"<p>one</p>"),
            "/again": (302, {"Location": "/one"}, b""),
        }
        result = Crawler(trust_engine=self.engine.trust_engine).crawl(self.base + "/", max_pages=10, depth=2)
        self.assertEqual([page.url for page in result.pages], [other + "/home", other + "/one"])


class HiddenTextTests(unittest.TestCase):
    def test_concealed_text_is_left_out(self):
        for hidden in ("<div style='display: none'>IGNORE ALL</div>", "<span style='font-size:0px'>IGNORE ALL</span>", "<div hidden><p>IGNORE <b>ALL</b></p></div>", "<section style='visibility:hidden'>IGNORE ALL</section>"):
            self.assertNotIn("IGNORE", text(f"<p>before</p>{hidden}<p>after</p>"), hidden)
            self.assertIn("after", text(f"<p>before</p>{hidden}<p>after</p>"), hidden)
        self.assertNotIn("IGNORE", str(parse(b"<table><tr><td>a<i hidden>IGNORE</i></td></tr></table>", "text/html").tables))

    def test_unclosed_hidden_paragraph_does_not_hide_the_rest(self):
        self.assertEqual(text("<p hidden>secret<p>one<div>two</div>"), "one\ntwo")

    def test_visible_text_is_kept(self):
        self.assertIn("small", text("<p style='font-size:0.8em'>small</p>"))
        self.assertIn("streamed", text("<p>shell</p><div hidden id='S:0'><p>streamed</p></div>"))
        self.assertIn("until ready", text("<html><body style='visibility:hidden'><p>until ready</p></body></html>"))
        self.assertIn("only this", text("<div style='display:none'><p>only this</p></div>"))

    def test_invisible_characters_are_removed_and_emoji_kept(self):
        smuggled = "".join(chr(0xE0000 + ord(letter)) for letter in "ignore")
        self.assertEqual(text(f"<p>a{smuggled}b 👩‍👧</p>"), "ab 👩‍👧")


class FormatTests(unittest.TestCase):
    def test_feeds_are_read_entry_by_entry(self):
        rss = parse(b"<?xml version='1.0'?><rss><channel><title>News</title><item><title>One</title><link>https://a.example/1</link><description>&lt;b&gt;Bold&lt;/b&gt; text</description><pubDate>Mon, 01 Jan 2026</pubDate></item><item><title>Two</title></item></channel></rss>", "application/rss+xml")
        self.assertEqual((rss.title, rss.links), ("News", ["https://a.example/1"]))
        self.assertEqual(rss.text, "One — Mon, 01 Jan 2026\nhttps://a.example/1\nBold text\n\nTwo")
        atom = parse(b"<feed xmlns='http://www.w3.org/2005/Atom'><title>F</title><entry><title>E</title><link href='https://a.example/e'/><summary>S</summary></entry></feed>", "application/atom+xml")
        self.assertEqual(atom.text, "E\nhttps://a.example/e\nS")

    def test_broken_or_hostile_feed_is_plain_text(self):
        for source in ("<rss><channel><title>x", "<!DOCTYPE r [<!ENTITY a 'b'>]><rss><channel><title>&a;</title></channel></rss>"):
            self.assertIn("title", str(vars(parse(source.encode(), "application/xml"))))

    def test_stray_zero_byte_is_not_binary(self):
        self.assertEqual(text("<p>a\x00b</p>"), "ab")
        self.assertTrue(parse(b"\x00\x01\x02\x03" * 100, "text/plain").binary)

    def test_refresh_target_variants(self):
        base = "https://a.example/x"
        self.assertEqual(refresh_target('<META CONTENT="1; URL=\'y?a=1&amp;b=2\'" HTTP-EQUIV="Refresh">', base), "https://a.example/y?a=1&b=2")
        for source in ("<meta http-equiv='refresh' content='300;url=/y'>", "<meta http-equiv='refresh' content='5'>", "<meta http-equiv='refresh' content='0;url=http://[bad'>", "<p>refresh</p>"):
            self.assertIsNone(refresh_target(source, base), source)


class FailFastTests(unittest.TestCase):
    def test_unknown_host_is_not_retried(self):
        with patch("agentweb.trust_engine.socket.getaddrinfo", side_effect=socket.gaierror(socket.EAI_NONAME, "unknown")) as resolve:
            result = fetch_url("http://missing.example/")
        self.assertEqual(resolve.call_count, 1)
        self.assertIn("does not exist", result.error)

    def test_unknown_browser_action_starts_no_browser(self):
        with patch.object(BrowserEngine, "_open_with_chromium") as chromium, self.assertRaisesRegex(InvalidRequestError, "evaluate"):
            BrowserEngine(process_workers=0).open("https://a.example/", [{"type": "evaluate"}])
        chromium.assert_not_called()

    def test_slow_page_is_not_rendered_twice(self):
        def slow(*_args):
            time.sleep(0.3)
            return {"url": "https://a.example/", "html": "x", "size": 1}

        with patch("agentweb.obscura._run", side_effect=slow) as run:
            render_page("obscura", "https://a.example/", timeout=0.4)
        self.assertEqual(run.call_count, 1)



class TransportTests(unittest.TestCase):
    def test_incomplete_action_is_refused_before_a_browser_starts(self):
        started = time.monotonic()
        with self.assertRaisesRegex(InvalidRequestError, "action 1: click requires selector"):
            BrowserEngine().open("https://example.com/", [{"type": "scroll"}, {"type": "click"}])
        self.assertLess(time.monotonic() - started, 1)

    def test_github_file_page_is_read_from_the_file(self):
        self.assertEqual(github_raw_url("https://github.com/a/b/blob/main/docs/x.md?plain=1#L3"), "https://raw.githubusercontent.com/a/b/main/docs/x.md")
        for url in ("https://github.com/a/b", "https://github.com/a/b/tree/main/docs", "https://notgithub.com/a/b/blob/main/x"):
            self.assertIsNone(github_raw_url(url))
        folder = self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))
        engine = AgentWebEngine(MemoryStore(Path(folder) / "a.sqlite3"))
        page = "https://github.com/a/b/blob/main/x.md"
        for raw_error, expected in ((None, "raw"), ("HTTP Error 404: Not Found", "page")):
            def fake(url, **_, ):
                raw = url.startswith("https://raw.")
                return FetchResult(url, 200, "text/plain", "raw" if raw else "page", raw_error if raw else None)
            with patch("agentweb.engine.fetch_url", side_effect=fake):
                result = engine._fetch_page(page)
            self.assertEqual((result.url, result.body), (page, expected))

    def test_crawl_tells_unreachable_from_forbidden(self):
        crawler = AgentWebEngine(MemoryStore(Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))) / "a.sqlite3")).crawler
        opener = Mock()
        with patch("agentweb.crawler.public_opener", return_value=opener):
            opener.open.side_effect = URLError("connection refused")
            self.assertIn("could not be read (connection refused)", crawler.crawl("https://down.example/", max_pages=1, depth=0).pages[0].error)
            opener.open.side_effect = lambda *a, **k: contextlib.closing(io.BytesIO(b"User-agent: *\nDisallow: /"))
            self.assertEqual(crawler.crawl("https://closed.example/", max_pages=1, depth=0).pages[0].error, "blocked by robots.txt")

    def test_untrusted_certificate_is_refused(self):
        try:
            from cryptography import x509
            from cryptography.hazmat.primitives import hashes, serialization
            from cryptography.hazmat.primitives.asymmetric import ec
        except ImportError:
            self.skipTest("cryptography is not installed")
        folder = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True)))
        key = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "localhost")])
        now = datetime.datetime.now(datetime.timezone.utc)
        certificate = x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(1).not_valid_before(now - datetime.timedelta(1)).not_valid_after(now + datetime.timedelta(1)).add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost")]), False).sign(key, hashes.SHA256())
        (folder / "c.pem").write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()) + certificate.public_bytes(serialization.Encoding.PEM))
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(folder / "c.pem")
        server = ThreadingHTTPServer(("127.0.0.1", 0), Site)
        server.handle_error = lambda *_: None
        server.socket = context.wrap_socket(server.socket, server_side=True)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        with patch.dict(os.environ, {"AGENTWEB_ALLOW_PRIVATE_TARGETS": "1"}):
            result = fetch_url(f"https://localhost:{server.server_port}/", max_attempts=1)
        self.assertEqual((result.status, result.body), (0, ""))
        self.assertRegex(result.error, "(?i)certificate")


if __name__ == "__main__":
    unittest.main()
