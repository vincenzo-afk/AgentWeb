"""Ranking and passage selection: the right page first, the right sentence quoted."""

import unittest
from unittest.mock import patch

from agentweb import mode_connectors
from agentweb.compaction import matching_row, relevance, relevant_excerpt
from agentweb.mode_connectors import StackExchangeBranch
from agentweb.models import Source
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


if __name__ == "__main__":
    unittest.main()
