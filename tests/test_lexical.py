"""Tokenizer, stemmer, BM25, coverage and the repeated-term gate."""

from __future__ import annotations

import unittest

import numpy as np

from src import lexical
from src.lexical import LexicalIndex, tokens


def page(doc_id: str, number: int, text: str) -> dict:
    return {
        "chunk_id": f"{doc_id}:{number}:1",
        "doc_id": doc_id,
        "page": number,
        "ordinal": 1,
        "text": text,
    }


class TokenizerTest(unittest.TestCase):
    def test_identifiers_survive(self) -> None:
        self.assertEqual(
            tokens("GPIO4 and I2C0 at 0x40014000"), ["gpio4", "i2c0", "0x40014000"]
        )

    def test_stopwords_and_instruction_words_are_dropped(self) -> None:
        self.assertEqual(tokens("explain the process in detail"), ["process"])

    def test_plural_stemming_is_minimal(self) -> None:
        self.assertEqual(lexical.stem("states"), "state")
        self.assertEqual(lexical.stem("processes"), "process")
        self.assertEqual(lexical.stem("entries"), "entry")
        # Not Porter: these are different words on this corpus.
        self.assertEqual(lexical.stem("processor"), "processor")
        self.assertEqual(lexical.stem("status"), "status")
        self.assertEqual(lexical.stem("analysis"), "analysis")

    def test_punctuation_and_case_do_not_matter(self) -> None:
        self.assertEqual(tokens("States, states! STATE."), ["state", "state", "state"])


class BuildTest(unittest.TestCase):
    def test_chunks_of_one_page_are_aggregated(self) -> None:
        records = [
            page("a", 1, "process states"),
            {**page("a", 1, "running ready"), "chunk_id": "a:1:2", "ordinal": 2},
            page("a", 2, "paging"),
        ]

        index = LexicalIndex.build(records)

        self.assertEqual(index.keys, [("a", 1), ("a", 2)])
        self.assertEqual(index.tf[0], {"process": 1, "state": 1, "running": 1, "ready": 1})
        self.assertEqual(index.df["process"], 1)
        self.assertEqual(index.n, 2)
        self.assertEqual(index.avgdl, 2.5)

    def test_keys_can_be_pinned_by_the_caller(self) -> None:
        records = [page("b", 2, "x"), page("a", 1, "y")]

        index = LexicalIndex.build(records, [("a", 1), ("b", 2)])

        self.assertEqual(index.keys, [("a", 1), ("b", 2)])
        self.assertEqual(index.row_of[("b", 2)], 1)


class ScoringTest(unittest.TestCase):
    def index(self) -> LexicalIndex:
        return LexicalIndex.build(
            [
                page("a", 1, "process states running ready blocked"),
                page("a", 2, "process creation fork exec"),
                page("a", 3, "process process process"),
                page("b", 1, "state diagram of a button circuit"),
                page("b", 2, "state machine clock diagram"),
            ]
        )

    def test_a_page_with_the_term_beats_one_without_it(self) -> None:
        bm25 = self.index().scores("process")

        self.assertGreater(bm25[0], bm25[3])
        self.assertEqual(bm25[3], 0.0)

    def test_more_occurrences_score_higher(self) -> None:
        bm25 = self.index().scores("process")

        self.assertGreater(bm25[2], bm25[0])

    def test_a_term_nobody_has_scores_zero_everywhere(self) -> None:
        bm25 = self.index().scores("hypervisor")

        self.assertTrue(np.all(bm25 == 0))

    def test_query_term_frequency_is_capped_not_ignored(self) -> None:
        index = self.index()
        once = index.scores("process")
        twice = index.scores("process process")

        self.assertGreater(twice[0], once[0])


class FocusTest(unittest.TestCase):
    def index(self) -> LexicalIndex:
        return LexicalIndex.build(
            [
                page("a", 1, "process states"),
                page("a", 2, "process creation"),
                page("a", 3, "process scheduling"),
                page("b", 1, "state diagram"),
                page("b", 2, "state"),
            ]
        )

    def test_a_repeated_content_word_is_the_focus(self) -> None:
        self.assertEqual(self.index().focus("the process and its process states"), ("process",))

    def test_a_word_once_is_not_a_gate(self) -> None:
        self.assertEqual(self.index().focus("what is a process"), ())

    def test_instruction_words_cannot_gate(self) -> None:
        self.assertEqual(self.index().focus("explain explain the process"), ())

    def test_an_unknown_repeated_word_cannot_gate(self) -> None:
        self.assertEqual(self.index().focus("flux capacitor flux capacitor"), ())

    def test_ties_are_all_returned_sorted(self) -> None:
        # "process" and "state" each appear twice and on enough pages.
        self.assertEqual(
            self.index().focus("process state process state"),
            ("process", "state"),
        )

    def test_contains_is_a_per_page_mask(self) -> None:
        mask = self.index().contains("process")

        self.assertEqual(mask.tolist(), [True, True, True, False, False])


if __name__ == "__main__":
    unittest.main()
