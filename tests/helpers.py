"""Small PDFs and Documents built in memory, so tests need no corpus files.

The real PDFs are git-ignored and hundreds of megabytes, which would make the
suite impossible to run on a fresh clone. A three-page PDF takes milliseconds
to generate and exercises the same PyMuPDF code path.
"""

from __future__ import annotations

from pathlib import Path

import pymupdf

from src.loader import Document, Page


def make_pdf(path: Path, pages: list[str]) -> Path:
    """Write a PDF with one line of text per page; ``""`` makes a blank page."""
    doc = pymupdf.open()
    try:
        for content in pages:
            page = doc.new_page()
            if content:
                page.insert_text((72, 100), content, fontsize=11)
        doc.save(str(path))
    finally:
        doc.close()
    return path


def make_document(
    page_texts: list[str], *, doc_id: str = "test-doc", sha256: str = "a" * 64
) -> Document:
    """A Document without touching disk, for chunker tests."""
    pages = [
        Page(
            doc_id=doc_id,
            number=number,
            text=text,
            width=595.0,
            height=842.0,
            image_count=0,
        )
        for number, text in enumerate(page_texts, start=1)
    ]
    return Document(doc_id=doc_id, path=Path(f"{doc_id}.pdf"), sha256=sha256, pages=pages)
