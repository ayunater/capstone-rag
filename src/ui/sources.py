"""The cited-page rows.

Each row is the reference's "row with pills": marker, document, a page pill and,
once the render lands, a small thumbnail and an image pill. The row is clickable
and asks the window to show that page; it never renders anything itself.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)


class SourceRow(QFrame):
    """One cited page. Clicking it asks for that page image."""

    clicked = Signal(str, int)

    def __init__(self, source, parent=None) -> None:
        super().__init__(parent)
        self.doc_id = str(source.doc_id)
        self.page = int(source.page)
        self._image_path: str | None = None

        self.setObjectName("sourceRow")
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(46)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 5, 10, 5)
        layout.setSpacing(9)

        self._thumb = QLabel()
        self._thumb.setObjectName("thumb")
        self._thumb.setFixedSize(34, 44)
        self._thumb.hide()
        layout.addWidget(self._thumb)

        marker = QLabel(f"[{source.marker}]")
        marker.setObjectName("marker")
        layout.addWidget(marker)

        document = QLabel(self.doc_id)
        layout.addWidget(document, 1)

        self._image_pill = QLabel("image")
        self._image_pill.setObjectName("imagePill")
        self._image_pill.hide()
        layout.addWidget(self._image_pill)

        page = QLabel(f"p{self.page}")
        page.setObjectName("pill")
        layout.addWidget(page)

    @property
    def image_path(self) -> str | None:
        return self._image_path

    def set_image(self, path) -> bool:
        pixmap = QPixmap(str(path))
        if pixmap.isNull():
            return False
        self._thumb.setPixmap(
            pixmap.scaled(
                34,
                44,
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation,
            )
        )
        self._thumb.show()
        self._image_pill.show()
        self._image_path = str(path)
        return True

    def set_selected(self, selected: bool) -> None:
        self.setProperty("selected", "true" if selected else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self.doc_id, self.page)
        super().mouseReleaseEvent(event)


class SourcePanel(QScrollArea):
    """A short scrollable stack of ``SourceRow`` widgets."""

    page_selected = Signal(str, int)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setMaximumHeight(152)

        self._container = QWidget()
        self._layout = QVBoxLayout(self._container)
        self._layout.setContentsMargins(0, 0, 4, 0)
        self._layout.setSpacing(5)
        self._layout.addStretch(1)
        self.setWidget(self._container)

        self._rows: dict[tuple[str, int], SourceRow] = {}
        self._selected: SourceRow | None = None

    @property
    def count(self) -> int:
        return len(self._rows)

    def row(self, doc_id: str, page: int) -> SourceRow | None:
        return self._rows.get((doc_id, int(page)))

    def add(self, source) -> SourceRow:
        row = SourceRow(source)
        row.clicked.connect(self.page_selected)
        self._rows[(row.doc_id, row.page)] = row
        self._layout.insertWidget(self._layout.count() - 1, row)
        return row

    def set_image(self, doc_id: str, page: int, path) -> bool:
        row = self.row(doc_id, page)
        return row.set_image(path) if row is not None else False

    def select(self, row: SourceRow | None) -> None:
        if self._selected is not None:
            self._selected.set_selected(False)
        self._selected = row
        if row is not None:
            row.set_selected(True)

    def clear(self) -> None:
        for row in self._rows.values():
            row.setParent(None)
            row.deleteLater()
        self._rows.clear()
        self._selected = None
