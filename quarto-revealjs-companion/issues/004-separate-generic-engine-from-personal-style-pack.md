# Decouple the generic co-authoring engine from the personal house-style pack

**Labels:** `refactor`, `architecture`, `priority: high`
**Affects:** `SKILL.md`, `references/user-style.md`, `assets/templates/*`, `assets/examples/*`, `README.md`

## Problem

Personal style is interleaved with generic Quarto mechanics throughout the skill:

- `assets/templates/layouts.qmd` hard-codes the original author's name in the frontmatter template and says the gallery matches that author's course decks.
- Word-count thresholds in `lint_qmd.py` are "derived from the user's existing decks."
- SKILL.md's "House style" section, the teaching/board deck anatomies, and both example decks encode one author's conventions.

The README describes distribution as a `.skill` file ("Install it via Cowork's skill installer"), i.e. reuse is an explicit goal — but today anyone else installing it inherits another person's name, footer, colour choices, and deck anatomy with no seam to swap them out. It also prevents the original author from maintaining multiple styles (personal vs. organisational) without forking the whole skill.

## Proposed solution

1. **Introduce a "style pack" convention.** A style pack is a directory:
   ```
   styles/<pack-name>/
   ├── style.md          # conventions cheat sheet (today's user-style.md)
   ├── layouts.qmd       # layout gallery for this style
   ├── examples/         # complete reference decks
   └── lint.json         # optional linter overrides, e.g.:
                         #   {"max_words": 50, "smaller_max_words": 100,
                         #    "hard_max_words": 130}
   ```
2. **Move current content into an author-named pack** (or `styles/default/`), replacing hard-coded names in templates with `[Author Name]` placeholders resolved from the pack.
3. **SKILL.md becomes engine-only.** The workflow steps, verification loop, and shared reveal.js mechanics stay; the "House style" section is replaced by: "Load the active style pack (see `styles/`); if more than one exists, ask the user which to use."
4. **Linter reads pack overrides.** `lint_qmd.py` gains `--style-config styles/<pack>/lint.json`; the module-level constants become defaults, not the only source of thresholds. Keep the implementation stdlib-only (`json` module) to preserve the dependency-free property.

## Pros / trade-offs considered

- Makes the skill genuinely shareable and multi-tenant; style updates no longer risk breaking engine logic.
- One-time migration cost and slightly deeper directory tree; mitigated by keeping a single pack the default so behaviour is unchanged for the current user.

## Acceptance criteria

- [ ] All personal identifiers live under `styles/<pack>/`; grep for the author name in engine files returns nothing.
- [ ] SKILL.md contains no style-specific numbers or anatomies — only the instruction to load the pack.
- [ ] `lint_qmd.py --style-config` works and is tested; defaults unchanged when the flag is absent.
- [ ] README documents how to create a new style pack in ≤ 10 lines.

---

**Resolution (v0.3.0):** implemented per the proposal, with two refinements:
(1) deck anatomies were extracted to an engine-level
`references/deck-anatomies.md` rather than living in any pack — anatomy is
genre, style is identity, and packs stay orthogonal to deck types;
(2) `lint.json` replaced the proposed `--style-config` JSON shape with a
typed `Thresholds` loader (unknown keys ignored for forward compatibility).
Shipped with two packs: `default` (the relocated house style) and a second
pack derived from a partner organisation's website theme — the derivation
process later generalised into `references/style-from-website.md`. The no-personal-identifiers
acceptance criterion is enforced as a test
(`tests/test_style_packs.py::TestEngineStyleSeparation`); the README license
line is exempt as ownership rather than style.
