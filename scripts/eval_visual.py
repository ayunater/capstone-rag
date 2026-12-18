"""Score page-image retrieval on the tagged questions, with no model in the loop.

This measures retrieval only: for each answerable question, where does the
expected page land in the image ranking? It is the same expected-page rule the
text evaluation uses (``src/evaluate.py``), so the two numbers are comparable,
but it is not an answer-quality score and it is not a hand score.

Questions whose expected document has no built image index are skipped and
counted, so a partial build cannot flatter the result.

    python scripts/eval_visual.py
    python scripts/eval_visual.py --out docs/eval/visual-eval.json --k 10
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import paths  # noqa: E402
from src.visual import ColSmolEmbedder, VisualError, VisualIndex  # noqa: E402


def load_questions(path: Path) -> list[dict]:
    entries = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            entries.append(json.loads(line))
    return entries


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Measure page-image retrieval (Hit@1, Hit@5, MRR) on the tagged set."
    )
    parser.add_argument("--questions", default=str(paths.data_file("questions.jsonl")))
    parser.add_argument("--k", type=int, default=10, help="depth to search (MRR needs >1)")
    parser.add_argument("--out", metavar="FILE", help="write the raw result as JSON")
    parser.add_argument("--root", metavar="DIR", help="index folder (default: index/visual)")
    parser.add_argument(
        "--device",
        choices=("auto", "xpu", "cuda", "cpu"),
        default="auto",
        help="encoder device (default: auto - xpu, then cuda, then cpu)",
    )
    parser.add_argument(
        "--dtype",
        choices=("auto", "float32", "float16", "bfloat16"),
        default="auto",
        help="encoder precision (default: auto - bf16 on GPU, fp32 on cpu)",
    )
    args = parser.parse_args(argv)

    try:
        index = VisualIndex.load(args.root)
    except VisualError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    built = set(index.documents())
    questions = [entry for entry in load_questions(Path(args.questions)) if entry["expect"]]
    runnable = [
        entry
        for entry in questions
        if any(doc_id in built for doc_id, _ in entry["expect"])
    ]
    skipped = len(questions) - len(runnable)
    if not runnable:
        print("error: none of the expected documents have page images", file=sys.stderr)
        return 2

    print(f"{len(runnable)} question(s); {skipped} skipped (document not built)")
    print(f"documents: {', '.join(sorted(built))}\n")

    embedder = ColSmolEmbedder(index.model(), device=args.device, dtype=args.dtype)
    # Load the encoder and every page matrix once, before timing questions.
    try:
        embedder.load()
        print(f"encoder: {embedder.device}/{embedder.dtype}\n")
        index.search("warm up", k=1, embedder=embedder)
    except VisualError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    results = []
    for entry in runnable:
        started = time.perf_counter()
        try:
            hits = index.search(entry["question"], k=args.k, embedder=embedder)
        except VisualError as exc:
            print(f"{entry['id']}: error: {exc}", file=sys.stderr)
            continue
        elapsed = time.perf_counter() - started

        expected = {(doc_id, int(page)) for doc_id, page in entry["expect"]}
        rank = None
        for position, hit in enumerate(hits, start=1):
            if (hit.doc_id, hit.page) in expected:
                rank = position
                break

        top = ", ".join(f"{hit.doc_id} p{hit.page}" for hit in hits[:5])
        want = ", ".join(f"{doc_id} p{page}" for doc_id, page in entry["expect"])
        state = f"rank {rank}" if rank else "miss"
        print(
            f"{entry['id']:<4} {entry['tag']:<10} {state:<8} "
            f"want {want:<40} got {top}  ({elapsed:.1f} s)"
        )
        results.append(
            {
                "id": entry["id"],
                "tag": entry["tag"],
                "question": entry["question"],
                "expect": [list(pair) for pair in entry["expect"]],
                "rank": rank,
                "seconds": round(elapsed, 2),
                "top": [
                    {"doc_id": hit.doc_id, "page": hit.page, "score": round(hit.score, 3)}
                    for hit in hits
                ],
            }
        )

    if not results:
        print("error: no question produced a result", file=sys.stderr)
        return 2

    at1 = sum(1 for item in results if item["rank"] == 1)
    at5 = sum(1 for item in results if item["rank"] and item["rank"] <= 5)
    mrr = sum(
        1.0 / item["rank"] if item["rank"] else 0.0 for item in results
    ) / len(results)
    figure = [item for item in results if item["tag"] == "figure"]
    mean_seconds = sum(item["seconds"] for item in results) / len(results)

    print()
    print(f"Hit@1 {at1}/{len(results)} ({at1 / len(results):.0%})")
    print(f"Hit@5 {at5}/{len(results)} ({at5 / len(results):.0%})")
    print(f"MRR {mrr:.2f}")
    if figure:
        figure_hits = sum(1 for item in figure if item["rank"] and item["rank"] <= 5)
        print(f"figure questions: {figure_hits}/{len(figure)} in the top 5")
    print(f"mean query time {mean_seconds:.2f} s (query encode + MaxSim, warm)")

    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            json.dumps(
                {
                    "built": sorted(built),
                    "k": args.k,
                    "questions": len(results),
                    "skipped": skipped,
                    "hit_at_1": at1,
                    "hit_at_5": at5,
                    "mrr": round(mrr, 3),
                    "mean_seconds": round(mean_seconds, 2),
                    "results": results,
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
