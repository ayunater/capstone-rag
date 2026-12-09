"""Score the text pipeline against the tagged question sheet.

Phase 1 is text-only. This measures three things, each separately:

- retrieval: was an expected page inside the top k, and at what rank;
- citations: when answers are generated, did the model cite an expected page;
- refusal: for questions whose answer is not in the corpus, did it refuse.

It does not judge prose quality. That column stays hand-scored, which is why the
question sheet carries a note for every expected page: the note is the evidence
that the page really answers the question, written before the score was seen.

The sheet is JSON Lines so a question and its evidence are one line in a diff.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from src import paths
from src.answer import Answer, ask
from src.ollama import OllamaError
from src.search import SearchError, SearchIndex, load_index, search_pages

QUESTIONS = paths.project_root() / "data" / "questions.jsonl"

TAGS = (
    "definition",
    "procedure",
    "mechanism",
    "table",
    "figure",
    "compare",
    "refusal",
)

_CITATION = re.compile(r"\[(\d+)\]")


class EvalError(Exception):
    """The question sheet is malformed; the score would be meaningless."""


@dataclass(frozen=True)
class Question:
    id: str
    question: str
    tag: str
    expect: tuple[tuple[str, int], ...]
    note: str = ""

    @property
    def refusal(self) -> bool:
        return self.tag == "refusal"


def load_questions(path: str | Path | None = None) -> list[Question]:
    sheet = Path(path) if path is not None else QUESTIONS
    if not sheet.exists():
        raise EvalError(f"no question sheet at {sheet}")

    questions: list[Question] = []
    seen: set[str] = set()
    for number, line in enumerate(sheet.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            data = json.loads(line)
        except json.JSONDecodeError as exc:
            raise EvalError(f"{sheet}:{number}: invalid JSON: {exc.msg}") from exc

        for key in ("id", "question", "tag", "expect"):
            if key not in data:
                raise EvalError(f"{sheet}:{number}: missing {key!r}")

        identifier = str(data["id"])
        if identifier in seen:
            raise EvalError(f"{sheet}:{number}: duplicate id {identifier!r}")
        seen.add(identifier)

        tag = str(data["tag"])
        if tag not in TAGS:
            raise EvalError(f"{sheet}:{number}: unknown tag {tag!r}")

        try:
            expect = tuple(
                (str(doc_id), int(page)) for doc_id, page in data["expect"]
            )
        except (TypeError, ValueError) as exc:
            raise EvalError(
                f"{sheet}:{number}: expect must be a list of [doc_id, page]"
            ) from exc

        if tag == "refusal" and expect:
            raise EvalError(f"{sheet}:{number}: a refusal question cannot expect a page")
        if tag != "refusal" and not expect:
            raise EvalError(f"{sheet}:{number}: an answerable question needs a page")

        questions.append(
            Question(
                id=identifier,
                question=str(data["question"]).strip(),
                tag=tag,
                expect=expect,
                note=str(data.get("note", "")).strip(),
            )
        )

    if not questions:
        raise EvalError(f"{sheet}: no questions")
    return questions


@dataclass
class Result:
    question: Question
    ranked: list[tuple[str, int]]
    latency_ms: float
    answer: Answer | None = None

    @property
    def rank(self) -> int | None:
        """Rank of the first expected page, or None when none was retrieved."""
        for position, page in enumerate(self.ranked, 1):
            if page in self.question.expect:
                return position
        return None

    def hit_at(self, k: int) -> bool:
        rank = self.rank
        return rank is not None and rank <= k

    @property
    def reciprocal_rank(self) -> float:
        rank = self.rank
        return 1.0 / rank if rank is not None else 0.0

    @property
    def cited(self) -> list[tuple[str, int]]:
        """Pages the model actually used, by marker, not every retrieved page."""
        if self.answer is None:
            return []
        markers = {int(marker) for marker in _CITATION.findall(self.answer.text)}
        return [
            (source.doc_id, source.page)
            for source in self.answer.sources
            if source.marker in markers
        ]

    @property
    def citation_hit(self) -> bool:
        return any(page in self.question.expect for page in self.cited)

    @property
    def refused(self) -> bool:
        return self.answer is not None and self.answer.refused


def evaluate(
    questions: list[Question],
    *,
    index: SearchIndex,
    k: int = 5,
    hybrid: bool | None = None,
    answers: bool = False,
    progress=None,
) -> list[Result]:
    """Run every question, optionally through the answer model as well."""
    if hybrid is None:
        from src import settings

        hybrid = bool(settings.get("hybrid", True))
    # Build the tokenised index once, before timing, so the first question is
    # not charged 0.3 s that belongs to process startup.
    if hybrid:
        index.lexical_index()

    results: list[Result] = []
    for position, question in enumerate(questions, 1):
        if progress is not None:
            progress(position, len(questions), question)
        started = time.perf_counter()
        if answers:
            reply = ask(question.question, k=k, index=index, hybrid=hybrid)
            ranked = [(source.doc_id, source.page) for source in reply.sources]
            result = Result(
                question=question,
                ranked=ranked,
                latency_ms=(time.perf_counter() - started) * 1000,
                answer=reply,
            )
        else:
            pages = search_pages(
                question.question, k=k, index=index, hybrid=hybrid
            )
            result = Result(
                question=question,
                ranked=[(page.doc_id, page.page) for page in pages],
                latency_ms=(time.perf_counter() - started) * 1000,
            )
        results.append(result)
    return results


@dataclass(frozen=True)
class TagScore:
    tag: str
    answerable: int
    refusals: int
    hit1: int
    hitk: int
    mrr: float
    cited: int
    abstained: int
    mean_ms: float


def _percent(part: int, whole: int) -> str:
    return f"{part}/{whole} ({round(100 * part / whole)}%)" if whole else "—"


def summarize(results: list[Result], k: int = 5) -> list[TagScore]:
    rows: list[TagScore] = []
    for tag in sorted({result.question.tag for result in results}):
        group = [result for result in results if result.question.tag == tag]
        answerable = [result for result in group if not result.question.refusal]
        refusals = [result for result in group if result.question.refusal]
        count = len(answerable)
        rows.append(
            TagScore(
                tag=tag,
                answerable=count,
                refusals=len(refusals),
                hit1=sum(1 for result in answerable if result.rank == 1),
                hitk=sum(1 for result in answerable if result.hit_at(k)),
                mrr=(
                    sum(result.reciprocal_rank for result in answerable) / count
                    if count
                    else 0.0
                ),
                cited=sum(1 for result in answerable if result.citation_hit),
                abstained=sum(1 for result in refusals if result.refused),
                mean_ms=sum(result.latency_ms for result in group) / len(group),
            )
        )
    return rows


def markdown(results: list[Result], *, k: int = 5, hybrid: bool = True) -> str:
    rows = summarize(results, k=k)
    answerable = sum(row.answerable for row in rows)
    refusals = sum(row.refusals for row in rows)
    answered = any(result.answer is not None for result in results)
    lines = [
        "# Phase 1 scores: text pipeline",
        "",
        f"Retrieval: top {k} pages, {'hybrid (BM25 + cosine)' if hybrid else 'cosine only'}. "
        f"{len(results)} questions: {answerable} answerable, {refusals} refusal.",
        "",
        "| Tag | Answerable | Hit@1 | Hit@%d | MRR | Cited page | Refused | Mean ms |"
        % k,
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in rows:
        cited = _percent(row.cited, row.answerable) if answered else "—"
        refused = (
            _percent(row.abstained, row.refusals) if row.refusals and answered else "—"
        )
        lines.append(
            f"| {row.tag} | {row.answerable} | "
            f"{_percent(row.hit1, row.answerable)} | "
            f"{_percent(row.hitk, row.answerable)} | "
            f"{row.mrr:.2f} | {cited} | {refused} | {row.mean_ms:.0f} |"
        )

    lines += [
        "",
        "| Question | Tag | Rank | Cited pages | Refused | Latency ms |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for result in results:
        rank = "—" if result.question.refusal or result.rank is None else str(result.rank)
        cited = (
            ", ".join(f"{doc}/p{page}" for doc, page in result.cited)
            if answered and not result.question.refusal
            else "—"
        )
        refused = "yes" if result.refused else ("no" if answered else "—")
        lines.append(
            f"| {result.question.id}: {result.question.question} | "
            f"{result.question.tag} | {rank} | {cited} | {refused} | "
            f"{result.latency_ms:.0f} |"
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Score retrieval and answers on the tagged question sheet."
    )
    parser.add_argument("--questions", type=Path, default=QUESTIONS)
    parser.add_argument("-k", type=int, default=5, help="pages retrieved (default 5)")
    parser.add_argument(
        "--tag", help="only run questions with this tag"
    )
    parser.add_argument(
        "--no-hybrid",
        action="store_true",
        help="cosine-only ranking, for comparing against hybrid",
    )
    parser.add_argument(
        "--answers",
        action="store_true",
        help="also call the answer model to score citations and refusals (slow)",
    )
    parser.add_argument("--out", type=Path, help="write the markdown table here")
    args = parser.parse_args(argv)

    try:
        questions = load_questions(args.questions)
        if args.tag:
            questions = [q for q in questions if q.tag == args.tag]
            if not questions:
                raise EvalError(f"no questions tagged {args.tag!r}")

        print("loading index ...", file=sys.stderr, flush=True)
        index = load_index()

        def progress(position: int, total: int, question: Question) -> None:
            print(
                f"[{position}/{total}] {question.id} {question.question}",
                file=sys.stderr,
                flush=True,
            )

        results = evaluate(
            questions,
            index=index,
            k=args.k,
            hybrid=not args.no_hybrid,
            answers=args.answers,
            progress=progress if args.answers else None,
        )
    except (EvalError, SearchError, OllamaError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    table = markdown(results, k=args.k, hybrid=not args.no_hybrid)
    print(table)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(table, encoding="utf-8")
        print(f"written to {args.out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
