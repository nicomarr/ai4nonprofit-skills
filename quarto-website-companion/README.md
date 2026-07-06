# quarto-website-companion

An Agent Skill for co-authoring **Quarto website content**: new pages,
page edits, and small sites, drafted incrementally, checked by a binding
copy-conventions linter, and verified against real renders. Sibling of
**quarto-revealjs-companion** (slides); the Quarto bootstrap, checksum
gating, and check-env machinery are shared by adaptation. For what this
skill does and who it is for, see the [repository README](../README.md);
this file documents the folder for people who run, test, fork, or extend
it.

Bundled style packs: a convention-light `default`, and `fbb`, derived
from the live website of Flat Bay Band, Inc. (No'kmaq Village) as the
worked example of the **style-from-website** workflow, which lets any
organisation inherit its own site's look
(`references/style-from-website.md`).

## Layout

```
quarto-website-companion/
├── SKILL.md                              # the workflow (4 steps + style packs)
├── README.md
├── CHANGELOG.md
├── references/
│   ├── site-anatomies.md                 # page genres + Quarto site mechanics
│   ├── style-from-website.md             # derive a pack from a live site
│   ├── deploy.md                         # manual deploy checklists (Netlify, Cloudflare)
│   ├── sandbox-verification.md           # env setup + verify loop
│   └── quarto-checksums.json             # known-good tarball digests
├── scripts/
│   ├── lint_website.py                   # copy-conventions + structure linter
│   ├── extract_site_style.py             # design-token inventory (style-from-website)
│   └── sandbox_verification.py           # bootstrap/render/screenshot/verify-page
├── styles/
│   ├── default/                          # convention-light starting pack
│   └── fbb/                              # flatbayband.ca: derived theme, config,
│       └── examples/                     #   three excerpt example pages
└── tests/                                # pytest suites (run from any directory)
```

## The linter

Copy conventions are the heart of website house style, and most are
mechanical, so they are enforced, not remembered:

```bash
python scripts/lint_website.py about.qmd --style-config styles/fbb/lint.json
python scripts/lint_website.py --project .   # every page + navbar/generated-file checks
```

Checks: em-dash ban with verbatim-quote exemption, protected terms kept
intact (split/hyphen-drop detection), single published contact address,
title-separator convention, no-H1-on-content-pages rule, heading
hierarchy, fence/div/brace balance, internal link targets, local assets,
navbar hrefs, and stale `search.json` hygiene. Convention checks are
switched on per style pack in its `lint.json`; structural checks always
run. The fbb pack, for example, protects Mi'kmaq terms (*No'kmaq
Village*, *Ewipkek*) from re-spelling and line-breaking and enforces the
single published contact address, while leaving em-dashes alone, because
FBB's own materials use them.

## Verification

`scripts/sandbox_verification.py` (CLI: `check-env`, `bootstrap`,
`setup --sha256`, `screenshot`, `verify-page`): environment probe,
checksum-gated Quarto install, whole-site or per-page renders with the
project as working directory, full-page screenshots, and a browser-free
structural page verifier for environments without Chromium.

## Running tests

```bash
python -m pytest quarto-website-companion/tests -q   # from anywhere
./run_tests.sh                # both skills, from the repo root
```

Run each skill's suite in its own pytest process: the sibling
skills mirror each other's module names by design, so a single
combined invocation collides on imports.

The bundled fbb example pages are themselves a fixture: they must lint
clean under the pack's own conventions, which pins the convention logic
to reality (development caught a real line-wrapped protected term this
way).

## Installing the skill

Package this folder as a `.skill` archive and load it into your agent
runtime; see "Installing a skill" in the
[repository README](../README.md). Users of CLI agents can install
directly from GitHub instead:

```bash
npx skills add https://github.com/nicomarr/ai4nonprofit-skills --skill quarto-website-companion
```

## Provenance and license

Derived from a privately developed and tested skill lineage (see the
sibling slides skill's `issues/` for curated design records). MIT, see
the repository [LICENSE](../LICENSE).
