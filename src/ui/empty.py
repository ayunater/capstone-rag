"""The empty state: greeting, indexed documents and three sample questions.

The reference fills the first screen with material instead of whitespace. The
document card is the "previously viewed files" idea, and each suggestion card
carries its tag and the PDF it comes from, so clicking one also sets the scope.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QGridLayout, QLabel, QVBoxLayout, QWidget


class SuggestionCard(QFrame):
    """One real question, with its tag and source document."""

    chosen = Signal(object)

    def __init__(self, suggestion, parent=None) -> None:
        super().__init__(parent)
        self.suggestion = suggestion
        self.setObjectName("suggestion")
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)
        self.setMinimumHeight(88)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 11, 14, 11)
        layout.setSpacing(3)

        tag = QLabel(suggestion.tag.upper())
        tag.setObjectName("tag")
        layout.addWidget(tag)

        question = QLabel(suggestion.question)
        question.setObjectName("suggestionText")
        question.setWordWrap(True)
        layout.addWidget(question, 1)

        document = QLabel(suggestion.doc_id)
        document.setObjectName("muted")
        layout.addWidget(document)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self.chosen.emit(self.suggestion)
        super().mouseReleaseEvent(event)


class DocumentsCard(QFrame):
    """How many PDFs are indexed, and the first few ids with their page counts."""

    def __init__(self, documents: list[str], pages: dict[str, int], parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("docsCard")
        self.setMinimumHeight(118)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(3)

        title = QLabel("Indexed documents")
        title.setObjectName("section")
        layout.addWidget(title)

        if not documents:
            empty = QLabel("No index yet. Build it before asking.")
            empty.setObjectName("muted")
            empty.setWordWrap(True)
            layout.addWidget(empty, 1)
            return

        count = QLabel(f"{len(documents)} documents")
        count.setObjectName("muted")
        layout.addWidget(count)
        layout.addSpacing(2)

        for doc_id in documents[:3]:
            row = QLabel(f"{doc_id} · {pages.get(doc_id, 0)} pp")
            row.setObjectName("docRow")
            layout.addWidget(row)
        if len(documents) > 3:
            more = QLabel(f"+{len(documents) - 3} more")
            more.setObjectName("docRow")
            layout.addWidget(more)
        layout.addStretch(1)


class EmptyState(QWidget):
    """First screen: greeting, document card and suggestion cards."""

    suggested = Signal(object)

    def __init__(
        self,
        documents: list[str],
        pages: dict[str, int],
        suggestions: list,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("empty")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 26, 8, 8)
        layout.setSpacing(4)

        heading = QLabel("Ask your PDFs")
        heading.setObjectName("h1")
        layout.addWidget(heading)

        sub = QLabel("What do you want to find?")
        sub.setObjectName("sub")
        layout.addWidget(sub)
        layout.addSpacing(20)

        grid = QGridLayout()
        grid.setSpacing(12)

        documents_card = DocumentsCard(documents, pages)
        if suggestions:
            grid.addWidget(documents_card, 0, 0)
        else:
            grid.addWidget(documents_card, 0, 0, 1, 2)

        for position, suggestion in enumerate(suggestions[:3]):
            card = SuggestionCard(suggestion)
            card.chosen.connect(self.suggested)
            grid.addWidget(card, (position + 1) // 2, (position + 1) % 2)

        layout.addLayout(grid)
        layout.addStretch(1)
