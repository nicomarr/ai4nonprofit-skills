---
name: quarto-website-companion
description: >-
  Co-author Quarto website content (.qmd pages) incrementally (new pages,
  page edits, whole small sites) with style packs, a binding
  copy-conventions linter, and a render → screenshot → verify loop.
  Trigger on Quarto websites, _quarto.yml site projects, "add a page",
  "update the site", "edit the About page", navbar/footer
  changes, or any request to write or rework website copy in a Quarto
  project, even without the word "Quarto".
license: MIT (see the repository LICENSE file)
---

# Co-authoring Quarto websites

Help the user write and maintain Quarto website pages the way a careful
editor would: understand the site first, draft in small increments,
enforce the house copy conventions mechanically, and verify every change
against a real render.

## Step 0: Set up the environment

Probe capabilities first (~1 second) and set expectations early:

```bash
python -m scripts.sandbox_verification check-env
```

Then make Quarto available (automated chain first, upload last resort):

```bash
python -m scripts.sandbox_verification bootstrap
```

(PATH → GitHub releases (checksum-verified) → PyPI. On failure it prints
exact upload instructions; `setup <tarball> --sha256 <digest>` enforces
verification before extraction.) If screenshots are unavailable
(Playwright CDN blocked), tell the user now that verification will be
structural (`verify-page`) plus their own `quarto preview` for visuals.
See `references/sandbox-verification.md`.

## Step 1: Understand the site and the task

### Choose the style pack (first question of the session)

Scan `styles/`: each subdirectory is a style pack (identity: palette,
typography, copy conventions, component markup). Ask which to use;
default to `default`. Skip the question when only one pack exists, the
user already named one, or the project's `_quarto.yml` clearly belongs to
a pack (e.g. the fbb examples site). Then **read the pack's `style.md` before
drafting anything**; its copy conventions are binding, and most are
machine-enforced by the linter.

### Determine the task type

- **Edit an existing page**: read the page AND `_quarto.yml` first;
  mirror the page's structure and tone.
- **Add a page**: follow the new-page checklist in
  `references/site-anatomies.md` (frontmatter → navbar entry →
  cross-links → render).
- **New site**: elicit essentials (purpose, pages, navigation, footer)
  with the multiple-choice widget, small batches; propose the sitemap and
  get agreement before writing any page.

Page genres (home/landing, about, programs, contact) are engine-level
knowledge in `references/site-anatomies.md`; any pack can dress any
genre.

## Step 2: Draft in small increments

- One page, or one section of a long page, per turn; pause for feedback.
- Follow the pack's conventions exactly (em-dash rules, protected terms,
  title separators, contact addresses, H1 policy). When a convention and
  the user's draft conflict, say so rather than silently "fixing" it.
- Internal links use `.qmd`-relative form; assets live beside the pages.
- Never hand-edit generated files (`search.json`, the output dir).

## Step 3: Lint, render, verify

Keep each iteration proportional to the edit, not the site:

1. **Lint** the changed page(s) with the pack's conventions:
   ```bash
   python scripts/lint_website.py about.qmd --style-config styles/<pack>/lint.json
   python scripts/lint_website.py --project . --style-config ...   # site-wide, at milestones
   ```
   ERRORs are must-fix (em-dash ban, broken fences); WARNINGs are
   look-and-decide. Surface findings to the user.

2. **Render**: single page during iteration, whole project at
   milestones (navbar or theme changes always need a full render):
   ```bash
   quarto render about.qmd     # or: quarto render
   ```

3. **Verify**: screenshot the 1–3 changed pages (full-page capture;
   pages scroll), or, without Chromium, run the structural check:
   ```bash
   python -m scripts.sandbox_verification verify-page _site/about.html \
     --expect-in-footer "<legal line>" --expect-title-contains "·"
   ```

4. **Inspect**: typography, spacing, nav/footer presence, link targets.
   Fix the `.qmd`, not the HTML.

**Unverified-theme handoff:** if a pack's `theme.scss` was created or
edited in a session where Quarto never compiled it, say so at handoff and
give the user a ready-to-render folder plus the one-minute local check
(see `references/sandbox-verification.md`).

## Step 4: Iterate, then hand off

Apply feedback in small diffs, re-lint scoped, re-render what changed.
At handoff: summarize what changed page-by-page, note anything the
session could not verify, and, if the user is publishing, walk them
through the deploy checklist in `references/deploy.md`
(render → upload → **purge cache** → verify live). Never handle
credentials; they belong in the user's private runbook.

## Style packs

```
styles/<pack>/
├── style.md       # identity contract: palette, type, copy rules, components
├── lint.json      # machine-enforced conventions for lint_website.py
├── theme.scss     # optional site theme (website Sass dialect)
├── _quarto.yml    # optional project template
└── examples/      # optional complete reference pages
```

Bundled: **`default`** (convention-light starting point) and
**`fbb`** (Flat Bay Band, Inc. • No'kmaq Village, flatbayband.ca: derived
theme, project config, and three excerpt example pages; binding
conventions incl. protected Mi'kmaq terms and a single published
contact). New packs can also be derived from any organisation's existing
website; see `references/style-from-website.md`. To create a pack: copy
`default/`, write the identity into `style.md`, encode the enforceable
conventions in `lint.json` (vocabulary: `em_dash_ban`,
`em_dash_exempt_containers`, `protected_terms`, `contact_email`,
`title_separator`, `content_pages_no_h1`), and add `theme.scss` /
examples as available.

## Bundled resources

- `scripts/lint_website.py`: copy-conventions + structure linter
  (`--style-config`, `--project`, `--json`).
- `scripts/sandbox_verification.py`: bootstrap / check-env / render /
  screenshot / verify-page pipeline (library + CLI).
- `references/site-anatomies.md`: page genres + Quarto site mechanics.
- `references/deploy.md`: manual deploy checklists (Netlify Drop,
  Cloudflare).
- `references/style-from-website.md`: derive a new pack from a live
  site (with `scripts/extract_site_style.py`).
- `references/sandbox-verification.md`: environment setup + verify loop.
- `references/quarto-checksums.json`: known-good tarball digest registry.
