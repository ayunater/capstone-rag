"""Open the desktop window.

    python -m src.ui
    python -m src.ui --doc ostep-cpu-intro
    python -m src.ui --smoke          # build the window, then quit (no model call)
"""

from __future__ import annotations

import argparse
import sys

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from src.chat import ChatSession
from src.ui.window import MainWindow


def document_ids() -> list[str]:
    """Every indexed document id, for the scope selector; empty if no index yet."""
    try:
        from src import search

        index = search.load_index()
        return sorted({record["doc_id"] for record in index.records})
    except Exception:
        return []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Open the RAG desktop window.")
    parser.add_argument("--doc", help="start scoped to this document id")
    parser.add_argument(
        "--detailed",
        action="store_true",
        help="use the longer answer profile",
    )
    parser.add_argument(
        "--smoke",
        action="store_true",
        help="open the window, then quit after a moment; does not call the model",
    )
    args = parser.parse_args(argv)

    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("capstone-rag")
    app.setStyle("Fusion")

    window = MainWindow(
        session_factory=lambda: ChatSession(
            doc_id=args.doc, detailed=args.detailed
        ),
        documents=document_ids(),
        initial_doc=args.doc,
    )
    window.show()

    if args.smoke:
        QTimer.singleShot(700, app.quit)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
