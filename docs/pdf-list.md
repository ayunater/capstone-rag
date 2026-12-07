# PDF list

Goal: 5 to 10 documents, a few hundred pages of the useful parts, mixing plain text,
tables and figures. Everything here is free to use; the licence column is what goes into
the report's references.

PDFs live in `data/pdfs/` and are **not committed** (git-ignored). This file is committed,
so it doubles as the bibliography.

## Documents

| # | Document | File | Pages | Licence | Role in the test set | Status |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | OSTEP, Ch. 4 "The Abstraction: The Process" | `ostep-cpu-intro.pdf` | 13 | Free PDF, © Arpaci-Dusseau | text questions, definitions, one figure | added |
| 2 | RP2040 Datasheet | `rp2040-datasheet.pdf` | 615 | CC BY-ND 4.0 | table + figure questions: pinouts, register maps, electrical specs | added |
| 3 | OSTEP, Ch. 5 "Interlude: Process API" | `ostep-cpu-api.pdf` | ~13 | Free PDF, © Arpaci-Dusseau | text + code questions | planned |
| 4 | OSTEP, Ch. 18 "Paging" | `ostep-vm-paging.pdf` | ~20 | Free PDF, © Arpaci-Dusseau | worked examples, small tables | planned |
| 5 | OSTEP, Ch. 26 "Concurrency: An Introduction" | `ostep-threads-intro.pdf` | ~15 | Free PDF, © Arpaci-Dusseau | text questions, diagrams | planned |
| 6 | Lessons In Electric Circuits, Vol. I (DC) | `liec-dc.pdf` | ~500 | CC BY | circuit diagrams, formulas, worked examples | planned |
| 7 | Lessons In Electric Circuits, Vol. IV (Digital) | `liec-digital.pdf` | ~400 | CC BY | diagrams, truth tables | planned |
| 8 | Computer Networks: A Systems Approach, v6.1 | `cn-systems-approach.pdf` | ~700 | CC BY 4.0 | protocol questions, layered diagrams | planned |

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

## Measured so far

`python -m src.loader data/pdfs/<file>.pdf --pages 1 --chars 300` verifies these:

| File | Pages | Characters | Empty pages | Notes |
| --- | --- | --- | --- | --- |
| `ostep-cpu-intro.pdf` | 13 | 29,484 | 0 | page headers put the chapter title + page number on line 1 (harmless, but chunking should not treat them as content) |
| `rp2040-datasheet.pdf` | 615 | 1,938,952 | 0 | only 5 pages carry raster images — the block diagrams and pinouts are **vector**, so text search cannot answer "what does figure 3 show" |

## Open decisions

1. **Whole books vs chapters.** LISC volumes and the networking book only ship as one big
   PDF, so indexing them whole means ~1,600 extra pages. Options: index a page range per
   document (a small config field), or keep only the chapters you actually ask questions
   about. Decide by 9 Dec, before the embedder is built.
2. **How much of the datasheet.** Chapter starts: 1 Introduction p9, 2 System Description
   p15, 3 PIO p303, 4 Peripherals p374, 5 Electrical and Mechanical p583, Appendix A p601.
   Chapters 1 to 3 are pages 9 to 373; chapter 5 (p583 to 600) is the table-dense
   electrical-spec section and is worth including even though it is short.
3. Datasheet "figure" questions will need the page-image retriever in January, because the
   diagrams have no text layer of their own. Keep 2 or 3 of those questions aside for it.
