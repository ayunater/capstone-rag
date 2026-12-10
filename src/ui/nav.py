"""The narrow left nav: Ask, Documents, History, Settings.

Only Ask is live in this pass; the other three open a short placeholder page so
a click is never dead. They are not disabled, because a grayed control that
still cannot be reached is the worse lie.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

PAGES = (
    ("ask", "Ask"),
    ("documents", "Documents"),
    ("history", "History"),
    ("settings", "Settings"),
)


class NavRail(QWidget):
    """Fixed-width navigation column."""

    page = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("nav")
        self.setFixedWidth(184)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 16, 6, 16)
        layout.setSpacing(3)

        brand = QLabel("capstone")
        brand.setObjectName("brand")
        layout.addWidget(brand)
        subtitle = QLabel("PDF assistant")
        subtitle.setObjectName("muted")
        layout.addWidget(subtitle)
        layout.addSpacing(18)

        self.buttons: dict[str, QPushButton] = {}
        for key, label in PAGES:
            button = QPushButton(label)
            button.setProperty("nav", True)
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(
                lambda _checked=False, name=key: self.select(name, emit=True)
            )
            layout.addWidget(button)
            self.buttons[key] = button

        layout.addStretch(1)
        footer = QLabel("on-device · Ollama")
        footer.setObjectName("muted")
        layout.addWidget(footer)

        self.buttons["ask"].setChecked(True)

    def select(self, key: str, *, emit: bool = False) -> None:
        for name, button in self.buttons.items():
            button.setChecked(name == key)
        if emit:
            self.page.emit(key)
