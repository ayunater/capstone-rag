"""Text helpers for the transcript.

HTML and plain text are mixed on purpose: a question, a label and the source
list are inserted as small HTML fragments, while the streamed answer is
inserted as plain text so a model reply containing ``<`` or ``&`` cannot break
the page. Each fragment is a single paragraph; the window inserts the block
break, which is what keeps the answer from inheriting the label's bold font.
"""

from __future__ import annotations

import html


def question_block(question: str) -> str:
    """The question as a single paragraph, escaped."""
    return f"<b>You</b><br>{html.escape(question)}"


def answer_header(model: str | None = None) -> str:
    label = "Assistant" if not model else f"Assistant · {html.escape(model)}"
    return f"<b>{label}</b>"


def sources_block(sources) -> str:
    """One line per cited page; used after the streamed answer."""
    if not sources:
        return '<span style="color:#8a5a00;">No sources cited.</span>'
    rows = "<br>".join(
        f'<span style="color:#4a4a4a;">[{source.marker}] '
        f"{html.escape(source.doc_id)} p{source.page}</span>"
        for source in sources
    )
    return f"<b>Sources</b><br>{rows}"


def error_block(message: str) -> str:
    return (
        '<span style="color:#a32020;">'
        f"<b>Error:</b> {html.escape(message)}</span>"
    )


def notice_block(message: str) -> str:
    return f'<span style="color:#6a6a6a;">{html.escape(message)}</span>'
