"""Where the app reads and writes.

Two locations, for two different reasons:

* **User data** (settings) goes to the per-user app-data folder. An installed app
  lives under ``C:\\Program Files``, which a normal user cannot write to, so a
  settings file saved next to the executable silently fails to persist. Readora
  hit exactly this and fixed it with ``AppPaths``; this is the same idea.
* **The index** stays inside the project. It is tens of megabytes and it has to
  travel to the demo laptop, so it is copied with the folder rather than looked
  up per user.

``CAPSTONE_RAG_HOME`` overrides the user-data folder, which is how tests run
without touching the real settings, and how a USB-stick demo can keep its own.

Everything resolves on call, not at import, so changing the environment in a
test (or before the UI starts) is enough.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

APP_NAME = "capstone-rag"
HOME_ENV = "CAPSTONE_RAG_HOME"


def is_frozen() -> bool:
    """True inside a PyInstaller build, where the code lives in a temp folder."""
    return bool(getattr(sys, "frozen", False))


def project_root() -> Path:
    """The folder containing ``src/`` and ``data/`` in a source checkout."""
    return Path(__file__).resolve().parent.parent


def resource_root() -> Path:
    """Read-only files that ship with the app.

    In a source checkout that is the project folder. PyInstaller unpacks a
    one-file build (and the data of an onedir build) under ``sys._MEIPASS``,
    so that is where ``web/dist``, ``data/`` and the seed ``index/`` live.
    """
    base = getattr(sys, "_MEIPASS", None)
    return Path(base) if base else project_root()


def web_dist() -> Path:
    """The built React app served by ``src.server`` and opened by ``src.desktop``."""
    return resource_root() / "web" / "dist"


def data_file(name: str) -> Path:
    return resource_root() / "data" / name


def data_dir() -> Path:
    """Per-user folder for settings and other writable state.

    ``%LOCALAPPDATA%\\capstone-rag`` on Windows,
    ``~/Library/Application Support/capstone-rag`` on macOS,
    ``$XDG_DATA_HOME/capstone-rag`` (or ``~/.local/share``) elsewhere.
    """
    override = os.environ.get(HOME_ENV)
    if override:
        return Path(override).expanduser()

    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA")
        root = Path(base) if base else Path.home() / "AppData" / "Local"
        return root / APP_NAME
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_NAME

    base = os.environ.get("XDG_DATA_HOME")
    root = Path(base) if base else Path.home() / ".local" / "share"
    return root / APP_NAME


def settings_file() -> Path:
    """The one file ``src.settings`` reads and writes."""
    return data_dir() / "settings.json"


def logs_dir() -> Path:
    """Rotating logs, so a packaged app that dies silently leaves evidence."""
    return data_dir() / "logs"


def index_dir() -> Path:
    """The writable index.

    A source checkout keeps it in the project. An installed app cannot write
    next to the executable, so it uses the per-user folder and seeds it from
    the copy bundled with the app the first time it is needed.
    """
    if not is_frozen():
        return project_root() / "index"

    target = data_dir() / "index"
    _seed_index(target)
    return target


def _seed_index(target: Path) -> None:
    vectors = target / "vectors"
    if vectors.is_dir() and any(vectors.glob("*.npz")):
        return

    seed = resource_root() / "index"
    if not seed.is_dir():
        return
    shutil.copytree(seed, target, dirs_exist_ok=True)


def chunks_dir() -> Path:
    """Saved chunk JSONL files, named by PDF hash."""
    return index_dir() / "chunks"


def vectors_dir() -> Path:
    """Saved embedding files, one ``.npz`` per chunk file."""
    return index_dir() / "vectors"


def pages_dir() -> Path:
    """Rendered page images (the page panel and the page-image retriever)."""
    return index_dir() / "pages"


def visual_dir() -> Path:
    """Page-image vectors, one folder per document (``src.visual``).

    Separate from ``vectors/`` because they are a different kind of vector -
    871 patch vectors per page, not one - and because the folder can be absent
    on an install that never built the image index.
    """
    return index_dir() / "visual"


def uploads_dir() -> Path:
    """PDFs added from the window.

    They live beside the index, not beside the source file they came from: an
    upload has no original path on this machine, and the renderer must still be
    able to open the page after a restart.
    """
    return index_dir() / "uploads"


def pdfs_dir() -> Path:
    """Local PDFs; git-ignored because they are large and mostly third-party."""
    return resource_root() / "data" / "pdfs"


def sources_file() -> Path:
    return resource_root() / "data" / "sources.json"


def ensure(directory: Path) -> Path:
    """Create a directory if needed and return it, so callers can chain."""
    directory.mkdir(parents=True, exist_ok=True)
    return directory
