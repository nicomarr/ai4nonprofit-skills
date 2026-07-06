# Deck anatomies (engine reference)

Genre-level arcs and reveal.js mechanics, independent of any visual/voice
style. The active style pack (see `styles/`) supplies identity: palette,
typography, word budgets, copy conventions, and copy-paste layouts. Anatomy
is *genre*; style is *identity*, an fbb-styled board deck follows the
board arc below in the fbb pack's voice.

## Teaching decks

### Deck anatomy

A standard lesson: **10–20 slides (~15 for ~20 min)**, following this arc:

1. **Title slide**: YAML frontmatter (`title`, `subtitle: "**Lesson N**"`,
   `date`, `author`).
2. **Recap of Last Lecture** `{.smaller}`: two columns; text left, code/image
   right.
3. **Roadmap** `{.smaller}`: vertical course timeline, current lesson marked
   `.active` (template in the pack, e.g.
   `styles/default/roadmap-timeline.qmd`).
4. **Today's Learning Objectives**: `::: {.incremental}` build list (~3
   items). No image, no `{.smaller}`.
5. **Body slides** `{.smaller}`: one idea per slide; columns for text +
   visual.
6. **Hands-On Session** `{.smaller .center}`: links to exercises (Colab
   badge).
7. **Additional Resources** `{.smaller}`: flat list of links.
8. **Questions?**: text + image columns.
9. **Closing** `{.center}`: feedback prompt + QR, with `::: {.footer}`.

Treat this as a default skeleton, not a rule.

### Anti-patterns (teaching)

- Walls of text: split or trim (the pack's word budgets are enforced by the
  linter).
- Plain bullets with no emphasis on the key term.
- Missing speaker notes.
- Callout blocks (`::: {.callout-note}`): these are for websites, not slides.
  Use columns, blockquotes, or bold text instead.

## Board-meeting decks

### Deck anatomy

Slide count driven by the agenda. A typical quarterly meeting: **15–20 slides**.

1. **Agenda** `{.smaller}`: two columns: numbered items (left), votes/notes
   (right, blockquote).
2. **Opening & quorum** `{.smaller}`: attendance checkboxes, quorum count,
   minutes status.
3. **Numbered items** `{.smaller}`: one or more slides per item, left-label
   column layout. Vote items split: context slide + resolution slide.
4. **Action items** `{.smaller}`: checkbox list, next meeting date.
5. **Closing** `{.center .smaller}`: chair's name and title.

### Frontmatter shape

```yaml
title: "Organisation Name"
subtitle: "_Q2 2026 Board Meeting_"
date: 2026-06-29
date-format: "MMMM D, YYYY"
author: "Chair Name"
format:
  revealjs:
    embed-resources: true
    link-external-newwindow: true
    footer: "Org Name -- Meeting Name -- Date"
    theme: default   # or [default, ../path/to/pack theme.scss]
```

Key differences from teaching: `title` = org name, `subtitle` = meeting name
(italic, not bold lesson number), `embed-resources: true`, custom `footer`.

### Recurring patterns

- **Left-label columns** (20–30% / 70–80%): narrow left carries labels
  ("**Vote required**", "*(no vote)*", "*(discussion)*"); wide right carries
  content in blockquote.
- **Blockquotes** for formal content: resolutions, statements, key facts.
- **Checkboxes** for attendance and vote tallies.
- **Vote/resolution split**: context slide (background, rationale) +
  resolution slide (formal text + roll-call vote).
- **Resolution slides**: 60/40 columns; resolution in blockquote (left),
  roll-call (right). Recusals: `~~Name~~ *(recused: reason)*`.
- **Speaker notes** guide the chair through procedure; even more important
  than in teaching decks.
- **`{.smaller}`** on every content slide.
- **`{.center}`** only on closing.
- **Numbered items** use hierarchical scheme (2a, 2b, 3c) matching the agenda.
- **Heading annotations**: `*(vote)*`, `*(discussion)*` signal purpose.

### Anti-patterns (board meetings)

- Teaching-deck patterns: roadmap timelines, learning objectives, recap slides,
  incremental reveal lists.
- Parliamentary overkill: "Moved by ___ / Seconded by ___" is too heavy for
  small nonprofit boards. Use **RESOLVED** blockquote + roll-call checklist.
- Blank-line placeholders (`___`): use `[Director Name]` or `[Date TBD]`.
- Callout blocks: use blockquotes instead.
- Informal tone: keep language precise and professional.
- Missing speaker notes: every slide needs procedural guidance.

## Other deck types

For conference talks, project updates, pitches: lean on the shared patterns
below plus the active pack's identity, and ask the user about their intended
arc.

## Shared reveal.js patterns (all styles)

- **`{.smaller}`** on most content headings.
- **`{.center}`** for closing / section slides.
- **Columns**: `:::: {.columns}` + `::: {.column width="NN%"}`. Thin spacer
  (`width="3%"` or `5%"`) between halves.
- **Speaker notes** (`::: {.notes}`) on most slides.
- **`::: {.incremental}`** for click-to-reveal lists.
- **Code highlighting**: `` ```{.python code-line-numbers="3-5"} `` with
  italic caption.
- **Footer override**: `::: {.footer}` on a slide replaces the global footer.
- **Images** under `assets/`, referenced with `{width="..."}`.
