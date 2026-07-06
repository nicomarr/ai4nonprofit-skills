---
name: quarto-revealjs-companion
description: >-
  Co-author Quarto reveal.js slide decks (.qmd) incrementally: teaching
  lessons, board meetings, conference talks, project updates, or any deck type.
  Trigger on .qmd files, Quarto presentations, revealjs slides, "my deck",
  "these slides", "a lesson", "board meeting slides", "meeting deck", or any
  request to build, edit, or rework slides, even without the word "Quarto".
license: MIT (see the repository LICENSE file)
---

# Co-authoring Quarto reveal.js presentations

Co-author `.qmd` slide decks **with** the user: small steps, early feedback,
user steers. A perfect deck dumped all at once is worse than two good slides
the user shaped.

## Step 0: Set up Quarto

Before writing any slides, probe the environment (~1 second) so you can
plan the session and set expectations early:

```bash
python -m scripts.sandbox_verification check-env
```

Its report names the workable Quarto install stage and whether screenshots
will exist at all; if they won't, tell the user now (not at slide 5) that
verification will be structural (`verify-html`) plus their own
`quarto preview` for visuals.

Then make Quarto available. Try the automated chain first; network availability varies by
environment, and asking the user to upload a tarball is the **last** resort, not the default:

```bash
python -m scripts.sandbox_verification bootstrap
```

This tries, in order: `quarto` already on `PATH` → download from GitHub
releases (version self-discovered when not pinned; verified against the
release's own `checksums.txt`) → install from PyPI (last automated resort:
it has no wheels and its build fetches the same GitHub asset). It prints
which stage succeeded, or prints exact upload instructions for the user
when all three fail (exit code 3).

Only if the chain fails: ask the user to upload the Linux tarball from
<https://quarto.org/docs/download/> (architecture must match `uname -m`)
**and paste its SHA-256 checksum** from the download page, then run:

```bash
python -m scripts.sandbox_verification setup /path/to/tarball --sha256 <checksum>
```

Verification must pass before extraction; `setup` refuses to extract
without a matching checksum (see `references/sandbox-verification.md`).

Finally, install shot-scraper + Chromium for screenshots (same reference).
The goal is: `quarto render` and `uvx shot-scraper` both work before you
start drafting.

## Step 1: Understand the deck

Pin down essentials using the **multiple-choice question widget**: small
batches, sensible defaults. Skip anything already specified.

### Choose the style pack (first question of the session)

Scan `styles/`: each subdirectory is a style pack (an identity: palette,
typography, voice, copy conventions, layouts). Ask which to use, listing the
packs by name with a one-line description from each pack's `style.md`;
default to `default` if the user has no preference. Skip the question when
only one pack exists, when the user already named one, or when editing an
existing deck whose project config points at a pack theme.

Then **read the chosen pack's `style.md` and `layouts.qmd` before drafting
anything**; copy conventions in a pack are binding. Style is orthogonal to
deck type: any pack can dress any anatomy below.

### Determine deck type

Arcs are engine-level genre knowledge; full details in
`references/deck-anatomies.md`.

- **Teaching / lesson**: pedagogical arc (recap → roadmap → objectives →
  body → hands-on → closing). Example:
  `styles/default/examples/example-lesson-api-and-jupyter.qmd`.
- **Board meeting**: governance arc (agenda → opening/quorum → numbered
  items with votes → action items → closing). Example:
  `styles/default/examples/example-board-meeting.qmd`.
- **Other** (conference talk, project update, pitch): ask about the intended
  arc.

### Essentials for any new deck

- **New vs. existing**: if existing, read the `.qmd` first; mirror its
  frontmatter, structure, and tone.
- **Audience**: who and what background.
- **Must-include content**: specific data, decisions, code, links.

### Additional by type

**Teaching**: lecture length (default ~20 min), whole-session length,
hands-on exercise after lecture, prior-lesson context (previous `.qmd`,
transcripts, exercise notebooks); invite the user to share those, and
flag the recap if they are unavailable.

**Board meeting**: meeting name & cadence, agenda items (which require a
vote), prior meeting's deck if available.

### Outline first

Propose slide titles and get a thumbs-up before writing bodies. Heuristic:
~1 slide per minute of presentation time.

## Step 2: Draft in small increments

Write **one slide or a few related slides**, then pause for feedback.

- Match the active style pack; its `style.md` is the identity contract;
  deck arcs live in `references/deck-anatomies.md`.
- Pull layouts from the pack's `layouts.qmd` (e.g.
  `styles/default/layouts.qmd`, `styles/fbb/layouts.qmd`).
- Keep visible text inside the pack's word budgets (lint with
  `--style-config styles/<pack>/lint.json`).
- Add `::: {.notes}` speaker notes by default.

Show slides inline, ask a specific question ("Does this density feel right?"),
then wait.

## Step 3: Render and verify

After writing or editing slides, verify **only what changed**: the loop
runs many times per session, so keep each iteration proportional to the
edit, not the deck:

1. **Lint**: catch structural issues before rendering. Scope to the slides
   you just touched:
   ```bash
   python scripts/lint_qmd.py path/to/deck.qmd --slides 5-7
   # or: --since-line 120   (findings from line 120 onward)
   ```
   Treat ERRORs as must-fix, WARNINGs as look-and-decide. Surface findings
   to the user. Run an unscoped full-deck lint at milestones (all outline
   slides drafted; final sign-off).

2. **Render**: produce the HTML. Render in the deck's own directory so the
   project `_quarto.yml` and relative `assets/` paths resolve exactly as
   they do for the user's `quarto preview`:
   ```bash
   quarto render path/to/deck.qmd --to revealjs
   ```

3. **Screenshot only the slides you just wrote or changed**: typically 1–3
   images per iteration:
   ```bash
   uvx shot-scraper path/to/deck.html \
     --javascript "Reveal.slide(N)" --wait 1000 -o slide-N.png
   ```
   Linter slide *N* corresponds to `Reveal.slide(N)` when the deck has a
   frontmatter `title:` (the title becomes reveal slide 0); title-less
   decks are offset by one; see the numbering note in
   `references/sandbox-verification.md`. Do not re-screenshot slides
   already verified unless you edited them or a
   shared element (CSS, frontmatter, `_quarto.yml`) changed. Run a full-deck
   sweep at most twice per session: once when all outline slides are
   drafted, once at final sign-off. See
   `references/sandbox-verification.md` for the screenshot loop, the
   `screenshot_range()` helper, and environment setup.

4. **Check** the screenshots: look for overflow, broken layouts, missing
   images, misaligned columns. If something's off, fix the `.qmd` and
   re-render. Show the user screenshots when relevant.

   **No Chromium?** (blocked Playwright CDN; `check-env` tells you up
   front): fall back to the structural verifier, and ask the user to
   eyeball `quarto preview` for visual issues it cannot catch:
   ```bash
   python -m scripts.sandbox_verification verify-html deck.html --expect-slides N
   ```
   where N is the linter's slide count (renders as N+1 sections when the
   deck has a frontmatter title).

   **Unverified-theme handoff:** if a pack's `theme.scss` was created or
   edited in a session where Quarto never compiled it (check-env tells
   you), say so explicitly at handoff and give the user a ready-to-render
   folder (deck + pack `theme.scss` + pack `_quarto.yml`) with the
   one-minute check: `quarto render <deck>.qmd`, confirm pandoc reports
   `to: revealjs`, then eyeball the title slide's display font, `.center`
   alignment, link hover, and code/blockquote backgrounds. Silent no-ops
   (an unused variable, a missing or non-matching rule) are the likely
   failure, not a loud compile error. Warn that the pack's `theme.scss` /
   `_quarto.yml` share filenames with common website repos; verify the
   folder contains the PACK's files (`to: html` in the render log means
   it doesn't).

The user may also have `quarto preview` running locally for live-reload. If
they spot an issue, they can paste a screenshot. Both verification paths
complement each other.

## Step 4: Iterate on feedback

Apply the user's notes, re-lint, re-render, re-verify. Keep the loop tight.
Move to the next slide or section when the user is happy.

## Style packs

Identity lives in `styles/<pack>/`, one directory per style:

```
styles/<pack>/
├── style.md       # identity contract: palette, type, voice, copy rules
├── layouts.qmd    # copy-paste-ready slide layouts for this style
├── lint.json      # word-budget overrides for lint_qmd.py --style-config
├── theme.scss     # optional reveal.js theme (omit to use Quarto's default)
├── _quarto.yml    # optional project template wiring theme/footer/fonts
└── examples/      # optional complete reference decks
```

Bundled packs:

- **`default`**: the original house style (stock reveal theme, bold key
  terms, emoji anchors, reference teaching + board decks).
- **`fbb`**: Flat Bay Band, Inc. • No'kmaq Village (flatbayband.ca):
  faithful monochrome palette, Libre Franklin, hero title anatomy, binding
  conventions (protected Mi'kmaq terms, bullet separator, no invented
  numbers, cultural-review placeholders). Derived from the live site via
  `references/style-from-website.md`.

To create a new pack: copy `default/`, rewrite `style.md` (identity only;
arcs stay in `references/deck-anatomies.md`), replace the layouts, adjust
`lint.json`, and add a `theme.scss` if the style needs one. The pack name
is the directory name.

## Bundled resources

- `scripts/lint_qmd.py`: dependency-free linter (`--slides N-M` /
  `--since-line L` scope findings for the incremental loop).
- `scripts/sandbox_verification.py`: bootstrap + render + screenshot
  pipeline (library and CLI; `bootstrap` tries PATH → GitHub → PyPI).
- `references/quarto-checksums.json`: known-good tarball digests registry.
- `styles/default/`: original house style pack (layouts, roadmap-timeline
  template, project config, two complete example decks, lint.json).
- `styles/fbb/`: FBB pack (reveal theme.scss, hero layouts, project
  config, binding conventions, lint.json); the style-from-website worked
  example.
- `references/style-from-website.md`: derive a new pack from any
  organisation's existing website.
- `scripts/extract_site_style.py`: mechanical design-token inventory for
  that workflow.
- `references/deck-anatomies.md`: deck arcs and shared reveal.js patterns
  (style-agnostic genre knowledge).
- `references/sandbox-verification.md`: Quarto + shot-scraper setup guide.
- `tests/test_lint_qmd.py`: linter test suite.
- `tests/test_sandbox_verification.py`: verification pipeline test suite.
