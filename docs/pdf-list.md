# PDF list

Goal: 5 to 10 documents, a few hundred pages of the useful parts, mixing plain text,
tables and figures. Everything here is free to use; the licence column is what goes into
the report's references.

PDFs live in `data/pdfs/` and are **not committed** (git-ignored). This file is committed,
so it doubles as the bibliography.

The installer ships only the four redistributable documents (Lessons In Electric Circuits
I and IV, Computer Networks, RP2040 datasheet). The four OSTEP chapters are free downloads
from the authors but are copyrighted and not open source (see `THIRD_PARTY.md`), so
`data/sources.json` marks them `"bundle": false` and the packaged app leaves their PDFs,
chunks and vectors out. Run `python scripts/fetch_ostep.py` in a source checkout to download
the official chapters into `data/pdfs/`, or download them from the OSTEP site and add them
on the Documents page in the installed app.

## Documents

| # | Document | File | Pages | Licence | Role in the test set | Status |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | OSTEP, Ch. 4 "The Abstraction: The Process" | `ostep-cpu-intro.pdf` | 13 | Free PDF, © Arpaci-Dusseau | text questions, definitions, one figure | added |
| 2 | RP2040 Datasheet (pages 9-60, 195-215, 583-600 indexed) | `rp2040-datasheet.pdf` | 615 (91 indexed) | CC BY-ND 4.0 | table + figure questions: pinouts, registers, electrical specs | added |
| 3 | OSTEP, Ch. 5 "Interlude: Process API" | `ostep-cpu-api.pdf` | 15 | Free PDF, © Arpaci-Dusseau | text + code questions | added |
| 4 | OSTEP, Ch. 18 "Paging" | `ostep-vm-paging.pdf` | 15 | Free PDF, © Arpaci-Dusseau | worked examples, small tables | added |
| 5 | OSTEP, Ch. 26 "Concurrency: An Introduction" | `ostep-threads-intro.pdf` | 16 | Free PDF, © Arpaci-Dusseau | text questions, diagrams | added |
| 6 | Lessons In Electric Circuits, Vol. I (DC) | `liec-dc.pdf` | 557 | CC BY | circuit diagrams, formulas, worked examples | added |
| 7 | Lessons In Electric Circuits, Vol. IV (Digital) | `liec-digital.pdf` | 516 | CC BY | diagrams, truth tables | added |
| 8 | Computer Networks: A Systems Approach, v6.1 | `cn-systems-approach.pdf` | 489 | CC BY 4.0 | protocol questions, layered diagrams | added |

Total: 2,236 pages on disk, 1,712 selected, 1,706 with text, 5,988 chunks.

## Sources and attribution

Paste these into the report's references.

- **OSTEP** — Arpaci-Dusseau, R. H. and Arpaci-Dusseau, A. C., *Operating Systems: Three
  Easy Pieces*. Free chapter PDFs: <https://pages.cs.wisc.edu/~remzi/OSTEP/>.
  The book is free in PDF form; use the free per-chapter files, not the paid full book.
- **RP2040 Datasheet** — Raspberry Pi Ltd, *RP2040 Datasheet*, CC BY-ND 4.0.
  <https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf>
  ND: the file must stay unmodified. Do not cut pages out of it and redistribute;
  limit what gets indexed in code instead.
- **Lessons In Electric Circuits** — Kuphaldt, T. R., *Lessons In Electric Circuits*,
  CC BY. <https://www.ibiblio.org/kuphaldt/electricCircuits/>
  (moved from the Design Science License to CC BY in 2021).
- **Computer Networks: A Systems Approach** — Peterson, L. and Davie, B., CC BY 4.0.
  Read: <https://book.systemsapproach.org/>. PDF asset: the `book.pdf` attached to the
  project's `v6.1` release at <https://github.com/SystemsApproach/book/releases>.
  Prefer that over third-party copies floating around course sites.

## Measured

`python -m src.corpus --list` loads every file, reports text layer and chunk counts:

| File | Pages | Indexed | Characters | Chunks | Empty pages |
| --- | --- | --- | --- | --- | --- |
| `ostep-cpu-intro.pdf` | 13 | 13 | 29,484 | 48 | 0 |
| `ostep-cpu-api.pdf` | 15 | 15 | 35,608 | 50 | 0 |
| `ostep-vm-paging.pdf` | 15 | 15 | 34,960 | 53 | 0 |
| `ostep-threads-intro.pdf` | 16 | 16 | 41,407 | 55 | 0 |
| `liec-dc.pdf` | 557 | 557 | 1,174,769 | 1,643 | 0 |
| `liec-digital.pdf` | 516 | 516 | 1,057,984 | 1,409 | 0 |
| `cn-systems-approach.pdf` | 489 | 489 | 1,457,885 | 2,504 | 1 |
| `rp2040-datasheet.pdf` | 615 | 91 | 1,938,952 | 235 | 0 |

These are printed pages, so a citation is the number you would type into a PDF viewer.

## Decisions taken

1. **Whole books, not chapters.** LISC and the networking book only ship as one PDF and
   only ship one subject each, so all of it is indexed. If retrieval on 19 Dec shows
   questions clustering in a few chapters, trim with the `pages` field in
   `data/sources.json` — no code change.
2. **Datasheet is page-ranged.** 91 of 615 pages are indexed: intro and pinouts (9-60),
   a register-cluster sample (195-215), and the electrical specs (583-600). This keeps the
   table-heavy pages without 500 pages of peripheral registers nobody asks about, and it
   keeps the CC BY-ND file unmodified.
3. Datasheet "figure" questions have diagrams that are vector and carry no text of their own.
   The ColSmol page-image retriever finds pages by their picture once its image index is
   built (`src/visual.py`, `scripts/build_visual_index.py`); so far only the four OSTEP
   chapters (59 pages) are indexed, while the datasheet and three other documents remain to
   be built. The rendered cited page still shows the diagram. No OCR: a figure is ranked as
   an image, not quoted as text.
