"""Page rendering is cached and keyed on the bytes, page and DPI."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.pageimage import (
    DEFAULT_DPI,
    MAX_DPI,
    PageImageError,
    cache_key,
    main,
    render_page,
    render_pages,
)
from tests.helpers import make_pdf


class PageImageTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.pdf = make_pdf(
            self.tmp / "notes.pdf",
            ["First page", "Second page", "Third page"],
        )
        self.cache = self.tmp / "pages"

    def render(self, page: int = 2, **kwargs):
        return render_page(
            self.pdf, page, cache_dir=self.cache, **kwargs
        )

    def test_renders_a_real_png(self) -> None:
        rendered = self.render()
        self.assertEqual(rendered.page, 2)
        self.assertEqual(rendered.dpi, DEFAULT_DPI)
        self.assertFalse(rendered.cached)
        self.assertTrue(rendered.path.is_file())
        self.assertEqual(rendered.byte_size, rendered.path.stat().st_size)
        self.assertGreater(rendered.width, 0)
        self.assertGreater(rendered.height, 0)
        self.assertTrue(rendered.path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))

    def test_second_call_is_a_cache_hit(self) -> None:
        first = self.render()
        second = self.render()
        self.assertFalse(first.cached)
        self.assertTrue(second.cached)
        self.assertEqual(first.path, second.path)
        self.assertEqual(first.byte_size, second.byte_size)
        self.assertEqual(first.width, second.width)

    def test_pages_and_dpis_get_their_own_files(self) -> None:
        page_two = self.render(page=2)
        page_three = self.render(page=3)
        larger = self.render(page=2, dpi=200)
        self.assertEqual(len({page_two.path, page_three.path, larger.path}), 3)
        self.assertGreater(larger.byte_size, page_two.byte_size)

    def test_a_half_written_image_is_redrawn(self) -> None:
        first = self.render()
        # A killed process can leave a valid-looking file that is not a PNG.
        first.path.write_bytes(b"not a png")
        second = self.render()
        self.assertFalse(second.cached)
        self.assertTrue(second.path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))

    def test_editing_the_pdf_changes_the_key(self) -> None:
        first = self.render()
        edited = make_pdf(
            self.tmp / "notes.pdf",
            ["First page", "Second page changed", "Third page"],
        )
        second = render_page(edited, 2, cache_dir=self.cache)
        self.assertNotEqual(first.path, second.path)

    def test_render_pages_sorts_and_deduplicates(self) -> None:
        rendered = render_pages(self.pdf, [3, 1, 3, 2], cache_dir=self.cache)
        self.assertEqual([item.page for item in rendered], [1, 2, 3])

    def test_empty_page_list_renders_nothing(self) -> None:
        self.assertEqual(render_pages(self.pdf, [], cache_dir=self.cache), [])

    def test_page_out_of_range_is_refused(self) -> None:
        with self.assertRaises(PageImageError):
            self.render(page=4)
        with self.assertRaises(PageImageError):
            self.render(page=0)

    def test_missing_or_non_pdf_file_is_refused(self) -> None:
        with self.assertRaises(PageImageError):
            render_page(self.tmp / "missing.pdf", 1, cache_dir=self.cache)
        text_file = self.tmp / "notes.txt"
        text_file.write_text("hello", encoding="utf-8")
        with self.assertRaises(PageImageError):
            render_page(text_file, 1, cache_dir=self.cache)

    def test_dpi_must_be_sane(self) -> None:
        for bad in (0, MAX_DPI + 1):
            with self.assertRaises(PageImageError):
                cache_key("a" * 64, 1, bad)
        with self.assertRaises(PageImageError):
            cache_key("a" * 64, 0, DEFAULT_DPI)

    def test_cli_prints_one_line_per_page(self) -> None:
        out = self.tmp / "cli-pages"
        code = main([str(self.pdf), "1-2", "--dpi", "96", "--out", str(out)])
        self.assertEqual(code, 0)
        self.assertEqual(len(list(out.glob("*.png"))), 2)

    def test_cli_rejects_a_page_past_the_end(self) -> None:
        out = self.tmp / "cli-pages"
        # parse_pages clamps ranges to the document, so 99 leaves nothing to
        # render; the CLI says so and exits non-zero instead of drawing page 3.
        self.assertEqual(main([str(self.pdf), "99", "--out", str(out)]), 2)
        self.assertEqual(list(out.glob("*.png")), [])

    def test_render_sources_groups_and_deduplicates(self) -> None:
        from types import SimpleNamespace

        from src.pageimage import render_sources

        other = make_pdf(self.tmp / "other.pdf", ["A", "B", "C"])
        sources = [
            SimpleNamespace(doc_id="notes", page=2),
            SimpleNamespace(doc_id="notes", page=2),
            SimpleNamespace(doc_id="other", page=1),
        ]
        paths = {"notes": self.pdf, "other": other}
        rendered = render_sources(
            sources, cache_dir=self.cache, pdf_for=lambda doc_id: paths[doc_id]
        )
        self.assertEqual(
            [(item.doc_id, item.page) for item in rendered],
            [("notes", 2), ("other", 1)],
        )

    def test_unknown_document_is_reported_not_guessed(self) -> None:
        from src.pageimage import document_path

        with self.assertRaises(PageImageError):
            document_path("no-such-document-id")


if __name__ == "__main__":
    unittest.main()
