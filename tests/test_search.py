"""Cosine ranking and the vector-to-chunk join, without an embedding server."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from src import embed
from src.search import SearchError, SearchIndex, load_index, search


def write_chunks(path: Path, records: list[dict]) -> Path:
    path.write_text(
        "\n".join(json.dumps(record) for record in records) + "\n", encoding="utf-8"
    )
    return path


def record(chunk_id: str, page: int, text: str) -> dict:
    doc_id, _, _ = chunk_id.partition(":")
    return {
        "chunk_id": chunk_id,
        "doc_id": doc_id,
        "page": page,
        "ordinal": 1,
        "text": text,
    }


class SearchTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.vectors = self.tmp / "vectors"
        self.chunks = self.tmp / "chunks"
        self.chunks.mkdir()

    def write_pair(self, ids: list[str], vectors: list[list[float]], records: list[dict]) -> None:
        write_chunks(self.chunks / "abc123.jsonl", records)
        embed.write_index(
            self.vectors / "abc123.npz",
            chunk_ids=ids,
            vectors=np.asarray(vectors, dtype=np.float32),
            model="test-model",
            chunks_sha256="hash",
        )

    def test_ranking_is_by_cosine_similarity(self) -> None:
        self.write_pair(
            ["doc:10:1", "doc:20:1"],
            [[3.0, 0.0], [0.0, 2.0]],
            [record("doc:10:1", 10, "process"), record("doc:20:1", 20, "thread")],
        )
        index = load_index(self.vectors, self.chunks)
        hits = index.search_vector(np.array([1.0, 0.0]), k=2)

        self.assertEqual([hit.page for hit in hits], [10, 20])
        self.assertAlmostEqual(hits[0].score, 1.0, places=5)
        self.assertAlmostEqual(hits[1].score, 0.0, places=5)

    def test_a_long_query_is_normalised_before_comparison(self) -> None:
        self.write_pair(
            ["doc:1:1", "doc:2:1"],
            [[1.0, 0.0], [0.0, 1.0]],
            [record("doc:1:1", 1, "a"), record("doc:2:1", 2, "b")],
        )
        index = load_index(self.vectors, self.chunks)
        hits = index.search_vector(np.array([100.0, 0.0]))

        self.assertEqual(hits[0].page, 1)
        self.assertAlmostEqual(hits[0].score, 1.0, places=5)

    def test_k_larger_than_the_index_returns_everything(self) -> None:
        self.write_pair(
            ["doc:1:1"],
            [[1.0, 0.0]],
            [record("doc:1:1", 1, "only chunk")],
        )
        index = load_index(self.vectors, self.chunks)
        self.assertEqual(len(index.search_vector(np.array([1.0, 0.0]), k=10)), 1)

    def test_records_are_joined_by_chunk_id_not_by_file_order(self) -> None:
        # The vectors deliberately list the second chunk first.
        self.write_pair(
            ["doc:20:1", "doc:10:1"],
            [[0.0, 1.0], [1.0, 0.0]],
            [record("doc:10:1", 10, "process"), record("doc:20:1", 20, "thread")],
        )
        index = load_index(self.vectors, self.chunks)
        hits = index.search_vector(np.array([1.0, 0.0]), k=1)

        self.assertEqual(hits[0].chunk_id, "doc:10:1")
        self.assertEqual(hits[0].text, "process")
        self.assertEqual(hits[0].page, 10)

    def test_a_missing_chunk_file_is_a_clear_error(self) -> None:
        embed.write_index(
            self.vectors / "orphan.npz",
            chunk_ids=["doc:1:1"],
            vectors=np.ones((1, 2), dtype=np.float32),
            model="m",
            chunks_sha256="h",
        )
        with self.assertRaises(SearchError):
            load_index(self.vectors, self.chunks)

    def test_search_embeds_the_question_then_ranks(self) -> None:
        self.write_pair(
            ["doc:1:1", "doc:2:1"],
            [[1.0, 0.0], [0.0, 1.0]],
            [record("doc:1:1", 1, "a"), record("doc:2:1", 2, "b")],
        )
        index = SearchIndex(
            np.array([[1.0, 0.0], [0.0, 1.0]]),
            [record("doc:1:1", 1, "a"), record("doc:2:1", 2, "b")],
        )

        with mock.patch("src.search.embed_texts", return_value=np.array([[0.0, 5.0]])):
            hits = search("anything", index=index, k=1)

        self.assertEqual(hits[0].page, 2)
        self.assertEqual(hits[0].chunk_id, "doc:2:1")

    def test_empty_question_is_rejected(self) -> None:
        with self.assertRaises(SearchError):
            search("   ")

    def test_zero_query_vector_is_rejected(self) -> None:
        index = SearchIndex(np.ones((1, 2)), [record("doc:1:1", 1, "a")])
        with self.assertRaises(SearchError):
            index.search_vector(np.zeros(2))


if __name__ == "__main__":
    unittest.main()
