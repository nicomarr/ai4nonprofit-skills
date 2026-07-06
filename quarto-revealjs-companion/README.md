# quarto-revealjs-companion

An Agent Skill for co-authoring Quarto reveal.js presentations (`.qmd`)
conversationally: one or a few slides at a time, with style-pack
enforcement, linting, and optional visual verification. Supports
**teaching decks**, **board-meeting decks**, and other presentation
types. For what this skill does and who it is for, see the
[repository README](../README.md); this file documents the folder for
people who run, test, fork, or extend it.

Bundled style packs: a generic `default`, and `fbb`, derived from the
live website of Flat Bay Band, Inc. (No'kmaq Village) as the worked
example of the **style-from-website** workflow, which lets any
organisation inherit its own site's look
(`references/style-from-website.md`).

## How it works

The agent drafts incrementally and asks for feedback often; it always
outputs `.qmd`, never rendered HTML. You run `quarto preview` and watch
the deck take shape. A dependency-free linter flags overlong slides,
unbalanced fences and divs, broken links, and missing images after each
change. In sandboxed agent environments the skill can additionally
install Quarto (checksum verified), render, and screenshot slides for
spot-checking; where that is impossible it falls back to a browser-free
structural check (see `references/sandbox-verification.md`).

## Layout

```
quarto-revealjs-companion/
├── SKILL.md                              # skill prompt (loaded by the agent)
├── README.md
├── CHANGELOG.md                          # release notes per version
├── references/
│   ├── deck-anatomies.md                 # deck arcs + shared patterns (engine)
│   ├── style-from-website.md             # derive a pack from a live site
│   ├── sandbox-verification.md           # render + screenshot setup guide
│   └── quarto-checksums.json             # known-good tarball digests
├── styles/                               # style packs: identity per directory
│   ├── default/                          # generic starting pack
│   │   ├── style.md                      # identity contract
│   │   ├── layouts.qmd                   # slide layout gallery
│   │   ├── roadmap-timeline.qmd          # course-timeline slide + CSS
│   │   ├── _quarto.yml                   # project template
│   │   ├── lint.json                     # word-budget thresholds
│   │   └── examples/                     # full teaching + board decks
│   └── fbb/                              # Flat Bay Band, Inc. • No'kmaq Village
│       ├── style.md                      # identity + binding conventions
│       ├── theme.scss                    # reveal.js theme (site tokens)
│       ├── layouts.qmd                   # hero title + content layouts
│       ├── _quarto.yml                   # project template (theme + fonts)
│       └── lint.json                     # word-budget thresholds
├── scripts/
│   ├── lint_qmd.py                       # dependency-free linter
│   ├── extract_site_style.py             # design-token inventory (style-from-website)
│   └── sandbox_verification.py           # bootstrap + render + screenshot pipeline
├── issues/                               # selected design-decision records
└── tests/                                # pytest suites
```

## Using the linter

```bash
python scripts/lint_qmd.py deck.qmd                    # human-readable report
python scripts/lint_qmd.py deck.qmd --json             # machine-readable output
python scripts/lint_qmd.py deck.qmd --slides 5-7       # scope findings to slides 5..7
python scripts/lint_qmd.py deck.qmd --style-config styles/fbb/lint.json
```

Exit code is non-zero when any ERROR-level finding is present.

## Running tests

```bash
python -m pytest quarto-revealjs-companion/tests -q   # from anywhere
./run_tests.sh                # both skills, from the repo root
```

Run each skill's suite in its own pytest process: the sibling
skills mirror each other's module names by design, so a single
combined invocation collides on imports.

Sandbox-dependent tests skip automatically when prerequisites are
missing (no Quarto tarball, blocked network, and so on). Eval cases for
the prompt layer are not bundled; the repository README's skill-creator
section covers generating and running your own.

## Creating a style pack

A pack is a directory under `styles/`; the directory name is the pack
name. Copy `styles/default/`, then rewrite `style.md` with the new
identity (palette, typography, voice, conventions; deck arcs stay in
`references/deck-anatomies.md`), replace `layouts.qmd`, adjust
`lint.json`, and add a `theme.scss` and `_quarto.yml` if the style needs
its own theme or fonts. To derive a pack from an organisation's existing
website, follow `references/style-from-website.md`. The agent discovers
packs automatically and offers them at the start of each session.

## Installing the skill

Package this folder as a `.skill` archive and load it into your agent
runtime; see "Installing a skill" in the
[repository README](../README.md). Users of CLI agents can install
directly from GitHub instead:

```bash
npx skills add https://github.com/nicomarr/ai4nonprofit-skills --skill quarto-revealjs-companion
```

## Provenance and license

Derived from a privately developed and tested skill lineage (18 recorded
design iterations; `issues/` preserves a curated subset). MIT, see the
repository [LICENSE](../LICENSE).
