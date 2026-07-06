# Changelog

All notable changes to the **quarto-website-companion** skill.
Format follows [Keep a Changelog](https://keepachangelog.com/).

## [1.0.0], 2026-07-06

Initial public release. Sibling of quarto-revealjs-companion; the engine is
derived from the same privately developed lineage (copy-conventions
linter, render → screenshot → verify pipeline, checksum-gated bootstrap,
style packs).

### Added (relative to the private lineage)

- **`styles/fbb/` pack**: flatbayband.ca: derived monochrome theme,
  project config, and three excerpt-length example pages (home, about,
  contact) as the acid-test fixture, they must lint clean under the pack's own
  `lint.json`. Conventions: protected Mi'kmaq terms (*No'kmaq Village*,
  *Ewipkek*, *Bay St. George Powwow*, *NARMN*) and a single published
  contact address (`info@flatbayband.ca`). The live site's personal-email
  staff directory and street addresses are deliberately omitted from
  the contact fixture. No
  FBB imagery is bundled.
- **Style-from-website workflow** (`references/style-from-website.md` +
  `scripts/extract_site_style.py` + tests), shared with the slides skill.
- **`references/deploy.md`**: provider-neutral deploy checklists
  (Netlify drag-and-drop, Cloudflare Direct Upload incl. the
  cache-purge step, and a note on Quarto sites alongside CMS-hosted
  organisations), replacing the private lineage's single-provider note.
- MIT license (repository-level).

### Known limitations

- The fbb `theme.scss` was authored where Quarto never compiled it, on
  first use, render the bundled examples and check the list in
  `styles/fbb/style.md`.
- A full `quarto render` shakedown of the bundled examples on a real
  Quarto install has not yet been recorded; the fixtures are verified by
  the linter and structural checks.
- `references/quarto-checksums.json` ships populated for Quarto 1.7.31
  and 1.9.38; top up as new stable releases appear.
