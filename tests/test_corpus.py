"""The corpus boundary: a scanned PDF is reported, not silently indexed as empty."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src import corpus
from tests.helpers import make_document, make_pdf


class TextLayerBoundaryTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def source(self, name: str) -> corpus.Source:
        return corpus.Source(
            file=name,
            title="Scan",
            licence="test",
            topic="test",
            pages="",
        )

    def test_pages_without_text_are_named(self) -> None:
        document = make_document(["alpha", "", "   ", "beta"])

        self.assertEqual(corpus.empty_text_pages(document.pages), [2, 3])

    def test_a_fully_scanned_pdf_builds_no_chunks(self) -> None:
        make_pdf(self.root / "scan.pdf", ["", ""])

        document, chunks = corpus.build_source(self.source("scan.pdf"), root=self.root)

        self.assertFalse(document.has_text_layer)
        self.assertEqual(chunks, [])

    def test_titles_map_file_stems_to_manifest_titles(self) -> None:
        path = self.root / "sources.json"
        path.write_text(
            json.dumps(
                {
                    "sources": [
                        {
                            "file": "scan.pdf",
                            "title": "A Human Title",
                            "licence": "test",
                            "topic": "test",
                            "pages": "",
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )

        self.assertEqual(corpus.document_titles(path), {"scan": "A Human Title"})

    def test_a_missing_manifest_falls_back_to_ids(self) -> None:
        self.assertEqual(corpus.document_titles(self.root / "missing.json"), {})

    def test_build_skips_writing_a_pdf_with_no_text(self) -> None:
        make_pdf(self.root / "scan.pdf", ["", ""])
        out = io.StringIO()

        with mock.patch("src.corpus.DATA_DIR", self.root), \
                mock.patch("src.corpus.load_sources", return_value=[self.source("scan.pdf")]), \
                mock.patch("src.corpus.write_jsonl") as write_jsonl, \
                contextlib.redirect_stdout(out):
            status = corpus.main(["--build"])

        self.assertEqual(status, 0)
        write_jsonl.assert_not_called()
        self.assertIn("no text to index; skipped writing", out.getvalue())
        self.assertIn("2 of 2 selected pages have no text layer", out.getvalue())


if __name__ == "__main__":
    unittest.main()
