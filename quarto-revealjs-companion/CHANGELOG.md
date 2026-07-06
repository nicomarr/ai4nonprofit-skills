# Changelog

All notable changes to the **quarto-revealjs-companion** skill.
Format follows [Keep a Changelog](https://keepachangelog.com/); issue
numbers refer to the curated design records in `issues/`.

## [1.0.0], 2026-07-06

Initial public release. The engine (workflow, linter, verification
pipeline, style-pack architecture) is derived from a privately developed
skill lineage: eighteen recorded design iterations across four minor
releases, 80+ tests, and live render shakedowns against real Quarto. Five
of those design records ship in `issues/` as a curated subset.

### Added (relative to the private lineage)

- **`styles/fbb/` pack**: Flat Bay Band, Inc. • No'kmaq Village
  (flatbayband.ca): faithful monochrome palette, Libre Franklin, hero
  title anatomy, binding conventions (protected Mi'kmaq terms, bullet
  separator, no invented numbers, cultural-review placeholders). No FBB
  imagery is bundled; colors and type only.
- **Style-from-website workflow** (`references/style-from-website.md` +
  `scripts/extract_site_style.py` + tests): derive a style pack from any
  organisation's existing website, token inventory, interpretation
  guidance, convention harvesting, verification. The fbb pack is the
  worked example.
- MIT license (repository-level); engine-purity test now also guards the
  public tree against personal identifiers.

### Known limitations

- The fbb `theme.scss` was authored where Quarto never compiled it, the
  unverified-theme handoff rule applies on first render (checklist in
  `styles/fbb/style.md`).
- `references/quarto-checksums.json` ships populated for Quarto 1.7.31
  and 1.9.38; top up as new stable releases appear.
