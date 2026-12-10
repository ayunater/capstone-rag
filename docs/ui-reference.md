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
beside the answer"; the renderer and the panel are built; making the `[n]` markers in the
answer clickable is still to come.

## Where the window is now (26 Dec)

![First screen: greeting, indexed documents and three questions from the sheet](window-empty-26-dec.png)

![A real answer: source rows with page pills and thumbnails, cited page beside it](window-26-dec.png)

The first visual pass landed with the working window, not after it. What is there now and
what the reference still has that we do not:

| Reference element | 26 Dec window | Next |
| --- | --- | --- |
| Left nav: Documents, Ask, History, Settings | present, with Ask selected; the other three open a short placeholder page | week 4 fills all three |
| Two-line greeting: "Ask your PDFs" + one question | present | — |
| Suggestion cards, three sample questions | present; each is a real question from `data/questions.jsonl`, one per tag, and clicking one sets the scope | — |
| Recently used documents card, with page counts | "Indexed documents": count and the first three ids with page counts, in index order, not recency | week 4, once the library tracks opens |
| Source rows with document, page and thumbnail as pills | present: marker, document, page pill, green `image` pill once the render lands, 34×44 thumbnail | clickable `[n]` markers in the answer text, week 4 |
| One rounded composer, scope inside it, send affordance | rounded composer, but the scope is still a separate combo and Ask is a text button | week 6, once typing `@doc` replaces the combo |
| Quiet card on a tinted page, generous spacing | adopted: one white card on `#eef1f5`, 14 px radii, hairline borders, one accent | — |
| Answer text with the cited page beside it | done | — |

Two things the screenshots hide: the source panel scrolls after three rows, and the page
pane is taller than the conversation card while a page is shown. Both are fine on a 1260×820
window and need a HiDPI check later.

The gap is narrower than it was, but it is still a gap: the nav destinations are placeholders,
history does not exist, and the composer is the last thing that should change, once scope
behaviour has settled. Week 4 replaces the three placeholder pages; week 6 replaces the
composer.


