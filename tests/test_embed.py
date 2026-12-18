"""The point of the vector cache is that a second run does not call the model.

These tests fake the model call, so they run without LM Studio and still prove the
cache decision: same chunks + same model -> load; either changes -> rebuild.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from src import embed, settings


def write_chunks(path: Path, records: list[dict]) -> Path:
    path.write_text(
        "\n".join(json.dumps(record) for record in records) + "\n", encoding="utf-8"
    )
    return path


def fake_embed(texts, **kwargs):
    return np.ones((len(texts), 4), dtype=np.float32)


class EmbedCacheTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.chunks = write_chunks(
            self.tmp / "abc123.jsonl",
            [
                {"chunk_id": "doc:1:1", "text": "first chunk"},
                {"chunk_id": "doc:1:2", "text": "second chunk"},
            ],
        )
        self.out = self.tmp / "vectors"

    def test_second_build_is_loaded_not_recomputed(self) -> None:
        with mock.patch("src.embed.embed_texts", side_effect=fake_embed) as model:
            first, first_status = embed.build_file(self.chunks, out_dir=self.out)
            second, second_status = embed.build_file(self.chunks, out_dir=self.out)

        self.assertEqual(first_status, "built")
        self.assertEqual(second_status, "cached")
        self.assertEqual(model.call_count, 1)  # the whole point
        self.assertEqual(first.chunk_ids, ["doc:1:1", "doc:1:2"])
        self.assertEqual(second.vectors.shape, (2, 4))
        self.assertEqual(second.model, settings.DEFAULTS["embed_model"])

    def test_changing_the_model_invalidates_the_cache(self) -> None:
        with mock.patch("src.embed.embed_texts", side_effect=fake_embed) as model:
            embed.build_file(self.chunks, out_dir=self.out)
            index, status = embed.build_file(
                self.chunks, out_dir=self.out, model="another-embedder"
            )

        self.assertEqual(status, "built")
        self.assertEqual(model.call_count, 2)
        self.assertEqual(index.model, "another-embedder")

    def test_changed_chunks_invalidate_the_cache(self) -> None:
        with mock.patch("src.embed.embed_texts", side_effect=fake_embed) as model:
            embed.build_file(self.chunks, out_dir=self.out)
            write_chunks(
                self.chunks,
                [
                    {"chunk_id": "doc:1:1", "text": "first chunk"},
                    {"chunk_id": "doc:1:2", "text": "second chunk"},
                    {"chunk_id": "doc:1:3", "text": "a new chunk"},
                ],
            )
            index, status = embed.build_file(self.chunks, out_dir=self.out)

        self.assertEqual(status, "built")
        self.assertEqual(model.call_count, 2)
        self.assertEqual(index.size, 3)

    def test_force_rebuilds_even_when_current(self) -> None:
        with mock.patch("src.embed.embed_texts", side_effect=fake_embed) as model:
            embed.build_file(self.chunks, out_dir=self.out)
            _, status = embed.build_file(self.chunks, out_dir=self.out, force=True)

        self.assertEqual(status, "built")
        self.assertEqual(model.call_count, 2)

    def test_corrupt_vector_file_is_rebuilt(self) -> None:
        self.out.mkdir(parents=True)
        embed.vectors_path(self.chunks, self.out).write_text("not an npz")

        with mock.patch("src.embed.embed_texts", side_effect=fake_embed) as model:
            _, status = embed.build_file(self.chunks, out_dir=self.out)

        self.assertEqual(status, "built")
        self.assertEqual(model.call_count, 1)

    def test_prefix_helpers_only_prefix_nomic_models(self) -> None:
        self.assertEqual(embed.query_prefix("nomic-embed-text"), "search_query: ")
        self.assertEqual(embed.query_prefix("nomic-embed-text:latest"), "search_query: ")
        self.assertEqual(embed.document_prefix("nomic-embed-text"), "search_document: ")
        self.assertEqual(embed.query_prefix("mxbai-embed-large"), "")
        self.assertEqual(embed.document_prefix("mxbai-embed-large"), "")
        self.assertEqual(embed.document_prefix(None), "")

    def test_chunks_are_embedded_with_the_document_prefix(self) -> None:
        seen: list[list[str]] = []

        def capture(texts, **kwargs):
            seen.append(list(texts))
            return np.ones((len(texts), 4), dtype=np.float32)

        with mock.patch("src.embed.embed_texts", side_effect=capture):
            nomic, _ = embed.build_file(self.chunks, out_dir=self.out, model="nomic-embed-text")
            other, _ = embed.build_file(self.chunks, out_dir=self.out, model="another-embedder")

        self.assertEqual(
            seen[0], ["search_document: first chunk", "search_document: second chunk"]
        )
        self.assertEqual(nomic.doc_prefix, "search_document: ")
        self.assertEqual(seen[1], ["first chunk", "second chunk"])  # no prefix
        self.assertEqual(other.doc_prefix, "")

    def test_vectors_built_without_the_prefix_are_rebuilt(self) -> None:
        embed.write_index(
            embed.vectors_path(self.chunks, self.out),
            chunk_ids=["doc:1:1", "doc:1:2"],
            vectors=np.ones((2, 4), dtype=np.float32),
            model="nomic-embed-text",
            chunks_sha256=embed.chunks_digest(self.chunks),
        )  # same chunks, same model, but no doc_prefix: the old, prefix-less index

        with mock.patch("src.embed.embed_texts", side_effect=fake_embed) as model:
            index, status = embed.build_file(
                self.chunks, out_dir=self.out, model="nomic-embed-text"
            )

        self.assertEqual(status, "built")
        self.assertEqual(model.call_count, 1)
        self.assertEqual(index.doc_prefix, "search_document: ")

    def test_a_file_from_before_the_prefix_column_reads_as_empty_prefix(self) -> None:
        self.out.mkdir(parents=True)
        legacy = self.out / "legacy.npz"
        np.savez(
            legacy,
            vectors=np.ones((1, 4), dtype=np.float32),
            chunk_ids=np.asarray(["doc:1:1"], dtype=np.str_),
            model=np.asarray("nomic-embed-text"),
            chunks_sha256=np.asarray("abc"),
            built_at=np.asarray("2026-12-08T00:00:00+00:00"),
        )
        self.assertEqual(embed.load_vectors(legacy).doc_prefix, "")

    def test_vectors_path_matches_the_chunk_stem(self) -> None:
        self.assertEqual(embed.vectors_path(self.chunks, self.out), self.out / "abc123.npz")

    def test_write_and_load_round_trip(self) -> None:
        target = self.out / "round.npz"
        matrix = np.arange(6, dtype=np.float32).reshape(2, 3)
        embed.write_index(
            target,
            chunk_ids=["a:1:1", "a:1:2"],
            vectors=matrix,
            model="m",
            chunks_sha256="deadbeef",
        )

        index = embed.load_vectors(target)
        self.assertEqual(index.chunk_ids, ["a:1:1", "a:1:2"])
        self.assertEqual(index.dim, 3)
        self.assertEqual(index.chunks_sha256, "deadbeef")
        np.testing.assert_array_equal(index.vectors, matrix)
        self.assertEqual(list(self.out.glob("*.tmp.npz")), [])

    def test_load_rejects_a_non_vector_file(self) -> None:
        broken = self.tmp / "broken.npz"
        broken.write_text("nope", encoding="utf-8")
        with self.assertRaises(embed.EmbedError):
            embed.load_vectors(broken)

    def test_embedding_no_texts_needs_no_server(self) -> None:
        vectors = embed.embed_texts([])
        self.assertEqual(vectors.shape, (0, 0))

    def test_a_transient_runner_failure_is_retried(self) -> None:
        calls = {"count": 0}

        def flaky(url, payload, timeout, **kwargs):
            calls["count"] += 1
            if calls["count"] < 3:
                raise embed.EmbedUnavailable("device lost")
            return {"data": [{"index": i, "embedding": [0.5, 0.5]} for i, _ in enumerate(payload["input"])]}

        with mock.patch("src.embed._post_json", side_effect=flaky):
            with mock.patch("src.embed.time.sleep"):
                vectors = embed.embed_texts(["a"], model="m", base_url="http://x")

        self.assertEqual(calls["count"], 3)
        self.assertEqual(vectors.shape, (1, 2))

    def test_a_batch_the_server_rejects_is_split_not_retried_forever(self) -> None:
        sizes = []

        def picky(url, payload, timeout, **kwargs):
            sizes.append(len(payload["input"]))
            if len(payload["input"]) > 1:
                raise embed.EmbedError("input too large")
            return {"data": [{"index": 0, "embedding": [1.0, 2.0]}]}

        with mock.patch("src.embed._post_json", side_effect=picky):
            vectors = embed.embed_texts(["a", "b", "c", "d"], model="m", batch_size=4)

        self.assertEqual(vectors.shape, (4, 2))
        self.assertEqual(sizes[0], 4)  # tried the full batch first
        self.assertEqual(sizes.count(1), 4)  # ended with one request per text
        self.assertTrue(all(size <= 2 for size in sizes[1:]))


if __name__ == "__main__":
    unittest.main()
