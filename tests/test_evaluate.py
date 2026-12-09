"""The question sheet and the Phase 1 score, without an embedding server."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from src.answer import Answer, NOT_FOUND, Source
from src.evaluate import (
    EvalError,
    Question,
    Result,
    evaluate,
    load_questions,
    markdown,
    summarize,
)
from src.search import PageHit


def line(**fields) -> str:
    return json.dumps(fields)


def sheet(*lines: str) -> Path:
    handle = tempfile.NamedTemporaryFile(
        "w", suffix=".jsonl", delete=False, encoding="utf-8"
    )
    handle.write("\n".join(lines) + "\n")
    handle.close()
    return Path(handle.name)


def question(identifier: str = "q01", tag: str = "definition") -> Question:
    expect = () if tag == "refusal" else (("doc", 7),)
    return Question(
        id=identifier,
        question="what?",
        tag=tag,
        expect=expect,
        note="the page says so",
    )


def page(doc_id: str, number: int) -> PageHit:
    return PageHit(
        chunk_id=f"{doc_id}:{number}:1",
        doc_id=doc_id,
        page=number,
        text="text",
        score=0.5,
    )


class LoadQuestionsTest(unittest.TestCase):
    def test_a_valid_sheet_is_read_with_its_evidence(self) -> None:
        path = sheet(
            line(
                id="q01",
                tag="definition",
                question="what is a process?",
                expect=[["a", 1], ["a", 10]],
                note="definition",
            ),
            line(
                id="q02",
                tag="refusal",
                question="who won?",
                expect=[],
            ),
        )

        questions = load_questions(path)

        self.assertEqual([q.id for q in questions], ["q01", "q02"])
        self.assertEqual(questions[0].expect, (("a", 1), ("a", 10)))
        self.assertTrue(questions[1].refusal)

    def test_a_duplicate_id_is_an_error(self) -> None:
        path = sheet(
            line(id="q01", tag="definition", question="one", expect=[["a", 1]]),
            line(id="q01", tag="definition", question="two", expect=[["a", 2]]),
        )

        with self.assertRaises(EvalError) as caught:
            load_questions(path)

        self.assertIn("duplicate", str(caught.exception))

    def test_an_unknown_tag_is_an_error(self) -> None:
        path = sheet(
            line(id="q01", tag="vibes", question="one", expect=[["a", 1]])
        )

        with self.assertRaises(EvalError) as caught:
            load_questions(path)

        self.assertIn("vibes", str(caught.exception))

    def test_a_refusal_cannot_expect_a_page(self) -> None:
        path = sheet(
            line(id="q01", tag="refusal", question="one", expect=[["a", 1]])
        )

        with self.assertRaises(EvalError):
            load_questions(path)

    def test_an_answerable_question_needs_a_page(self) -> None:
        path = sheet(line(id="q01", tag="definition", question="one", expect=[]))

        with self.assertRaises(EvalError):
            load_questions(path)

    def test_the_committed_sheet_parses(self) -> None:
        questions = load_questions()

        self.assertGreaterEqual(len(questions), 15)
        self.assertEqual(len({q.id for q in questions}), len(questions))


class ResultTest(unittest.TestCase):
    def test_rank_is_the_first_expected_page(self) -> None:
        result = Result(
            question=question(),
            ranked=[("other", 1), ("doc", 7), ("doc", 9)],
            latency_ms=1.0,
        )

        self.assertEqual(result.rank, 2)
        self.assertFalse(result.hit_at(1))
        self.assertTrue(result.hit_at(5))
        self.assertEqual(result.reciprocal_rank, 0.5)

    def test_a_missing_page_has_no_rank(self) -> None:
        result = Result(question=question(), ranked=[("other", 1)], latency_ms=1.0)

        self.assertIsNone(result.rank)
        self.assertFalse(result.hit_at(5))
        self.assertEqual(result.reciprocal_rank, 0.0)

    def test_only_cited_pages_count(self) -> None:
        reply = Answer(
            question="q",
            text="Answer with [2].",
            sources=[
                Source(marker=1, chunk_id="a:1:1", doc_id="other", page=1, score=0.4),
                Source(marker=2, chunk_id="doc:7:1", doc_id="doc", page=7, score=0.3),
            ],
            model="m",
        )
        result = Result(
            question=question(), ranked=[], latency_ms=1.0, answer=reply
        )

        self.assertEqual(result.cited, [("doc", 7)])
        self.assertTrue(result.citation_hit)

    def test_an_answer_that_never_cites_the_page_is_not_a_hit(self) -> None:
        reply = Answer(
            question="q",
            text="Answer without a marker.",
            sources=[
                Source(marker=1, chunk_id="doc:7:1", doc_id="doc", page=7, score=0.4)
            ],
            model="m",
        )
        result = Result(question=question(), ranked=[], latency_ms=1.0, answer=reply)

        self.assertEqual(result.cited, [])
        self.assertFalse(result.citation_hit)


class SummarizeTest(unittest.TestCase):
    def test_hit_rates_and_mrr_are_counted_per_tag(self) -> None:
        results = [
            Result(question=question("q01"), ranked=[("doc", 7)], latency_ms=10),
            Result(question=question("q02"), ranked=[("x", 1), ("doc", 7)], latency_ms=20),
            Result(
                question=question("q03"),
                ranked=[("x", 1), ("y", 2), ("z", 3)],
                latency_ms=30,
            ),
            Result(
                question=question("r01", tag="refusal"),
                ranked=[],
                latency_ms=40,
            ),
        ]

        rows = summarize(results, k=5)
        definition = next(row for row in rows if row.tag == "definition")
        refusal = next(row for row in rows if row.tag == "refusal")

        self.assertEqual(definition.answerable, 3)
        self.assertEqual(definition.hit1, 1)
        self.assertEqual(definition.hitk, 2)
        self.assertAlmostEqual(definition.mrr, (1 + 0.5) / 3)
        self.assertEqual(refusal.answerable, 0)
        self.assertEqual(refusal.refusals, 1)

    def test_refusals_score_abstention_only_when_answers_ran(self) -> None:
        reply = Answer(question="q", text=NOT_FOUND, sources=[], model="m")
        results = [
            Result(
                question=question("r01", tag="refusal"),
                ranked=[],
                latency_ms=1,
                answer=reply,
            )
        ]

        row = summarize(results)[0]

        self.assertEqual(row.abstained, 1)
        self.assertEqual(row.cited, 0)


class EvaluateTest(unittest.TestCase):
    def test_retrieval_only_asks_for_k_pages(self) -> None:
        questions = [question("q01"), question("q02")]
        index = mock.Mock()
        index.lexical_index.return_value = None

        with mock.patch(
            "src.evaluate.search_pages",
            return_value=[page("doc", 7)],
        ) as patched:
            results = evaluate(
                questions, index=index, k=3, hybrid=True, answers=False
            )

        self.assertEqual(len(results), 2)
        self.assertEqual(results[0].rank, 1)
        self.assertEqual(patched.call_count, 2)
        self.assertEqual(patched.call_args.kwargs["k"], 3)
        self.assertTrue(patched.call_args.kwargs["hybrid"])

    def test_answers_mode_uses_the_sources_the_model_saw(self) -> None:
        reply = Answer(
            question="q",
            text="See [1].",
            sources=[
                Source(marker=1, chunk_id="doc:7:1", doc_id="doc", page=7, score=0.5)
            ],
            model="m",
        )

        with mock.patch("src.evaluate.ask", return_value=reply):
            results = evaluate(
                [question("q01")],
                index=mock.Mock(),
                k=5,
                hybrid=True,
                answers=True,
            )

        self.assertEqual(results[0].ranked, [("doc", 7)])
        self.assertTrue(results[0].citation_hit)


class MarkdownTest(unittest.TestCase):
    def test_the_table_names_the_configuration_and_the_counts(self) -> None:
        results = [
            Result(question=question("q01"), ranked=[("doc", 7)], latency_ms=12),
            Result(question=question("q02"), ranked=[("doc", 7)], latency_ms=13),
            Result(
                question=question("q03"),
                ranked=[("x", 1)],
                latency_ms=14,
            ),
        ]

        text = markdown(results, k=5, hybrid=True)

        self.assertIn("top 5 pages, hybrid", text)
        self.assertIn("| definition | 3 | 2/3 (67%) | 2/3 (67%) |", text)
        self.assertIn("q01: what?", text)


if __name__ == "__main__":
    unittest.main()
