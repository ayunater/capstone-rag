# UI reference: what to borrow

![Stratify web app](ui/reference-stratify.png)

Screenshot of the Stratify web app (<https://stratify.com>), kept as a layout reference for the
end-of-December UI work. Reference only: no assets, fonts, icons or copy are reused, and the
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
beside the answer"; the renderer is built; the panel lands in week 4, and the chat surface
follows in week 6.
