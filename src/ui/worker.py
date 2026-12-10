"""One question on a background thread, so the window never freezes.

Retrieval plus a 4B model takes about 13 s on CPU. The existing pipeline
streams text, so the thread only has to forward three kinds of event: a piece
of text, the finished answer, and each rendered page image. Images are rendered
after the answer is delivered, which is why they are separate events rather
than part of the answer.
"""

from __future__ import annotations

from PySide6.QtCore import QThread, Signal

from src.chat import ChatSession
from src.pageimage import PageImageError, document_path, render_page


class AskThread(QThread):
    """Ask one question, streaming pieces and then page images."""

    piece = Signal(str)
    done = Signal(object)
    image = Signal(object)
    warning = Signal(str)
    failed = Signal(str)

    def __init__(self, session: ChatSession, question: str, parent=None) -> None:
        super().__init__(parent)
        self.session = session
        self.question = question

    def run(self) -> None:  # noqa: D401 - QThread entry point
        try:
            answer = self.session.ask(self.question, on_text=self.piece.emit)
        except Exception as exc:  # surfaced in the window, never a dead thread
            self.failed.emit(f"{type(exc).__name__}: {exc}")
            return

        self.done.emit(answer)
        if not answer.sources:
            return

        by_doc: dict[str, set[int]] = {}
        for source in answer.sources:
            by_doc.setdefault(source.doc_id, set()).add(int(source.page))

        for doc_id in sorted(by_doc):
            try:
                pdf_path = document_path(doc_id)
            except PageImageError as exc:
                self.warning.emit(str(exc))
                continue
            for page in sorted(by_doc[doc_id]):
                try:
                    self.image.emit(render_page(pdf_path, page, doc_id=doc_id))
                except PageImageError as exc:
                    self.warning.emit(str(exc))
