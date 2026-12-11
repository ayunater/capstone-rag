# UI reference: what to borrow

![Stratify web app](ui/reference-stratify.png)

Screenshot of the Stratify web app (<https://stratify.com>), kept as a layout reference for the
December–January UI work. Reference only: no assets, fonts, icons or copy are reused, and the
finished app should not look like a copy of this.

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

## Where the window is now (28 Dec)

![First screen: greeting, indexed documents and three questions from the sheet](web-empty-26-dec.png)

![A real answer: source rows with page pills and thumbnails, cited page beside it](web-answer-26-dec.png)

![Documents: the upload row and the bundled demo library below it](web-documents-26-dec.png)

![The cited page opened enlarged over the window](web-page-zoom-26-dec.png)

The first visual pass landed with the working window, not after it; the second pass, on 28 Dec,
took the reference's depth rather than only its structure. On 26 Dec the shell moved from
PySide6 to React + Vite in a pywebview/WebView2 window; on 27 Dec that build got the loopback
API and the installer. The reason was iteration cost: CSS made the remaining layout work
cheaper, while the Python pipeline stayed exactly where it was. The Qt window was deleted, not
kept as a second path.

What the second pass changed:

- **Type.** Inter is bundled (`web/public/fonts/`, SIL Open Font License) and served locally,
  so the app does not wait on a CDN or depend on a system font.
- **Depth.** The app fills the window: there is no inset rounded shell, because inside a real
  window that reads as a window drawn inside a window. The columns sit edge to edge with
  hairline rules, and depth comes from the cards and the detached composer. The reference's
  outer frame is its browser, not its app.
- **Greeting.** A display-size line with the key phrase highlighted, not a form label.
- **Bento.** The empty state is a grid: a cream documents card with tag icons and three white
  suggestion cards, each with the tag icon (definition, figure, table).
- **Composer.** Detached from the column, rounded, with its own shadow and an icon send button.
- **Navigation.** Brand mark, a filled **New chat**, icon-led workspace items, the indexed list
  with page counts and a plus, and an on-device status card. The nav still explains itself.

| Reference element | 28 Dec window | Next |
| --- | --- | --- |
| Left nav: Home, New Chat, Saved Files, Settings | brand, New chat, Ask, Documents, History, Settings; Documents is a real page, the other two are still short placeholders | week 4 fills History and Settings |
| Greeting with one question | display greeting with a highlight | — |
| Suggestion cards with one idea each | three real questions from `data/questions.jsonl`, one per tag; clicking sets that PDF's scope and fills the input | — |
| Bento of a large card and small cards | Indexed documents card plus three suggestion cards; cream is reserved for the document card | — |
| Recently viewed files card, with page counts | "Indexed documents": count, the first three ids, page counts, three tag icons; index order, not recency | week 4, once the library tracks opens |
| Every list row carries its state | source rows: marker, document, page pill, green `image` pill once the render lands, 40×52 thumbnail | — |
| Tag icons | definition, figure and table icons on the cards | — |
| Floating composer with scope inside it | detached rounded composer, scope select inside it, icon send | week 6, once typing `@doc` replaces the select |
| Answer text with the cited page beside it | done; `[n]` markers and source rows swap the pane, and the page opens enlarged | — |
| Add a file from the input row | plus in the nav and on the documents card, plus an Add PDF button on Documents; a picked PDF is copied to `index/uploads`, embedded on this machine and listed under **Your PDFs** above the demo library | removal from the window |

Three things the screenshots hide: long conversations scroll inside the work card, the page
pane scrolls a tall page rather than shrinking it, and an upload blocks on embedding (the
spinner is honest about the wait, but there is no percentage). All three need a HiDPI and a
large-file check later.

The gap is narrower than it was, but it is still a gap. History and Settings are placeholders,
there is no conversation history, an uploaded PDF can only be removed from the CLI, the
composer still uses a select rather than `@doc`, and the native WebView2 window has not been
captured — the screenshots are the same build in Edge. The installer is built; running it on a
clean machine is week 5.


