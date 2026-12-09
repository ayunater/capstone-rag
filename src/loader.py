"""Read a PDF into pages of text that still know their page number.

Why this file exists
--------------------
Every later feature (chunks, citations, page images, the UI) needs to answer
"which page did this come from?". A PDF page number is easiest to get right
exactly once, here, and carry along with the text. Nothing downstream should
ever recompute it.

PyMuPDF returns 0-based pages internally; `Page.number` is deliberately 1-based
so it matches what a reader sees in the corner of the page.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import pymupdf

# Anything that is not a letter or digit becomes a dash in a document id.
_SLUG_CHARS = re.compile(r"[^a-z0-9]+")
# "multi-\nline" -> "multiline" (a line break inside a word is not a real space).
# The next line may be indented ("mem-\n     ory"), which PyMuPDF keeps, so the
# pattern allows spaces and tabs after the newline.
_LINE_BREAK_HYPHEN = re.compile(r"(\w)-\n[ \t]*(\w)")
# PDFs store "fi", "fl", ... as single ligature characters. The question a person
# types has plain letters, so "\ufb01rst" and "first" would embed differently.
# Only the ligature block is folded; NFKC would also rewrite things like "mm\u00b2".
_LIGATURES = str.maketrans(
    {
        "\ufb00": "ff",
        "\ufb01": "fi",
        "\ufb02": "fl",
        "\ufb03": "ffi",
        "\ufb04": "ffl",
        "\ufb05": "st",
        "\ufb06": "st",
    }
)


class PdfError(Exception):
    """Anything that stops us reading a PDF, with a message meant for a human."""


@dataclass(frozen=True)
class Page:
    doc_id: str
    number: int  # 1-based, same number a PDF viewer shows
    text: str
    width: float
    height: float
    image_count: int

    @property
    def is_empty(self) -> bool:
        """True for a scanned or blank page: no selectable text layer."""
        return not self.text.strip()

    @property
    def char_count(self) -> int:
        return len(self.text)


@dataclass(frozen=True)
class Document:
    doc_id: str
    path: Path
    sha256: str  # identity of the file's bytes: the key the index is stored under
    pages: list[Page]

    @property
    def page_count(self) -> int:
        return len(self.pages)

    @property
    def empty_pages(self) -> list[int]:
        return [page.number for page in self.pages if page.is_empty]

    @property
    def has_text_layer(self) -> bool:
        """A mostly-empty document is probably a scan and will need OCR later."""
        if not self.pages:
            return False
        with_text = self.page_count - len(self.empty_pages)
        return with_text / self.page_count >= 0.5


def doc_id_for(path: Path) -> str:
    """A stable, readable id from the filename: 'Ch 3 - Strings.pdf' -> 'ch-3-strings'."""
    # Fold accents to plain letters first, so 'Café' does not become 'caf-'.
    folded = unicodedata.normalize("NFKD", path.stem).encode("ascii", "ignore").decode()
    slug = _SLUG_CHARS.sub("-", folded.lower()).strip("-")
    return slug or "document"


def clean_text(raw: str) -> str:
    """Tidy extraction noise but keep line breaks: tables and code need them."""
    text = raw.replace("\x00", "").replace("\u00ad", "")  # nulls, soft hyphens
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.translate(_LIGATURES)
    text = _LINE_BREAK_HYPHEN.sub(r"\1\2", text)
    text = re.sub(r"[ \t]+\n", "\n", text)  # trailing spaces on a line
    text = re.sub(r"\n{3,}", "\n\n", text)  # keep paragraph breaks, drop runs
    return text.strip()


def file_sha256(path: Path) -> str:
    """Hash the actual bytes. Two copies of the same PDF share one index; an edited
    PDF gets a new hash and therefore its own index."""
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def load_pdf(path: str | Path, *, sort_blocks: bool = True) -> Document:
    """Open one PDF and return every page with its number and text.

    Raises PdfError (never a bare PyMuPDF exception) so callers, and later the UI,
    can show one clear message.
    """
    path = Path(path)
    if not path.is_file():
        raise PdfError(f"No such file: {path}")
    if path.suffix.lower() != ".pdf":
        raise PdfError(f"Not a PDF: {path.name}")

    doc_id = doc_id_for(path)
    pages: list[Page] = []

    try:
        with pymupdf.open(path) as pdf:
            if pdf.needs_pass:
                raise PdfError(f"{path.name} is password-protected; unlock it first.")

            for number, page in enumerate(pdf, start=1):
                # sort=True reads top-to-bottom then left-to-right, which is what a
                # human does. It costs a little speed but makes multi-column pages sane.
                raw = page.get_text("text", sort=sort_blocks)
                pages.append(
                    Page(
                        doc_id=doc_id,
                        number=number,
                        text=clean_text(raw),
                        width=round(page.rect.width, 1),
                        height=round(page.rect.height, 1),
                        image_count=len(page.get_images(full=True)),
                    )
                )
    except pymupdf.FileDataError as exc:
        raise PdfError(f"Cannot read {path.name}: {exc}") from exc

    if not pages:
        raise PdfError(f"{path.name} has no pages.")

    return Document(doc_id=doc_id, path=path, sha256=file_sha256(path), pages=pages)


def load_dir(folder: str | Path) -> list[Document]:
    """Load every .pdf directly inside a folder, in filename order."""
    folder = Path(folder)
    if not folder.is_dir():
        raise PdfError(f"No such folder: {folder}")
    pdfs = sorted(p for p in folder.iterdir() if p.suffix.lower() == ".pdf")
    return [load_pdf(p) for p in pdfs]


def _parse_pages(spec: str, total: int) -> list[int]:
    """'1-3' -> [1, 2, 3], '5' -> [5], '2-' -> [2, ..., total]."""
    if not spec:
        return list(range(1, total + 1))
    start, _, end = spec.partition("-")
    try:
        first = int(start)
        last = int(end) if end else first
    except ValueError as exc:
        raise SystemExit(f"--pages wants like 1-3, got {spec!r}") from exc
    first = max(1, first)
    last = min(total, last)
    return list(range(first, last + 1))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Print a PDF page by page, with page numbers.")
    parser.add_argument("pdf", type=Path, help="path to a .pdf")
    parser.add_argument("--pages", default="", help="page range, e.g. 1-3 (default: all)")
    parser.add_argument("--chars", type=int, default=0, help="cut each page to N chars (0 = full)")
    args = parser.parse_args(argv)

    document = load_pdf(args.pdf)

    print(f"{document.path.name}  ->  id={document.doc_id}  sha256={document.sha256[:12]}  "
          f"pages={document.page_count}")
    for number in _parse_pages(args.pages, document.page_count):
        page = document.pages[number - 1]
        print(f"\n--- page {page.number}/{document.page_count} | {page.char_count} chars | "
              f"{page.width}x{page.height} pt | {page.image_count} images ---")
        text = page.text
        if args.chars and len(text) > args.chars:
            print(text[: args.chars], f"\n… {len(text) - args.chars} more chars")
        else:
            print(text or "(no text on this page)")

    if not document.has_text_layer:
        print(f"\n! {len(document.empty_pages)} of {document.page_count} pages have no text layer "
              "(scanned?). Text search will miss them until OCR.")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
