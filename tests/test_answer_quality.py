"""Ranking and passage selection: the right page first, the right sentence quoted."""

import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler
from types import SimpleNamespace
from unittest.mock import patch
from urllib.request import urlopen

from agentweb import mode_connectors
from agentweb.api import _GracefulHTTPServer
from agentweb.compaction import compact_page, compact_research, matching_row, query_terms, relevance, relevant_excerpt, respelled
from agentweb.fetch import extract_metadata
from agentweb.mode_connectors import BranchSearchProvider, QuickFactBranch, StackExchangeBranch
from agentweb.models import Source
from agentweb.parser import parse
from agentweb.ranking import rank
from agentweb.synthesis import synthesize


def source(name, title, snippet, **extra):
    return Source(id=name, url=f"https://{name}.example/", title=title, snippet=snippet, trust_score=0.7, **extra)


class RelevanceTests(unittest.TestCase):
    def test_page_about_the_subject_beats_pages_that_mention_it(self):
        scores = relevance("What is the capital of Kazakhstan?", [
            ("Kazakhstan - Wikipedia", "A country in Central Asia"),
            ("Capital punishment in Kazakhstan - Wikipedia", "Law in Kazakhstan"),
            ("Burmese python", "A snake"),
        ])
        self.assertEqual(scores.index(max(scores)), 0)
        self.assertEqual(scores[2], 0.0)

    def test_irrelevant_sources_are_left_out_unless_requested(self):
        sources = [source("a", "Python 3.13 release", "Python 3.13 was released in October 2024."), source("b", "Burmese python", "A large snake.")]
        included = lambda **options: {item.source.id for item in rank(sources, "When was Python 3.13 released?", **options) if item.include}  # noqa: E731
        self.assertEqual(included(), {"a"})
        self.assertEqual(included(pinned={"b"}), {"a", "b"})

    def test_empty_inputs(self):
        self.assertEqual(relevance("query", []), [])
        self.assertEqual(relevance("", [("a", "b")]), [0.0])
        self.assertEqual(rank([], "query"), [])


class PassageTests(unittest.TestCase):
    filler = " ".join(f"The language has feature number {n}." for n in range(40))

    def test_creation_question_finds_the_creator(self):
        text = f"Rust is a programming language. {self.filler} Graydon Hoare designed Rust at Mozilla. {self.filler} The Rust Programming Language."
        self.assertIn("Graydon Hoare", relevant_excerpt(text, "Who created the Rust programming language?", 200, "Rust (programming language)")[0])

    def test_when_question_prefers_a_date_and_ignores_the_version_number(self):
        text = f"Python 3.13 added a JIT compiler. {self.filler} Python 3.13 was released in October 2024. {self.filler}"
        self.assertIn("October 2024", relevant_excerpt(text, "When was Python 3.13 released?", 60, "History of Python")[0])

    def test_reference_lists_do_not_outrank_statements(self):
        text = f"↑ \"Boiling point of ethanol\" . Retrieved May 3, 2020 . {self.filler} The boiling point of ethanol is 78 °C."
        self.assertIn("78 °C", relevant_excerpt(text, "What is the boiling point of ethanol?", 60)[0])

    def test_fact_table_row_is_matched_by_label(self):
        table = [["Marie Curie"], ["Born", "Maria [ 1 ] 7 November 1867"], ["Known for", "being born"], ["", "x"], "broken"]
        self.assertEqual(matching_row("When was Marie Curie born?", [table], "Marie Curie"), "Born | Maria 7 November 1867")
        self.assertIsNone(matching_row("What is the weather?", [table], "Marie Curie"))
        self.assertIsNone(matching_row("", [table]))

    def test_answer_quotes_the_matching_row(self):
        item = source("a", "Mount Everest", "Highest mountain.", structured_data={"tables": [[["Everest"], ["Elevation", "8,848.86 m"]]]})
        result = synthesize(rank([item], "What is the height of Mount Everest?"), "What is the height of Mount Everest?")
        self.assertIn("Elevation | 8,848.86 m", result.answer)


class StackOverflowAnswerTests(unittest.TestCase):
    questions = {"items": [{"question_id": 1, "link": "https://stackoverflow.com/q/1", "title": "A &amp; B", "answer_count": 2}, {"question_id": 2, "link": "https://stackoverflow.com/q/2", "title": "Open", "answer_count": 0, "tags": ["x"]}]}

    def test_best_answer_is_quoted_and_unanswered_questions_are_dropped(self):
        answers = {"items": [{"question_id": 1, "body": "<p>Use <code>git reset</code>.</p>"}, {"question_id": 1, "body": "worse"}]}
        with patch.object(mode_connectors, "_json_get", side_effect=[self.questions, answers]):
            rows = StackExchangeBranch().search("git reset", 5)
        self.assertEqual([(row["title"], "git reset" in row["snippet"]) for row in rows], [("A & B", True)])

    def test_questions_survive_when_answers_cannot_be_loaded(self):
        with patch.object(mode_connectors, "_json_get", side_effect=[self.questions, TimeoutError()]):
            self.assertEqual(len(StackExchangeBranch().search("git reset", 5)), 2)


class ReadableTextTests(unittest.TestCase):
    body = "<p>" + "Real content sentence. " * 20 + "</p>"

    def _text(self, markup):
        return parse(markup.encode(), "text/html").text

    def test_menus_and_footers_are_left_out(self):
        text = self._text(f"<header>Sign in</header><nav>Home<nav>Deep</nav>Shop</nav><div role='navigation'>Menu<div>More</div></div><main><header><h1>Title</h1></header>{self.body}<sup class='reference'>[1]</sup></main><footer>Imprint</footer>")
        self.assertTrue(text.startswith("Title\nReal content"))
        for noise in ("Sign in", "Home", "Deep", "Shop", "Menu", "More", "Imprint", "[1]"):
            self.assertNotIn(noise, text)

    def test_links_in_menus_are_still_found(self):
        self.assertEqual(parse(f"<nav><a href='/a'>A</a></nav><main>{self.body}</main>".encode(), "text/html").links, ["/a"])

    def test_unclear_markup_falls_back_to_the_whole_page(self):
        self.assertIn("Real content", self._text(f"<nav>Home{self.body}"))  # the menu is never closed
        self.assertIn("Real content", self._text(f"<main>Loading</main>{self.body}"))
        self.assertEqual(self._text("<nav>Only a menu</nav>"), "Only a menu")
        self.assertEqual(self._text(""), "")

    def test_code_keeps_its_lines_and_words_are_not_split(self):
        text = self._text("<p>A <b>bold</b>, word</p><pre>def f():\n    return 1</pre><table><tr><td>k</td><td><p>v</p></td></tr></table>")
        self.assertEqual(text, "A bold, word\ndef f():\n    return 1\nk v")

    def test_metadata_is_fast_without_a_description(self):
        page = "<title>T</title>" + '<meta property="x" content="y">' * 2_000 + "x" * 2_000_000
        started = time.perf_counter()
        self.assertEqual(extract_metadata(page), ("T", ""))
        self.assertLess(time.perf_counter() - started, 1.0)
        self.assertEqual(extract_metadata("<meta content='It&#39;s' name=\"Description\">")[1], "It's")


class ResponseShapeTests(unittest.TestCase):
    def test_small_budget_keeps_the_text(self):
        page = {"url": "https://a.example", "title": "T" * 300, "description": "d" * 300, "media": {"title": "m" * 300, "author": "a" * 200}, "text": "Body text. " * 500, "parse_warnings": ["w" * 200] * 5}
        result = compact_page(page, max_chars=900)
        self.assertNotIn("error", result)
        self.assertIn("Body text.", result["text"])

    def test_citations_are_joined_per_source(self):
        payload = {"answer": "h" * 100, "sources": [{"id": "a"}, {"id": "b"}], "citations": [
            {"claim_span": [0, 9], "source_ids": ["a", "b"]}, {"claim_span": [10, 20], "source_ids": ["a"]}, {"claim_span": [21, 30], "source_ids": ["a"]}, {"claim_span": [31, 40], "source_ids": ["b"]}]}
        self.assertEqual(compact_research(payload)["citations"], [{"claim_span": [10, 30], "source_ids": ["a"]}, {"claim_span": [31, 40], "source_ids": ["b"]}])
        only = {"answer": "h" * 100, "sources": [{"id": "a"}], "citations": [{"claim_span": [0, 9], "source_ids": ["a"]}]}
        self.assertEqual(len(compact_research(only)["citations"]), 1)


class SlowSourceTests(unittest.TestCase):
    def _provider(self, rows):
        release = threading.Event()
        self.addCleanup(release.set)
        slow = SimpleNamespace(name="slow", search=lambda *args: release.wait(5) and [])
        primary = SimpleNamespace(search=lambda query, limit=10, freshness=None: rows)
        provider = BranchSearchProvider(primary, {"focus": [slow]})
        provider.patience_seconds = 0.1
        return provider, release

    def test_slow_source_does_not_delay_a_sufficient_result(self):
        provider, _ = self._provider([{"url": f"https://a.example/{n}", "title": "t"} for n in range(3)])
        started = time.monotonic()
        self.assertEqual(len(provider.search_many(["q"], mode="focus", limit=3)), 3)
        self.assertLess(time.monotonic() - started, 3)
        self.assertEqual(provider.last_metadata["failures"], {"slow": "too slow"})

    def test_slow_source_is_awaited_when_there_is_too_little(self):
        provider, release = self._provider([])
        threading.Timer(0.5, release.set).start()
        provider.search_many(["q"], mode="focus", limit=3)
        self.assertEqual(provider.last_metadata["failures"], {})


class QuickFactTests(unittest.TestCase):
    def test_current_population_comes_from_wikidata(self):
        def claim(amount, year, rank="normal", **qualifiers):
            return {"rank": rank, "mainsnak": {"datavalue": {"value": {"amount": amount, "unit": "1"}}}, "qualifiers": {"P585": [{"datavalue": {"value": {"time": f"+{year}-01-01T00:00:00Z"}}}], **qualifiers}}

        claims = {"claims": {"P1082": [claim("+300000", 2010), claim("+394324", 2026), claim("+1", 2030, "deprecated"), claim("+2", 2031, P582=[{}])]}}
        with patch.object(mode_connectors.WikidataBranch, "search", return_value=[{"url": "https://www.wikidata.org/wiki/Q189"}]), patch.object(mode_connectors, "_json_get", return_value=claims) as get:
            rows = QuickFactBranch().search("What is the population of Iceland?")
        self.assertEqual(rows[0]["snippet"], "Iceland's population is 394,324 (2026).")
        self.assertEqual(get.call_count, 1)


class ShutdownTests(unittest.TestCase):
    def test_close_waits_for_the_running_request(self):
        finished = threading.Event()

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.flush()
                time.sleep(0.3)
                finished.set()

            def log_message(self, *args):
                pass

        server = _GracefulHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        response = urlopen(f"http://127.0.0.1:{server.server_port}/", timeout=5)
        server.shutdown()
        server.server_close()
        self.assertTrue(finished.is_set())
        response.close()


class SpellingTests(unittest.TestCase):
    RESULTS = ["Paris is the capital of France", "France: capital city Paris", "The capital of France", "teh road app"]

    def test_mistyped_words_follow_the_search_results(self):
        self.assertEqual(respelled("wat is teh captial of frnace", self.RESULTS), "is capital of france")

    def test_correct_and_unknown_words_are_kept(self):
        for query in ("What is the capital of France?", "What is the capital of Wakanda?", "max_connections default", "https://a.example/captial"):
            self.assertEqual(respelled(query, self.RESULTS), query)
        self.assertEqual(respelled("captial", []), "captial")

    def test_symbol_names_are_words(self):
        self.assertEqual(query_terms("C++ vs C# main difference"), {"c++", "c#", "main", "difference"})
        best, other = relevance("C++ vs C# main difference", [("C Sharp and C++ compared", "The difference is memory."), ("Paul vs. Tyson", "The main age difference.")])
        self.assertGreater(best, other)


if __name__ == "__main__":
    unittest.main()
