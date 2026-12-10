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
clickable and scrolling that panel to the page. That is the feature the plan calls "page image
beside the answer"; the renderer is built; the panel lands in week 4 on the chat window
started in week 3.

## Where the window is now (26 Dec)

![The first window, 26 Dec](window-26-dec.png)

The first slice is only the working part: a chat column and a cited-page column. It is not
yet the reference layout, and the gap is worth writing down so the next pass is judged
against the reference rather than against "it runs".

| Reference element | 26 Dec window | Week |
| --- | --- | --- |
| Left nav: Documents, Ask, History, Settings | absent; the window opens straight into the conversation | 4 for Documents, Ask and Settings; 5 for History |
| Two-line greeting: "Ask your PDFs" + one question | absent; the transcript is empty until the first question | 4 |
| Suggestion cards, three sample questions | absent | 4 |
| Recently used documents card, with page counts | only the scope combo, which lists document ids | 4 |
| Source rows with document, page and thumbnail as pills | plain list rows below the transcript; the page image is in the right pane | 4 |
| One rounded composer, scope inside it, send affordance | boxed text area, separate scope combo, blue Ask button | 6 |
| Quiet card on a tinted page, generous spacing | splitters with hard 1 px borders, Qt's default type scale | 4 |
| Answer text with the cited page beside it | done | 3 |

So "started" means the answer path works end to end. The visual shell is the week-4 pass,
and the composer that matches the reference waits for week 6, once the scope and
attachment behaviour stop moving. The page pane is the one deliberate departure: the
reference has no answer pane, and ours keeps it.

