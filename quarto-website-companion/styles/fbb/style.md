# FBB style pack: identity notes

Derived from the live site of **Flat Bay Band, Inc. • No'kmaq Village**
(flatbayband.ca, WordPress Twenty Seventeen 4.1) using the
style-from-website workflow (`references/style-from-website.md`). Page
*genres* live at the engine level (`references/site-anatomies.md`); this
file carries identity only.

## Design tokens

Same monochrome set as the sibling slides pack: paper `#ffffff`, ink
`#333333`, ink-deep `#222222` (headings/links), ink-soft `#767676`, rule
`#dddddd`, wash `#fafafa`. Type is Libre Franklin throughout, 800 for
headings, 300 for the H1 display role and `.lead`, 400 for body. The
palette is deliberately monochrome; identity comes from type, the `•`
separator, Mi'kmaq content, and the site's double-curve motifs (which are
FBB's cultural property and are **not** bundled; reference by URL only
with permission).

## Conventions (mechanically enforced via `lint.json`)

- **Protected terms**: must appear intact, unbroken, un-re-hyphenated:
  *No'kmaq Village*, *Ewipkek*, *Bay St. George Powwow*, *NARMN*.
- **Single published contact**: `info@flatbayband.ca`. Any other address
  in page copy is flagged. This is deliberate: the live site's contact
  page lists named staff with personal email addresses, and this pack's
  fixture intentionally omits that directory; do not add personal
  contact details to pages without an explicit decision by FBB.

## Conventions (editorial, not lintable)

- **Mi'kmaq / Mi'kmaw orthography** (Francis-Smith) is cultural-review
  territory: both forms are valid in different grammatical contexts. When
  unsure, leave `[CULTURAL REVIEW NEEDED: …]` rather than guess; this is
  the same rule the fbb-doc-coauthoring skill applies. Note the live site
  itself varies (`No'kmaw Village` appears in body text); this pack
  follows the site title's canonical `No'kmaq Village`.
- **Em-dashes are allowed**: FBB's own materials use them. (A per-pack
  convention; the linter can enforce a ban for packs that want one.)
- **Pages carry on-page H1s** via ordinary `title:` frontmatter, matching
  the site's page structure. No `pagetitle:`-without-H1 convention here.
- **No invented numbers**; community-led framing (see the slides pack's
  style.md for the shared voice rules).

## Examples

`examples/` holds three excerpt-length pages (home, about, contact)
derived from the live site (fetched 2026-07-06). Deliberately short:
they exercise this pack's conventions and show Quarto page structure
rather than republish the site, and they are the pack's acid-test
fixture: all three must lint clean under this `lint.json`. The contact
page omits the live page's personal-email staff directory and street
addresses by design.

## Verified / unverified against live Quarto

Authored in a sandbox without Quarto. On first use, render the examples
(`quarto render` in `examples/` with the pack's `_quarto.yml` and
`theme.scss` copied in) and check: navbar hairline + bold links, H1
weight 300 vs H2 weight 800 with top rules, link underlines, blockquote
spine on the mission statement, footer treatment.
