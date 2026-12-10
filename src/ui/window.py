"""The desktop window: one chat column and one cited-page column.

The window is a view over ``ChatSession``. It never calls the model directly;
``AskThread`` does that and reports back with signals. Page images arrive after
the answer, because a render is a separate, slower step than retrieval.

Week 3 scope: ask, stream, list sources, show a cited page. Document scope and
settings come in weeks 4–5; the layout already leaves room for them.
"""

from __future__ import annotations

import time
from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import (
    QFont,
    QKeySequence,
    QPixmap,
    QShortcut,
    QTextCharFormat,
    QTextCursor,
)
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from src.chat import ChatSession
from src.ui.text import (
    answer_header,
    error_block,
    notice_block,
    question_block,
    sources_block,
)
from src.ui.worker import AskThread


class PageView(QScrollArea):
    """A scrollable page image that refits when the pane is resized."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._pixmap: QPixmap | None = None

        self.label = QLabel("Cited page will appear here.")
        self.label.setAlignment(Qt.AlignCenter)
        self.label.setWordWrap(True)
        self.label.setStyleSheet("color:#777; padding:24px;")
        self.setWidget(self.label)

    def set_message(self, text: str) -> None:
        self._pixmap = None
        self.label.setPixmap(QPixmap())
        self.label.setText(text)

    def set_image(self, path) -> None:
        pixmap = QPixmap(str(path))
        if pixmap.isNull():
            self.set_message(f"Could not read {path}")
            return
        self._pixmap = pixmap
        self.label.setText("")
        self._fit()

    def _fit(self) -> None:
        if self._pixmap is None:
            return
        width = max(240, self.viewport().width() - 24)
        self.label.setPixmap(
            self._pixmap.scaledToWidth(width, Qt.SmoothTransformation)
        )

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit()


class MainWindow(QMainWindow):
    """The chat window. ``session_factory`` is injectable so tests need no index."""

    def __init__(
        self,
        *,
        session_factory: Callable[[], ChatSession] | None = None,
        documents: list[str] | None = None,
        initial_doc: str | None = None,
    ) -> None:
        super().__init__()
        self.setWindowTitle("Capstone RAG — ask your PDFs")
        self._session_factory = session_factory or (lambda: ChatSession())
        self._session: ChatSession | None = None
        self._thread: AskThread | None = None
        self._started = 0.0
        self._rows: dict[tuple[str, int], QListWidgetItem] = {}
        self._images: dict[tuple[str, int], str] = {}
        self._first_key: tuple[str, int] | None = None
        self._page_shown = False
        self._last_answer = None

        self._build(documents or [], initial_doc)
        self.resize(1180, 760)

    # -- construction ----------------------------------------------------

    def _build(self, documents: list[str], initial_doc: str | None) -> None:
        split = QSplitter(Qt.Horizontal)
        split.addWidget(self._build_chat())
        split.addWidget(self._build_page_pane())
        split.setSizes([730, 450])
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)

        self.setCentralWidget(split)
        self.setStyleSheet(
            """
            QMainWindow, QWidget { background: #f4f5f7; color: #1f2328; }
            QLabel { color: #1f2328; }
            QTextBrowser, QPlainTextEdit, QListWidget {
                border: 1px solid #d5d5d5; border-radius: 6px;
                background: #ffffff; color: #1f2328;
            }
            QPlainTextEdit { padding: 6px; }
            QComboBox {
                border: 1px solid #c8c8c8; border-radius: 6px;
                background: #ffffff; color: #1f2328; padding: 4px 8px;
            }
            QPushButton { padding: 6px 14px; border-radius: 6px; }
            QPushButton#ask { background: #1f5f9e; color: white; font-weight: 600; }
            QPushButton#ask:disabled { background: #9db4cb; }
            QStatusBar { color: #4a4a4a; }
            """
        )

        self._documents = documents
        self._scope.clear()
        self._scope.addItem("All documents", None)
        for doc_id in documents:
            self._scope.addItem(doc_id, doc_id)
        if initial_doc:
            index = self._scope.findData(initial_doc)
            if index >= 0:
                self._scope.setCurrentIndex(index)

        self.statusBar().showMessage("Ready. Type a question, then Ask.")
        self._shortcut = QShortcut(QKeySequence("Ctrl+Return"), self)
        self._shortcut.activated.connect(self._submit)

    def _build_chat(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)

        self._transcript = QTextBrowser()
        self._transcript.setOpenExternalLinks(True)
        self._transcript.setPlaceholderText(
            "Answers appear here, with the pages they used."
        )
        layout.addWidget(self._transcript, 5)

        layout.addWidget(QLabel("Sources"))
        self._sources = QListWidget()
        self._sources.setMaximumHeight(110)
        self._sources.itemClicked.connect(self._on_source_clicked)
        layout.addWidget(self._sources, 1)

        self._input = QPlainTextEdit()
        self._input.setPlaceholderText(
            "Ask about your PDFs…  (Ctrl+Enter to send)"
        )
        self._input.setMaximumHeight(88)
        layout.addWidget(self._input)

        row = QHBoxLayout()
        self._scope = QComboBox()
        self._scope.setMinimumWidth(200)
        self._scope.setToolTip("Limit the answer to one PDF")
        row.addWidget(self._scope)

        self._clear_button = QPushButton("Clear")
        self._clear_button.clicked.connect(self._clear)
        row.addWidget(self._clear_button)

        row.addStretch(1)
        self._ask = QPushButton("Ask")
        self._ask.setObjectName("ask")
        self._ask.setDefault(True)
        self._ask.clicked.connect(self._submit)
        row.addWidget(self._ask)
        layout.addLayout(row)
        return panel

    def _build_page_pane(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        header = QLabel("Cited page")
        header.setStyleSheet("font-weight:600; padding:2px 2px 6px;")
        layout.addWidget(header)
        self._page = PageView()
        layout.addWidget(self._page, 1)
        return panel

    # -- asking ----------------------------------------------------------

    def _selected_doc(self) -> str | None:
        data = self._scope.currentData()
        return str(data) if data else None

    def _append_html(self, fragment: str) -> None:
        """Insert one HTML paragraph at the end, never merged into the last one."""
        cursor = self._transcript.textCursor()
        cursor.movePosition(QTextCursor.End)
        if not self._transcript.document().isEmpty():
            cursor.insertBlock()
        cursor.insertHtml(fragment)
        self._transcript.setTextCursor(cursor)
        self._scroll_to_end()

    def _scroll_to_end(self) -> None:
        bar = self._transcript.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _begin_plain_block(self) -> None:
        """Start a block that is explicitly normal weight, not inherited bold."""
        cursor = self._transcript.textCursor()
        cursor.movePosition(QTextCursor.End)
        cursor.insertBlock()
        fmt = QTextCharFormat()
        fmt.setFontWeight(QFont.Normal)
        cursor.setCharFormat(fmt)
        self._transcript.setTextCursor(cursor)

    def _submit(self) -> None:
        if self._thread is not None and self._thread.isRunning():
            return
        question = self._input.toPlainText().strip()
        if not question:
            return

        if self._session is None:
            self._session = self._session_factory()
        self._session.doc_id = self._selected_doc()

        self._input.clear()
        self._ask.setEnabled(False)
        self._append_html(question_block(question))
        self._append_html(answer_header())
        self._begin_plain_block()
        self._rows.clear()
        self._images.clear()
        self._first_key = None
        self._page_shown = False
        self._sources.clear()
        self._page.set_message("Rendering the cited page…")

        self._started = time.monotonic()
        self.statusBar().showMessage("Searching…")

        thread = AskThread(self._session, question, self)
        thread.piece.connect(self._on_piece)
        thread.done.connect(self._on_done)
        thread.image.connect(self._on_image)
        thread.warning.connect(self._on_warning)
        thread.failed.connect(self._on_failed)
        thread.finished.connect(self._on_thread_finished)
        self._thread = thread
        thread.start()

    def _elapsed(self) -> float:
        return time.monotonic() - self._started

    def _on_piece(self, piece: str) -> None:
        if self.sender() is not self._thread:
            return
        self._transcript.moveCursor(QTextCursor.End)
        self._transcript.insertPlainText(piece)
        self._transcript.moveCursor(QTextCursor.End)
        self._scroll_to_end()
        self.statusBar().showMessage(f"Streaming…  {self._elapsed():.1f} s")

    def _on_done(self, answer) -> None:
        if self.sender() is not self._thread:
            return
        self._last_answer = answer
        self._append_html(sources_block(answer.sources))

        self._sources.clear()
        self._rows.clear()
        self._first_key = None
        self._page_shown = False
        for source in answer.sources:
            item = QListWidgetItem(
                f"[{source.marker}] {source.doc_id} p{source.page}"
            )
            key = (source.doc_id, source.page)
            self._rows[key] = item
            self._sources.addItem(item)
        if answer.sources:
            self._first_key = (answer.sources[0].doc_id, answer.sources[0].page)

        self._ask.setEnabled(True)
        self.statusBar().showMessage(
            f"{answer.model} · {self._elapsed():.1f} s · "
            f"{len(answer.sources)} source(s)"
        )
        if not answer.sources:
            self._page.set_message("No cited page: the documents did not answer this.")

    def _on_image(self, rendered) -> None:
        if self.sender() is not self._thread:
            return
        key = (rendered.doc_id, rendered.page)
        self._images[key] = str(rendered.path)
        item = self._rows.get(key)
        if item is None:
            item = QListWidgetItem(f"{rendered.doc_id} p{rendered.page}")
            self._rows[key] = item
            self._sources.addItem(item)
        item.setData(Qt.UserRole, str(rendered.path))

        # Show the page of source [1] when it is ready, not whichever render
        # happened to finish first.
        if key == self._first_key and not self._page_shown:
            self._page.set_image(rendered.path)
            self._sources.setCurrentItem(item)
            self._page_shown = True

    def _on_warning(self, message: str) -> None:
        if self.sender() is not self._thread:
            return
        self.statusBar().showMessage(f"Page image: {message}")

    def _on_failed(self, message: str) -> None:
        if self.sender() is not self._thread:
            return
        self._append_html(error_block(message))
        self._append_html(notice_block("Check that Ollama is running."))
        self._ask.setEnabled(True)
        self._page.set_message("No page image for a failed answer.")
        self.statusBar().showMessage("Failed. See the message in the chat.")

    def _on_thread_finished(self) -> None:
        thread = self.sender()
        if thread is self._thread:
            self._thread = None
        thread.deleteLater()

    # -- sources and clearing -------------------------------------------

    def _on_source_clicked(self, item: QListWidgetItem) -> None:
        path = item.data(Qt.UserRole)
        if path:
            self._page.set_image(path)
        else:
            self.statusBar().showMessage("That page image is still rendering…")

    def _clear(self) -> None:
        if self._thread is not None and self._thread.isRunning():
            return
        self._session = None
        self._last_answer = None
        self._rows.clear()
        self._images.clear()
        self._transcript.clear()
        self._sources.clear()
        self._input.clear()
        self._page.set_message("Cited page will appear here.")
        self.statusBar().showMessage("Cleared. Ready for a new conversation.")

    def closeEvent(self, event) -> None:
        if self._thread is not None and self._thread.isRunning():
            self._thread.requestInterruption()
            if not self._thread.wait(3000):
                event.ignore()
                self.statusBar().showMessage(
                    "Still answering. Close again when it finishes."
                )
                return
        event.accept()
