# Hybrid ranking: cosine + BM25, with a repeated-term gate

Status: design only. The numbers below come from a throwaway script over the current
index (5,988 chunks, 8 vectors); none of this is in `src/` yet. Keep this file updated
with the before/after table when the real implementation lands.

## 1. The failure being fixed

The question

> list all the steps the process goes through in it execution. refer process states to all
> the requied info and explain in detail and draw an ascii diagram to explain it better

retrieved `liec-digital` p349 (a sequential-circuit state machine) as source [4], and the
model cited it for the running/ready definitions. `ostep-cpu-intro` p6 — the page with
Figure 4.2 and the definition of the blocked state — ranked 30, so the answer said that
definition was missing.

Two properties of the current ranker cause this:

- **Cosine scores are compressed.** For this query the top twelve chunks span 0.765 to
  0.735. A page that is about the wrong thing can sit 0.016 below the right one.
- **Embeddings do not weight words.** p349 contains "process" 0 times, "state" 20 times and
  "diagram" 5 times; the question repeats "process" twice. Cosine cannot see that the
  repeated word is the topic.

## 2. What the spike measured

Chunk-level ranking, 5,988 rows. "cos" is today's behaviour; "hybrid" is the rule in §3.

| Query | Target | cos rank | hybrid rank |
| --- | --- | --- | --- |
| as typed (A) | p5 | 2 | **1** |
| | p6 | 30 | **3** |
| | liec-digital p349 | 4 | **not retrieved** |
| cleaned + diagram (B) | p5 | 2 | **1** |
| | p6 | 12 | **3** |
| | p349 | 1 | **not retrieved** |
| cleaned, no diagram (C) | p6 | 7 | **3** |

Top five for A after the change: `ostep p5`, `p2`, `p6`, `p10`, `cn-systems p245`. p5 stays
first, p6 enters, the circuit page is gone. For D–I (states, creation, GPIO, OSI, fork/exec,
OSI vs TCP/IP) the top page is unchanged or moves within the same chapter; G's p32 stays
first.

Two rules were needed. RRF on its own still left p349 at rank 2, because its cosine rank 4
contributes regardless of how weak its lexical score is. The gate is what removes it.

## 3. The design

### 3.1 Tokenizer (`src/lexical.py`)

- Lowercase, `[a-z0-9]+` runs: keeps `gpio4`, `0x40014000`, `i2c0`.
- Drop English stopwords and **instruction words** (`explain`, `detail`, `draw`, `list`,
  `describe`, `show`, `write`, `make`, `give`, `refer`, `info`). Instruction words are not
  topic evidence; leaving them in is how "diagram" outvoted "process".
- Minimal plural stemmer, not Porter:
  - `ies` → `y` (`entries` → `entry`)
  - `sses` → strip `es` (`processes` → `process`)
  - final `s` → strip one, unless `ss`/`us`/`is` (`states` → `state`, `status` kept)
  - everything else unchanged (`paging`, `pipeline`)
- Test `stat` vs `state`: stripping `es` from `states` produced `stat` in the first draft
  and silently broke the gate. The stemmer needs its own tests, not just "it runs".

Keep stemming minimal: "processor" must not collapse into "process". If the tagged set
shows plural misses dominating, revisit with measurements, not with a bigger stemmer.

### 3.2 Statistics (`LexicalIndex`)

Built once per loaded index, from the same chunk records search already reads:

```python
@dataclass(frozen=True)
class LexicalIndex:
    tf: list[dict[str, int]]   # one per page, not per chunk
    dl: np.ndarray             # token count per page
    df: dict[str, int]
    n: int
    avgdl: float
```

Pages, not chunks: the prompt is built from pages, and a page's chunks share the page's
tokens. Chunking never crosses pages, so page `tf` is the sum of its chunks' counts.

Cost measured: 0.23 s tokenising + 0.09 s counting = **0.32 s per process start**, 5,988
pages. That is acceptable next to loading 18.9 MB of vectors and 5.5 MB of JSON, and small
enough not to justify a cache file yet. If startup becomes a complaint, persist
`index/lexical/<chunks_sha>.npz` with the same atomic-write rule as vectors.

BM25 with `k1=1.2`, `b=0.75`, and query-term frequency capped at 3 (standard BM25 ignores
how often a word appears in the question, which is exactly the signal here):

```
score(page) = Σ_t min(qtf(t), 3) · idf(t) · tf·(k1+1) / (tf + k1·(1 − b + b·dl/avgdl))
idf(t)      = ln(1 + (N − df + 0.5) / (df + 0.5))
```

### 3.3 Coverage

`coverage(page) = distinct query terms present / distinct query terms`, using only terms
with `df >= 3` (a term nobody has cannot measure anything). Lexical score is `bm25 ×
coverage`.

Without it, a page that repeats one common query word is rewarded; with it, a page has to
be about more of the question. It is a soft ratio, not a filter, so a page with the single
decisive term still survives.

### 3.4 The repeated-term gate

> If the question repeats a content word, a page without that word is not a candidate.

`focus = {t : qtf(t) = max qtf, max qtf >= 2, df(t) >= 3}`. A candidate page must contain
every focus term. For query A the focus set is `{process}`; p349 fails, and the gate is why
it disappears rather than merely sinking.

This is the search-engine behaviour people already expect (an implicit AND), it is
explainable in one sentence, and it is deliberately conservative:

- one occurrence in the question (the normal case) never triggers it;
- instruction words are stripped before counting, so "explain … explain" cannot gate;
- `df >= 3` stops a typo from emptying the result set;
- if fewer than `POOL` pages survive, the gate is ignored for that query (fallback, and
  the fallback is a test).

The risk is the same meaning, different word ("processor" for "process"): the gate does not
fire when the word appears once, which is the common case. A query that repeats a synonym
twice can still be gated wrongly; the fallback keeps the result usable and the tagged set
will say whether it happens.

### 3.5 Fusion

Over **pages**, not chunks:

1. cosine per chunk → page score is the best chunk on the page
   (`np.maximum.at(page_scores, page_ids, scores)`), keeping that chunk for provenance;
2. lexical per page → `bm25 × coverage`;
3. gate;
4. Reciprocal Rank Fusion over the top `POOL = 50` of each list:
   `1/(60 + rank_cos) + 1/(60 + rank_lex)`, ties broken by cosine.

RRF, not a weighted sum: cosine scores are compressed and BM25 spans 0–30, so any weighted
sum needs per-query calibration; RRF uses ranks and one constant. The cost is that it
ignores how far ahead the best cosine hit is — acceptable because both lists are cut to the
same 50 candidates, and the cosine score is still the tie-breaker.

Page-level fusion also stops one page with four matching chunks from filling four slots;
`expand_pages()` currently dedupes after the fact, which wastes pool space.

### 3.6 Where it plugs in

```python
# src/search.py
POOL = 50
RRF_K = 60

def search_pages(question, *, k=5, index=None, model=None, doc_id=None,
                 hybrid=True) -> list[PageHit]:
    ...
```

- `search()` keeps today's cosine behaviour; `search_pages()` is what the answer path
  calls, so `ask()` changes only in which pages it receives.
- `--doc` scoping applies before the gate and both rankings (the gate is computed from the
  scoped rows).
- Add `--no-hybrid` to `src.answer` and `src.chat`, and a `hybrid` key in settings,
  defaulting to off until the tagged set says otherwise. A flag on the same command is how
  the before/after comparison stays reproducible at the viva.

### 3.7 Tests

Unit, in `tests/test_lexical.py`:

- tokenizer: `gpio4`, `0x40014000`, `i2c0`, punctuation, empty string;
- stemmer: `states → state`, `processes → process`, `status`, `analysis`, `entries → entry`;
- BM25: a page containing the term beats one without it; two occurrences beat one; a term
  with `df = 0` contributes nothing; `avgdl` normalises long pages;
- coverage: a page matching 2 of 4 terms scores under one matching 4 of 4, same `tf`;
- gate: fires only at `qtf >= 2`, ignores instruction words, ignores `df < 3`, falls back
  when too few pages survive;
- fusion: constructed index where the cosine winner is absent from the lexical list and a
  page ranked 40 by cosine but 1 by BM25 enters the top 5; equal lists keep cosine order.

Integration, in `tests/test_search.py`:

- A/B/C behaviour above, with the index built from generated PDFs (the suite does not
  depend on the corpus);
- `--doc` scoping still excludes other documents;
- `hybrid=False` reproduces today's ranking exactly.

### 3.8 Acceptance

On the real index, before calling it done:

| Check | Pass |
| --- | --- |
| A, B: p6 rank | ≤ 5 |
| A, B: p349 rank | > 10 |
| A, B: p5 rank | 1 |
| C: p6 rank | ≤ 5 |
| D–I: top page | unchanged, or a page from the same chapter |
| five draft questions | rank 1 |
| query latency added | < 300 ms |
| startup added | < 1 s |

Measured spike latency: 43–250 ms per query (first call includes NumPy warm-up), 0.32 s
build. Numbers per query go in the report table.

## 4. What this does not fix, and the layout question

"Info is weirdly placed" is real, and it is a different layer. p6 is a page whose text
opens with the extracted remains of a figure (`Descheduled / Running Ready / Scheduled …`)
before any prose. Its embedding is an average of figure fragments and definitions, which is
part of why it ranked 30. The lexical signal sees through that because it counts words, but
the page still reads badly and a model given it must separate fragments from sentences.

Do not change layout yet. First measure it: for each of the 25–30 tagged questions, record
the page, the chunk ordinal of the sentence that answers it, and whether that chunk is
prose or figure fragment. If the misses cluster in figure-adjacent pages, the next levers
are, in order:

1. **Figure-text flag.** Mark pages whose text is mostly short lines (no sentence-ending
   punctuation, high line count per character) and keep that fragment out of the page
   embedding while keeping it in the prompt. Vectors change, so this is a rebuild.
2. **Reading order.** Two-column documents (check `cn-systems-approach` by measuring
   PyMuPDF's block order against page columns) produce interleaved text. Fixing that is a
   loader change and a full rebuild; it needs evidence from the tagged set, not intuition.
3. **Page-image retrieval**, January: p6's figure is already in the text index as
   fragments, so image retrieval is not needed for this case. It is justified by diagrams
   that extract to nothing, which the figure-flag diagnostic will name.

Record every one of these as a tagged `figure` or `table` question, with the expected page,
so the claim is measurable rather than a story about layout.
