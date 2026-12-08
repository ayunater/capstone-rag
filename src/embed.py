"""Turn chunks into vectors with Ollama, and cache them on disk.

Why this file exists
--------------------
Embedding is the slow step: about 30 ms per chunk with batching on this laptop,
so a few minutes for the whole corpus. A rerun of the pipeline must *load* the
vectors, not recompute them. Readora's lesson applies at a smaller scale: an
expensive derived artifact needs an identity and a cache check, or every bug fix
pays the full cost again.

Format: ``index/vectors/<sha[:12]>.npz``

=============  =========================================================
vectors        float32 (N, dim), one row per chunk, same order as the JSONL
chunk_ids      unicode (N,), the join key back to ``index/chunks/<sha>.jsonl``
model          str, e.g. ``nomic-embed-text`` - vectors from two models are
               not comparable, so the name is stored, not assumed
chunks_sha256  hash of the chunk file this was built from; if the chunker
               changes, the hash changes and the vectors rebuild
built_at       ISO-8601 UTC timestamp, for the report
=============  =========================================================

NumPy is used for the array and later for cosine search: 6,000 x 768 floats in
pure Python is seconds per query, versus milliseconds with one matrix multiply.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from src import paths, settings


class EmbedError(Exception):
    """Anything that stops embedding, with a message meant for a human."""


class EmbedUnavailable(EmbedError):
    """The server or its runner dropped the request; retry the same batch."""


def _looks_transient(detail: str) -> bool:
    text = detail.lower()
    return any(
        marker in text
        for marker in ("connection", "reset", "closed", "eof", "device lost", "broken pipe")
    )


@dataclass(frozen=True)
class VectorIndex:
    chunk_ids: list[str]
    vectors: np.ndarray
    model: str
    chunks_sha256: str
    built_at: str

    @property
    def size(self) -> int:
        return len(self.chunk_ids)

    @property
    def dim(self) -> int:
        return int(self.vectors.shape[1]) if self.vectors.ndim == 2 else 0


def read_chunks(path: str | Path) -> list[dict]:
    """One JSON object per line, in the same order the chunker wrote them."""
    records: list[dict] = []
    with Path(path).open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def chunks_digest(path: str | Path) -> str:
    """Identity of the chunk file's bytes: the chunker's output, not the PDF."""
    with Path(path).open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _post_json(url: str, payload: dict, timeout: float) -> dict:
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace").strip()
        message = f"{url} returned HTTP {exc.code}: {detail[:300]}"
        if exc.code >= 500 or _looks_transient(detail):
            raise EmbedUnavailable(message) from exc
        raise EmbedError(message) from exc
    except urllib.error.URLError as exc:
        raise EmbedUnavailable(
            f"cannot reach Ollama at {url} ({exc.reason}). Is `ollama serve` running?"
        ) from exc
    except json.JSONDecodeError as exc:
        raise EmbedError(f"{url} returned something that is not JSON: {exc}") from exc


def _request_embeddings(
    url: str, model: str, batch: list[str], timeout: float, *, attempts: int = 3
) -> list[list[float]]:
    """One batch, retried on transport errors, split if the server rejects its size.

    A local model runner is not a reliable service: during the first full build,
    Ollama's Vulkan backend lost the GPU and closed the connection mid-request.
    Retrying the batch costs two seconds and saves the whole file; splitting
    handles an input the runner refuses rather than a dead server.
    """
    last: EmbedError | None = None
    for attempt in range(attempts):
        try:
            reply = _post_json(url, {"model": model, "input": batch}, timeout)
            embeddings = reply.get("embeddings")
            if not isinstance(embeddings, list) or len(embeddings) != len(batch):
                got = len(embeddings) if isinstance(embeddings, list) else type(embeddings)
                raise EmbedError(
                    f"asked for {len(batch)} embeddings from {model!r}, received {got}"
                )
            return embeddings
        except EmbedUnavailable as exc:
            last = exc
            if attempt + 1 < attempts:
                time.sleep(2.0 * (attempt + 1))
        except EmbedError as exc:
            last = exc
            break

    assert last is not None
    if len(batch) > 1 and not isinstance(last, EmbedUnavailable):
        middle = len(batch) // 2
        return _request_embeddings(
            url, model, batch[:middle], timeout, attempts=2
        ) + _request_embeddings(url, model, batch[middle:], timeout, attempts=2)
    raise last


def embed_texts(
    texts: list[str],
    *,
    model: str | None = None,
    base_url: str | None = None,
    timeout: float | None = None,
    batch_size: int = 64,
    progress=None,
) -> np.ndarray:
    """Embed ``texts`` in order, in batches, and return an (N, dim) float32 array.

    ``base_url``, ``model`` and ``timeout`` fall back to ``src.settings`` so the
    Settings page can move the endpoint without touching this file.
    """
    config = settings.load()
    model = model or config["embed_model"]
    base_url = (base_url or config["base_url"]).rstrip("/")
    timeout = timeout or config["request_timeout"]
    url = f"{base_url}/api/embed"

    if not texts:
        return np.zeros((0, 0), dtype=np.float32)

    batch_size = max(1, int(batch_size))
    vectors: list[list[float]] = []
    for start in range(0, len(texts), batch_size):
        batch = texts[start : start + batch_size]
        vectors.extend(_request_embeddings(url, model, batch, timeout))
        if progress is not None:
            progress(min(start + len(batch), len(texts)), len(texts))

    try:
        array = np.asarray(vectors, dtype=np.float32)
    except (TypeError, ValueError) as exc:
        raise EmbedError(f"{model!r} returned non-numeric vectors: {exc}") from exc

    if array.ndim != 2 or array.shape[0] != len(texts):
        raise EmbedError(f"{model!r} returned vectors with an unexpected shape {array.shape}")
    if not np.isfinite(array).all():
        raise EmbedError(f"{model!r} returned NaN or infinite values")
    return array


def vectors_path(chunks_path: str | Path, out_dir: str | Path | None = None) -> Path:
    """Same stem as the chunk file, ``.npz`` instead of ``.jsonl``."""
    directory = Path(out_dir) if out_dir is not None else paths.vectors_dir()
    return directory / f"{Path(chunks_path).stem}.npz"


def write_index(
    target: str | Path,
    *,
    chunk_ids: list[str],
    vectors: np.ndarray,
    model: str,
    chunks_sha256: str,
) -> Path:
    """Write the index atomically, so a crash never leaves half a matrix."""
    target = Path(target)
    matrix = np.asarray(vectors, dtype=np.float32)
    if matrix.ndim != 2 or matrix.shape[0] != len(chunk_ids):
        raise ValueError(
            f"{len(chunk_ids)} chunk ids but vectors shaped {matrix.shape}"
        )

    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.stem + ".tmp.npz")
    np.savez(
        temporary,
        vectors=matrix,
        chunk_ids=np.asarray(chunk_ids, dtype=np.str_),
        model=np.asarray(model),
        chunks_sha256=np.asarray(chunks_sha256),
        built_at=np.asarray(datetime.now(timezone.utc).isoformat(timespec="seconds")),
    )
    os.replace(temporary, target)
    return target


def load_vectors(path: str | Path) -> VectorIndex:
    path = Path(path)
    try:
        with np.load(path, allow_pickle=False) as data:
            vectors = data["vectors"]
            chunk_ids = [str(value) for value in data["chunk_ids"].tolist()]
            return VectorIndex(
                chunk_ids=chunk_ids,
                vectors=vectors,
                model=str(data["model"].item()),
                chunks_sha256=str(data["chunks_sha256"].item()),
                built_at=str(data["built_at"].item()),
            )
    except (OSError, ValueError, KeyError, EOFError) as exc:
        raise EmbedError(f"{path.name} is not a readable vector index: {exc}") from exc


def build_file(
    chunks_path: str | Path,
    *,
    out_dir: str | Path | None = None,
    force: bool = False,
    model: str | None = None,
    batch_size: int = 64,
    progress=None,
) -> tuple[VectorIndex, str]:
    """Build or load one document's vectors.

    Returns ``(index, "built" | "cached")``. A cache hit requires the same chunk
    bytes *and* the same model name: either changing invalidates the vectors.
    """
    chunks_path = Path(chunks_path)
    target = vectors_path(chunks_path, out_dir)
    digest = chunks_digest(chunks_path)
    model_name = model or settings.get("embed_model")

    if not force and target.is_file():
        try:
            existing = load_vectors(target)
        except EmbedError:
            existing = None
        if (
            existing is not None
            and existing.model == model_name
            and existing.chunks_sha256 == digest
        ):
            return existing, "cached"

    records = read_chunks(chunks_path)
    if not records:
        raise EmbedError(f"{chunks_path.name} has no chunks")

    vectors = embed_texts(
        [record["text"] for record in records],
        model=model_name,
        batch_size=batch_size,
        progress=progress,
    )
    write_index(
        target,
        chunk_ids=[record["chunk_id"] for record in records],
        vectors=vectors,
        model=model_name,
        chunks_sha256=digest,
    )
    return load_vectors(target), "built"


def build_all(
    *,
    out_dir: str | Path | None = None,
    force: bool = False,
    model: str | None = None,
    batch_size: int = 64,
    quiet: bool = False,
) -> dict:
    """Every chunk file in the project, skipping the ones already up to date."""
    files = sorted(paths.chunks_dir().glob("*.jsonl"))
    if not files:
        raise EmbedError("no chunk files; run `python -m src.corpus --build` first")

    model_name = model or settings.get("embed_model")
    started_all = time.perf_counter()
    built = cached = total = 0
    total_chunks = 0

    for chunks_path in files:
        doc = chunks_path.stem
        started = time.perf_counter()
        state = {"next": 0}

        def show(done: int, size: int, doc: str = doc) -> None:
            if done >= state["next"] or done == size:
                if not quiet:
                    print(f"  {doc}: {done}/{size}", flush=True)
                state["next"] = done + max(size // 4, 1)

        index, status = build_file(
            chunks_path,
            out_dir=out_dir,
            force=force,
            model=model_name,
            batch_size=batch_size,
            progress=show,
        )
        elapsed = time.perf_counter() - started
        built += status == "built"
        cached += status == "cached"
        total += 1
        total_chunks += index.size
        if not quiet:
            print(
                f"{doc:28} {index.size:>5} chunks  {index.dim:>4}d  "
                f"{elapsed:6.1f}s  {status}"
            )

    megabytes = sum(
        vectors_path(chunk_file, out_dir).stat().st_size
        for chunk_file in files
        if vectors_path(chunk_file, out_dir).is_file()
    ) / 1e6
    summary = {
        "files": total,
        "chunks": total_chunks,
        "built": built,
        "cached": cached,
        "model": model_name,
        "mb": megabytes,
        "seconds": time.perf_counter() - started_all,
    }
    if not quiet:
        print(
            f"\n{total_chunks} vectors, {model_name}, {megabytes:.1f} MB | "
            f"{built} built, {cached} cached | {summary['seconds']:.1f}s"
        )
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Embed chunk files with Ollama and cache the vectors."
    )
    parser.add_argument("--build", action="store_true", help="build or refresh the vectors")
    parser.add_argument("--force", action="store_true", help="rebuild even if the cache is current")
    parser.add_argument("--model", default=None, help="override settings.embed_model")
    parser.add_argument("--batch-size", type=int, default=64)
    args = parser.parse_args(argv)

    if not args.build:
        parser.print_help()
        return 1

    try:
        build_all(force=args.force, model=args.model, batch_size=args.batch_size)
    except EmbedError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
