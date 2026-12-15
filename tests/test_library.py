"""Adding a user's PDF: chunking, the registry, conflicts and the no-text refusal."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from src import embed, library
from tests.helpers import make_pdf


def fake_index(model: str = "test-model") -> embed.VectorIndex:
    return embed.VectorIndex(
        chunk_ids=[],
        vectors=np.zeros((0, 2), dtype=np.float32),
        model=model,
        chunks_sha256="hash",
        built_at="now",
    )


class LibraryTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.chunks = self.tmp / "chunks"
        self.vectors = self.tmp / "vectors"
        self.registry = self.tmp / "index"

    def add(self, path: Path, **kwargs):
        with mock.patch(
            "src.library.embed.build_file", return_value=(fake_index(), "built")
        ):
            return library.add_pdf(
                path,
                chunks_root=self.chunks,
                vectors_root=self.vectors,
                registry_root=self.registry,
                **kwargs,
            )

    def test_a_pdf_is_chunked_indexed_and_recorded(self) -> None:
        pdf = make_pdf(self.tmp / "my-paper.pdf", ["alpha " * 600, "beta " * 600])

        document, chunks, status = self.add(pdf)

        self.assertEqual(status, "built")
        self.assertGreater(chunks, 0)
        chunk_file = self.chunks / f"{document.sha256[:12]}.jsonl"
        self.assertTrue(chunk_file.is_file())
        entry = library.read_registry(self.registry)[document.doc_id]
        self.assertEqual(entry["chunks"], chunks)
        self.assertEqual(entry["sha256"], document.sha256)
        self.assertEqual(Path(entry["path"]), pdf.resolve())

    def test_a_cancelled_embedding_leaves_no_chunk_file_or_registry_entry(self) -> None:
        pdf = make_pdf(self.tmp / "my-paper.pdf", ["alpha " * 600])

        def cancel(chunk_file, *, progress=None, **kwargs):
            progress(1, 2)
            raise RuntimeError("cancelled")

        with mock.patch("src.library.embed.build_file", side_effect=cancel):
            with self.assertRaises(RuntimeError):
                library.add_pdf(
                    pdf,
                    chunks_root=self.chunks,
                    vectors_root=self.vectors,
                    registry_root=self.registry,
                    progress=lambda done, total: None,
                )

        self.assertEqual(list(self.chunks.glob("*.jsonl")), [])
        self.assertEqual(library.read_registry(self.registry), {})

    def test_adding_the_same_bytes_twice_keeps_one_entry(self) -> None:
        pdf = make_pdf(self.tmp / "paper.pdf", ["alpha " * 600])

        first = self.add(pdf)
        second = self.add(pdf)

        self.assertEqual(first[1], second[1])
        self.assertEqual(len(library.read_registry(self.registry)), 1)

    def test_two_pdfs_with_the_same_name_are_refused(self) -> None:
        first_dir = self.tmp / "one"
        second_dir = self.tmp / "two"
        first_dir.mkdir()
        second_dir.mkdir()
        make_pdf(first_dir / "paper.pdf", ["from the first file"])
        make_pdf(second_dir / "paper.pdf", ["from the second file"])
        self.add(first_dir / "paper.pdf")

        with self.assertRaises(library.LibraryError) as caught:
            self.add(second_dir / "paper.pdf")

        self.assertIn("already used", str(caught.exception))

    def test_a_pdf_with_no_text_is_refused_with_a_reason(self) -> None:
        pdf = make_pdf(self.tmp / "scan.pdf", ["", ""])

        with self.assertRaises(library.LibraryError) as caught:
            self.add(pdf)

        self.assertIn("no extractable text", str(caught.exception))
        self.assertIn("scanned", str(caught.exception))

    def test_a_missing_file_is_refused(self) -> None:
        with self.assertRaises(library.LibraryError):
            self.add(self.tmp / "nope.pdf")

    def test_remove_deletes_an_imported_document(self) -> None:
        pdf = make_pdf(self.tmp / "paper.pdf", ["alpha " * 600])
        document, _, _ = self.add(pdf)

        removed = library.remove_document(
            document.doc_id,
            chunks_root=self.chunks,
            vectors_root=self.vectors,
            registry_root=self.registry,
        )

        self.assertEqual(removed, document.doc_id)
        self.assertFalse((self.chunks / f"{document.sha256[:12]}.jsonl").is_file())
        self.assertNotIn(document.doc_id, library.read_registry(self.registry))

    def test_remove_refuses_a_document_it_did_not_add(self) -> None:
        with self.assertRaises(library.LibraryError) as caught:
            library.remove_document(
                "ostep-cpu-intro",
                chunks_root=self.chunks,
                vectors_root=self.vectors,
                registry_root=self.registry,
            )

        self.assertIn("data/sources.json", str(caught.exception))

    def test_a_corrupt_registry_is_an_error_not_an_empty_library(self) -> None:
        self.registry.mkdir()
        library.registry_file(self.registry).write_text("{not json", encoding="utf-8")

        with self.assertRaises(library.LibraryError):
            library.read_registry(self.registry)


if __name__ == "__main__":
    unittest.main()
