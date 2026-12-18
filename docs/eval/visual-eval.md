# Phase 2 scores: page-image retrieval (ColSmol), partial build

Retriever (for this recorded run): ColSmol-256M base encoder on CPU torch (fp32), one rendered
page at 120 DPI encoded to ~871 patch vectors of 128 dims and ranked by MaxSim. Scoring is
retrieval only, with the same expected-page rule as `src/evaluate.py`. Raw results:
`docs/eval/visual-eval.json` (`python scripts/eval_visual.py --out docs/eval/visual-eval.json`).

**Status update (16 Dec):** the default model was switched to ColSmol-500M (`src/visual.py`),
the 256M index was cleared, and the full 500M index build restarted. The rebuilt index now runs
on the Intel Arc XPU path (`torch 2.16.0+xpu`, bf16, batch 2, ~0.90 s/page measured vs CPU's
15.9–17.4 s/page on OSTEP; XPU/CPU vector cosine >= 0.99955, MaxSim diff <= 0.0225), so a
1,712-page corpus takes roughly 30–40 minutes instead of ~6 hours. The numbers below are the
recorded 256M partial-corpus run; no 500M score has been measured yet.

**This is a partial-corpus result, not the final 24-question Phase 2 score.** The index holds
the four OSTEP chapters: 59 pages total (`ostep-cpu-api` 15, `ostep-cpu-intro` 13,
`ostep-threads-intro` 16, `ostep-vm-paging` 15). The other four corpus documents
(`liec-dc`, `liec-digital`, `cn-systems-approach`, `rp2040-datasheet`) are not built, so
`scripts/eval_visual.py` scored the 11 answerable questions whose expected document is in the
built set and skipped the other 13 instead of ranking them on a partial index.

| Metric | Result |
| --- | --- |
| Answerable questions scored | 11 / 24 (13 skipped: expected document not built) |
| Hit@1 | 5/11 (45%) |
| Hit@5 | 9/11 (82%) |
| MRR | 0.58 |
| Figure questions in the built set | 1/1 in top 5; `q09` rank 1 (`ostep-cpu-intro` p6) |
| Warm query time | 0.19 s mean, 0.16–0.22 s range (query encode + MaxSim over 59 pages) |

| Question | Tag | Expected page(s) | Rank | Top 5 pages |
| --- | --- | --- | --- | --- |
| q01 What is a process? | definition | ostep-cpu-intro p1, p10 | 4 | ostep-cpu-intro p13, p9, p2, p10, p8 |
| q02 What is a thread? | definition | ostep-threads-intro p1 | 8 | ostep-threads-intro p10, p3, p6, p5, p9 |
| q04 What is a page table? | definition | ostep-vm-paging p3, p6 | 1 | ostep-vm-paging p6, p5, p7, p3, p10 |
| q05 What does the operating system do to get a program running? | procedure | ostep-cpu-intro p4, p5 | 1 | ostep-cpu-intro p4, p2; ostep-cpu-api p6; ostep-cpu-intro p10; ostep-cpu-api p2 |
| q06 Why does the operating system save registers when switching processes? | mechanism | ostep-cpu-intro p8 | 3 | ostep-cpu-intro p12, p2, p8; ostep-threads-intro p1; ostep-cpu-intro p10 |
| q09 What transitions are possible between process states? | figure | ostep-cpu-intro p6 | 1 | ostep-cpu-intro p6, p12, p5, p3, p8 |
| q10 What is the difference between fork and exec? | compare | ostep-cpu-api p11 | 3 | ostep-cpu-api p5, p8, p11, p14, p6 |
| q13 How does paging translate a virtual address into a physical address? | mechanism | ostep-vm-paging p4, p5 | 8 | ostep-vm-paging p8, p3, p2, p9, p1 |
| q16 What is a race condition? | definition | ostep-threads-intro p10, p13 | 1 | ostep-threads-intro p13, p10, p14, p15, p16 |
| q17 What is a linear page table? | definition | ostep-vm-paging p6 | 1 | ostep-vm-paging p6, p14, p10, p3, p5 |
| q18 What does the wait() system call do? | procedure | ostep-cpu-api p4 | 5 | ostep-cpu-api p11, p5, p14; ostep-threads-intro p16; ostep-cpu-api p4 |

**Caveats.** The ranking pool is only 59 pages from four chapters, so a rank here is not
comparable to a rank over all 5,988 chunks / 1,712 selected pages or to the 24-question text
retrieval baseline. The question sheet is not blind and this is one run. The metric covers
retrieval only: no answer was generated, cited or hand-scored. MaxSim scores are raw and
only comparable within the same model and dtype. The build is resumable per page; the 500M full
rebuild is expected to take roughly 6 h for the 1,712 pages on this CPU machine and about
500 MB on disk (~12 s/page, 1,135×128 float16 = 284 KB per page), and the full 24-question
score is still open.
No OCR is involved: pages are ranked from their rendered pixels, never turned into text.
