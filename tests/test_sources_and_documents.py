"""Search chain, source-specific search, document reading, and page fallbacks."""

import gzip
import io
import json
import tempfile
import unittest
import zipfile
from concurrent.futures import ThreadPoolExecutor
from email.message import Message
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError

from agentweb import mode_connectors, web_search
from agentweb.compaction import relevant_excerpt, serialized_size
from agentweb.crawler import Crawler
from agentweb.documents import extract_document, looks_like_document
from agentweb.engine import AgentWebEngine
from agentweb.fetch import FetchResult, fetch_url
from agentweb.mcp_server import RESEARCH_CHARS, AgentWebMCPTools, normalize_sites
from agentweb.memory import MemoryStore
from agentweb.mode_connectors import BranchSearchProvider, RedditWebBranch, YouTubeBranch, build_mode_search_provider
from agentweb.parser import parse
from agentweb.web_search import Cooldowns, SearchProviderError, TavilyProvider, WebSearchChain, build_web_chain, retry_delay

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def http_error(code, **headers):
    message = Message()
    for name, value in headers.items():
        message[name.replace("_", "-")] = value
    return HTTPError("https://api.test/", code, "refused", message, io.BytesIO(b""))


def archive(files):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as target:
        for name, data in files.items():
            target.writestr(name, data)
    return buffer.getvalue()


def make_pdf(*pages, password=None):
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    font = writer._add_object(DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"), NameObject("/BaseFont"): NameObject("/Helvetica")}))
    for text in pages:
        page = writer.add_blank_page(300, 300)
        if text:
            stream = DecodedStreamObject()
            stream.set_data(f"BT /F1 12 Tf 20 200 Td ({text}) Tj ET".encode())
            page[NameObject("/Contents")] = writer._add_object(stream)
            page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
    if password:
        writer.encrypt(password, algorithm="RC4-128")
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


class FakeProvider:
    def __init__(self, name, outcome):
        self.name, self.outcome, self.calls = name, outcome, []

    def search(self, query, limit, freshness=None, sites=()):
        self.calls.append((query, limit, freshness, sites))
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


ROW = {"url": "https://a.example/1", "title": "A", "snippet": "text"}


class SearchChainTests(unittest.TestCase):
    def test_refusing_provider_is_paused_then_tried_again(self):
        now = [0.0]
        refused, backup = FakeProvider("api", SearchProviderError("api: rate limited", retry_after=60)), FakeProvider("backup", [ROW])
        chain = WebSearchChain([refused, backup], clock=lambda: now[0], cooldowns=Cooldowns(lambda: now[0]))
        for query in ("one", "two", "three"):
            self.assertEqual(chain.search(query)[0]["url"], ROW["url"])
        self.assertEqual(len(refused.calls), 1)
        self.assertIsNone(chain.status())
        now[0] = 61.0
        refused.outcome = [ROW]
        chain.search("four")
        self.assertEqual(len(refused.calls), 2)

    def test_status_reports_refusals_until_a_provider_works(self):
        provider = FakeProvider("api", SearchProviderError("api: rate limited"))
        chain = WebSearchChain([provider])
        self.assertIsNone(chain.status())
        self.assertEqual(chain.search("q"), [])
        self.assertIn("rate limited", chain.status())
        provider.outcome = [ROW]
        chain.search("q")
        self.assertIsNone(chain.status())

    def test_site_restriction_is_enforced_when_a_provider_ignores_it(self):
        rows = [ROW, {**ROW, "url": "https://sub.b.example/1"}, {**ROW, "url": "https://notb.example/1"}]
        self.assertEqual([row["url"] for row in WebSearchChain([FakeProvider("api", rows)]).search("q", sites=("b.example",))], ["https://sub.b.example/1"])

    def test_parallel_callers_do_not_repeat_a_refused_request(self):
        refused = FakeProvider("api", SearchProviderError("no", retry_after=60))
        chain = WebSearchChain([refused])
        with ThreadPoolExecutor(8) as pool:
            self.assertEqual(list(pool.map(chain.search, map(str, range(8)))), [[]] * 8)
        self.assertEqual(len(refused.calls), 1)

    def test_same_question_is_sent_once_and_callers_cannot_change_the_cache(self):
        provider = FakeProvider("api", [ROW])
        chain = WebSearchChain([provider])
        chain.search("Question")[0]["title"] = "changed"
        self.assertEqual(chain.search("question")[0]["title"], "A")
        self.assertEqual(len(provider.calls), 1)
        chain.search("question", sites=("b.example",))
        self.assertEqual(len(provider.calls), 2)

    def test_unexpected_error_moves_on_to_the_next_provider(self):
        chain = WebSearchChain([FakeProvider("api", KeyError("x")), FakeProvider("other", [ROW])])
        self.assertEqual(len(chain.search("q")), 1)

    def test_chain_without_providers_explains_itself(self):
        chain = WebSearchChain([])
        self.assertEqual(chain.search("q"), [])
        self.assertIn("no provider is configured", chain.status())

    def test_retry_delay_reads_server_instructions(self):
        self.assertEqual(retry_delay(http_error(429, Retry_After="600")), 600)
        self.assertEqual(retry_delay(http_error(429, Retry_After="99999")), 3600)
        self.assertEqual(retry_delay(http_error(429, Retry_After="Wed, 21 Oct 2026 07:28:00 GMT")), 300)
        self.assertIsNone(retry_delay(http_error(404)))

    def test_api_key_never_appears_in_errors(self):
        with patch.object(web_search, "urlopen", side_effect=http_error(401)):
            with self.assertRaises(SearchProviderError) as raised:
                TavilyProvider("tvly-secret").search("q", 3)
        self.assertNotIn("secret", str(raised.exception))
        self.assertIsNone(raised.exception.__cause__)

    def test_provider_order_follows_configuration(self):
        secrets = SimpleNamespace(get=lambda name, required=True: {"BRAVE_SEARCH_API_KEY": "b", "EXA_API_KEY": "e"}.get(name))
        with patch.dict("os.environ", {"AGENTWEB_SEARXNG_URL": "http://localhost:8888", "AGENTWEB_KEYLESS_SEARCH": "1"}):
            self.assertEqual([item.name for item in build_web_chain(secrets).providers], ["searxng", "brave_api", "exa", "tavily_keyless"])
        with patch.dict("os.environ", {"AGENTWEB_KEYLESS_SEARCH": "0", "AGENTWEB_SEARXNG_URL": ""}):
            self.assertEqual([item.name for item in build_web_chain(secrets).providers], ["brave_api", "exa"])

    def test_vendor_responses_are_normalised(self):
        def reply(payload):
            return patch.object(web_search, "urlopen", return_value=io.BytesIO(json.dumps(payload).encode()))

        with reply({"web": {"results": [{"url": "https://a.example", "title": "T", "description": "D", "page_age": "2026-01-01"}, {"url": "javascript:x"}]}}):
            self.assertEqual(web_search.BraveApiProvider("k").search("q", 5), [{"url": "https://a.example", "title": "T", "snippet": "D", "published_at": "2026-01-01"}])
        with reply({"results": [{"url": "https://a.example", "title": None, "highlights": ["x", "y"]}]}):
            self.assertEqual(web_search.ExaProvider("k").search("q", 5)[0]["snippet"], "x … y")
        with reply({"results": None}):
            self.assertEqual(web_search.SearxngProvider("http://localhost:1").search("q", 5), [])


class SourceSearchTests(unittest.TestCase):
    def setUp(self):
        cooldowns = patch.object(mode_connectors, "_COOLDOWNS", Cooldowns())
        cooldowns.start()
        self.addCleanup(cooldowns.stop)

    def test_specialised_branch_is_asked_once_per_wave(self):
        branch = FakeProvider("special", [ROW])
        branch.search = lambda query, limit=5, freshness=None: branch.calls.append(query) or [ROW]
        primary = FakeProvider("primary", [])
        BranchSearchProvider(primary, {"dive": [branch]}).search_many(["first", "second", "third"], mode="dive", limit=3)
        self.assertEqual((len(primary.calls), branch.calls), (3, ["first"]))

    def test_refused_public_api_is_left_alone(self):
        with patch.object(mode_connectors, "urlopen", side_effect=http_error(429, Retry_After="120")) as opened:
            for _ in range(3):
                with self.assertRaises(Exception):
                    mode_connectors._json_get("https://api.example/x")
        self.assertEqual(opened.call_count, 1)

    def test_youtube_uses_the_official_api_with_a_key_and_web_search_without(self):
        payload = {"items": [{"id": {"videoId": "abc"}, "snippet": {"title": "A &amp; B", "channelTitle": "C", "description": "D"}}, {"id": {}}]}
        with patch.object(mode_connectors, "_json_get", return_value=payload) as get:
            rows = YouTubeBranch("key", always=True).search("rust", 5)
        self.assertEqual([(row["url"], row["title"]) for row in rows], [("https://www.youtube.com/watch?v=abc", "A & B")])
        self.assertNotIn("key=", get.call_args.args[0])
        with patch.object(mode_connectors, "_public_web_search", return_value=[ROW]) as web:
            YouTubeBranch().search("rust tutorial", 5)
            self.assertEqual(web.call_args.args[3], ("youtube.com",))
            self.assertEqual(YouTubeBranch().search("capital of France", 5), [])
            self.assertEqual(web.call_count, 1)

    def test_reddit_falls_back_only_for_discussion_questions(self):
        with patch.object(mode_connectors, "_json_get", side_effect=http_error(403)), patch.object(mode_connectors, "_public_web_search", return_value=[ROW]) as web:
            self.assertEqual(RedditWebBranch().search("best laptop reviews", 5), [ROW])
            with self.assertRaises(HTTPError):
                RedditWebBranch().search("capital of France", 5)
        self.assertEqual(web.call_count, 1)

    def test_every_source_parses_its_api_and_survives_odd_payloads(self):
        good = {
            mode_connectors.HackerNewsBranch: {"hits": [{"objectID": "1", "title": "T", "points": 2}]},
            mode_connectors.NewsBranch: {"articles": [{"url": "https://n.example", "title": "T", "seendate": "20260102T000000Z"}]},
            mode_connectors.CrossrefBranch: {"message": {"items": [{"title": ["T"], "URL": "https://doi.org/1", "issued": {"date-parts": [[2020]]}}]}},
            mode_connectors.EuropePMCBranch: {"resultList": {"result": [{"id": "1", "source": "MED", "title": "T"}]}},
            mode_connectors.InternetArchiveBranch: {"response": {"docs": [{"identifier": "x", "title": "T", "description": ["a", "b"]}]}},
            mode_connectors.PeerTubeBranch: {"data": [{"url": "https://v.example/1", "name": "T", "channel": None}]},
            mode_connectors.SharedVideoBranch: {"hits": [{"url": "https://blog.example", "title": "no"}, {"url": "https://youtu.be/x", "title": "T"}]},
            mode_connectors.NpmBranch: {"objects": [{"package": {"name": "T", "version": "1"}}]},
        }
        for branch, payload in good.items():
            with self.subTest(branch=branch.name):
                with patch.object(mode_connectors, "_json_get", return_value=payload):
                    rows = branch().search("rust language", 3)
                self.assertEqual(rows[0]["title"], "T")
                self.assertTrue(rows[0]["url"].startswith("https://"))
                for odd in ({}, []):
                    with patch.object(mode_connectors, "_json_get", return_value=odd):
                        self.assertEqual(branch().search("rust language", 3), [])

    def test_web_search_without_an_engine_uses_open_reference_sources(self):
        provider = build_mode_search_provider(WebSearchChain([]))
        with patch.object(mode_connectors, "_public_web_search", return_value=[]), patch.object(mode_connectors.WikipediaBranch, "search", return_value=[ROW]), patch.object(mode_connectors.HackerNewsBranch, "search", return_value=[]):
            found = provider.search_source("web", "q", 3)
        self.assertEqual(found["results"], [ROW])
        self.assertIn("web", found["failures"])

    def test_source_search_interleaves_and_reports_what_failed(self):
        def branch(name, outcome):
            fake = FakeProvider(name, outcome)
            return SimpleNamespace(name=name, search=lambda query, limit=5, freshness=None: fake.search(query, limit))

        provider = build_mode_search_provider(WebSearchChain([]))
        provider.sources["papers"] = [branch("a", [ROW, {**ROW, "url": "https://a.example/2"}]), branch("b", [{**ROW, "url": "https://b.example"}, ROW]), branch("c", TimeoutError())]
        found = provider.search_source("papers", "q", 3)
        self.assertEqual([row["url"] for row in found["results"]], ["https://a.example/1", "https://b.example", "https://a.example/2"])
        self.assertEqual(found["failures"], {"c": "TimeoutError"})
        with self.assertRaises(ValueError):
            provider.search_source("nonsense", "q")
        with self.assertRaises(ValueError):
            provider.search_source("papers", "q", freshness="hour")
        with self.assertRaises(ValueError):
            provider.search_source("papers", "q", sites=("a.example",))

    def test_search_tool_is_bounded_and_validates_input(self):
        rows = [{"url": f"https://a.example/{n}", "title": "t" * 5000, "snippet": "s" * 5000} for n in range(20)]
        engine = SimpleNamespace(search_provider=SimpleNamespace(search_source=lambda *args: {"results": rows, "failures": {"x": "y" * 9000}}))
        tools = AgentWebMCPTools(engine)
        response = tools.search("q", limit=20)
        self.assertLessEqual(serialized_size(response), RESEARCH_CHARS)
        self.assertGreater(len(response["results"]), 5)
        for bad in ({"query": ""}, {"query": "q", "limit": 0}, {"query": "q", "freshness": "hour"}, {"query": "q", "sites": ["not a site"]}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                tools.search(**bad)
        self.assertEqual(normalize_sites(["https://www.Example.com/x", "example.com"]), ("example.com",))


class DocumentTests(unittest.TestCase):
    def test_passages_keep_their_page_and_prefer_numbers_for_quantity_questions(self):
        filler = " ".join(f"Unrelated sentence {n}." for n in range(60))
        text = f"[page 1] Attention heads are useful. {filler}\n[page 2] Intro here. {filler} We use 8 attention heads. {filler}"
        excerpt, matched = relevant_excerpt(text, "how many attention heads", 120)
        self.assertTrue(matched)
        self.assertIn("[page 2]", excerpt)
        self.assertIn("We use 8 attention heads.", excerpt)
        self.assertLessEqual(len(excerpt), 120)

    def test_pdf_pages_are_labelled(self):
        document = extract_document(make_pdf("Revenue was 42", "Second part"))
        self.assertEqual(document.text, "[page 1] Revenue was 42\n[page 2] Second part")

    def test_pdf_problems_are_explained(self):
        for raw, expected in ((make_pdf(""), "scanned"), (make_pdf("x", password="pw"), "password"), (b"%PDF-1.7 broken", "could not be read|no text layer")):
            document = parse(raw, "application/pdf")
            self.assertTrue(document.binary)
            self.assertEqual(document.text, "")
            self.assertRegex(" ".join(document.parse_warnings), expected)

    def test_word_powerpoint_and_opendocument(self):
        word = archive({"word/document.xml": f"<w:document {W}><w:body><w:p><w:r><w:t>Hello</w:t></w:r></w:p><w:tbl><w:tr><w:tc><w:p><w:r><w:t>a</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>b</w:t></w:r></w:p></w:tc></w:tr></w:tbl></w:body></w:document>", "docProps/core.xml": "<broken"})
        self.assertEqual(extract_document(word).text, "Hello\na | b")
        slide = '<p:sld xmlns:p="p" xmlns:a="a"><a:p><a:r><a:t>{}</a:t></a:r></a:p></p:sld>'
        slides = archive({"ppt/presentation.xml": "<x/>", **{f"ppt/slides/slide{n}.xml": slide.format(f"S{n}") for n in (10, 2, 1)}})
        self.assertEqual(extract_document(slides).text, "[slide 1] S1\n[slide 2] S2\n[slide 10] S10")
        odt = archive({"mimetype": "application/vnd.oasis.opendocument.text", "content.xml": '<o:c xmlns:o="o" xmlns:t="t"><t:h>Title</t:h><t:p>Body <t:span>text</t:span></t:p></o:c>'})
        self.assertEqual(extract_document(odt).text, "Title\nBody text")

    def test_spreadsheet_keeps_columns_and_sheet_names(self):
        raw = archive({
            "xl/workbook.xml": '<w xmlns:r="r"><sheets><sheet name="Second" r:id="r2"/><sheet name="First" r:id="r1"/></sheets></w>',
            "xl/_rels/workbook.xml.rels": '<R><Relationship Id="r1" Target="worksheets/sheet1.xml"/><Relationship Id="r2" Target="/xl/worksheets/sheet2.xml"/></R>',
            "xl/sharedStrings.xml": "<sst><si><t>Name</t></si></sst>",
            "xl/worksheets/sheet1.xml": '<w><row><c r="A1" t="s"><v>0</v></c><c r="D1"><v>7</v></c></row></w>',
            "xl/worksheets/sheet2.xml": '<w><row><c r="A1" t="s"><v>99</v></c><c r="B1"><v>1</v></c></row></w>',
        })
        self.assertEqual(extract_document(raw).text, "[sheet Second]\n | 1\n[sheet First]\nName |  |  | 7")

    def test_epub_and_rtf(self):
        epub = archive({"mimetype": "application/epub+zip", "META-INF/container.xml": '<c><rootfile full-path="O/p.opf"/></c>', "O/p.opf": '<p><item id="b" href="b%20.html"/><item id="a" href="a.html"/><itemref idref="a"/><itemref idref="b"/></p>', "O/a.html": "<p>One</p>", "O/b .html": "<p>Two</p>"})
        self.assertEqual(extract_document(epub).text, "One\nTwo")
        self.assertEqual(extract_document(rb"{\rtf1{\fonttbl{\f0 Arial;}}Caf\'e9 \u8364? 5\par Next}").text, "Café € 5\nNext")

    def test_hostile_and_damaged_files_are_refused(self):
        entity = archive({"word/document.xml": '<!DOCTYPE x [<!ENTITY a "aaaa">]><x>&a;</x>'})
        bomb = archive({"word/document.xml": b"0" * 45_000_000})
        for raw, expected in ((entity, "entity"), (bomb, "safety limit"), (b"PK\x03\x04junk", "damaged"), (b"\xd0\xcf\x11\xe0" + b"\0" * 20, "legacy")):
            document = extract_document(raw)
            self.assertEqual(document.text, "")
            self.assertRegex(document.warnings[0], expected)

    def test_ordinary_content_is_not_a_document(self):
        self.assertIsNone(extract_document(b"<html>hi</html>", "text/html"))
        self.assertTrue(parse(archive({"a.bin": "x"}), "application/zip").binary)
        self.assertFalse(looks_like_document("text/html", b"<html>", "https://a.example/file.pdf"))
        self.assertTrue(looks_like_document("application/octet-stream", b"", "https://a.example/file.PDF?x=1"))


class _Response(io.BytesIO):
    status = 200

    def __init__(self, body, url, **headers):
        super().__init__(body)
        self.headers = Message()
        for name, value in headers.items():
            self.headers[name.replace("_", "-")] = value
        self._url = url

    def geturl(self):
        return self._url


class FetchDocumentTests(unittest.TestCase):
    def _fetch(self, body, **headers):
        url = "https://93.184.216.34/report"
        with patch("agentweb.fetch.build_opener", return_value=SimpleNamespace(open=lambda *a, **k: _Response(body, url, **headers))):
            return fetch_url(url)

    def test_large_and_compressed_documents_arrive_whole(self):
        raw = make_pdf("Whole") + b"\n%" + b"x" * 2_500_000
        self.assertEqual(self._fetch(raw, Content_Type="application/pdf").content, raw)
        self.assertEqual(self._fetch(gzip.compress(raw), Content_Type="application/pdf", Content_Encoding="gzip").content, raw)

    def test_oversized_document_is_an_error(self):
        with patch("agentweb.fetch.MAX_DOCUMENT_BYTES", 2_000_100):
            self.assertIn("larger than", self._fetch(b"%PDF" + b"x" * 2_100_000, Content_Type="application/pdf").error)

    def test_web_text_is_unchanged(self):
        result = self._fetch(b"<p>hi</p>", Content_Type="text/html")
        self.assertEqual((result.body, result.raw), ("<p>hi</p>", b""))


class PageFallbackTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(directory.cleanup)
        self.engine = AgentWebEngine(MemoryStore(Path(directory.name) / "test.db"))
        self.engine.trust_engine = SimpleNamespace(should_fetch=lambda url: SimpleNamespace(allowed=True, reason=None), should_surface=lambda text: SimpleNamespace(allowed=True, reason=None))

    def _extract(self, url, pages):
        self.requested = []

        def fake(target, **_):
            self.requested.append(target)
            for prefix, result in pages.items():
                if target.startswith(prefix):
                    return result
            return FetchResult(target, 404, "", "", "not found")

        with patch("agentweb.engine.fetch_url", side_effect=fake):
            return self.engine.extract(url)

    def test_removed_page_is_read_from_the_archive_and_labelled(self):
        found = json.dumps({"archived_snapshots": {"closest": {"available": True, "timestamp": "20200101000000"}}})
        page = self._extract("https://gone.example.org/a", {
            "https://archive.org/wayback": FetchResult("x", 200, "application/json", found),
            "https://web.archive.org/web/20200101000000id_/": FetchResult("https://web.archive.org/web/20200101000000id_/https://gone.example.org/a", 200, "text/html", "<title>T</title><p>Old words</p>"),
        })
        self.assertIn("Old words", page["text"])
        self.assertIn("Internet Archive copy", json.dumps(page))

    def test_archive_is_not_used_for_refusals_private_links_or_policy(self):
        cases = {
            "https://site.org/a": FetchResult("x", 403, "", "", "Forbidden"),
            "https://site.org/b?access_token=1": FetchResult("x", 404, "", "", "gone"),
            "https://wiki.corp.internal/a": FetchResult("x", 0, "", "", "no host"),
            "https://site.org/c": FetchResult("x", 0, "", "", "private address", blocked=True),
        }
        for url, result in cases.items():
            with self.subTest(url=url), self.assertRaises(RuntimeError):
                self._extract(url, {url: result})
            self.assertFalse([item for item in self.requested if "archive.org" in item])

    def test_javascript_page_is_rendered_or_explained(self):
        shell = FetchResult("https://app.org/", 200, "text/html", "<div id=root></div><script>" + "x" * 2_000 + "</script>")
        self.engine.browser = SimpleNamespace(open=lambda *args: SimpleNamespace(text="Rendered words"))
        self.assertIn("Rendered words", self._extract("https://app.org/", {"https://app.org": shell})["text"])

        def missing(*args):
            raise RuntimeError("browser is not installed")

        self.engine.browser = SimpleNamespace(open=missing)
        self.assertIn("needs JavaScript", json.dumps(self._extract("https://app.org/", {"https://app.org": shell})))

    def test_document_is_extracted_through_the_engine(self):
        page = self._extract("https://a.org/r.pdf", {"https://a.org": FetchResult("https://a.org/r.pdf", 200, "application/pdf", "", raw=make_pdf("Annual result 42"))})
        self.assertIn("Annual result 42", page["text"])
        self.assertEqual(page["confidence"], 0.85)

    def test_video_page_text_describes_the_video_and_withheld_captions(self):
        player = {"captions": {"playerCaptionsTracklistRenderer": {"captionTracks": [{"baseUrl": f"https://www.youtube.com/api/timedtext?n={n}", "languageCode": "en"} for n in range(3)]}}, "videoDetails": {"videoId": "abc", "title": "Rust talk", "author": "Conf", "lengthSeconds": "125", "viewCount": "9", "shortDescription": "All about borrowing"}}
        body = "<html><body>Menu Home<script>var ytInitialPlayerResponse = " + json.dumps(player) + ";</script></body></html>"
        page = self._extract("https://www.youtube.com/watch?v=abc", {"https://www.youtube.com/watch": FetchResult("https://www.youtube.com/watch?v=abc", 200, "text/html", body), "https://www.youtube.com/api/": FetchResult("x", 200, "text/xml", "")})
        for expected in ("Rust talk", "Channel: Conf", "Duration: 2:05", "All about borrowing"):
            self.assertIn(expected, page["text"])
        self.assertNotIn("Menu Home", page["text"])
        self.assertIn("does not provide them", json.dumps(page))
        self.assertEqual(len([item for item in self.requested if "timedtext" in item]), 1)


class SitemapTests(unittest.TestCase):
    def test_discovery_uses_robots_sitemap_index_and_llms_txt(self):
        pages = {
            "https://s.org/robots.txt": "User-agent: *\nSitemap: https://s.org/index.xml\n",
            "https://s.org/index.xml": "<sitemapindex><loc>https://s.org/blog.xml</loc><loc>https://s.org/pricing-map.xml</loc></sitemapindex>",
            "https://s.org/pricing-map.xml": "<urlset><loc>https://s.org/pricing?a=1&amp;b=2</loc><loc>https://evil.org/pricing</loc><loc>https://s.org/about</loc></urlset>",
            "https://s.org/llms.txt": "- [Pricing plans](https://s.org/plans)",
        }
        crawler = Crawler(trust_engine=SimpleNamespace(should_fetch=lambda url: SimpleNamespace(allowed=True, reason=None)))
        requested = []

        def fake(url, **_):
            requested.append(url)
            return FetchResult(url, 200, "text/plain", pages[url]) if url in pages else FetchResult(url, 404, "", "", "missing")

        with patch("agentweb.crawler.fetch_url", side_effect=fake):
            found = crawler.discover("https://s.org/", "pricing", 5)
        self.assertEqual(set(found), {"https://s.org/plans", "https://s.org/pricing?a=1&b=2"})
        self.assertLessEqual(len(requested), 7)
        requested.clear()
        with patch("agentweb.crawler.fetch_url", side_effect=fake):
            crawler.discover("https://s.org/project/", "pricing", 5)
        self.assertIn("https://s.org/project/sitemap.xml", requested)
        self.assertEqual(len(requested), len(set(requested)))

    def test_links_about_the_question_are_crawled_first(self):
        links = "".join(f'<a href="/{name}">x</a>' for name in ("one", "two", "three", "docker-guide"))
        crawler = Crawler(trust_engine=SimpleNamespace(should_fetch=lambda url: SimpleNamespace(allowed=True, reason=None)))

        def fake(url, **_):
            return FetchResult(url, 200, "text/html", links) if url == "https://s.org/" else FetchResult(url, 404, "", "", "missing")

        with patch("agentweb.crawler.fetch_url", side_effect=fake), patch.object(Crawler, "_allowed_by_robots", return_value=True):
            result = crawler.crawl("https://s.org/", max_pages=2, depth=1, query="docker")
        self.assertEqual([page.url for page in result.pages], ["https://s.org/", "https://s.org/docker-guide"])


if __name__ == "__main__":
    unittest.main()
