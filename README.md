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

Verified:

- `dcn_question_bank.pdf` — 17 pages, 23,928 chars, every page has a text layer
- `eic_microproject.pdf` — 40 pages, 54,265 chars, numbering 1..40 matches the viewer
- a scanned chapter (`Chapter 3 - Strings.pdf`) correctly reports 3 of 4 pages empty
  instead of silently returning nothing

Known limits: box-drawn tables come out ragged (`│ │ │ ●`), and scanned pages need the
page-image retriever (January), not OCR, for this project.

## Next

Day 3 (9 Dec): chunk text while keeping `doc_id` + page number on every chunk; check a
table-heavy page from `dcn_question_bank.pdf` looks sensible after chunking.
