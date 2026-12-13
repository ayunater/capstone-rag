# UI reference: what to borrow

![Stratify web app](ui/reference-stratify.png)

Screenshot of the Stratify web app (<https://stratify.com>), kept as a layout reference for the
Decemberâ€“January UI work. Reference only: no assets, fonts, icons or copy are reused, and the
finished app should not look like a copy of this.

The notes below belong to the 26â€“28 Dec pass, which borrowed Stratify's structure and depth. The
29 Dec pixeloPDF reskin replaced the cream/Inter look with a terminal theme; it keeps the three
zones and the rule that every source row carries its own state.

## What is worth taking

- **Three zones.** Narrow left nav, one wide work column, nothing else. No dashboard tiles and
  no chart furniture.
- **The greeting asks one question.** "How can I help you today?" with a single input below it,
  and the input is the same component inside a conversation.
- **Suggestions instead of empty space.** Two small cards above the task list: a recently
  viewed file and a suggested next action. For us that becomes recently asked PDFs and three
  sample questions drawn from the corpus.
- **Every list row carries its state.** Owner, priority, due, status as small pills on the row
  itself, not in a separate column of badges.
- **Quiet borders.** Hairline outlines, white cards, one accent colour. The screenshot's warm
  cream panel behind "Previously viewed files" is the only filled block on the page.
- **Input with an attachment affordance.** "@ to tag a file or collection" in the placeholder is
  the same idea as our `--doc` scope: the scope lives in the input, not in a settings dialog.

## What does not carry over

- The upgrade banner and "Only 5 AI reports left" counter. Our app has no quota.
- The task board, meetings, task prioritisation. Ours is a question-answering app, not a
  project tool.
- The emoji in the heading and the marketing chips in the top strip.

## Mapping to our app

| Reference element | Ours |
| --- | --- |
| Left nav (Home, New Chat, Saved Files, Settings) | Documents, Ask, History, Settings |
| "Welcome, Sam" heading + question | "Ask your PDFs" heading + question, no name |
| Previously viewed files card | Recently used documents, with page counts |
| Suggested task cards | Three sample questions, one per tag (definition, figure, table) |
| Task rows with pills | Source rows: document, page, and the page-image thumbnail |
| Input placeholder with @ | Input placeholder: "Ask, or type @doc to scope one PDF" |

## Where the page image goes

The reference has no answer pane, so this is the one place we depart: an answer keeps its text
in the main column and the cited page image opens in a side panel, with the `[n]` markers
clickable and the pane swapping to that page. Clicking the page itself opens it enlarged over
the window, because a 300 px column is a preview, not a reading surface. That is the feature
the plan calls "page image beside the answer", and it is built: the renderer, the pane, the
markers and the enlarged view.

## Where the window is now (30 Dec)

![First screen: terminal-style greeting, indexed documents and the sample questions](web-empty-29-dec.png)

![A real answer: cited pages first, retrieved-but-uncited pages marked](web-answer-29-dec.png)

![Documents: upload and remove your own PDF above the bundled demo library](web-documents-29-dec.png)

![Settings: answer model, retrieval depth and the Ollama test](web-settings-29-dec.png)

![The cited page opened enlarged over the window](web-page-zoom-29-dec.png)

The shell moved from PySide6 to React + Vite in a pywebview/WebView2 window on 26 Dec, got the
loopback API and the installer on 27 Dec, and on 29 Dec was reskinned as **pixeloPDF**. The
reason for React was iteration cost: CSS made the remaining layout work cheaper, while the
Python pipeline stayed exactly where it was. The Qt window was deleted, not kept as a second
path.

What the 29 and 30 Dec passes changed:

- **Look.** The window is a terminal: JetBrains Mono for text, Space Mono for headings, a deep
  slate ground, one lime accent, 2px panes whose title sits on the border, a `$` prompt and
  a block cursor. Active edges carry a soft lime glow driven by `--glow-*` tokens; the white
  theme sets them to `none`, and deleting the last block of `styles.css` removes it everywhere.
- **Themes.** `black` is the default; `white` is a high-contrast projector theme. `T` or the
  sidebar chip switches, and the choice is kept in `localStorage`.
- **Citations.** Cited pages come first (`2/5`), and pages that were retrieved but not cited
  carry a `retrieved` pill; an answer with no citations says so.
- **Recent questions.** The empty state lists the last eight questions from `localStorage`, so
  one can be run again after a restart.
- **Uploads.** The Documents page can add and remove a user PDF; removal calls
  `DELETE /api/documents` and leaves the demo library intact.
- **Settings.** A real page: answer model, `top_k`, hybrid ranking, base URL and timeout, a
  read-only embedding model, and **Test Ollama**, which reports installed/missing models and the
  exact `ollama pull` commands. An environment override is labelled instead of pretending a saved
  value won. The enlarged page viewer now keeps the page at its natural size and scrolls.
- **Name and icon.** The window, installer and exe are `pixeloPDF`; the icon is a lime tile with
  a dark page, a pixel `P` and a magnifier over the corner, in `assets/` (SVG, PNG tiles and
  `.ico`). Still a placeholder until the final mark is drawn.

| Reference element | 29 Dec window | Next |
| --- | --- | --- |
| Left nav: Home, New Chat, Saved Files, Settings | brand, New chat, Ask, Documents, History, Settings; Documents and Settings are real pages, History is still a short placeholder | week 4 fills History |
| Greeting with one question | "Ask your PDFs" with a block cursor | â€” |
| Suggestion cards with one idea each | three real questions from `data/questions.jsonl`, one per tag; clicking sets that PDF's scope and fills the input | â€” |
| Bento of a large card and small cards | Indexed documents card, three suggestion cards and a recent-questions panel | â€” |
| Recently viewed files card, with page counts | "Recent questions" from `localStorage`, plus the indexed list in the nav | conversation history |
| Every list row carries its state | source rows: marker, document, page pill, `retrieved`/`image` pills, 40Ã—52 thumbnail | â€” |
| Tag icons | definition, figure and table icons on the cards | â€” |
| Floating composer with scope inside it | detached composer with the scope select inside it | week 6, once typing `@doc` replaces the select |
| Answer text with the cited page beside it | done; `[n]` markers and source rows swap the pane, the page opens at natural size, and a tall page scrolls with the close button pinned | â€” |
| Add a file from the input row | plus in the nav and on the documents card, plus an Add PDF button on Documents; a picked PDF is copied to `index/uploads`, embedded on this machine and listed under **Your PDFs** above the demo library; uploaded rows have a remove button | upload progress and cancel |

Four things the screenshots hide: long conversations scroll inside the work column, a tall page
scrolls inside the enlarged viewer rather than shrinking, an upload blocks on embedding (the
spinner is honest about the wait, but there is no percentage), and the Settings page's Test button
waits on Ollama's `/api/tags`. All four need a HiDPI and a large-file check later.

The gap is narrower than it was, but it is still a gap. History is a placeholder, there is no
conversation history, the composer still uses a select rather than `@doc`, and the native WebView2
window has not been captured â€” the screenshots are the same build in Edge. The installer was last
built before the pixeloPDF rename and needs one rebuild before it matches the
new exe name; running it on a clean machine is week 5.


