"""PySide6 desktop UI for the RAG assistant.

The UI is deliberately thin: it owns widgets and threads, not retrieval. Every
answer comes from ``src.chat.ChatSession`` and every page image from
``src.pageimage``, so the terminal and the window cannot drift apart.

    python -m src.ui
    python -m src.ui --doc ostep-cpu-intro
"""

__all__ = ["MainWindow"]

from src.ui.window import MainWindow
