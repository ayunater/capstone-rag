"""One stylesheet for the window.

Qt widgets default to a dense desktop look; the reference is a quiet card on a
tinted page, so the colours, radii and type scale are set once here instead of
being repeated in every widget. No fonts or images are borrowed: the family is
whatever the system has, and the only accent is one blue.
"""

from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QPalette

ACCENT = "#2f6fb0"

QSS = """
QWidget#shell { background: #eef1f5; }
QWidget { color: #1f2937; }

QFrame#card {
    background: #ffffff;
    border: 1px solid #e3e7ec;
    border-radius: 14px;
}

QLabel#brand { font-size: 16px; font-weight: 600; color: #1f2937; }
QLabel#muted { color: #6b7280; }
QLabel#h1 { font-size: 26px; font-weight: 600; color: #1f2937; }
QLabel#sub { font-size: 17px; color: #6b7280; }
QLabel#section { font-weight: 600; color: #374151; }

QPushButton[nav="true"] {
    text-align: left;
    padding: 9px 12px;
    border: none;
    border-radius: 8px;
    color: #3b424b;
    background: transparent;
}
QPushButton[nav="true"]:hover { background: #e6ebf1; }
QPushButton[nav="true"]:checked {
    background: #e2e9f2;
    color: #1e3f5e;
    font-weight: 600;
}

QFrame#suggestion {
    background: #ffffff;
    border: 1px solid #e4e8ed;
    border-radius: 12px;
}
QFrame#suggestion:hover { border-color: #b7c7d8; background: #fbfdff; }
QLabel#tag { color: #8a94a3; font-size: 10px; font-weight: 600; letter-spacing: 1px; }
QLabel#suggestionText { font-size: 13px; font-weight: 600; color: #1f2937; }

QFrame#docsCard {
    background: #fbf6ea;
    border: 1px solid #efe6d2;
    border-radius: 12px;
}
QLabel#docRow { color: #5b6472; font-size: 11px; }

QFrame#sourceRow {
    background: #fbfcfd;
    border: 1px solid #e6eaef;
    border-radius: 10px;
}
QFrame#sourceRow:hover { border-color: #c3d0dd; }
QFrame#sourceRow[selected="true"] {
    border-color: #7aa6cc;
    background: #f3f8fd;
}
QLabel#marker { color: #2f6fb0; font-weight: 600; }
QLabel#pill {
    background: #eef2f6;
    border-radius: 8px;
    padding: 1px 8px;
    color: #3d4a5a;
    font-size: 10px;
}
QLabel#imagePill {
    background: #e8f5ec;
    border-radius: 8px;
    padding: 1px 8px;
    color: #2f6b3d;
    font-size: 10px;
}
QLabel#thumb { border: 1px solid #dfe4ea; border-radius: 4px; background: #ffffff; }

QTextBrowser#transcript { border: none; background: #ffffff; }

QFrame#composer {
    background: #ffffff;
    border: 1px solid #d8dee5;
    border-radius: 12px;
}
QPlainTextEdit#input { border: none; background: transparent; padding: 2px; }
QComboBox#scope {
    border: none;
    background: #f3f5f8;
    border-radius: 8px;
    padding: 5px 8px;
    color: #3b424b;
}
QPushButton#ask {
    background: #2f6fb0;
    color: white;
    font-weight: 600;
    border-radius: 15px;
    padding: 6px 18px;
}
QPushButton#ask:disabled { background: #a9bfd4; }
QPushButton#clear {
    border: none;
    background: transparent;
    color: #6b7280;
    padding: 4px 8px;
}
QPushButton#clear:hover { color: #1f2937; }

QScrollArea { border: none; background: #ffffff; }
QScrollArea > QWidget > QWidget { background: #ffffff; }
QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 0;
}
QScrollBar::handle:vertical {
    background: #c9d2dc;
    border-radius: 5px;
    min-height: 24px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QStatusBar { background: transparent; color: #6b7280; }
QStatusBar::item { border: none; }
"""


def apply(app) -> None:
    """Set the window font, a light palette and the stylesheet once, at startup."""
    app.setFont(QFont("Segoe UI", 10))

    # Fusion follows the system palette; on a dark Windows theme the scroll-area
    # viewports painted near-black even though the cards were white.
    palette = app.palette()
    palette.setColor(QPalette.Window, QColor("#ffffff"))
    palette.setColor(QPalette.Base, QColor("#ffffff"))
    palette.setColor(QPalette.Button, QColor("#ffffff"))
    palette.setColor(QPalette.WindowText, QColor("#1f2937"))
    palette.setColor(QPalette.Text, QColor("#1f2937"))
    palette.setColor(QPalette.ButtonText, QColor("#1f2937"))
    app.setPalette(palette)

    app.setStyleSheet(QSS)
