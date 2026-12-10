"""Suggestion questions drawn from the tagged sheet.

The cards are not invented copy: each one is a real question from
``data/questions.jsonl``, one per tag, with the document the sheet expects. When
the sheet is missing (a fresh checkout without the corpus), the app still opens
with the greeting and the document card, just no suggestions.
"""

from __future__ import annotations

from dataclasses import dataclass

PICKS = ("definition", "figure", "table")


@dataclass(frozen=True)
class Suggestion:
    tag: str
    question: str
    doc_id: str


def sample_questions() -> list[Suggestion]:
    """One question per tag, in PICKS order; empty if the sheet cannot be read."""
    try:
        from src.evaluate import EvalError, load_questions

        questions = load_questions()
    except (EvalError, OSError, ValueError):
        return []

    picks: list[Suggestion] = []
    for tag in PICKS:
        for question in questions:
            if question.tag == tag and question.expect:
                picks.append(
                    Suggestion(
                        tag=tag,
                        question=question.question,
                        doc_id=question.expect[0][0],
                    )
                )
                break
    return picks
