# Capstone: Multimodal RAG Assistant (PDF only)

Ask a question, get an answer grounded in your own PDFs, with the cited page shown next to it.
Text retrieval first, page-image retrieval (ColSmol) added later as a second retriever.

**Scope:** PDFs with a text layer. A scanned or image-only PDF is detected and reported, but
it contributes no searchable text; OCR is out of scope. The page-image retriever finds pages,
it does not read them. `python -m src.corpus --build` names pages with no text and skips
writing a chunk file when a document has none.

## Stack

| Piece | Choice |
| --- | --- |
| PDF parsing | PyMuPDF 2.2 (includes layout/table helpers via `pymupdf_layout`) |
| Embeddings | `nomic-embed-text` through Ollama's HTTP API, 768 dimensions |
| Vectors | NumPy arrays in `index/vectors/*.npz` |
| Search | cosine similarity over one NumPy matrix; no vector database |
| Settings | `settings.json` in the per-user app-data folder, overridden by environment variables for development |
| Answer model | `qwen3.5:4b` through the same local Ollama server; an API endpoint is a possible override, not a requirement |
| UI | To be chosen on 26 Dec |

## Setup

```bash
python -m venv .venv
source .venv/Scripts/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

`requirements.txt` lists the direct dependencies with pins.
`requirements.lock.txt` is the exact resolved set (`pip freeze`), use it if you need a byte-identical environment.

Python 3.14 is confirmed working: PyMuPDF 2.2 and its dependencies have `cp314` wheels.

## Layout

```
capstone-rag/
  data/
    pdfs/              local PDFs (git-ignored, .gitkeep only)
    sources.json       corpus manifest: files and page ranges
  index/               saved indexes and page images (git-ignored)
  src/                 loader, chunker, corpus, paths, settings, embed, ollama, search, answer
  tests/               unittest suite, standard library only
  docs/
    pdf-list.md        bibliography: title, source, licence, page count
    progress.md        report-ready description, decisions, viva answers
  requirements.txt
  requirements.lock.txt
```

Code folders are added with the task that needs them, not before.

## Corpus

Eight free documents: OSTEP chapters 4, 5, 18 and 26, Lessons In Electric Circuits
volumes I and IV, Computer Networks: A Systems Approach v6.1, and the RP2040 datasheet
(91 of its 615 pages). 1,712 indexed pages, 5,997 chunks.

`data/sources.json` is the manifest that decides what gets indexed, including optional
page ranges; `docs/pdf-list.md` is the bibliography (title, source, licence, page count).

```bash
python -m src.corpus --list     # what would be indexed, with chunk counts
python -m src.corpus --build    # write index/chunks/<hash>.jsonl
```

### Note on the OneDrive-synced desktop

This project lives on the desktop, which Windows redirects to `C:\Users\Ayush\OneDrive\Desktop`.
OneDrive treats `.venv` as thousands of tiny files it may offload ("free up space"), which breaks the
interpreter. If imports suddenly fail with missing modules, right-click the project folder, choose
**Always keep on this device**, and as a last resort rebuild the venv with
`python -m venv .venv && .venv\Scripts\pip install -r requirements.lock.txt`.

## Day 1 - done

- [x] Git repo on `main`
- [x] `.gitignore` (venv, secrets, PDFs, generated indexes)
- [x] Virtual environment + pinned requirements
- [x] README
- [x] PDF list started
- [ ] First commit pushed to a remote

## Day 2 - done

`src/loader.py` turns a PDF into `Document` → `Page` objects. Every page carries
`number` (1-based), `text`, size, and image count, so the page number is captured once
and never recomputed downstream.

```bash
python -m src.loader data/pdfs/dcn_question_bank.pdf --pages 1-2 --chars 400
```

Verified on the first two corpus files:

- `ostep-cpu-intro.pdf` — 13 pages, 29,484 chars, no empty pages
- `rp2040-datasheet.pdf` — 615 pages, 1,938,952 chars, no empty pages
- a scanned chapter (throwaway test) — correctly reports 3 of 4 pages empty instead of returning nothing

Those checks are now automated in `tests/test_loader.py` (see Tests below).

Known limits: box-drawn tables come out ragged (`│ │ │ ●`). Scanned PDFs are out of scope:
the loader reports pages with no text layer, and the page-image retriever can find such a page
but cannot quote it without OCR.

## Day 3 - done

`src/chunker.py` cuts pages into chunks that never cross a page boundary, so a citation
can only ever name one page.

Rules, and why each one exists:

| Rule | Why |
| --- | --- |
| never cross pages | a chunk from two pages makes "cited page 41" a lie |
| strip margin lines repeated across pages | `RP2040 Datasheet` on all 615 pages is noise in every embedding |
| table/code pages stay whole (up to 4x size) | a register table split between rows is unreadable for both the embedder and the model |
| ~800 chars, 1.2x hard cap, 120 overlap | fits the embedder's context with room for the question, overlap stops a definition being cut in half |
| rebase a <120 char page stub | avoids junk chunks like "PIECES" |

```bash
python -m src.chunker data/pdfs/rp2040-datasheet.pdf --pages 201 --chars 400
python -m src.chunker data/pdfs/ostep-cpu-intro.pdf --write
```

Measured:

| File | Chunks | Median | Max | Margin lines removed |
| --- | --- | --- | --- | --- |
| `ostep-cpu-intro.pdf` | 48 | 605c | 1,904c | 6 |
| `rp2040-datasheet.pdf` | 2,083 | 759c | 3,196c | 4 |

Datasheet page 201 (three register tables) comes out as exactly one chunk with every
row intact and the footer gone - the Day 3 done-when.

Chunks are saved to `index/chunks/<first 12 chars of sha256>.jsonl`, one JSON object per
line with `chunk_id` (`doc_id:page:ordinal`), `pdf_sha256`, `doc_id`, `page`, `ordinal`,
`text`, `chars`. Same PDF bytes always produce the same index path, whatever the file is
called.

## Paths and settings (8 Dec)

Two writable locations, for two different reasons:

| What | Where | Why |
| --- | --- | --- |
| Settings | `%LOCALAPPDATA%\capstone-rag\settings.json` (macOS: `~/Library/Application Support/capstone-rag/`) | an installed app lives under `Program Files`, which is not writable, so a file saved next to the `.exe` silently fails to persist |
| Index | `index/` inside the project | it has to travel to the demo laptop, so it is copied with the folder |

`src/paths.py` resolves both. `CAPSTONE_RAG_HOME` moves the settings folder, which is how tests avoid the real one (and how a USB-stick demo could keep its own). `src/settings.py` is the only module that touches the file:

| Key | Default | Environment override |
| --- | --- | --- |
| `provider` | `ollama` | `CAPSTONE_RAG_PROVIDER` |
| `base_url` | `http://127.0.0.1:11434` | `CAPSTONE_RAG_BASE_URL` |
| `embed_model` | `nomic-embed-text` | `CAPSTONE_RAG_EMBED_MODEL` |
| `answer_model` | `qwen3.5:4b` | `CAPSTONE_RAG_ANSWER_MODEL` |
| `top_k` | 5 | `CAPSTONE_RAG_TOP_K` |
| `request_timeout` | 120 s | `CAPSTONE_RAG_REQUEST_TIMEOUT` |

Behaviour that matters: saves are atomic (temp file, then replace), keys a newer version does not know about survive a save, and a corrupt JSON file is renamed to `settings.json.bad` with defaults used instead of crashing the app. A `.env` in the project root is read at import (git-ignored, shell variables win). No API key belongs in `settings.json` — it is plain text; keys come from `.env` or the environment.

The idea is borrowed from Readora's `AppPaths` and `AppSettings`: same failure, same fix.

## Tests (8 Dec)

```bash
python -m unittest discover -s tests -v
```

60 tests, about 0.8 s, standard library only (no pytest to install). They build their own PDFs, so the git-ignored corpus is not needed:

| File | Covers |
| --- | --- |
| `tests/test_loader.py` | page count and numbering, scanned-page detection, stable `doc_id`, content hash, missing/non-PDF/password errors, text cleanup |
| `tests/test_chunker.py` | no chunk mixes pages, a short page stays its own chunk, chunk ids, header/footer removal, stub folding, table page intact, page-range parsing, hash-named index path |
| `tests/test_paths.py` | home override, Windows and Linux defaults, project-relative index |
| `tests/test_settings.py` | defaults, save/load round trip, environment override, bad override ignored, corrupt file quarantined, unknown keys preserved |
| `tests/test_embed.py` | cache hit on second run, model change rebuilds, chunk change rebuilds, force rebuild, corrupt vector file, atomic write, retry then batch split |
| `tests/test_search.py` | cosine ranking, query normalisation, k larger than the index, records joined by chunk id not file order, missing chunk file, zero query |
| `tests/test_answer.py` | prompt numbering and page labels, citation-to-page mapping, refusal normalised to one string, no sources means no model call, model failure surfaced, per-source truncation, detailed-mode budgets and explicit `-k` |
| `tests/test_corpus.py` | blank pages named, a fully scanned PDF yields no chunks, build skips writing and says why |

## What is verified (and what is not)

| Area | Verified | Not verified |
| --- | --- | --- |
| Loader | 8 corpus PDFs and generated test PDFs; Windows 11, Python 3.14 | real password-protected PDFs; files above 1 GB |
| Chunker | 5,997 chunks over 1,712 pages; datasheet page 201 measured | table pages other than the datasheet sample |
| Settings and paths | Windows `%LOCALAPPDATA%`, environment override, corrupt file | macOS/Linux branches (code written, not run); packaged app |
| Embeddings | 5,997 chunks to 768-d vectors; second run cached in 0.0 s | CPU-only build; a different GPU or Ollama version |
| Search | 5 recorded questions, top-1 hit on the expected page; ranking over 5,997 vectors | broad question set (25–30 questions on 19 Dec); paraphrase-heavy or non-English questions |
| Answers | 4 questions end to end on `qwen3.5:4b`: process creation with [1]–[4]; GPIO registers from p30; an off-topic question refused; the same fork question in normal and `--detailed` mode | hallucination rate; long answers; other models; page numbers the model writes in prose |

The last column is the point: the report's limitations section can cite this table, and anything not run is marked as not run.

## Day 4 - done (8 Dec, planned 10 Dec)

`src/embed.py` turns chunk files into vectors through Ollama's `/api/embed` and caches them.

```bash
python -m src.embed --build
```

Measured on this machine (Windows 11, Ollama on Vulkan GPU, `nomic-embed-text`, batch 32):

| Metric | Value |
| --- | --- |
| Vectors | 5,997, one per chunk |
| Dimensions | 768 |
| Vector files | 8 `.npz`, 18.9 MB |
| Build time | about 2.7 minutes for the full corpus (103 s for the last 3,675 chunks) |
| Second run | 0 built, 8 cached, 0.0 s |

Rules that make the cache trustworthy:

- `index/vectors/<sha[:12]>.npz` holds `vectors` (float32, N x 768), `chunk_ids`, `model`, `chunks_sha256` and `built_at`. `chunk_ids` join back to the JSONL; the chunk-file hash and model name decide "cached" versus "rebuild".
- Change the chunker and the chunk file's hash changes, so the vectors rebuild. Change `embed_model` and they rebuild too. Vectors from two different models are never mixed.
- Writes are atomic (`.tmp.npz`, then replace), so an interrupted build leaves the previous index intact.
- A batch is retried up to three times on a transport error, then split in half if the server rejects its size. That exists because the first full build lost Ollama's Vulkan runner mid-request (`device lost`): one batch failed, that file was not written, and the rerun resumed from the five cached files.

Sanity check, not an evaluation: embedding *"What is the difference between a process and a program?"* and ranking all 5,997 vectors puts OSTEP page 10 first (0.785) and page 1 second - the pages that define the process abstraction.

## Day 5 - done (8 Dec, planned 11 Dec)

`src/search.py` embeds one question, multiplies it against the saved matrix, and returns the
top chunks with document and page. No vector database: 5,997 × 768 floats is 18.9 MB, and one
`matrix @ query` takes milliseconds, so Chroma or FAISS would add an install and a service
without making anything faster.

```bash
python -m src.search "What states can a process be in?" -k 5
```

The five draft questions. The expected page was fixed by reading that page *before* running
the search, so this is a smoke test, not a blind evaluation:

| Question | Expected page | Top hit | Cosine |
| --- | --- | --- | --- |
| What is the difference between a process and a program? | OSTEP ch. 4, p10 or p1 | p10 | 0.785 |
| What states can a process be in? | ch. 4, p5–p8 | p8 | 0.760 |
| What is the difference between time sharing and space sharing? | ch. 4, p2 | p2 | 0.844 |
| How does the operating system create a process? | ch. 4, p4–p5 | p4 | 0.764 |
| Which registers set the output level of a GPIO pin? | RP2040 datasheet p30 | p30 | 0.819 |

5 of 5 top hits land on the expected page, against a done-when of 3 of 5. Two caveats for the
report: the questions and pages were written by the same person who tuned the chunker, and
five questions cannot measure retrieval quality. That is what the 25–30 tagged questions on
19 Dec are for.

## Day 6 - done (8 Dec, planned 12 Dec)

`src/answer.py` retrieves five chunks, numbers them `[1]`–`[5]` with document and page, and
gives the model only those sources:

```bash
python -m src.answer "How does the operating system create a process?"
```

Measured on the installed 4B model:

- "How does the operating system create a process?" – a four-sentence answer citing `[1]`,
  `[2]` and `[4]`, with the sources listed as OSTEP pp. 4, 1, 10, 5 and 8.
- "Which registers set the output level of a GPIO pin?" – `GPIO_OUT` and `GPIO_HI_OUT`,
  from datasheet p30, with the p48 read-back note from a second source.
- "What is the capital of France?" – `Not in the documents.`, even though five chunks were
  retrieved and scored 0.44–0.46. Retrieval always returns *something*; the refusal comes
  from the prompt and from a check that maps any reply containing the refusal phrase back to
  one exact string.

Two prompt details are deliberate. Thinking is disabled (`think: false`): with it on, a
one-word reply took 18.6 s; with it off, 0.6 s warm. And each source is capped at 1,500
characters in an 8k context, because a table chunk can be 3,200 characters and five of them
would crowd out the question.

`--detailed` is the opt-in profile, so a long answer does not require writing "answer
thoroughly" into the question:

```bash
python -m src.answer --detailed "How does fork return different values in parent and child?"
```

It retrieves six sources, allows 3,000 characters per source, uses a 16k context and adds one
instruction to answer thoroughly with examples. The grounding rules and refusal sentence are
unchanged, and an explicit `-k` still wins. Measured on the fork question: normal mode gave
three sentences from p3; detailed mode gave the numbered parent/child explanation, quoted the
actual `p1.c` code from p2, and cited `[5]` alongside `[2]`.

One limit to state plainly: the **source list is built from retrieval**, not parsed out of the
model's prose, so the pages shown are real. The model is told not to write page numbers in
sentences, but a 4B model can still add a wrong one; the app's citation list does not depend
on it.

This completes the week-1 pipeline, tagged `v0.1`.

## Next

Day 7 (14 Dec) is the buffer: rerun the five questions, fix the worst miss, and start the
tagged question set (25–30 questions, five held back). Then the UI, which is the only part of
week 1 not built yet; the pipeline functions it needs already exist.
