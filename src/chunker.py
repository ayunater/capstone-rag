"""Cut a Document into chunks that still know their page.

Two rules do most of the work here:

1. A chunk never crosses a page boundary. That is what makes "cited page 41" true
   later; the cost is a short chunk at some page ends, which we merge away.
2. Pages that are really tables or code become one chunk. Splitting a register table
   between two rows produces chunks that are individually meaningless.

Text is split on paragraph boundaries first, then on sentences, then on words, so a
chunk is always made of whole units rather than a cut in the middle of a sentence.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

from src import paths
from src.loader import Document, load_pdf

# A line repeated on more than half the pages is furniture (running header/footer),
# not content. Digits are masked before counting so "3  THE ABSTRACTION" and
# "THE ABSTRACTION  3" count as the same line.
_DIGITS = re.compile(r"\d+")
_WHITESPACE = re.compile(r"\s+")
# Four or more spaces between non-space characters: a column break, not a word gap.
_COLUMN_GAP = re.compile(r"\S {4,}\S")
# End of a sentence: punctuation, space, then something that starts a sentence.
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[\"'(A-Z0-9])")
_BLANK_LINE = re.compile(r"\n\s*\n")
# "Figure 12." on its own is a caption label, not a running header: keep it.
_CAPTION_LABEL = re.compile(r"(?i)^(figure|table)\s+#\.?$")


@dataclass(frozen=True)
class Chunk:
    chunk_id: str  # stable: doc_id:page:ordinal
    pdf_sha256: str
    doc_id: str
    page: int  # 1-based, same as loader.Page.number
    ordinal: int  # 1-based position of this chunk within its page
    text: str

    @property
    def chars(self) -> int:
        return len(self.text)

    def to_dict(self) -> dict:
        return {**asdict(self), "chars": self.chars}


def _normalise(line: str) -> str:
    return _WHITESPACE.sub(" ", line).strip()


def furniture_lines(pages: list, *, share: float = 0.05, minimum: int = 4, edge: int = 2) -> set[str]:
    """Lines that repeat in the top/bottom margin across the document.

    Only edge lines are considered: a running header is furniture, while a repeated
    figure caption in the middle of a page is content. Digits are masked so
    "System Description 200" and "System Description 201" count as the same line.
    """
    if len(pages) < 6:
        return set()
    seen_on: Counter[str] = Counter()
    for page in pages:
        lines = [line for line in page.text.splitlines() if line.strip()]
        edges = {_DIGITS.sub("#", _normalise(line)) for line in lines[:edge] + lines[-edge:]}
        seen_on.update(
            line for line in edges if line and not _CAPTION_LABEL.match(line)
        )
    limit = max(minimum, int(len(pages) * share))
    return {line for line, count in seen_on.items() if count >= limit}


def drop_furniture(text: str, furniture: set[str]) -> str:
    kept = [
        line
        for line in text.splitlines()
        if _DIGITS.sub("#", _normalise(line)) not in furniture
    ]
    return "\n".join(kept).strip()


def is_table_page(text: str) -> bool:
    """Heuristic: many lines with a wide gap or a drawn column are a table/code block."""
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        return False
    gap_rows = sum(1 for line in lines if _COLUMN_GAP.search(line))
    bar_rows = sum(1 for line in lines if "│" in line or line.lstrip().startswith("|"))
    return gap_rows / len(lines) >= 0.30 or bar_rows / len(lines) >= 0.30


def _hard_split(text: str, hard_cap: int) -> list[str]:
    """Last resort for a unit longer than the cap: sentences, then words."""
    if len(text) <= hard_cap:
        return [text]
    pieces, current = [], ""
    for sentence in _SENTENCE_END.split(text):
        if len(current) + len(sentence) + 1 <= hard_cap:
            current = f"{current} {sentence}".strip()
            continue
        if current:
            pieces.append(current)
        if len(sentence) <= hard_cap:
            current = sentence
            continue
        # One monster sentence: cut on spaces.
        current = ""
        for word in sentence.split():
            if len(current) + len(word) + 1 > hard_cap:
                pieces.append(current)
                current = word
            else:
                current = f"{current} {word}".strip()
    if current:
        pieces.append(current)
    return pieces


def _overlap_tail(text: str, overlap: int) -> str:
    """The last few words of a chunk, used as the start of the next one."""
    if overlap <= 0 or not text:
        return ""
    tail = text[-overlap:]
    if " " in tail:
        tail = tail[tail.index(" ") + 1 :]
    return tail.strip()


def split_page(text: str, *, max_chars: int = 800, overlap: int = 120) -> list[str]:
    """Split one page's text into chunks, never crossing the page boundary."""
    hard_cap = int(max_chars * 1.5)
    if is_table_page(text):
        # Keep tabular pages whole up to ~4x the normal size: a register table split
        # between rows is worse than one slightly large chunk.
        if len(text) <= 4 * max_chars:
            return [text]
        blocks, current = [], ""
        for line in text.splitlines():
            if len(current) + len(line) + 1 > hard_cap and current:
                blocks.append(current)
                current = line
            else:
                current = f"{current}\n{line}".strip("\n")
        if current:
            blocks.append(current)
        return blocks

    paragraphs: list[str] = []
    for block in _BLANK_LINE.split(text):
        block = block.strip()
        if block:
            paragraphs.extend(_hard_split(block, hard_cap))

    chunks: list[str] = []
    current = ""
    for paragraph in paragraphs:
        room = max_chars if current else hard_cap
        if current and len(current) + len(paragraph) + 2 > room:
            chunks.append(current)
            prefix = _overlap_tail(current, overlap)
            current = f"{prefix}\n\n{paragraph}" if prefix else paragraph
        else:
            current = f"{current}\n\n{paragraph}" if current else paragraph

    if current:
        chunks.append(current)

    # A stub of a few words at the end of a page is noise; fold it back in.
    if len(chunks) > 1 and len(chunks[-1]) < 120:
        chunks[-2] = f"{chunks[-2]}\n\n{chunks[-1]}"
        chunks.pop()
    return chunks


def parse_pages(spec: str, total: int) -> list[int]:
    """'9-120,583-600' -> page numbers; empty spec means every page."""
    if not spec.strip():
        return list(range(1, total + 1))
    wanted: list[int] = []
    for part in spec.split(","):
        first, _, last = part.strip().partition("-")
        if not first:
            continue
        try:
            start = int(first)
            end = int(last) if last else start
        except ValueError as exc:
            raise ValueError(f"bad page range {part!r}") from exc
        wanted.extend(range(max(1, start), min(total, end) + 1))
    return sorted(set(wanted))


def chunk_document(
    document: Document,
    *,
    pages: list | None = None,
    max_chars: int = 800,
    overlap: int = 120,
    furniture: set[str] | None = None,
) -> list[Chunk]:
    if furniture is None:
        furniture = furniture_lines(document.pages)
    chunks: list[Chunk] = []
    for page in pages if pages is not None else document.pages:
        text = drop_furniture(page.text, furniture)
        if not text:
            continue
        for ordinal, piece in enumerate(
            split_page(text, max_chars=max_chars, overlap=overlap), start=1
        ):
            chunks.append(
                Chunk(
                    chunk_id=f"{document.doc_id}:{page.number}:{ordinal}",
                    pdf_sha256=document.sha256,
                    doc_id=document.doc_id,
                    page=page.number,
                    ordinal=ordinal,
                    text=piece,
                )
            )
    return chunks


def write_jsonl(chunks: list[Chunk], path: str | Path) -> Path:
    """One chunk per line, so the file can be streamed instead of loaded whole."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for chunk in chunks:
            handle.write(json.dumps(chunk.to_dict(), ensure_ascii=False) + "\n")
    return path


def index_path(document: Document, root: str | Path | None = None) -> Path:
    """Index files are named by the PDF's hash: same bytes, same index, any filename.

    The default comes from ``src.paths`` rather than the working directory, so
    running the CLI from another folder still writes into the project.
    """
    directory = Path(root) if root is not None else paths.chunks_dir()
    return directory / f"{document.sha256[:12]}.jsonl"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Chunk a PDF while keeping page numbers.")
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--pages", default="", help="only these pages: 201, 1-3 or 9-120,583-600")
    parser.add_argument("--chars", type=int, default=300, help="show this many chars per chunk")
    parser.add_argument("--max-chars", type=int, default=800)
    parser.add_argument("--overlap", type=int, default=120)
    parser.add_argument("--write", action="store_true", help="save to index/chunks/<hash>.jsonl")
    args = parser.parse_args(argv)

    document = load_pdf(args.pdf)
    furniture = furniture_lines(document.pages)

    wanted = set(parse_pages(args.pages, document.page_count))
    pages = [page for page in document.pages if page.number in wanted]
    chunks = chunk_document(
        document,
        pages=pages,
        max_chars=args.max_chars,
        overlap=args.overlap,
        furniture=furniture,
    )
    sizes = [chunk.chars for chunk in chunks] or [0]
    print(
        f"{document.doc_id}: {len(pages)} pages -> {len(chunks)} chunks | "
        f"avg {sum(sizes) // len(sizes)}c | min {min(sizes)}c | max {max(sizes)}c | "
        f"furniture lines dropped: {len(furniture)}"
    )
    for chunk in chunks:
        kind = " (table page)" if is_table_page(chunk.text) else ""
        print(f"\n[{chunk.ordinal}] p{chunk.page} {chunk.chars}c{kind}")
        print(chunk.text[: args.chars])

    if args.write:
        path = write_jsonl(chunks, index_path(document))
        print(f"\nwrote {len(chunks)} chunks -> {path}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
