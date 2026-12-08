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
import sys
from pathlib import Path

APP_NAME = "capstone-rag"
HOME_ENV = "CAPSTONE_RAG_HOME"


def project_root() -> Path:
    """The folder containing ``src/`` and ``data/``."""
    return Path(__file__).resolve().parent.parent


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


def index_dir() -> Path:
    return project_root() / "index"


def chunks_dir() -> Path:
    """Saved chunk JSONL files, named by PDF hash."""
    return index_dir() / "chunks"


def vectors_dir() -> Path:
    """Saved embedding files, one ``.npz`` per chunk file."""
    return index_dir() / "vectors"


def pages_dir() -> Path:
    """Rendered page images (January: the page-image retriever and the UI)."""
    return index_dir() / "pages"


def pdfs_dir() -> Path:
    """Local PDFs; git-ignored because they are large and mostly third-party."""
    return project_root() / "data" / "pdfs"


def sources_file() -> Path:
    return project_root() / "data" / "sources.json"


def ensure(directory: Path) -> Path:
    """Create a directory if needed and return it, so callers can chain."""
    directory.mkdir(parents=True, exist_ok=True)
    return directory
