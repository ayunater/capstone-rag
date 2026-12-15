# Third-party documents and licences

The project's own source code is licensed under the MIT License (see `LICENSE`). The PDFs
in the demo corpus keep their own terms; the project licence does not override them.

| Document | Files | Licence / terms | Official source | Bundled in the installer? |
| --- | --- | --- | --- | --- |
| OSTEP: Operating Systems: Three Easy Pieces, ch. 4, 5, 18, 26 — Arpaci-Dusseau & Arpaci-Dusseau | `ostep-cpu-intro.pdf`, `ostep-cpu-api.pdf`, `ostep-vm-paging.pdf`, `ostep-threads-intro.pdf` | © Arpaci-Dusseau. Free PDF chapters, not open source: the preface says "free" does not mean open source, and asks readers to link to the chapters instead of making local copies. | <https://pages.cs.wisc.edu/~remzi/OSTEP/> | **No.** `data/sources.json` marks these `"bundle": false`; their PDFs, chunks and vectors are left out of the packaged app. `scripts/fetch_ostep.py` downloads them for a local source checkout, or download from the official site and add them on the Documents page. |
| Lessons In Electric Circuits, Vol. I (DC) and Vol. IV (Digital) — Tony R. Kuphaldt | `liec-dc.pdf`, `liec-digital.pdf` | CC BY (full licence text is in the book's appendix A-3, "CC BY License"; moved from the Design Science License in 2021) | <https://www.ibiblio.org/kuphaldt/electricCircuits/> | Yes, unmodified |
| Computer Networks: A Systems Approach, v6.1 — Peterson & Davie | `cn-systems-approach.pdf` | CC BY 4.0 | <https://github.com/SystemsApproach/book/releases> (the `book.pdf` asset of release v6.1) | Yes, unmodified |
| RP2040 Datasheet — Raspberry Pi Ltd | `rp2040-datasheet.pdf` | CC BY-ND 4.0; shipped unmodified, so pages are selected for indexing in `data/sources.json` rather than trimmed from the file | <https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf> | Yes, unmodified |

## Derived index files

Chunk files (`index/chunks/*.jsonl`) and vectors (`index/vectors/*.npz`) derived from the
OSTEP chapters are not redistributed either. They are git-ignored, rebuilt locally only when
the chapters are present, and excluded from the packaged app. During development the local
index still contains all eight documents so the evaluation sheet can be run.

## Python packages and front-end libraries

The Python runtime dependencies are listed in `requirements.txt` and pinned transitively in
`requirements.lock.txt` (PyMuPDF, NumPy, pywebview, python-dotenv, and their dependencies);
the React/Vite build in `web/package-lock.json` includes the front-end packages. Each keeps
its own licence as recorded by its package metadata.
