"""Smoke-test the local page-image encoder on one real corpus page.

This intentionally does not import anything from `src`: it answers the narrow
question "does the installed vision stack encode a query and a page?", before
any of our retrieval code is involved.

Run from the project root (the batch file does this):

    .venv\\Scripts\\python.exe scripts\\smoke_vision.py --both
"""

from __future__ import annotations

import argparse
import gc
import sys
import tempfile
from pathlib import Path

import pymupdf  # PyMuPDF, already a text-pipeline dependency

MODELS = {
    "500m": "vidore/colSmol-500M",
    "256m": "vidore/colSmol-256M",
}
QUERY = "which registers set the output level of a gpio pin"


def pick_page() -> tuple[Path, int]:
    """Prefer the RP2040 GPIO page; otherwise page 1 of any corpus PDF."""
    preferred = Path("data/pdfs/rp2040-datasheet.pdf")
    if preferred.exists():
        return preferred, 30  # PDF page 30, 1-based
    pdfs = sorted(Path("data/pdfs").glob("*.pdf"))
    if not pdfs:
        raise SystemExit("no PDFs in data/pdfs; copy the corpus first")
    return pdfs[0], 1


def render(pdf: Path, page_number: int) -> Path:
    document = pymupdf.open(pdf)
    try:
        if page_number > len(document):
            page_number = 1
        page = document[page_number - 1]
        pixmap = page.get_pixmap(dpi=150)
        handle = tempfile.NamedTemporaryFile(
            "wb", suffix=f"-{pdf.stem}-p{page_number}.png", delete=False
        )
        handle.write(pixmap.tobytes("png"))
        handle.close()
        return Path(handle.name)
    finally:
        document.close()


def runtime(torch) -> tuple[str, str]:
    """Same auto choice as src.visual: XPU, then CUDA, then CPU."""
    try:
        if getattr(torch, "xpu", None) is not None and torch.xpu.is_available():
            return "xpu", "bfloat16"
        if torch.cuda.is_available():
            try:
                bf16 = bool(torch.cuda.is_bf16_supported())
            except Exception:
                bf16 = False
            return "cuda", "bfloat16" if bf16 else "float16"
    except Exception:
        pass
    return "cpu", "float32"


def as_array(item):
    import numpy as np

    if hasattr(item, "detach"):
        item = item.detach().cpu().float().numpy()
    return np.asarray(item, dtype=np.float32)


def run(name: str, model_name: str, image: Path, device: str, dtype: str) -> None:
    import torch
    from sentence_transformers import MultiVectorEncoder

    print(f"\n--- {name}: {model_name} on {device}/{dtype} ---")
    model = MultiVectorEncoder(
        model_name, device=device, model_kwargs={"dtype": getattr(torch, dtype)}
    )
    query_vectors = model.encode_query([QUERY])
    page_vectors = model.encode_document([str(image)])
    query = as_array(query_vectors[0])
    page = as_array(page_vectors[0])
    scores = model.similarity(query_vectors, page_vectors)
    score = float(as_array(scores).reshape(-1)[0])

    print(f"query shape: {query.shape}")
    print(f"page  shape: {page.shape}")
    print(f"score:       {score:.4f}")
    if score != score:  # NaN
        raise SystemExit("score is NaN")
    if query.shape[-1] != 128 or page.shape[-1] != 128:
        raise SystemExit("unexpected embedding width; expected 128")

    del model, query_vectors, page_vectors
    gc.collect()
    if device == "cuda" and torch.cuda.is_available():
        torch.cuda.empty_cache()
    elif (
        device == "xpu"
        and getattr(torch, "xpu", None) is not None
        and torch.xpu.is_available()
    ):
        torch.xpu.empty_cache()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--both",
        action="store_true",
        help="check 500M and 256M; default is 500M only",
    )
    args = parser.parse_args()

    import torch

    device, dtype = runtime(torch)
    xpu_available = bool(
        getattr(torch, "xpu", None) is not None and torch.xpu.is_available()
    )
    print(f"python {sys.version.split()[0]}")
    print(
        f"torch {torch.__version__}, xpu available: {xpu_available}, "
        f"cuda available: {torch.cuda.is_available()}"
    )
    print(f"encoder runtime: {device}/{dtype}")

    pdf, page_number = pick_page()
    image = render(pdf, page_number)
    print(f"page: {pdf} page {page_number} -> {image}")

    try:
        names = ["500m", "256m"] if args.both else ["500m"]
        for name in names:
            run(name.upper(), MODELS[name], image, device, dtype)
    finally:
        image.unlink(missing_ok=True)

    print("\nvision stack OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
