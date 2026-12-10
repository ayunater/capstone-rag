"""The desktop window: nav, chat column and cited-page column.

The window is a view over ``ChatSession``. It never calls the model directly;
``AskThread`` does that and reports back by signal. Page images arrive after the
answer, because a render is a separate, slower step.

This is the first visual pass: the left nav, the greeting with real questions
from the tagged sheet, and source rows with a page pill and thumbnail. The
Documents, History and Settings destinations are placeholders until their weeks.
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
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from src.chat import ChatSession
from src.ui.empty import EmptyState
from src.ui.nav import NavRail
from src.ui.sources import SourcePanel
from src.ui.text import (
    answer_header,
    error_block,
    notice_block,
    question_block,
    sources_block,
)
from src.ui.worker import AskThread

PLACEHOLDERS = {
    "documents": (
        "Documents",
        "The in-app document list, add and remove arrive in the week-4 pass. "
        "For now the registry is on the command line:\n\n"
        "python -m src.library list",
    ),
    "history": (
        "History",
        "Conversations are not saved yet; history arrives in the week-4 pass. "
        "Clear starts a new conversation.",
    ),
    "settings": (
        "Settings",
        "The settings page and its Test button arrive in the week-4 pass. "
        "The settings file exists and the command line already reads it.",
    ),
}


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
        document_pages: dict[str, int] | None = None,
        suggestions: list | None = None,
    ) -> None:
        super().__init__()
        self.setWindowTitle("Capstone RAG — ask your PDFs")
        self._session_factory = session_factory or (lambda: ChatSession())
        self._session: ChatSession | None = None
        self._thread: AskThread | None = None
        self._started = 0.0
        self._documents = list(documents or [])
        self._document_pages = dict(document_pages or {})
        self._suggestions = list(suggestions or [])
        self._rows: dict[tuple[str, int], object] = {}
        self._images: dict[tuple[str, int], str] = {}
        self._first_key: tuple[str, int] | None = None
        self._page_shown = False
        self._last_answer = None
        self._conversation = False
        self._plain_format = QTextCharFormat()
        self._plain_format.setFontWeight(QFont.Normal)

        self._build()
        self._fill_scope(initial_doc)
        self.resize(1260, 820)
        self.setMinimumSize(1000, 640)

    # -- construction ----------------------------------------------------

    def _build(self) -> None:
        shell = QWidget()
        shell.setObjectName("shell")
        row = QHBoxLayout(shell)
        row.setContentsMargins(16, 16, 16, 10)
        row.setSpacing(14)

        self._nav = NavRail()
        self._nav.page.connect(self._on_nav)
        row.addWidget(self._nav)
        row.addWidget(self._build_chat_card(), 5)
        row.addWidget(self._build_page_card(), 3)

        self.setCentralWidget(shell)
        self.statusBar().showMessage("Ready. Type a question, then Ask.")
        self._shortcut = QShortcut(QKeySequence("Ctrl+Return"), self)
        self._shortcut.activated.connect(self._submit)

    def _build_chat_card(self) -> QWidget:
        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 16, 20, 14)
        layout.setSpacing(10)

        self._stack = QStackedWidget()

        self._empty = EmptyState(
            self._documents, self._document_pages, self._suggestions
        )
        self._empty.suggested.connect(self._use_suggestion)
        self._stack.addWidget(self._empty)

        chat_page = QWidget()
        chat_layout = QVBoxLayout(chat_page)
        chat_layout.setContentsMargins(0, 0, 0, 0)
        chat_layout.setSpacing(8)
        self._transcript = QTextBrowser()
        self._transcript.setObjectName("transcript")
        self._transcript.setOpenExternalLinks(True)
        chat_layout.addWidget(self._transcript, 1)
        self._sources_heading = QLabel("Sources")
        self._sources_heading.setObjectName("section")
        self._sources_heading.hide()
        chat_layout.addWidget(self._sources_heading)
        self._sources = SourcePanel()
        self._sources.page_selected.connect(self._on_source_clicked)
        self._sources.hide()
        chat_layout.addWidget(self._sources)
        self._chat_page = chat_page
        self._stack.addWidget(chat_page)

        self._placeholders: dict[str, QWidget] = {}
        for key, (title, body) in PLACEHOLDERS.items():
            page = self._placeholder(title, body)
            self._placeholders[key] = page
            self._stack.addWidget(page)

        layout.addWidget(self._stack, 1)
        layout.addWidget(self._build_composer())
        return card

    def _build_composer(self) -> QWidget:
        composer = QFrame()
        composer.setObjectName("composer")
        layout = QVBoxLayout(composer)
        layout.setContentsMargins(10, 7, 10, 6)
        layout.setSpacing(2)

        row = QHBoxLayout()
        row.setSpacing(8)

        self._scope = QComboBox()
        self._scope.setObjectName("scope")
        self._scope.setMinimumWidth(170)
        self._scope.setToolTip("Limit the answer to one PDF")
        row.addWidget(self._scope)

        self._input = QPlainTextEdit()
        self._input.setObjectName("input")
        self._input.setPlaceholderText("Ask your PDFs…  (Ctrl+Enter to send)")
        self._input.setMaximumHeight(62)
        row.addWidget(self._input, 1)

        self._clear_button = QPushButton("Clear")
        self._clear_button.setObjectName("clear")
        self._clear_button.setCursor(Qt.PointingHandCursor)
        self._clear_button.clicked.connect(self._clear)
        row.addWidget(self._clear_button)

        self._ask = QPushButton("Ask")
        self._ask.setObjectName("ask")
        self._ask.setCursor(Qt.PointingHandCursor)
        self._ask.setFixedHeight(32)
        self._ask.setDefault(True)
        self._ask.clicked.connect(self._submit)
        row.addWidget(self._ask)

        layout.addLayout(row)
        return composer

    def _build_page_card(self) -> QWidget:
        card = QFrame()
        card.setObjectName("card")
        card.setMinimumWidth(380)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(6)

        head = QHBoxLayout()
        title = QLabel("Cited page")
        title.setObjectName("section")
        head.addWidget(title)
        head.addStretch(1)
        self._page_caption = QLabel("No page selected")
        self._page_caption.setObjectName("muted")
        head.addWidget(self._page_caption)
        layout.addLayout(head)

        self._page = PageView()
        layout.addWidget(self._page, 1)
        return card

    @staticmethod
    def _placeholder(title: str, body: str) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 28, 8, 8)
        heading = QLabel(title)
        heading.setObjectName("h1")
        layout.addWidget(heading)
        text = QLabel(body)
        text.setObjectName("muted")
        text.setWordWrap(True)
        layout.addWidget(text)
        layout.addStretch(1)
        return page

    def _fill_scope(self, initial_doc: str | None) -> None:
        self._scope.clear()
        self._scope.addItem("All documents", None)
        for doc_id in self._documents:
            self._scope.addItem(doc_id, doc_id)
        if initial_doc:
            index = self._scope.findData(initial_doc)
            if index >= 0:
                self._scope.setCurrentIndex(index)

    # -- navigation ------------------------------------------------------

    def _on_nav(self, key: str) -> None:
        if key == "ask":
            self._show_conversation_page()
            return
        self._stack.setCurrentWidget(self._placeholders[key])

    def _show_conversation_page(self) -> None:
        self._stack.setCurrentWidget(
            self._chat_page if self._conversation else self._empty
        )

    def _use_suggestion(self, suggestion) -> None:
        index = self._scope.findData(suggestion.doc_id)
        if index >= 0:
            self._scope.setCurrentIndex(index)
        self._input.setPlainText(suggestion.question)
        self._input.setFocus()
        self._nav.select("ask")
        self.statusBar().showMessage(
            f"{suggestion.doc_id} · press Ask to send the sample question"
        )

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
        cursor.setCharFormat(self._plain_format)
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

        self._conversation = True
        self._nav.select("ask")
        self._show_conversation_page()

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
        self._sources.hide()
        self._sources_heading.hide()
        self._page_caption.setText("Rendering…")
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
        cursor = self._transcript.textCursor()
        cursor.movePosition(QTextCursor.End)
        # End inherits the previous block's format, so set the weight every time.
        cursor.setCharFormat(self._plain_format)
        cursor.insertText(piece)
        self._transcript.setTextCursor(cursor)
        self._scroll_to_end()
        self.statusBar().showMessage(f"Streaming…  {self._elapsed():.1f} s")

    def _on_done(self, answer) -> None:
        if self.sender() is not self._thread:
            return
        self._last_answer = answer

        self._sources.clear()
        self._rows.clear()
        self._first_key = None
        self._page_shown = False
        for source in answer.sources:
            row = self._sources.add(source)
            self._rows[(source.doc_id, int(source.page))] = row
        if answer.sources:
            self._first_key = (answer.sources[0].doc_id, int(answer.sources[0].page))
            self._sources_heading.setText(f"Sources · {len(answer.sources)}")
            self._sources_heading.show()
            self._sources.show()
        else:
            self._sources_heading.hide()
            self._sources.hide()
            self._append_html(sources_block([]))
            self._page_caption.setText("No sources")
            self._page.set_message(
                "No cited page: the documents did not answer this."
            )

        self._ask.setEnabled(True)
        self.statusBar().showMessage(
            f"{answer.model} · {self._elapsed():.1f} s · "
            f"{len(answer.sources)} source(s)"
        )

    def _on_image(self, rendered) -> None:
        if self.sender() is not self._thread:
            return
        key = (rendered.doc_id, int(rendered.page))
        self._images[key] = str(rendered.path)
        row = self._rows.get(key)
        if row is None:
            return
        row.set_image(rendered.path)

        # Show the page of source [1] when it is ready, not whichever render
        # happened to finish first.
        if key == self._first_key and not self._page_shown:
            self._show_page(rendered.doc_id, int(rendered.page), rendered.path)
            self._page_shown = True

    def _show_page(self, doc_id: str, page: int, path) -> None:
        self._page.set_image(path)
        self._page_caption.setText(f"{doc_id} · p{page}")
        self._sources.select(self._rows.get((doc_id, int(page))))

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
        self._page_caption.setText("No page")
        self._page.set_message("No page image for a failed answer.")
        self.statusBar().showMessage("Failed. See the message in the chat.")

    def _on_thread_finished(self) -> None:
        thread = self.sender()
        if thread is self._thread:
            self._thread = None
        thread.deleteLater()

    # -- sources and clearing -------------------------------------------

    def _on_source_clicked(self, doc_id: str, page: int) -> None:
        path = self._images.get((doc_id, int(page)))
        if path:
            self._show_page(doc_id, int(page), path)
        else:
            self.statusBar().showMessage("That page image is still rendering…")

    def _clear(self) -> None:
        if self._thread is not None and self._thread.isRunning():
            return
        self._session = None
        self._last_answer = None
        self._conversation = False
        self._rows.clear()
        self._images.clear()
        self._first_key = None
        self._page_shown = False
        self._transcript.clear()
        self._sources.clear()
        self._sources.hide()
        self._sources_heading.hide()
        self._input.clear()
        self._page_caption.setText("No page selected")
        self._page.set_message("Cited page will appear here.")
        self._nav.select("ask")
        self._show_conversation_page()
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
