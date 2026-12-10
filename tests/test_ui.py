"""The window builds, routes screens, and never blocks on a thread."""

from __future__ import annotations

import os
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
except ImportError:  # pragma: no cover - the dependency is pinned
    QApplication = None

from src.answer import Answer, Source
from src.ui.text import (
    answer_header,
    error_block,
    question_block,
    sources_block,
)
from src.ui.window import MainWindow
from src.ui.worker import AskThread
from tests.helpers import make_pdf


class FakeSession:
    def __init__(self) -> None:
        self.doc_id = None
        self.calls: list[tuple[str, str | None]] = []

    def ask(self, question: str, *, on_text=None) -> Answer:
        self.calls.append((question, self.doc_id))
        if on_text is not None:
            on_text("Half ")
            on_text("an answer.")
        return Answer(
            question=question,
            text="Half an answer.",
            sources=[
                Source(
                    marker=1,
                    chunk_id="c1",
                    doc_id="no-such-doc",
                    page=3,
                    score=0.5,
                )
            ],
            model="fake-model",
        )


def make_answer() -> Answer:
    return Answer(
        question="q",
        text="answer",
        sources=[
            Source(marker=1, chunk_id="c1", doc_id="doc-a", page=3, score=0.7),
            Source(marker=2, chunk_id="c2", doc_id="doc-a", page=5, score=0.6),
        ],
        model="fake-model",
    )


def make_suggestion():
    return SimpleNamespace(
        tag="figure",
        question="What transitions are possible between process states?",
        doc_id="doc-a",
    )


@unittest.skipIf(QApplication is None, "PySide6 is not installed")
class UiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.created: list[FakeSession] = []

        def factory() -> FakeSession:
            session = FakeSession()
            self.created.append(session)
            return session

        self.window = MainWindow(
            session_factory=factory,
            documents=["doc-a", "doc-b"],
            initial_doc=None,
            document_pages={"doc-a": 12, "doc-b": 7},
            suggestions=[make_suggestion()],
        )
        self.addCleanup(self.window.deleteLater)

    # -- construction ----------------------------------------------------

    def test_window_has_the_expected_controls(self) -> None:
        self.assertIsNotNone(self.window._input)
        self.assertIsNotNone(self.window._ask)
        self.assertEqual(self.window._scope.count(), 3)  # All + 2 docs
        self.assertEqual(self.window._scope.itemText(0), "All documents")

    def test_scope_is_read_at_ask_time(self) -> None:
        self.assertIsNone(self.window._selected_doc())
        self.window._scope.setCurrentIndex(1)
        self.assertEqual(self.window._selected_doc(), "doc-a")

    def test_initial_document_selects_its_row(self) -> None:
        window = MainWindow(
            session_factory=FakeSession, documents=["a", "b"], initial_doc="b"
        )
        self.addCleanup(window.deleteLater)
        self.assertEqual(window._selected_doc(), "b")

    def test_first_screen_is_the_empty_state(self) -> None:
        self.assertIs(self.window._stack.currentWidget(), self.window._empty)

    # -- navigation ------------------------------------------------------

    def test_documents_opens_a_placeholder_and_ask_returns(self) -> None:
        self.window._nav.buttons["documents"].click()
        self.assertIs(
            self.window._stack.currentWidget(),
            self.window._placeholders["documents"],
        )
        self.window._nav.buttons["ask"].click()
        self.assertIs(self.window._stack.currentWidget(), self.window._empty)

    def test_suggestion_sets_scope_and_fills_the_input(self) -> None:
        self.window._use_suggestion(make_suggestion())
        self.assertEqual(self.window._selected_doc(), "doc-a")
        self.assertIn("process states", self.window._input.toPlainText())
        self.assertTrue(self.window._nav.buttons["ask"].isChecked())

    def test_clear_returns_to_the_empty_state(self) -> None:
        self.window._conversation = True
        self.window._show_conversation_page()
        self.assertIs(self.window._stack.currentWidget(), self.window._chat_page)
        self.window._clear()
        self.assertIs(self.window._stack.currentWidget(), self.window._empty)

    # -- transcript ------------------------------------------------------

    def test_blocks_do_not_merge_into_the_bold_label(self) -> None:
        self.window._append_html(question_block("What is a process?"))
        self.window._append_html(answer_header("fake-model"))
        text = self.window._transcript.toPlainText()
        self.assertIn("You", text)
        self.assertIn("Assistant", text)
        self.assertNotIn("What is a process?Assistant", text)
        self.assertGreaterEqual(self.window._transcript.document().blockCount(), 2)

    def test_answer_text_is_normal_weight_after_the_bold_label(self) -> None:
        self.window._append_html(question_block("What is a process?"))
        self.window._append_html(answer_header("fake-model"))
        self.window._begin_plain_block()
        self.window._transcript.insertPlainText("An answer in normal weight.")

        block = self.window._transcript.document().lastBlock()
        weights = set()
        iterator = block.begin()
        while not iterator.atEnd():
            fragment = iterator.fragment()
            if fragment.isValid() and fragment.text().strip():
                weights.add(fragment.charFormat().fontWeight())
            iterator += 1
        self.assertEqual(weights, {400})  # QFont.Normal, not the label's 700

    def test_streamed_pieces_stay_normal_weight(self) -> None:
        self.window._thread = None
        self.window._started = time.monotonic()
        self.window._append_html(question_block("What is a process?"))
        self.window._append_html(answer_header("fake-model"))
        self.window._begin_plain_block()
        self.window._on_piece("Half ")
        self.window._on_piece("an answer.")

        block = self.window._transcript.document().lastBlock()
        weights = set()
        iterator = block.begin()
        while not iterator.atEnd():
            fragment = iterator.fragment()
            if fragment.isValid() and fragment.text().strip():
                weights.add(fragment.charFormat().fontWeight())
            iterator += 1
        self.assertEqual(weights, {400})

    def test_question_html_is_escaped(self) -> None:
        fragment = question_block("<b>not markup</b>")
        self.assertIn("&lt;b&gt;", fragment)
        self.assertNotIn("<b>not markup</b>", fragment)

    def test_sources_block_lists_each_page(self) -> None:
        block = sources_block(make_answer().sources)
        self.assertIn("[1] doc-a p3", block)
        self.assertIn("[2] doc-a p5", block)

    def test_no_sources_says_so(self) -> None:
        self.assertIn("No sources cited", sources_block([]))

    def test_error_block_escapes_the_message(self) -> None:
        self.assertIn("&lt;", error_block("bad <thing>"))

    # -- answer handling -------------------------------------------------

    def test_done_fills_the_source_panel(self) -> None:
        self.window._thread = None  # direct call, as a queued signal would arrive
        self.window._on_done(make_answer())
        self.assertEqual(self.window._sources.count, 2)
        self.assertIsNotNone(self.window._sources.row("doc-a", 3))
        self.assertIn("fake-model", self.window.statusBar().currentMessage())

    def test_refusal_leaves_no_sources(self) -> None:
        self.window._thread = None
        self.window._on_done(
            Answer(question="q", text="Not in the documents.", sources=[], model="m")
        )
        self.assertEqual(self.window._sources.count, 0)
        self.assertIn("did not answer", self.window._page.label.text())

    def test_image_is_shown_and_attached_to_its_row(self) -> None:
        from src.pageimage import render_page

        pdf = make_pdf(self.tmp / "notes.pdf", ["one", "two", "three"])
        rendered = render_page(pdf, 3, cache_dir=self.tmp / "pages", doc_id="doc-a")

        self.window._thread = None
        self.window._on_done(make_answer())
        self.window._on_image(rendered)

        self.assertIsNotNone(self.window._page._pixmap)
        row = self.window._sources.row("doc-a", 3)
        self.assertIsNotNone(row)
        self.assertEqual(row.image_path, str(rendered.path))
        self.assertFalse(row._image_pill.isHidden())
        self.assertIn("p3", self.window._page_caption.text())

    def test_failure_is_shown_and_asks_are_reenabled(self) -> None:
        self.window._thread = None
        self.window._on_failed("boom")
        text = self.window._transcript.toPlainText()
        self.assertIn("Error: boom", text)
        self.assertIn("Ollama", text)
        self.assertTrue(self.window._ask.isEnabled())

    # -- worker ----------------------------------------------------------

    def test_worker_emits_answer_then_a_warning_for_a_missing_pdf(self) -> None:
        thread = AskThread(FakeSession(), "q")
        events: list[object] = []
        thread.piece.connect(events.append)
        thread.done.connect(events.append)
        thread.warning.connect(events.append)
        thread.failed.connect(events.append)

        thread.run()  # synchronously, no event loop needed

        answers = [event for event in events if isinstance(event, Answer)]
        self.assertEqual(len(answers), 1)
        self.assertEqual(answers[0].text, "Half an answer.")
        self.assertTrue(
            any(isinstance(event, str) and "no PDF on disk" in event for event in events)
        )


if __name__ == "__main__":
    unittest.main()
