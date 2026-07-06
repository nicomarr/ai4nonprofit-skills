# Website page anatomies (engine reference)

Genre-level page shapes and Quarto website mechanics, independent of any
visual/voice style. The active style pack (see `styles/`) supplies
identity: palette, typography, copy conventions, component markup. Anatomy
is *genre*; style is *identity*.

## Page genres

### Home / landing
Hero (identity-specific: often a raw `{=html}` block) followed by short
`##` section summaries, each ending in an arrow link to its full page
(`[See what we do →](what-we-do.qmd)`). The home page carries the site's
one-line description in frontmatter (`description:`) for meta/SEO.

### About
Mission first, then governance/credibility material, then people, then
how to support/verify. Long verbatim material (bylaws, policies) goes in
collapsed folds (plain-language summary + exact text), not walls of text
and not paraphrase; credibility comes from the exact words being one
click away.

### Programs / services ("What we do")
Short framing intro (no heading), then one `##` section per area.
Concrete lists beat adjectives; link out to public artifacts (repos,
materials) rather than describing them.

### Contact
Short: how to reach, expectation-setting, registered/postal address.
One published contact channel, stated once.

## Quarto website mechanics (all styles)

- **Project**: `_quarto.yml` with `project: type: website`, `output-dir`
  (default `_site`), site `title`, `navbar`, `page-footer`, and a single
  `format: html` block carrying the theme and fonts.
- **Internal links**: use `.qmd`-relative links (`[About](about.qmd)`);
  Quarto rewrites them to `.html` at render time and they stay valid in
  `quarto preview`.
- **Frontmatter**: `pagetitle:` sets the exact browser-tab title
  (compound titles per the pack's separator convention); `title:` also
  renders an on-page H1; packs that omit page H1s use `pagetitle:` only.
- **Generated files**: `search.json`, `site_libs/`, and everything under
  the output dir are render artifacts. Never hand-edit; never commit
  stale copies next to the sources.
- **New page checklist**: create `page.qmd` with frontmatter → add the
  navbar entry in `_quarto.yml` → cross-link from related pages →
  `quarto render` → verify.
