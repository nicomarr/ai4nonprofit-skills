# Changelog — fbb-doc-coauthoring

All notable changes to this skill are recorded here.
The format follows [Keep a Changelog](https://keepachangelog.com/),
and the project follows [Semantic Versioning](https://semver.org/).

## [v0.0.2] — 2026-04-30

Bug-fix patch. The v0.0.1 frontmatter `description` was ~1350 characters, which violates the [Agent Skills Specification](https://agentskills.io/specification) constraint that the `description` field must be at most 1024 characters. This non-conformance went unnoticed at v0.0.1 release because the GitHub release process does not validate frontmatter against the spec; it only surfaced when uploading to a spec-conformant client (the claude.ai web app skill uploader rejected the package with the exact 1024-character error). v0.0.2 brings the frontmatter into spec compliance. No change to the workflow, references, or behaviour.

### Fixed

- **Frontmatter `description` shortened from ~1350 to 993 characters** to comply with the Agent Skills Specification's 1024-character limit on the `description` field. The trim removed (a) the duplicate enumeration of document types — the list now appears once and the trigger sentence references "any of the document types above"; (b) the sub-cluster sub-bullets inside Community Development and Social Development; (c) the parenthetical detail on Mi'kmaq language preservation (Francis-Smith orthography, language-teaching films) — Francis-Smith remains in the SKILL.md body. Preserved triggers: Flat Bay Band, FBB, No'kmaq Village, NARMN, Bay St. George Powwow, the four Directions Departments by name, Mi'kmaq language preservation, and the explicit "Use in preference to generic doc-coauthoring" deferral clause.

### Known issues

- The skill router has slightly less surface area to match against for the Community Development sub-streams (Memberships & Cultural Connections, Employment & Training, Environment & Development) and the Social Development sub-stream (Social Empowerment & Equity), which were dropped from the description. If routing accuracy on those specific sub-streams degrades in practice, the v0.0.3 plan is to move them into a `references/triggers.md` cheat-sheet and let the router reach them through the SKILL.md body rather than the frontmatter.

## [v0.0.1] — 2026-04-29

Initial public release.

### Overview

`fbb-doc-coauthoring` is a Flat Bay Band Inc. (No'kmaq Village) extension of the publicly available [`doc-coauthoring`](https://github.com/anthropics/skills/blob/main/skills/doc-coauthoring/) skill released by Anthropic. The upstream skill provides a generic three-stage co-authoring workflow (Context Gathering → Refinement & Structure → Reader Testing) for structured documents such as proposals, technical specs, and decision docs. It has no domain-specific grounding, no funder-identification step, no evidence-grounding rules beyond general "be specific" guidance, and no awareness of Flat Bay Band programmes, Band Council, NARMN partnerships, or Mi'kmaq language conventions.

This skill keeps the upstream workflow's overall shape but adapts it for the kinds of documents Flat Bay Band Inc. actually produces — newsletter articles, annual report sections, funding proposals and Letters of Intent, fundraising-strategy documents, funder-matching shortlists, programme updates, Council briefs, progress reports, and Language & Culture documents — and adds the discipline needed for Indigenous funding work in Newfoundland and Labrador, where eligibility rules, deadlines, and required attestations vary substantially by funder and by the applicant's recognition status under Canadian law.

The skill is bundled with a `references/` corpus of FBB website content and a funding-landscape report so that the workflow can ground its outputs in real organisational context rather than inventing it.

### Added

- **Bundled `references/` corpus.** Five Markdown files scraped from `flatbayband.ca/fbb-wp/` covering the home page, mission, departments, Band Council and staff, and Language & Culture — plus a multi-thousand-word funding-landscape report (`2026-04-28_FBB_Funding_Landscape_Report.md`) covering federal Indigenous-specific programmes, federal Indigenous streams within general programmes, NL provincial sources, Atlantic regional sources, Indigenous-led national foundations, mainstream private foundations with Indigenous portfolios, international and cross-border sources, and non-grant revenue channels. The report is a snapshot — funder pages remain the source of truth, and re-verification is required before any cited claim ships in a draft.
- **Mandatory orientation stage** prepended to the workflow. Before any context-gathering questions, the skill reads the bundled references and produces a brief grounded summary that proves to the user it has absorbed them. This catches the failure mode where the model generates plausible-sounding but invented FBB programme names, departments, or Council positions.
- **`AskUserQuestion` guidance block** listing eleven explicit decision points where the structured-input tool should be used (document type, audience, length, voice, eligibility track, funder selection from a shortlist, citation strategy, treatment of NARMN partners, treatment of Council attribution, treatment of Mi'kmaq-language content, sign-off path) and five points where free-text is the point and the tool should not be used (lived-experience anecdotes, draft prose, opinion on tone, free-form goals for a programme, free-form summary of a meeting).
- **Three-track eligibility framework** threaded through the entire workflow:
  - **Track A** — Indian Act bands.
  - **Track B** — Section 35 / self-government / modern-treaty signatories.
  - **Track C** — self-identified Mi'kmaq communities and non-status organisations.
  Surfaces as a mandatory pre-shortlist confirmation in Stage 1; constrains the funder shortlist; appears as a column in funder-matching templates; appears as a class of failure in the Stage 3 audit. Eligibility-track mismatch is the most expensive failure mode in this workflow because it can disqualify a proposal at the intake stage, before content is even reviewed.
- **"Always ask before drafting" rule.** Even when the user supplies a complete-looking spec, run the minimum bar of three confirmations (document type, audience, eligibility track if grant-related) before generating draft text. If the user explicitly says "just draft it, I'll edit", honour that — but include an `## Open questions for the user` block at the top of the draft so the questions get answered during review rather than skipped.
- **Six numbered evidence-grounding rules** with mandatory inline source-tag forms:
  - `(web: <name>, <url>, verified YYYY-MM-DD)` for any factual claim verified against a live web source.
  - `(web: <title>, DOI 10.xxxx/yyyy)` for any claim drawn from a peer-reviewed publication.
  - `(ref: <filename>.md)` as a fallback for claims grounded in the bundled references when no live web check has been done.
  - A mandatory closing `## References` block listing every cited source.
  - A specific verification step for funder-eligibility claims that requires distinguishing "First Nations" from "Indigenous" from "Indigenous-led organisations" — these are not interchangeable in Canadian funder language and the difference can be the line between an eligible application and a disqualified one.
- **Three placeholder forms** for material the model cannot supply on its own:
  - `[USER INPUT NEEDED: …]` — for FBB-specific context the model can't know (Council resolution numbers, NARMN partner involvement, internal contact information, programme-level outcomes not yet published).
  - `[NEEDS SOURCING: …]` — for any unverified factual claim that should not ship without a citation.
  - `[CULTURAL REVIEW NEEDED: …]` — flags Mi'kmaq language or cultural framing (Francis-Smith orthography, ceremonial references, Elder / Knowledge Keeper attributions, Mi'kmaq programme names) that needs sign-off from the language programme before publication.
- **Default-length guidance.** First-draft length defaults to the lower end of what the document type can carry, with explicit per-type ceilings: 1 page for Letters of Intent, fundraising-strategy single-pagers, Council briefs, programme updates, and newsletter articles; 1–2 pages for progress reports and annual-report sections; 6–10 pages for funding-proposal narratives without a funder-imposed limit.
- **Per-doc-type section structures** for the documents FBB actually produces — funding proposals, Letters of Intent, fundraising strategies, funder-matching shortlists, progress reports, Council briefs, newsletter articles, annual report sections, and Language & Culture documents. Two templates have FBB-specific structural elements:
  - The fundraising-strategy template ends with a sequenced **Action items & key decisions** block so the document is directly useful in a Council meeting rather than requiring the reader to extract decisions themselves.
  - The Council-brief template includes a dedicated **Related Council resolutions and current FBB governance context** row, marked by default with a `[USER INPUT NEEDED:]` placeholder because the model cannot know current resolution numbers.
- **Mi'kmaw-led tone and voice guidance.** Plain, dignified, community-oriented language. No bureaucratic detachment when describing Elders, Knowledge Keepers, Council members, or community participants. Explicit notes on Francis-Smith orthography for Mi'kmaq terms, on naming conventions (No'kmaq Village, Ewipkek), on representing the four Department clusters (Community Roots & Future, Health & Wellness, Creation & Expression, Social Empowerment & Equity), and on attribution of NARMN partners.
- **Cultural-fit and rigor audit** as Stage 3. Five categories:
  1. Unsupported claims — anything without an inline source tag and without a `[NEEDS SOURCING:]` placeholder.
  2. Tone lapses — bureaucratic, distancing, or extractive language about community members.
  3. Funder-fit and eligibility-track mismatches — claims about funder eligibility that don't match the funder's actual published criteria, or recommended funders whose track requirements FBB doesn't meet.
  4. Cultural-fit issues — Mi'kmaq terminology, orthography, or framing of Elders, Knowledge Keepers, NARMN partners, or Council that has not been signed off by the language programme.
  5. Internal contradictions — figures, dates, or programme details that don't line up across the document.
- **Reader Testing dual-path** — explicit handling for both agentic clients with sub-agents (spawn a fresh reviewer via the `Agent` tool with the document and an audience-specific prompt) and chat-only clients (walk the user through running the same review prompt in a fresh Claude.ai conversation).
- **Extended final review.** Explicit checks for language-programme review (any document with Mi'kmaq content), Council resolution citation (any Council-facing document), and submission-portal requirements (any grant submission).

### Changed

- **Frontmatter description.** Replaced the upstream skill's brief generic description with a detailed FBB-specific description (~300 words) that lists explicit trigger terms (Flat Bay Band, FBB, No'kmaq Village, NARMN, Bay St. George Powwow, Four Directions, Francis-Smith), explicit grounding language ("no invented figures, programme outcomes, Council members, funder eligibility rules, deadlines, or budget caps"), and an explicit deferral instruction ("Use in preference to generic doc-coauthoring whenever Flat Bay Band Inc. or No'kmaq Village is in scope"). The denser triggers help the upstream skill router pick this skill rather than the generic one when FBB context is implied but not literally named.
- **Workflow stage names** renamed and tightened from the upstream three-stage shape:
  - Stage 0: **Orientation** *(new — see Added)*.
  - Stage 1: **Context Gathering** — retained from upstream, with FBB-specific question scaffolds.
  - Stage 2: **Refinement & Structure** — retained from upstream, but now drives the per-doc-type templates and the evidence-grounding rules.
  - Stage 3: **Reader Testing & Cultural-Fit Review** *(renamed from upstream's "Reader Testing" — adds the cultural-fit audit categories)*.

### Known issues

- The bundled funding-landscape report ages quickly. The skill's evidence-grounding rules require web-verification before any cited claim ships, but if FBB staff use the skill for grant work without re-verifying funder pages, eligibility tags and deadlines may be wrong. Re-verification is the user's responsibility, not the skill's.
- The `[USER INPUT NEEDED:]` placeholder discipline depends on FBB staff actually filling the placeholders rather than shipping a draft with placeholders intact. Stage 3 catches this, but the user can opt out of Stage 3.
- Eligibility-track ambiguity is encoded as a feature of the workflow, not a bug — but it shifts the cost of getting the track wrong onto the Stage 3 audit. If the audit is skipped, an ineligible proposal could ship.
- The bundled reference corpus is intentionally narrow (FBB website + one funding-landscape report). Documents that depend on internal FBB material not in the corpus — financial statements, programme evaluations, Council minutes — will still need that material supplied at runtime via `[USER INPUT NEEDED:]` placeholders.
