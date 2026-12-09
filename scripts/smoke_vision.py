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


def run(name: str, model_name: str, image: Path) -> None:
    import torch
    from sentence_transformers import MultiVectorEncoder

    print(f"\n--- {name}: {model_name} ---")
    model = MultiVectorEncoder(model_name)
    query_vectors = model.encode_query([QUERY])
    page_vectors = model.encode_document([str(image)])
    score = model.similarity(query_vectors, page_vectors)[0][0]

    print(f"query shape: {tuple(query_vectors[0].shape)}")
    print(f"page  shape: {tuple(page_vectors[0].shape)}")
    print(f"score:       {float(score):.4f}")
    if float(score) != float(score):  # NaN
        raise SystemExit("score is NaN")
    if tuple(query_vectors[0].shape)[-1] != 128:
        raise SystemExit("unexpected embedding width; expected 128")
    if tuple(page_vectors[0].shape)[-1] != 128:
        raise SystemExit("unexpected page embedding width; expected 128")

    del model, query_vectors, page_vectors
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--both",
        action="store_true",
        help="check 500M and 256M; default is 500M only",
    )
    args = parser.parse_args()

    import torch

    print(f"python {sys.version.split()[0]}")
    print(f"torch {torch.__version__}, cuda available: {torch.cuda.is_available()}")

    pdf, page_number = pick_page()
    image = render(pdf, page_number)
    print(f"page: {pdf} page {page_number} -> {image}")

    try:
        names = ["500m", "256m"] if args.both else ["500m"]
        for name in names:
            run(name.upper(), MODELS[name], image)
    finally:
        image.unlink(missing_ok=True)

    print("\nvision stack OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
