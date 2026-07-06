# FBB style pack: identity notes

Derived from the live site of **Flat Bay Band, Inc. • No'kmaq Village**
(flatbayband.ca, WordPress Twenty Seventeen) using the style-from-website
workflow (`references/style-from-website.md`). Deck *genres* live at the
engine level (`references/deck-anatomies.md`); this file carries identity
only.

## Design tokens

| Token | Value | Use |
|---|---|---|
| paper | `#ffffff` | slide background |
| ink | `#333333` | body text |
| ink-deep | `#222222` | headings, links, rules, `.key` underline |
| ink-soft | `#767676` | eyebrow, subheads, chrome |
| rule | `#dddddd` | hairline dividers |
| wash | `#fafafa` | code blocks, blockquote background |

The palette is deliberately **monochrome**: the site carries identity
through type, the bullet separator, Mi'kmaq content, and double-curve
motifs, not color. Do not introduce accent colors; if FBB adopts brand
colors later, they belong here as a token change, not ad-hoc in decks.

**Type:** Libre Franklin throughout (the site's face). Weight 800 for
headings (the site's title weight), 300 for large display text (title
slides, section dividers), 600 for the eyebrow, 400 for body.

## Conventions (binding in FBB-styled decks)

- **Bullet separator** `•` in title-line contexts, matching the site's own
  usage: `Flat Bay Band, Inc. • No'kmaq Village`, `Ewipkek • Calm Waters`.
- **Protected terms**: never re-spell, re-hyphenate, or line-break:
  *No'kmaq Village*, *Ewipkek*, *Bay St. George Powwow*, *NARMN*.
- **Mi'kmaq / Mi'kmaw orthography** (Francis-Smith) is cultural-review
  territory, not lint territory: both forms are valid in different
  grammatical contexts. When unsure of a Mi'kmaq term, leave a
  `[CULTURAL REVIEW NEEDED: …]` placeholder rather than guess; this is
  the same rule the fbb-doc-coauthoring skill applies.
- **No invented numbers.** Use facts from FBB's public materials
  (established 1971, renamed No'kmaq Village 2012, three communities
  governed, ~10,000 powwow visitors) or leave `[NEEDS SOURCING]`.
- **Em-dashes are allowed.** FBB's own materials use them; do not
  import another pack's ban.
- **Community-led framing.** Lead with FBB's self-determined work; avoid
  phrasing that casts the community as a passive recipient.
- **Personal contact details stay out of decks.** The site publishes a
  staff directory; decks use only the general contact
  (`info@flatbayband.ca`) unless the user explicitly supplies names.
- **No FBB imagery bundled.** The logo and double-curve motifs are FBB's
  cultural property; reference them by URL only when the deck owner has
  the right to use them.

## Filename-collision warning

This pack's `theme.scss` / `_quarto.yml` intentionally mirror the names
used by Quarto website projects. If a deck folder accidentally contains a
*website's* `_quarto.yml`, the render produces a web page (`to: html`,
navbar-link warnings) instead of slides; check the render log says
`to: revealjs`.

## Verified / unverified against live Quarto

This theme was authored in a sandbox without a Quarto install. Per the
unverified-theme handoff rule (SKILL.md Step 3): on first use, render
locally and check the one-minute list: title-slide weight (300), heading
weight (800), `.center` alignment, link underline, code-block wash,
blockquote spine.
