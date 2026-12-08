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

from src import paths
from src.embed import embed_texts, load_vectors, read_chunks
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

    def __len__(self) -> int:
        return len(self.records)

    @property
    def dim(self) -> int:
        return int(self.vectors.shape[1])

    def search_vector(self, query: np.ndarray, k: int = 5) -> list[SearchHit]:
        vector = np.asarray(query, dtype=np.float32).reshape(-1)
        if vector.shape[0] != self.dim:
            raise SearchError(
                f"query has {vector.shape[0]} dimensions, index has {self.dim}"
            )
        norm = float(np.linalg.norm(vector))
        if norm == 0:
            raise SearchError("query vector is all zeros")

        scores = self.vectors @ (vector / norm)
        k = max(1, min(int(k), len(self.records)))
        # argpartition finds the top k without sorting all 5,997 scores.
        top = np.argpartition(-scores, k - 1)[:k]
        top = top[np.argsort(-scores[top])]

        hits: list[SearchHit] = []
        for position in top:
            record = self.records[int(position)]
            hits.append(
                SearchHit(
                    chunk_id=record["chunk_id"],
                    doc_id=record["doc_id"],
                    page=int(record["page"]),
                    text=record["text"],
                    score=float(scores[position]),
                )
            )
        return hits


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
) -> list[SearchHit]:
    """Embed the question once, then rank the saved vectors."""
    if not question.strip():
        raise SearchError("question is empty")
    index = index if index is not None else load_index()
    vector = embed_texts([question.strip()], model=model)[0]
    return index.search_vector(vector, k=k)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Search the saved vectors for a question.")
    parser.add_argument("question", nargs="+", help="the question to search for")
    parser.add_argument("-k", type=int, default=5, help="how many chunks to show")
    parser.add_argument("--chars", type=int, default=200, help="snippet length per hit")
    args = parser.parse_args(argv)

    question = " ".join(args.question)
    try:
        hits = search(question, k=args.k)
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
