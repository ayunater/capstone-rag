"""``python -m src.ui`` opens the desktop window."""

from __future__ import annotations

import sys

from src.ui.app import main

if __name__ == "__main__":
    raise SystemExit(main())
