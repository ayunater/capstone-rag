# Capstone: Multimodal RAG Assistant (PDF only)

Ask a question, get an answer grounded in your own PDFs, with the cited page shown next to it.
Text retrieval first, page-image retrieval (ColSmol) added later as a second retriever.

## Stack

| Piece | Choice |
| --- | --- |
| PDF parsing | PyMuPDF 2.2 (includes layout/table helpers via `pymupdf_layout`) |
| Embeddings | `nomic-embed-text` through Ollama's HTTP API, 768 dimensions |
| Vectors | NumPy arrays in `index/vectors/*.npz` |
| Settings | `settings.json` in the per-user app-data folder, overridden by environment variables for development |
| Answer model | Any OpenAI-compatible endpoint, set per user in Settings, not in code |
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
  src/                 loader, chunker, corpus, paths, settings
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

Known limits: box-drawn tables come out ragged (`│ │ │ ●`), and scanned pages need the
page-image retriever (January), not OCR, for this project.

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
| `answer_model` | empty until 12 Dec | `CAPSTONE_RAG_ANSWER_MODEL` |
| `top_k` | 5 | `CAPSTONE_RAG_TOP_K` |
| `request_timeout` | 120 s | `CAPSTONE_RAG_REQUEST_TIMEOUT` |

Behaviour that matters: saves are atomic (temp file, then replace), keys a newer version does not know about survive a save, and a corrupt JSON file is renamed to `settings.json.bad` with defaults used instead of crashing the app. A `.env` in the project root is read at import (git-ignored, shell variables win). No API key belongs in `settings.json` — it is plain text; keys come from `.env` or the environment.

The idea is borrowed from Readora's `AppPaths` and `AppSettings`: same failure, same fix.

## Tests (8 Dec)

```bash
python -m unittest discover -s tests -v
```

39 tests, about 0.3 s, standard library only (no pytest to install). They build their own PDFs, so the git-ignored corpus is not needed:

| File | Covers |
| --- | --- |
| `tests/test_loader.py` | page count and numbering, scanned-page detection, stable `doc_id`, content hash, missing/non-PDF/password errors, text cleanup |
| `tests/test_chunker.py` | no chunk mixes pages, a short page stays its own chunk, chunk ids, header/footer removal, stub folding, table page intact, page-range parsing, hash-named index path |
| `tests/test_paths.py` | home override, Windows and Linux defaults, project-relative index |
| `tests/test_settings.py` | defaults, save/load round trip, environment override, bad override ignored, corrupt file quarantined, unknown keys preserved |
| `tests/test_embed.py` | cache hit on second run, model change rebuilds, chunk change rebuilds, force rebuild, corrupt vector file, atomic write, retry then batch split |

## What is verified (and what is not)

| Area | Verified | Not verified |
| --- | --- | --- |
| Loader | 8 corpus PDFs and generated test PDFs; Windows 11, Python 3.14 | real password-protected PDFs; files above 1 GB |
| Chunker | 5,997 chunks over 1,712 pages; datasheet page 201 measured | table pages other than the datasheet sample |
| Settings and paths | Windows `%LOCALAPPDATA%`, environment override, corrupt file | macOS/Linux branches (code written, not run); packaged app |
| Embeddings | 5,997 chunks to 768-d vectors; second run cached in 0.0 s | CPU-only build; a different GPU or Ollama version |
| Search, answers, UI | — | not built yet |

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

## Next

Day 5 (11 Dec): top-k cosine search that returns chunks with their page numbers, then five draft questions; 3 of 5 must return the right page.
