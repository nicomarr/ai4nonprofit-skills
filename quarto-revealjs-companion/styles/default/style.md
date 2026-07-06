# Style pack: default

The original house style, the identity layer for decks in this pack. Deck
arcs (teaching, board meeting) live in the engine reference
`references/deck-anatomies.md`; this file covers how decks in this style
look, sound, and are budgeted.

## Pack contents

- `style.md`: this file.
- `layouts.qmd`: copy-paste-ready slide layouts (columns, code, images,
  quotes). Read it before drafting.
- `roadmap-timeline.qmd`: the vertical course-timeline slide for teaching
  decks (`.active` marks the current lesson).
- `_quarto.yml`: project template (theme, footer, execution defaults).
- `examples/`: two complete reference decks:
  - Teaching: `examples/example-lesson-api-and-jupyter.qmd`
  - Board meeting: `examples/example-board-meeting.qmd`
- `lint.json`: word-budget thresholds for `lint_qmd.py --style-config`.

## Visual identity

- Quarto's stock `default` reveal.js theme, no custom SCSS.
- Emphasis carries the load: **bold key terms** in every bullet.
- **Emoji** sparingly as visual anchors.
- Images under `assets/`, sized with `{width="..."}`.

## Voice

- Compact and instructional; one idea per slide.
- Every bullet leads with or contains a **bolded key term**.
- Speaker notes on most slides carry what the slide doesn't say.

## Word budgets (enforced by lint.json)

- ~40–50 visible words per normal slide; up to ~100 with `{.smaller}`;
  hard ceiling ~130.
- If a slide needs two ideas, split it.
