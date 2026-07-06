# Deriving a style pack from an organisation's existing website

Most organisations already have a visual identity: their website. This
workflow turns that site into a style pack, so decks and pages inherit an
identity the organisation already owns. The bundled **fbb** pack is the
worked example (flatbayband.ca → `styles/fbb/`).

## 0. Permission and cultural property

A brand is the organisation's identity, derive a pack only for an
organisation you work with or with their knowledge. **Never bundle
imagery** (logos, motifs, photographs): colors, font choices, and layout
conventions are design facts; artwork is property, and for Indigenous and
community organisations may be cultural property. Reference images by URL
only when the pack's owner has the right to use them.

## 1. Gather the raw material

- Fetch the homepage and 2–3 representative pages (about, contact).
- Locate the stylesheets: `<link rel="stylesheet">` in the page head.
  On WordPress sites the main theme lives at
  `wp-content/themes/<theme-name>/style.css`; the meta generator tag
  tells you the platform, and the theme often identifies itself in the
  stylesheet header (`Theme Name: …`).
- Watch for **customizer overrides**: platforms often inject custom
  colors as inline `<style>` blocks in the HTML, not in the theme file.
  If the fetched page looks different from what the theme CSS suggests,
  that's where the difference lives.

## 2. Inventory the tokens

Run the mechanical inventory:

```bash
python -m scripts.extract_site_style style.css            # local file
python -m scripts.extract_site_style https://…/style.css  # where network allows
curl -s https://…/style.css | python -m scripts.extract_site_style -
```

In sandboxes without direct network, fetch the CSS with the agent's own
web tools and pipe or save it. The report ranks colors by frequency,
merges `rgb()` into hex, normalizes font stacks, and lists custom
properties and font weights.

## 3. Interpret: the step the script cannot do

- **Framework noise inflates grays.** Resets, vendor CSS, and admin
  styles contribute `#eee`/`#ddd`/`#fff` counts that say nothing about
  identity. Ask: which colors appear *in the site as rendered*?
- **A monochrome result is a real result.** Some identities (fbb) carry
  themselves through type and content, not color. Do not invent an
  accent color to fill the gap, record the restraint as a convention in
  `style.md`.
- Identify: body/heading text colors, background, link treatment
  (color? underline?), heading weights, the display weight for large
  type, and the one or two accent colors if any exist.

## 4. Harvest the conventions, not just the pixels

The site also encodes editorial identity, capture it in `style.md` and,
where mechanical, in `lint.json`:

- title patterns and separators (fbb: `Flat Bay Band, Inc. • No'kmaq
  Village`),
- the published contact address (one canonical address → the
  `contact_email` convention; leave personal staff addresses out),
- terms that must never be re-spelled or broken (`protected_terms`),
- footer/legal lines, tagline, voice ("community-led", "plain words").

## 5. Write the pack

Copy `styles/default/`, then: `style.md` (identity + conventions, tokens
table, what is deliberately absent), `theme.scss` (tokens as variables in
the correct Sass dialect, reveal.js here, Bootstrap in the website
skill), `lint.json` (only the mechanical conventions), `_quarto.yml`
(fonts via include-in-header), and layouts/examples in the organisation's
real voice. Cite the source URLs and fetch date in comments.

## 6. Verify

The render → screenshot → verify loop applies as always. A theme authored
where Quarto never compiled it ships under the **unverified-theme handoff
rule** (SKILL.md Step 3): say so, and hand the owner the one-minute
render checklist. If you recreated real pages as examples, make them the
pack's **acid-test fixture**: they must lint clean under the pack's own
`lint.json`: that pins the conventions to reality and catches both bad
rules and bad fixtures (a line-wrapped protected term, for instance).
