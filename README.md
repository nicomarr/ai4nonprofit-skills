# AI for Nonprofits — Agent Skills

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/nicomarr/ai4nonprofit-skills)

A small collection of [Agent Skills](https://agentskills.io/) for nonprofit and community-led organisations — document co-authoring, programme communications, funder-facing writing, and the supporting workflows that come with grant-funded work. Developed alongside the *AI Literacy & Capacity Building for Rural Mi'kmaw Nations* initiative, in collaboration with [Flat Bay Band Inc. (No'kmaq Village)](https://flatbayband.ca/) and supported by the [Immune Resilience research team](https://immuneresilience.github.io/) at Dalhousie University.

The skills here are designed to be useful out of the box for the organisation they were built with, then forked and re-grounded for others. The first published skill (`fbb-doc-coauthoring`) is grounded in FBB's own website content and a 2026 Newfoundland-and-Labrador funding-landscape report; the patterns it encodes — orientation against a bundled reference corpus, evidence-grounding rules, eligibility-track confirmation, cultural-fit review — generalise to any community-led nonprofit working with Canadian Indigenous funders or similar landscapes.

Each skill is a self-contained folder with a `SKILL.md`, any reference files or scripts it needs, and — where releases are tracked — a `CHANGELOG.md`. Each skill installs into any [Agent Skills-compatible agent product](https://agentskills.io/clients).

## Skills

### [`fbb-doc-coauthoring`](fbb-doc-coauthoring/)

A workflow skill for co-authoring community documents — newsletter articles, annual report sections, funding proposals and Letters of Intent, fundraising-strategy documents, funder-matching shortlists, programme updates, Council briefs, progress reports, and Language & Culture documents — for [Flat Bay Band Inc. (No'kmaq Village)](https://flatbayband.ca/), a Mi'kmaw community organisation in Newfoundland, Canada. Bundles a reference library scraped from the FBB website and a 2026 funding-landscape report covering federal Indigenous-specific programmes, NL provincial sources, Atlantic regional sources, Indigenous-led national foundations, mainstream private foundations with Indigenous portfolios, and non-grant revenue channels.

The skill applies anti-hallucination evidence rules that prefer verifiable web and DOI citations over unsourced claims, threads a three-track eligibility framework (Indian Act bands / Section 35 / self-identified Mi'kmaq) through the workflow to catch funder-eligibility mismatches before they cost a proposal at intake, and adds a cultural-fit audit covering Mi'kmaq terminology, Francis-Smith orthography, and attribution of Elders, Knowledge Keepers, NARMN partners, and Council members.

Release history is in [`fbb-doc-coauthoring/references/CHANGELOG.md`](fbb-doc-coauthoring/references/CHANGELOG.md).

### [`quarto-revealjs-companion`](quarto-revealjs-companion/)

Work with LLM agents to build slide decks in [Quarto](https://quarto.org/), a free tool that turns plain text files into polished presentations. The skill drafts a few slides at a time and asks for your feedback as it goes, instead of dumping a finished deck on you. Built-in checks catch common problems before you present: slides with too much text, broken links, or missing images. It knows the difference between a teaching deck and a board-meeting deck, and it comes with two looks: a plain `default`, and `fbb`, which matches the [flatbayband.ca](https://flatbayband.ca/) website. If your organisation has its own website, point the LLM agent to the URL and let it create a matching look for your decks, using colours and fonts only (never your logo or artwork, which stay yours).

The `issues/` folder is a look behind the scenes: five records of how this skill was reviewed and improved during development, kept as learning material for anyone adapting this agent skill to their own projects and organisations.

### [`quarto-website-companion`](quarto-website-companion/)

The companion for **Quarto websites**: writing new web pages, editing existing ones, and keeping small sites consistent. Its built-in checks protect the wording that matters to your organisation. In the `fbb` setup, for example, names like *No'kmaq Village* and *Ewipkek* can never be re-spelled or broken across lines, and only the official contact address (`info@flatbayband.ca`) may appear on a page; personal staff emails are kept off the site by design. Three short example pages derived from flatbayband.ca show what finished pages look like, and step-by-step publishing checklists (Netlify, Cloudflare) are included in `references/deploy.md`. Like the slides skill, it contains instructions for any LLM agent to inspect your organisation's existing website and match its look.

### [`fact-check`](fact-check/)

Verify a draft before it goes out. The skill lists every checkable claim in a document, gives each one a verdict, and backs it with two independent sources — publisher, page title, a link that lands on the sentence being cited, the date retrieved, and a short quote — returned as a Markdown table the reader can confirm without taking your word for it. Its governing rule is that no URL may be written unless the page was actually opened: a paywalled, dead, or merely remembered source counts as no source rather than a plausible-looking one. Claims resting on the author's own first-hand knowledge are routed back to the author instead of into a search, and the scope of the job is agreed with you before any searching starts.

Useful ahead of publishing a newsletter article, funder-facing proposal, or annual report section, and especially where a draft was written from memory or by an LLM. Unlike the other skills here it bundles no reference corpus — it is a single `SKILL.md` and needs only web search and fetch, which makes it organisation-agnostic and safe to pair with any of the document-authoring skills above.

## Composing with `ai4biomed-skills`

If your work involves a literature review, evidence-informed proposals, or citation-heavy progress reports, the [`search-pubmed`](https://github.com/nicomarr/ai4biomed-skills/tree/main/search-pubmed) and [`search-openalex`](https://github.com/nicomarr/ai4biomed-skills/tree/main/search-openalex) skills from [`ai4biomed-skills`](https://github.com/nicomarr/ai4biomed-skills) compose well with `fbb-doc-coauthoring`'s evidence-grounding rules. Rather than duplicate them here, install them straight from that repo:

```bash
npx skills add https://github.com/nicomarr/ai4biomed-skills --skill search-pubmed
npx skills add https://github.com/nicomarr/ai4biomed-skills --skill search-openalex
```

Once installed, both skills are usable from any Agent Skills-compatible client (Claude Code, Cowork, Claude Desktop, etc.) and will be picked up automatically when the document-authoring workflow needs to ground a citation. `search-pubmed` finds and parses PubMed records; `search-openalex` enriches them with citation counts, open-access status, and DOIs. A worked composition example lives in the OpenAlex SKILL.md under "Enrich PubMed results with citation metrics."

## Using in GitHub Codespaces

Click the badge above to launch a ready-to-use cloud environment with everything pre-installed — no setup required.

What's included out of the box:
- **`llm`** — a command-line tool to chat with AI models. Comes pre-configured with access to GPT-4.1 at no cost via your GitHub account
- **Claude Code** — an AI coding assistant you can use directly in the terminal
- **All bundled skills** — available to `llm` and Claude Code automatically via `.claude/skills/` and `.agents/skills/`

To get started with Claude Code, run `claude` in the terminal and follow the login prompt.

## Installing a skill

To use a skill with an LLM agent, the skill folder needs to be packaged as a zip archive (conventionally with a `.skill` extension) and loaded into your agent runtime. Two paths, depending on whether you want a pre-built file or to build it yourself.

**Download a pre-built archive.** Once releases are published, grab the `.skill` file for the version you want from the repo's [Releases page](https://github.com/nicomarr/ai4nonprofit-skills/releases). This is the same content as the folder in the repo, pre-zipped and version-tagged.

**Zip the folder yourself.** If you've cloned the repo or downloaded it as a ZIP from GitHub, compress the skill folder you want and give it a `.skill` extension:

```bash
cd ai4nonprofit-skills
zip -r fbb-doc-coauthoring.skill fbb-doc-coauthoring -x "*/__pycache__/*" "*/.DS_Store"
```

On macOS you can also right-click the skill folder in Finder → **Compress "fbb-doc-coauthoring"** → then rename the resulting `.zip` to `.skill`.

Then install the `.skill` file in your agent runtime — see the [Agent Skills documentation](https://agentskills.io/) for the current install path in your client (desktop app, CLI, etc.).

## Forking a skill for another community organisation

`fbb-doc-coauthoring` is intentionally specific to Flat Bay Band Inc. — it bundles FBB's website content, an FBB-shaped funding-landscape report, and FBB-specific cultural and language conventions. The *workflow* (orientation → context gathering → refinement → cultural-fit review), the evidence-grounding rules, the eligibility-track framework, and the per-doc-type templates are organisation-agnostic and portable.

To re-ground the skill for another community organisation:

1. **Replace the `references/` corpus.** Swap the FBB website Markdown for the new organisation's own published material. Replace the funding-landscape report with one written for the new organisation's funder context — the deep-research prompt template that produced FBB's report can be adapted; open an issue if you'd like a copy.
2. **Update the frontmatter description and the `Before you begin` block** in `SKILL.md` to name the new organisation, its trigger terms (programme names, departments, partners), and its governance structure.
3. **Adjust the eligibility-track framework** if the funder landscape uses different categories. The three-track structure is specific to Canadian First Nations funding; Indigenous funders elsewhere (Aotearoa, Australia, US tribes) and non-Indigenous community funders use different eligibility taxonomies.
4. **Adjust the cultural-fit audit categories** to reflect the new organisation's language, naming, and attribution conventions.
5. **Adjust the per-doc-type templates** if the new organisation's documents differ in shape (for example, uses a different governance vocabulary than "Council").

If you fork the skill, please link the upstream `fbb-doc-coauthoring` in your fork's CHANGELOG so the lineage is traceable, and consider opening a PR back to this repo if your changes are general enough to share.

The whole forking workflow — scaffolding, frontmatter editing, evals — is much easier with Anthropic's `skill-creator` installed; see [*Creating and improving skills with Anthropic's `skill-creator`*](#creating-and-improving-skills-with-anthropics-skill-creator) below.

## Creating and improving skills with Anthropic's `skill-creator`

The cleanest way to author a new skill, fork an existing one, or run evals against a skill you're iterating on is Anthropic's official [`skill-creator`](https://github.com/anthropics/skills/tree/main/skill-creator) skill, distributed from the [`anthropics/skills`](https://github.com/anthropics/skills) repo. It walks an agent through skill scaffolding, frontmatter conventions, evaluation harness setup, and the Anthropic skill validator's quirks (no `version` key, etc.) — which removes most of the trial-and-error you'd otherwise hit when building a skill from scratch.

Install it from the upstream repo:

```bash
npx skills add https://github.com/anthropics/skills --skill skill-creator
```

Once installed, just describe what you want to Claude Code or Cowork — for example, "create a new skill grounded in <organisation>'s website content", "fork `fbb-doc-coauthoring` for the <new organisation> context", or "design eval cases for the funder-matching template" — and `skill-creator` will guide you through the full process, including evaluation. The skill-improvement workflow it provides was used iteratively to build `fbb-doc-coauthoring`, so the patterns in this repo are a good worked example of what `skill-creator` produces.

The same `npx skills add` command can also install other community skills from any GitHub repo — see the *Composing with `ai4biomed-skills`* section above for runtime examples.

## Citation

If these skills contribute to published work, a citation is appreciated but not required — the MIT license does not mandate attribution.

> Marr, N. (2026). *AI for Nonprofits — Agent Skills* [Software]. GitHub. https://github.com/nicomarr/ai4nonprofit-skills

Developed alongside the *AI Literacy & Capacity Building for Rural Mi'kmaw Nations* initiative, in collaboration with [Flat Bay Band Inc. (No'kmaq Village)](https://flatbayband.ca/).

## License

MIT — see [LICENSE](LICENSE). Copyright (c) 2026 Nico Marr.

Each skill folder also contains a copy of the license so the `LICENSE` file travels inside the packaged `.skill` archive. The MIT license allows commercial use, modification, and redistribution, provided the copyright and license notice is preserved; in practice this means you're free to build on these skills in your own community work, with or without affiliation to FBB or the Mi'kmaw initiative.
