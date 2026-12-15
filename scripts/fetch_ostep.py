"""Download the four OSTEP chapters for local development.

    python scripts/fetch_ostep.py            # into data/pdfs/ (skips files already there)
    python scripts/fetch_ostep.py --out DIR  # somewhere else

The OSTEP chapters are free PDFs from the authors, but they are not open
source and are not redistributed inside the installer (THIRD_PARTY.md). They
are git-ignored like every other PDF in ``data/pdfs/``. The installed app asks
for them instead: download from https://pages.cs.wisc.edu/~remzi/OSTEP/ and
add them through the Documents page.

After a download into data/pdfs/, rebuild the local corpus index:

    python -m src.corpus --build
    python -m src.embed --build
"""

from __future__ import annotations

import argparse
import sys
import urllib.request
from pathlib import Path

BASE = "https://pages.cs.wisc.edu/~remzi/OSTEP/"
CHAPTERS = {
    "ostep-cpu-intro.pdf": "cpu-intro.pdf",        # Ch. 4  The Abstraction: The Process
    "ostep-cpu-api.pdf": "cpu-api.pdf",            # Ch. 5  Interlude: Process API
    "ostep-vm-paging.pdf": "vm-paging.pdf",        # Ch. 18 Introduction to Paging
    "ostep-threads-intro.pdf": "threads-intro.pdf",  # Ch. 26 Concurrency and Threads
}


def download_one(url: str, target: Path, *, force: bool = False) -> str:
    """Save ``url`` to ``target``; return what happened, or raise ValueError."""
    if target.exists() and not force:
        return "already present"
    request = urllib.request.Request(url, headers={"User-Agent": "pixeloPDF-corpus-fetch/1"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            data = response.read()
    except OSError as exc:
        raise ValueError(f"download failed for {url}: {exc}") from exc
    if not data.startswith(b"%PDF-"):
        raise ValueError(f"{url} did not return a PDF")
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".pdf.part")
    partial.write_bytes(data)
    partial.replace(target)
    return f"downloaded {len(data):,} bytes"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--out",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "data" / "pdfs",
        help="folder for the PDFs (default: data/pdfs)",
    )
    parser.add_argument("--force", action="store_true", help="replace files already there")
    args = parser.parse_args(argv)

    failures = 0
    for local_name, remote_name in CHAPTERS.items():
        target = args.out / local_name
        try:
            outcome = download_one(BASE + remote_name, target, force=args.force)
        except ValueError as exc:
            print(f"{local_name:24} FAILED: {exc}", file=sys.stderr)
            failures += 1
            continue
        print(f"{local_name:24} {outcome}")
    if failures:
        return 1
    if args.out.resolve() == (Path(__file__).resolve().parent.parent / "data" / "pdfs").resolve():
        print("\nNext, rebuild the local index:\n  python -m src.corpus --build\n  python -m src.embed --build")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
