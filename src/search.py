"""Top-k cosine search over the saved vectors.

Why cosine and not a vector database
------------------------------------
There are 5,997 vectors of 768 dimensions: 18.9 MB, one matrix. A single
``matrix @ query`` in NumPy is a few milliseconds, so a database would add an
install, a service and a failure mode without making anything faster. This is
also the honest answer to "why not use Chroma/FAISS" in the viva: at this size
the index is a file and the search is one multiply.

The vectors are L2-normalised on load, so the dot product is the cosine
similarity. Query vectors are normalised the same way. Normalising at load, not
at query time, also makes any future non-normalised embedder safe.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from src import paths, settings
from src.embed import document_prefix, embed_texts, load_vectors, query_prefix, read_chunks
from src.ollama import OllamaError


class SearchError(Exception):
    """No usable index, or a query that cannot be searched."""


@dataclass(frozen=True)
class SearchHit:
    chunk_id: str
    doc_id: str
    page: int  # 1-based, same number the PDF viewer shows
    text: str
    score: float  # cosine similarity, higher is closer


@dataclass(frozen=True)
class PageHit:
    """One whole page, put forward by its best-ranked chunk.

    Ranking happens on chunks because a question and an 800-character excerpt
    are comparable in size. Answering happens on pages because a list, a table
    or a procedure is often split across several chunks of the same page; a
    chunk that says "see the list above" is useless alone.
    """

    chunk_id: str  # the best-ranked chunk that put this page in the set
    doc_id: str
    page: int
    text: str  # every chunk on the page, in reading order
    score: float  # that chunk's cosine similarity


class SearchIndex:
    """The whole corpus in memory: one normalised matrix plus chunk records."""

    def __init__(self, vectors: np.ndarray, records: list[dict]) -> None:
        matrix = np.asarray(vectors, dtype=np.float32)
        if matrix.ndim != 2:
            raise SearchError(f"vectors must be 2-D, got shape {matrix.shape}")
        if len(records) != matrix.shape[0]:
            raise SearchError(
                f"{len(records)} chunk records but {matrix.shape[0]} vectors"
            )

        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        self.vectors = matrix / norms
        self.records = records

        # Page -> its chunks, in chunk order. Built once so expanding a hit to a
        # whole page never rescans the 5,997 records.
        self._by_page: dict[tuple[str, int], list[dict]] = {}
        self._positions: dict[str, list[int]] = {}
        for position, record in enumerate(records):
            key = (record["doc_id"], int(record["page"]))
            self._by_page.setdefault(key, []).append(record)
            self._positions.setdefault(record["doc_id"], []).append(position)

        # Document -> its row numbers, for `--doc` scoped search. Kept as an
        # array so a scoped query is a submatrix multiply, not a mask over all.
        self._by_doc = {
            doc_id: np.asarray(rows, dtype=np.intp)
            for doc_id, rows in self._positions.items()
        }

    def __len__(self) -> int:
        return len(self.records)

    @property
    def dim(self) -> int:
        return int(self.vectors.shape[1])

    def documents(self) -> list[str]:
        """Document ids in the index, sorted, for `--doc` and the UI."""
        return sorted(self._by_doc)

    def unknown_document(self, doc_id: str) -> str:
        known = ", ".join(self.documents())
        return f"no document {doc_id!r}; indexed documents: {known}"

    def search_vector(
        self, query: np.ndarray, k: int = 5, doc_id: str | None = None
    ) -> list[SearchHit]:
        vector = np.asarray(query, dtype=np.float32).reshape(-1)
        if vector.shape[0] != self.dim:
            raise SearchError(
                f"query has {vector.shape[0]} dimensions, index has {self.dim}"
            )
        norm = float(np.linalg.norm(vector))
        if norm == 0:
            raise SearchError("query vector is all zeros")

        query_vector = vector / norm
        if doc_id is None:
            scores = self.vectors @ query_vector
            rows = None
        else:
            rows = self._by_doc.get(doc_id)
            if rows is None or rows.size == 0:
                raise SearchError(self.unknown_document(doc_id))
            scores = self.vectors[rows] @ query_vector

        count = len(self.records) if rows is None else int(rows.size)
        k = max(1, min(int(k), count))
        # argpartition finds the top k without sorting every score.
        top = np.argpartition(-scores, k - 1)[:k]
        top = top[np.argsort(-scores[top])]

        hits: list[SearchHit] = []
        for local in top:
            record = self.records[int(local) if rows is None else int(rows[local])]
            hits.append(
                SearchHit(
                    chunk_id=record["chunk_id"],
                    doc_id=record["doc_id"],
                    page=int(record["page"]),
                    text=record["text"],
                    score=float(scores[local]),
                )
            )
        return hits

    def page_hit(self, hit: SearchHit) -> PageHit:
        """Expand one chunk hit to every chunk of its page, in reading order."""
        records = self._by_page.get((hit.doc_id, hit.page), [])
        return PageHit(
            chunk_id=hit.chunk_id,
            doc_id=hit.doc_id,
            page=hit.page,
            text="\n".join(record["text"] for record in records) or hit.text,
            score=hit.score,
        )


def load_index(
    vectors_dir: str | Path | None = None,
    chunks_dir: str | Path | None = None,
) -> SearchIndex:
    """Load every vector file and join it back to its chunk records by id."""
    vector_root = Path(vectors_dir) if vectors_dir is not None else paths.vectors_dir()
    chunk_root = Path(chunks_dir) if chunks_dir is not None else paths.chunks_dir()

    vector_files = sorted(vector_root.glob("*.npz"))
    if not vector_files:
        raise SearchError(
            f"no vectors in {vector_root}; run `python -m src.embed --build` first"
        )

    matrices: list[np.ndarray] = []
    records: list[dict] = []
    for vector_file in vector_files:
        index = load_vectors(vector_file)
        if index.doc_prefix != document_prefix(index.model):
            raise SearchError(
                f"{vector_file.name} was embedded without the task prefix "
                f"{index.model!r} expects; run `python -m src.embed --build`"
            )
        chunk_file = chunk_root / f"{vector_file.stem}.jsonl"
        if not chunk_file.is_file():
            raise SearchError(
                f"{vector_file.name} has no matching {chunk_file.name}; rebuild the chunks"
            )
        by_id = {record["chunk_id"]: record for record in read_chunks(chunk_file)}
        missing = [chunk_id for chunk_id in index.chunk_ids if chunk_id not in by_id]
        if missing:
            raise SearchError(
                f"{vector_file.name} references {len(missing)} chunks not in "
                f"{chunk_file.name}; run `python -m src.embed --build --force`"
            )
        records.extend(by_id[chunk_id] for chunk_id in index.chunk_ids)
        matrices.append(index.vectors)

    return SearchIndex(np.vstack(matrices), records)


def search(
    question: str,
    *,
    k: int = 5,
    index: SearchIndex | None = None,
    model: str | None = None,
    doc_id: str | None = None,
) -> list[SearchHit]:
    """Embed the question once, then rank the saved vectors (or one document)."""
    if not question.strip():
        raise SearchError("question is empty")
    index = index if index is not None else load_index()
    model_name = model or settings.get("embed_model")
    text = query_prefix(model_name) + question.strip()
    vector = embed_texts([text], model=model_name)[0]
    return index.search_vector(vector, k=k, doc_id=doc_id)


def expand_pages(
    hits: list[SearchHit], index: SearchIndex, *, limit: int | None = None
) -> list[PageHit]:
    """Group ranked chunks by page, keeping rank order and the best score.

    The first hit for a page is its highest-scoring chunk, because ``hits`` is
    already sorted. Deduplicating before applying ``limit`` means five hits on
    one page cost one page of context, not five copies of it.
    """
    pages: list[PageHit] = []
    seen: set[tuple[str, int]] = set()
    for hit in hits:
        key = (hit.doc_id, hit.page)
        if key in seen:
            continue
        seen.add(key)
        pages.append(index.page_hit(hit))
    if limit is not None:
        pages = pages[: max(1, limit)]
    return pages


def search_pages(
    question: str,
    *,
    k: int = 5,
    index: SearchIndex | None = None,
    model: str | None = None,
    doc_id: str | None = None,
) -> list[PageHit]:
    """:func:`search`, then expand the winners to whole pages for the prompt."""
    index = index if index is not None else load_index()
    hits = search(question, k=k, index=index, model=model, doc_id=doc_id)
    return expand_pages(hits, index, limit=k)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Search the saved vectors for a question.")
    parser.add_argument("question", nargs="*", help="the question to search for")
    parser.add_argument("-k", type=int, default=5, help="how many chunks to show")
    parser.add_argument("--chars", type=int, default=200, help="snippet length per hit")
    parser.add_argument("--doc", help="only search this document id")
    parser.add_argument("--docs", action="store_true", help="list indexed document ids")
    args = parser.parse_args(argv)

    if args.docs:
        for doc_id in load_index().documents():
            print(doc_id)
        return 0

    if not args.question:
        parser.print_help()
        return 1

    question = " ".join(args.question)
    try:
        hits = search(question, k=args.k, doc_id=args.doc)
    except (SearchError, OllamaError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    for rank, hit in enumerate(hits, start=1):
        print(f"{rank}. {hit.score:.3f}  {hit.doc_id} p{hit.page}  {hit.chunk_id}")
        print(f"   {hit.text[: args.chars].replace(chr(10), ' ')}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
