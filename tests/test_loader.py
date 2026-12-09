"""The loader is the only place a page number is decided, so it gets the most tests."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import pymupdf

from src.loader import PdfError, clean_text, doc_id_for, file_sha256, load_pdf
from tests.helpers import make_pdf


class LoaderTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)

    def test_pages_are_numbered_from_one(self) -> None:
        pdf = make_pdf(self.tmp / "notes.pdf", ["First page", "Second page", "Third page"])
        document = load_pdf(pdf)
        self.assertEqual(document.page_count, 3)
        self.assertEqual([page.number for page in document.pages], [1, 2, 3])
        self.assertIn("Second", document.pages[1].text)
        self.assertEqual(document.doc_id, "notes")

    def test_scanned_document_is_flagged(self) -> None:
        # Three empty pages out of four is what a scan looks like: no text layer.
        pdf = make_pdf(self.tmp / "scan.pdf", ["", "", "", "one page of text"])
        document = load_pdf(pdf)
        self.assertEqual(document.empty_pages, [1, 2, 3])
        self.assertFalse(document.has_text_layer)

    def test_mostly_text_document_passes(self) -> None:
        pdf = make_pdf(self.tmp / "mixed.pdf", ["text", "text", ""])
        document = load_pdf(pdf)
        self.assertTrue(document.has_text_layer)  # 2 of 3 pages have text

    def test_doc_id_is_a_stable_slug(self) -> None:
        self.assertEqual(doc_id_for(Path("Ch 3 - Strings.pdf")), "ch-3-strings")
        self.assertEqual(doc_id_for(Path("Café Notes.pdf")), "cafe-notes")
        # Same name, same id on every run: chunk ids depend on it.
        self.assertEqual(doc_id_for(Path("Ch 3 - Strings.pdf")), "ch-3-strings")

    def test_hash_follows_content_not_filename(self) -> None:
        first = self.tmp / "a.bin"
        copy = self.tmp / "b.bin"
        other = self.tmp / "c.bin"
        first.write_bytes(b"same bytes")
        copy.write_bytes(b"same bytes")
        other.write_bytes(b"different bytes")
        self.assertEqual(file_sha256(first), file_sha256(copy))
        self.assertNotEqual(file_sha256(first), file_sha256(other))

    def test_rejects_missing_and_non_pdf_files(self) -> None:
        with self.assertRaises(PdfError):
            load_pdf(self.tmp / "nope.pdf")

        not_a_pdf = self.tmp / "notes.txt"
        not_a_pdf.write_text("hello", encoding="utf-8")
        with self.assertRaises(PdfError):
            load_pdf(not_a_pdf)

    def test_password_protected_pdf_gives_a_clear_error(self) -> None:
        pdf = self.tmp / "locked.pdf"
        doc = pymupdf.open()
        doc.new_page().insert_text((72, 100), "secret")
        doc.save(
            str(pdf),
            encryption=pymupdf.PDF_ENCRYPT_AES_256,
            owner_pw="owner",
            user_pw="secret",
        )
        doc.close()

        with self.assertRaises(PdfError) as caught:
            load_pdf(pdf)
        self.assertIn("password", str(caught.exception).lower())

    def test_clean_text_repairs_extraction_noise(self) -> None:
        self.assertEqual(clean_text("multi-\nline"), "multiline")
        self.assertEqual(clean_text("a\x00b\u00adc"), "abc")
        self.assertEqual(clean_text("one   \n\ntwo"), "one\n\ntwo")
        self.assertEqual(clean_text("a\n\n\n\nb"), "a\n\nb")

    def test_clean_text_joins_a_hyphenated_word_whose_next_line_is_indented(self) -> None:
        # PyMuPDF keeps the indentation of the continuation line.
        self.assertEqual(clean_text("the mem-\n     ory it uses"), "the memory it uses")
        self.assertEqual(clean_text("multi-\n\tline"), "multiline")

    def test_clean_text_leaves_real_dashes_and_lists_alone(self) -> None:
        self.assertEqual(clean_text("one\n- two"), "one\n- two")
        self.assertEqual(clean_text("well-known"), "well-known")
        self.assertEqual(clean_text("trailing -\nnext"), "trailing -\nnext")

    def test_clean_text_folds_ligatures_into_plain_letters(self) -> None:
        self.assertEqual(
            clean_text("\ufb01rst re\ufb01ne \ufb02ow o\ufb03ce ba\ufb04e"),
            "first refine flow office baffle",
        )
        self.assertEqual(clean_text("area 5 mm\u00b2"), "area 5 mm\u00b2")  # not NFKC


if __name__ == "__main__":
    unittest.main()
