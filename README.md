# Capstone: Multimodal RAG Assistant (PDF only)

Ask a question, get an answer grounded in your own PDFs, with the cited page shown next to it.
Text retrieval first, page-image retrieval (ColSmol) added later as a second retriever.

## Stack

| Piece | Choice |
| --- | --- |
| PDF parsing | PyMuPDF 2.2 (includes layout/table helpers via `pymupdf_layout`) |
| Settings | `python-dotenv` (`.env`, never committed) |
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
  data/pdfs/         local PDFs (git-ignored, .gitkeep only)
  index/             saved indexes and page images (git-ignored)
  docs/pdf-list.md   the 5 to 10 documents and why they were chosen
  requirements.txt
  requirements.lock.txt
```

Code folders (`src/`, `app/`) get created with the tasks that need them, not before.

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

## Next

Day 4 (10 Dec): embed chunks with `nomic-embed-text` through Ollama, store vectors next
to the chunk records, and prove a second run loads them without recomputing.
