"""Search requests as agents really write them: operators, identifiers, pasted logs, other languages."""
from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import patch

import agentweb.mode_connectors as connectors
from agentweb.mcp_server import AgentWebMCPTools, _web_url, normalize_sites, search_text
from agentweb.mode_connectors import BranchSearchProvider, PaperByIdBranch, _question_language
from agentweb.synthesis import synthesize
from agentweb.web_search import SearchProviderError


class SearchQueryTests(unittest.TestCase):
    def setUp(self):
        self.asked: list[tuple[str, tuple[str, ...]]] = []
        self.requested: list[str] = []
        self.web_works = True

        def web(query, limit, freshness=None, sites=()):
            self.asked.append((query, sites))
            if not self.web_works:
                raise SearchProviderError("rate limited")
            return [{"url": f"https://{(sites or ('a.example',))[0]}/page", "title": query, "snippet": ""}]

        def fetch(url, *args, **kwargs):
            self.requested.append(url)
            if "wikipedia.org" in url:
                return {"query": {"search": [{"pageid": 1, "title": "T", "snippet": "S"}]}}
            if "api.crossref.org/works/" in url:
                return {"message": {"title": ["Paper"], "URL": "https://doi.org/10.1/x"}}
            if "stackexchange" in url:
                return {"items": [{"link": "https://stackoverflow.com/questions/1", "title": "Q"}]}
            return {}

        self.enterContext(patch.object(connectors, "_public_web_search", side_effect=web))
        self.enterContext(patch.object(connectors, "_json_get", side_effect=fetch))
        self.provider = BranchSearchProvider(None)

    def _urls(self, *args, **kwargs):
        return [item["url"] for item in self.provider.search_source(*args, **kwargs)["results"]]

    def test_site_operator_becomes_a_site_limit(self):
        self._urls("web", "asyncio gather site:docs.python.org")
        self._urls("web", "tuning site:https://www.postgresql.org/docs/")
        self.assertEqual(self.asked, [("asyncio gather", ("docs.python.org",)), ("tuning", ("postgresql.org",))])

    def test_grouped_sites_and_other_sources(self):
        self._urls("web", "tls handshake (site:wikipedia.org OR site:arxiv.org)")
        self.assertEqual(self.asked[-1], ("tls handshake", ("wikipedia.org", "arxiv.org")))
        self._urls("news", "ai site:bbc.com")
        self.assertEqual(self.asked[-1], ("ai news", ("bbc.com",)))
        self._urls("web", "Portland OR Seattle")
        self.assertEqual(self.asked[-1], ("Portland OR Seattle", ()))
        self._urls("web", "attention filetype:pdf site:arxiv.org")
        self.assertEqual(self.asked[-1], ("attention filetype:pdf", ("arxiv.org",)))
        with self.assertRaises(ValueError):
            self._urls("papers", "x", sites=("a.com",))

    def test_pdf_files_come_before_pages_about_them(self):
        urls = ["https://a.com/pdf-guide", "https://b.org/x.PDF", "https://arxiv.org/pdf/1706.03762"]
        with patch.object(connectors, "_public_web_search", return_value=[{"url": url, "title": "", "snippet": ""} for url in urls]):
            self.assertEqual(self._urls("web", "x filetype:pdf", sites=("a.com",)), [urls[1], urls[2], urls[0]])

    def test_excluded_sites_and_similar_words_stay_in_the_query(self):
        for query in ("rust -site:reddit.com", "what is website:builder.com"):
            self._urls("web", query)
            self.assertEqual(self.asked[-1], (query, ()))

    def test_cached_results_never_cross_sites(self):
        for number in range(200):
            self.assertEqual(self._urls("web", "same question", sites=(f"s{number}.example",)), [f"https://s{number}.example/page"])

    def test_paper_identifiers_find_the_paper_first(self):
        self.assertEqual(self._urls("web", "summary of (doi 10.1038/s41586-021-03819-2).")[0], "https://doi.org/10.1/x")
        self.assertTrue(self.requested[-1].endswith("/works/10.1038/s41586-021-03819-2"))
        for query, expected in (("arXiv:1706.03762", True), ("https://arxiv.org/abs/1706.03762v7", True), ("version 10.15 of 1706.03762", False), ("ratio 10.5/3", False)):
            self.assertEqual(PaperByIdBranch.matches(query), expected, query)

    def test_error_messages_reach_stack_overflow_without_a_web_engine(self):
        self.web_works = False
        self.assertIn("https://stackoverflow.com/questions/1", self._urls("web", "ECONNREFUSED 127.0.0.1:5432"))
        self.requested.clear()
        self._urls("web", "capital of Peru")
        self.assertFalse([url for url in self.requested if "stackexchange" in url])

    def test_sites_with_their_own_api_work_without_a_web_engine(self):
        self.web_works = False
        self.assertEqual(self._urls("web", "Berlin", sites=("de.wikipedia.org",)), ["https://de.wikipedia.org/?curid=1"])
        self.assertEqual(self._urls("web", "Berlin", sites=("unknown.example",)), [])
        tools = AgentWebMCPTools(SimpleNamespace(search_provider=self.provider))
        self.assertIn("agentweb_crawl", tools.search("Berlin site:unknown.example")["hint"])

    def test_question_script_selects_the_wikipedia(self):
        for text, language in (("東京の人口は", "ja"), ("北京人口", "zh"), ("столица Австралии", "ru"), ("서울 인구", "ko"), ("இந்தியா", "ta"), ("plain English", "en"), ("angle α in physics", "en"), ("Was ist die Hauptstadt von Australien?", "de"), ("Quelle est la capitale de l'Australie ?", "fr"), ("¿Cuál es la capital de Australia?", "es"), ("Qual é a capital da Austrália?", "pt"), ("why was die casting invented", "en"), ("De La Soul albums", "en"), ("Los Angeles population", "en"), ("Rio de Janeiro weather", "en"), ("Leonardo da Vinci", "en")):
            self.assertEqual(_question_language(text)[0], language, text)

    def test_filler_words_do_not_reach_the_search(self):
        self.assertEqual(_question_language("Qual è la capitale dell'Australia?"), ("it", "capitale Australia"))

    def test_highlighting_leaves_no_gaps_in_snippets(self):
        found = {"query": {"search": [{"pageid": 1, "title": "首都", "snippet": '<span class="searchmatch">日本</span>の<span class="searchmatch">首都</span>'}]}}
        with patch.object(connectors, "_json_get", return_value=found):
            self.assertEqual(connectors.WikipediaBranch().search("日本の首都")[0]["snippet"], "日本の首都")

    def test_long_task_is_not_repeated_in_the_answer(self):
        answer = synthesize([], "Explain why the sky is blue. " * 60).answer
        self.assertLess(len(answer), 420)

    def test_long_pasted_log_is_searched_by_its_error(self):
        log = "Traceback (most recent call last):\n" + '  File "app.py", line 1, in f\n' * 60 + "KeyError: 'user_id'"
        self.assertEqual(search_text(log), "KeyError: 'user_id'")
        self.assertLessEqual(len(search_text("word " * 400)), 500)
        self.assertEqual(len(search_text("x" * 900)), 500)
        with self.assertRaises(ValueError):
            search_text("  ")
        engine = SimpleNamespace(search_provider=self.provider)
        self.assertEqual(AgentWebMCPTools(engine).search(log)["searched_for"], "KeyError: 'user_id'")

    def test_addresses_are_accepted_without_a_scheme(self):
        for text, expected in (("example.com", "https://example.com"), ("docs.a.org/x?y=1", "https://docs.a.org/x?y=1"), ("a.com:8080/x", "https://a.com:8080/x"), ("http://a.com", "http://a.com"), ("javascript:alert(1)", "javascript:alert(1)"), ("ftp://a.com", "ftp://a.com"), ("169.254.169.254/x", "169.254.169.254/x"), ("user@a.com", "user@a.com"), ("localhost", "localhost")):
            self.assertEqual(_web_url(text), expected)

    def test_sites_are_accepted_as_people_write_them(self):
        self.assertEqual(normalize_sites(["*.python.org", "https://www.a.com:443/x", "b.com.", "münchen.de"]), ("python.org", "a.com", "b.com", "xn--mnchen-3ya.de"))
        for wrong in ("not a domain", "localhost", "*", ""):
            with self.assertRaises(ValueError):
                normalize_sites([wrong])


if __name__ == "__main__":
    unittest.main()
