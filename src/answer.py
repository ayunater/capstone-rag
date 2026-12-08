"""Answer a question from retrieved chunks, with the pages it used.

Grounding rules, in order of importance
---------------------------------------
1. The model sees only the numbered sources, never the whole PDF.
2. It must cite a source number for a claim; the number maps to a page here,
   so a page in the answer is never invented by the model.
3. If the sources do not contain the answer it must say "Not in the documents."
   The refusal is checked here as well, so a model that adds a sentence after
   the phrase still produces the one deterministic string the UI and the
   evaluation expect.

The model is the 4B Qwen installed locally. Reasoning traces are disabled: they
cost seconds and the sources already contain the facts.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass

from src import ollama, settings
from src.ollama import OllamaError
from src.search import SearchError, SearchHit, SearchIndex, search

NOT_FOUND = "Not in the documents."

SYSTEM_PROMPT = (
    "You answer questions about technical documents. Use only the numbered "
    "sources in the user message. Cite the number of every source you rely on "
    "in square brackets, like [1] or [2][3]. Do not use outside knowledge and "
    "do not invent page numbers. If the sources do not contain the answer, "
    f"reply exactly: {NOT_FOUND}"
)

# One chunk can be a whole table; cap each so five sources fit the 4k context.
SOURCE_CHARS = 1500


@dataclass(frozen=True)
class Source:
    marker: int  # matches [n] in the answer text
    chunk_id: str
    doc_id: str
    page: int
    score: float


@dataclass(frozen=True)
class Answer:
    question: str
    text: str
    sources: list[Source]
    model: str

    @property
    def refused(self) -> bool:
        return self.text == NOT_FOUND


def format_sources(hits: list[SearchHit], *, max_chars: int = SOURCE_CHARS) -> str:
    blocks = []
    for marker, hit in enumerate(hits, start=1):
        blocks.append(
            f"[{marker}] {hit.doc_id}, page {hit.page}\n{hit.text[:max_chars]}"
        )
    return "\n\n".join(blocks)


def build_messages(question: str, hits: list[SearchHit]) -> list[dict]:
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": f"Sources:\n\n{format_sources(hits)}\n\nQuestion: {question}",
        },
    ]


def ask(
    question: str,
    *,
    k: int = 5,
    index: SearchIndex | None = None,
    hits: list[SearchHit] | None = None,
) -> Answer:
    """Retrieve, prompt, and return the reply with the pages behind it."""
    config = settings.load()
    model = config["answer_model"]

    if hits is None:
        hits = search(question, k=k, index=index)

    if not hits:
        return Answer(question=question, text=NOT_FOUND, sources=[], model=model)

    text = ollama.chat(
        build_messages(question, hits),
        model=model,
        base_url=config["base_url"],
        timeout=config["request_timeout"],
        options={"temperature": 0.1, "num_ctx": 4096},
    )
    if "not in the documents" in text.lower():
        text = NOT_FOUND

    sources = [
        Source(
            marker=marker,
            chunk_id=hit.chunk_id,
            doc_id=hit.doc_id,
            page=hit.page,
            score=hit.score,
        )
        for marker, hit in enumerate(hits, start=1)
    ]
    return Answer(question=question, text=text, sources=sources, model=model)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Ask a question across the indexed PDFs."
    )
    parser.add_argument("question", nargs="+")
    parser.add_argument("-k", type=int, default=5, help="sources to retrieve")
    args = parser.parse_args(argv)

    question = " ".join(args.question)
    try:
        answer = ask(question, k=args.k)
    except (SearchError, OllamaError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    print(answer.text)
    if answer.sources:
        print("\nSources:")
        for source in answer.sources:
            print(
                f"  [{source.marker}] {source.doc_id} p{source.page} "
                f"({source.score:.3f})"
            )
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
