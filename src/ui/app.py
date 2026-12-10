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
from src.ui.suggestions import sample_questions
from src.ui.theme import apply as apply_theme
from src.ui.window import MainWindow


def index_overview() -> tuple[list[str], dict[str, int]]:
    """Document ids and their indexed page counts; empty if no index yet."""
    try:
        from src import search

        index = search.load_index()
    except Exception:
        return [], {}

    pages: dict[str, set[int]] = {}
    for record in index.records:
        pages.setdefault(record["doc_id"], set()).add(int(record["page"]))
    documents = sorted(pages)
    return documents, {doc_id: len(found) for doc_id, found in pages.items()}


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
    apply_theme(app)

    documents, pages = index_overview()
    window = MainWindow(
        session_factory=lambda: ChatSession(
            doc_id=args.doc, detailed=args.detailed
        ),
        documents=documents,
        initial_doc=args.doc,
        document_pages=pages,
        suggestions=sample_questions(),
    )
    window.show()

    if args.smoke:
        QTimer.singleShot(700, app.quit)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
