# Style pack: default

A minimal, convention-light pack for general Quarto websites; the
starting point when no house style applies. Page genres live in
`references/site-anatomies.md`.

## Pack contents

- `style.md`: this file.
- `lint.json`: empty (`{}`): all copy-convention checks off; structural
  checks (fences, links, assets, frontmatter) always run.

## Guidance

- Use Quarto's stock website theme unless the user has one.
- Set a `title`/`pagetitle` per page; keep heading hierarchy `##` → `###`.
- Prefer relative `.qmd` links for internal navigation so Quarto rewrites
  them at render time.
- To make this a real house style: copy this pack, fill `lint.json` with
  the conventions to enforce (see `styles/fbb/lint.json` for the
  full vocabulary), and document identity in `style.md`.
