"""Add a PDF to the index without editing the curated corpus manifest.

`data/sources.json` describes the eight documents the report is about. A user's
own PDF does not belong there: the corpus should keep describing the report's
data even after someone drops a file into the app. So user documents are added
through this module instead:

    python -m src.library add "C:\\Users\\me\\paper.pdf"
    python -m src.library list
    python -m src.library remove my-paper
    python -m src.chat --doc my-paper

What `add` does, in order:

1. load the PDF (the loader raises a human-readable error for a bad file);
2. refuse if another PDF already owns the same ``doc_id`` with different bytes,
   because two documents with one id would merge silently in search;
3. chunk all pages (or ``--pages``), and refuse a document with no text layer;
4. write ``index/chunks/<sha>.jsonl`` and build its vectors, reusing the same
   hash cache as the corpus;
5. record the source path in ``index/library.json`` so the UI can reopen it.

Nothing is copied: the index refers to the file where it already lives. If the
file moves, search still works (the chunks are saved) but page rendering later
will not; re-add it from the new location.

Scope stays the same as the rest of the project: PDFs with a text layer. A
scanned PDF is reported, not OCR'd.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from src import embed, paths
from src.chunker import chunk_document, index_path, write_jsonl
from src.corpus import select_pages
from src.loader import Document, PdfError, load_pdf


class LibraryError(Exception):
    """A file that cannot be added, or a registry that cannot be read."""


def registry_file(root: str | Path | None = None) -> Path:
    base = Path(root) if root is not None else paths.index_dir()
    return base / "library.json"


def read_registry(root: str | Path | None = None) -> dict[str, dict]:
    path = registry_file(root)
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise LibraryError(f"{path.name} is not readable: {exc}") from exc
    documents = raw.get("documents", {})
    if not isinstance(documents, dict):
        raise LibraryError(f"{path.name} has no 'documents' object")
    return documents


def write_registry(documents: dict[str, dict], root: str | Path | None = None) -> Path:
    path = registry_file(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(
        json.dumps({"documents": documents}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, path)
    return path


def document_conflict(document: Document, chunks_root: str | Path | None = None) -> Path | None:
    """The chunk file of a *different* PDF that already uses this doc_id."""
    root = Path(chunks_root) if chunks_root is not None else paths.chunks_dir()
    own = f"{document.sha256[:12]}.jsonl"
    for chunk_file in sorted(root.glob("*.jsonl")):
        if chunk_file.name == own:
            continue
        for record in embed.read_chunks(chunk_file):
            if record.get("doc_id") == document.doc_id:
                return chunk_file
    return None


def add_pdf(
    source: str | Path,
    *,
    pages: str = "",
    force: bool = False,
    chunks_root: str | Path | None = None,
    vectors_root: str | Path | None = None,
    registry_root: str | Path | None = None,
    progress=None,
) -> tuple[Document, int, str]:
    """Index one PDF and record where it came from. Returns (document, chunks, status)."""
    source = Path(source).expanduser()
    if not source.is_file():
        raise LibraryError(f"no such file: {source}")
    if source.suffix.lower() != ".pdf":
        raise LibraryError(f"not a PDF: {source.name}")

    document = load_pdf(source)  # raises PdfError with a readable message

    conflict = document_conflict(document, chunks_root)
    if conflict is not None:
        raise LibraryError(
            f"the document id {document.doc_id!r} is already used by {conflict.name} "
            f"for a different PDF; rename {source.name} and add it again"
        )

    selected = select_pages(document, pages)
    chunks = chunk_document(document, pages=selected)
    if not chunks:
        empty = [page.number for page in selected if page.is_empty]
        detail = f" ({len(empty)} of {len(selected)} pages have no text layer)" if empty else ""
        raise LibraryError(
            f"{source.name} has no extractable text{detail}; "
            "scanned PDFs are out of scope (see README)"
        )

    chunk_file = write_jsonl(chunks, index_path(document, root=chunks_root))
    try:
        vector_index, status = embed.build_file(
            chunk_file,
            out_dir=vectors_root,
            force=force,
            progress=progress,
        )
    except Exception:
        # A cancelled or failed embedding must not leave an orphan chunk file
        # behind; vectors are only written once every batch succeeded.
        chunk_file.unlink(missing_ok=True)
        raise

    entry = {
        "path": str(source.resolve()),
        "sha256": document.sha256,
        "pages": pages or "all",
        "chunks": len(chunks),
        "model": vector_index.model,
        "added_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    documents = read_registry(registry_root)
    documents[document.doc_id] = entry
    write_registry(documents, registry_root)
    return document, len(chunks), status


def remove_document(
    doc_id: str,
    *,
    chunks_root: str | Path | None = None,
    vectors_root: str | Path | None = None,
    registry_root: str | Path | None = None,
) -> str:
    """Delete an imported document's index. Corpus documents are not in the registry."""
    documents = read_registry(registry_root)
    entry = documents.pop(doc_id, None)
    if entry is None:
        raise LibraryError(
            f"{doc_id!r} was not added through `src.library`; "
            "corpus documents are removed by editing data/sources.json"
        )

    stem = str(entry["sha256"])[:12]
    chunk_root = Path(chunks_root) if chunks_root is not None else paths.chunks_dir()
    vector_root = Path(vectors_root) if vectors_root is not None else paths.vectors_dir()
    for path in (chunk_root / f"{stem}.jsonl", vector_root / f"{stem}.npz"):
        if path.is_file():
            path.unlink()

    write_registry(documents, registry_root)
    return doc_id


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Add your own PDF to the index.")
    sub = parser.add_subparsers(dest="command", required=True)

    add = sub.add_parser("add", help="chunk and embed one PDF")
    add.add_argument("pdf", type=Path)
    add.add_argument("--pages", default="", help="page range, e.g. 1-20 (default: all)")
    add.add_argument("--force", action="store_true", help="rebuild vectors even if cached")

    sub.add_parser("list", help="show PDFs added with this command")

    drop = sub.add_parser("remove", help="delete an imported PDF's index")
    drop.add_argument("doc_id")

    args = parser.parse_args(argv)

    if args.command == "list":
        documents = read_registry()
        if not documents:
            print("No imported PDFs. `python -m src.search --docs` lists the whole index.")
            return 0
        for doc_id, entry in sorted(documents.items()):
            print(
                f"{doc_id:30} {entry.get('chunks', 0):>5} chunks  "
                f"{entry.get('pages', 'all'):>12}  {entry.get('path', '?')}"
            )
        return 0

    try:
        if args.command == "add":
            document, chunks, status = add_pdf(
                args.pdf, pages=args.pages, force=args.force
            )
            print(
                f"{document.doc_id}: {chunks} chunks, {document.page_count} pages, "
                f"vectors {status}"
            )
            print(f"ask it with: python -m src.chat --doc {document.doc_id}")
            return 0
        if args.command == "remove":
            doc_id = remove_document(args.doc_id)
            print(f"removed {doc_id} from the index")
            return 0
    except (LibraryError, PdfError, embed.EmbedError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    return 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
