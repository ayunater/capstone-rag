"""What the packaged app carries: the redistributable corpus and its index files.

The OSTEP chapters are free to download from the authors' site, but the book is
copyrighted and its preface asks readers to link to the chapters rather than
make local copies (see THIRD_PARTY.md). ``data/sources.json`` marks them
``"bundle": false``, and the PyInstaller spec calls :func:`bundled_datas` so
those PDFs and their derived chunks/vectors stay out of the installed app.
Users who want them can download the official chapters and add them on the
Documents page; ``scripts/fetch_ostep.py`` does the download for a source
checkout.
"""

from __future__ import annotations

import json
from pathlib import Path

from src.loader import doc_id_for


def manifest(root: str | Path) -> list[dict]:
    path = Path(root) / "data" / "sources.json"
    return json.loads(path.read_text(encoding="utf-8"))["sources"]


def bundled_doc_ids(root: str | Path) -> set[str]:
    """Document ids of manifest entries allowed to ship with the app."""
    return {
        doc_id_for(Path(entry["file"]))
        for entry in manifest(root)
        if entry.get("bundle", True)
    }


def bundled_datas(root: str | Path) -> list[tuple[str, str]]:
    """PyInstaller ``datas`` entries for the redistributable app payload.

    Includes ``web/dist``, ``VERSION``, non-PDF data files, only the manifest
    PDFs with ``bundle`` true, and only the chunk + vector files whose first
    chunk belongs to one of those bundled documents. User uploads and the page
    cache are never bundled, even if they happen to sit in ``index/``.
    """
    root = Path(root)
    datas: list[tuple[str, str]] = [
        (str(root / "web" / "dist"), "web/dist"),
        (str(root / "VERSION"), "."),
    ]

    entries = manifest(root)
    bundled = {entry["file"] for entry in entries if entry.get("bundle", True)}
    for path in sorted((root / "data").rglob("*")):
        if not path.is_file() or path.name.startswith("."):
            continue
        relative = path.relative_to(root).as_posix()
        if relative.startswith("data/pdfs/"):
            if path.suffix.lower() == ".pdf" and path.name not in bundled:
                continue
        datas.append((str(path), relative.rsplit("/", 1)[0]))

    ids = bundled_doc_ids(root)
    chunks = root / "index" / "chunks"
    vectors = root / "index" / "vectors"
    for chunk in sorted(chunks.glob("*.jsonl")):
        try:
            with chunk.open(encoding="utf-8") as fh:
                first = json.loads(fh.readline() or "{}")
        except (OSError, ValueError):
            continue
        if first.get("doc_id") not in ids:
            continue
        datas.append((str(chunk), "index/chunks"))
        vector = vectors / f"{chunk.stem}.npz"
        if vector.is_file():
            datas.append((str(vector), "index/vectors"))
    return datas
