"""PyInstaller entry point for the desktop window.

Kept at the project root so the bundle does not need the source tree on
``sys.path``; the logic is in ``src.desktop``.
"""

from src.desktop import main

if __name__ == "__main__":
    raise SystemExit(main())
