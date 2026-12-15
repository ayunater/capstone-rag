"""Build a clean source zip for submission from tracked files only.

    python scripts/make_source_zip.py                 # dist/pixeloPDF-source.zip
    python scripts/make_source_zip.py out.zip

Uses ``git ls-files`` so build output (build/, dist/, __pycache__, .venv,
node_modules, local PDFs, .env) can never leak into the archive even when it
sits in the working tree. The archive is written under ``dist/`` by default,
which is git-ignored. After writing, the script reopens the zip and refuses to
report success if any forbidden path is inside.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PREFIX = "pixeloPDF"
FORBIDDEN_PARTS = {"__pycache__", ".venv", "venv", "node_modules", ".git", ".pytest_cache", ".mypy_cache"}
FORBIDDEN_SUFFIXES = {".pyc", ".pyo", ".exe", ".zip", ".log"}
FORBIDDEN_PREFIXES = ("build/", "dist/", "index/", "data/pdfs/")


def tracked_files() -> list[str]:
    result = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    return sorted(
        name for name in result.stdout.decode("utf-8").split("\0") if name
    )


def check_name(name: str) -> str | None:
    """Return why a tracked path is forbidden in a clean source zip, or None."""
    relative = name.removeprefix(PREFIX + "/")
    if relative == "data/pdfs/.gitkeep":
        return None
    if relative.startswith(FORBIDDEN_PREFIXES):
        return "ignored build/local path"
    parts = set(relative.split("/"))
    if parts & FORBIDDEN_PARTS:
        return "cache or virtualenv directory"
    if Path(relative).suffix.lower() in FORBIDDEN_SUFFIXES:
        return "build artifact suffix"
    if Path(relative).name == ".env":
        return "local secrets file"
    return None


def build(output: Path) -> tuple[int, int]:
    files = tracked_files()
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name in files:
            source = ROOT / name
            if not source.is_file():
                print(f"skipping missing tracked file: {name}", file=sys.stderr)
                continue
            archive.write(source, f"{PREFIX}/{name}")
    with zipfile.ZipFile(output) as archive:
        names = archive.namelist()
    offenders = [(name, reason) for name in names if (reason := check_name(name))]
    if offenders:
        output.unlink(missing_ok=True)
        for name, reason in offenders[:20]:
            print(f"forbidden file in zip: {name} ({reason})", file=sys.stderr)
        raise SystemExit(1)
    return len(names), output.stat().st_size


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "output",
        nargs="?",
        type=Path,
        default=ROOT / "dist" / "pixeloPDF-source.zip",
        help="where to write the zip (default: dist/pixeloPDF-source.zip)",
    )
    args = parser.parse_args(argv)
    count, size = build(args.output.resolve())
    print(f"{args.output}: {count} files, {size / (1024 * 1024):.2f} MB, no build or cache artefacts")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
