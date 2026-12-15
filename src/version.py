"""The one place the app version is written.

``VERSION`` at the project root is read by ``src.server`` (the health probe and
logs) and by ``installer.iss`` at compile time, so the window, the API and the
installer cannot drift apart. PyInstaller copies the same file to the resource
root, which is where ``paths.resource_root()`` points in a frozen build.
"""

from __future__ import annotations

from pathlib import Path

from src import paths


def read_version(root: str | Path | None = None) -> str:
    """Read ``VERSION``, trimmed; ``"0.0"`` if it is missing or empty."""
    base = Path(root) if root is not None else paths.resource_root()
    try:
        value = (base / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        return "0.0"
    return value or "0.0"


VERSION = read_version()
