---
name: fact-check
description: >
  Check the factual claims in a document against primary sources and return a
  Markdown table where every claim gets a verdict and two independent sources —
  publisher, page title, a link that jumps straight to the sentence being cited,
  the date retrieved, and a short quote. Use whenever someone asks to fact-check,
  verify, source, cite-check, or corroborate any piece of writing (essay, report,
  article, proposal, bio, thesis, marketing copy, speech), or says a draft was
  written from memory or by an LLM. Trigger too on "check these numbers", "are
  these dates right", "find two independent sources for each of these", "is any
  of this wrong", "verify this before I publish". Not for a single lookup that
  one web search answers.
---

# Fact-Check Workflow

Turn "check this for me" into something the reader can confirm without trusting
you: every claim listed separately, given a verdict, and backed by links that
land on the sentence proving it. A fact-check taken on faith has checked nothing.

**Every checkable claim gets checked.** Don't offer to sample, prioritise, or
stop at the important ones — a document is only as sound as the claim nobody
looked at.

## Rule 1: never cite a page you did not open

Made-up URLs that look real are the classic way this goes wrong, and they are
worse than doing nothing — they make an unchecked claim look checked. Every
source must come from a `web_search` result you received or a page you pulled up
with `web_fetch`. Not a URL you remember, not one you built by editing a path you
saw, not a DOI you feel sure about.

| Situation | What to do |
|---|---|
| No web access | Stop and say so. Offer a review based only on what you already know — clearly labelled, with no URLs at all. |
| A page won't load (paywall, 404, 403) | It doesn't count. Keep looking. |
| Only a search snippet, never the page | Usable, but say so in the note — the user should know which rows rest on a snippet. |
| Tempted to add a URL from memory | Don't. An empty cell is honest; a plausible URL is not. |

## Stage 0 — Confirm the job before you search

Read the document, list every claim that could be shown right or wrong, then
report back **in your own words**: what you take the job to be, how many claims
you found, how they break down by kind, and anything blocking you. **Then wait.**
Don't start searching.

This gate is about agreeing the job, not narrowing it. Two things worth naming
while you're there: where the document is being published, since a personal blog
and a regulatory filing deserve different thresholds; and any claims resting on
the author's own first-hand knowledge, which nobody outside can confirm and which
go back to the author rather than into a search.

Different kinds of document fail in different places. Weight your attention
accordingly, but check everything either way:

| Document | Where the errors usually are |
|---|---|
| Journalism, essays | Quotes, named people, dates, numbers repeated from other coverage |
| Science, medicine, theses | Cause-and-effect claims, sample sizes, whether a citation says what it's cited for |
| Grant proposals, policy memos | Funder rules, deadlines, eligibility, statistics used as justification |
| Marketing, About pages, bios | "First", "leading", "only"; credentials; certifications; user counts |
| History, obituaries, institutional writing | Dates that mix up founding, chartering, and reopening; long-repeated stories with no source |
| Legal or regulatory writing | Whether a rule still stands, in the jurisdiction being discussed |

## Stage 1 — Split the document into single claims

One row per claim that could be shown right or wrong, using the document's own
wording, with a location the user can find. Split sentences that carry several
claims at once — merged rows hide exactly the errors you were asked to find.

> "The 2019 trial enrolled 4,200 patients across twelve countries and cut deaths
> by a third" → four claims, four verdicts, four sets of sources.

| Kind of claim | What usually goes wrong |
|---|---|
| **Date** | Founded, chartered, incorporated, first mentioned, or traditionally dated — sources disagree because they're answering different questions |
| **Quotation or attribution** | Wording drifts; a real quote gets tied to the wrong work, year, or speaker; some quotes exist only in retellings |
| **Number** | Widely repeated figures with no traceable origin; different methods behind the same label; true once, stale now |
| **Cause and effect** | A correlation described as a cause; one small study treated as settled; an effect real in a trial but not at the size claimed |
| **Rule, ruling, or policy** | Popular shorthand replaces what was actually decided; a side remark quoted as the ruling; later amended; wrong jurisdiction |
| **Person or credential** | Job titles, affiliations, qualifications, and awards that were true once, are held by a namesake, or were never held at all |
| **Current state** | "Still operating", "sole owner of", "the current standard" — needs the date it was true, and a fresh check rather than memory |
| **"Oldest", "first", "only"** | Depends entirely on the category, and is usually disputed |
| **Summing-up** | Not false so much as squeezed — ask whether a specialist would accept the compression |
| **First-hand** | "In our clinic we saw…", "at the meeting she told me…" — no outside source can settle it; send it back to the author |

**Framing is out of scope.** Arguments, opinions, predictions, interpretations,
and metaphors are not facts and never get verdicts — don't check them, don't
argue with them. List them at the end under *not checked* so the author sees the
edge of the exercise, and move on. Where an argument rests on a fact, check the
fact and leave the argument alone.

## Stage 2 — Group the claims, then check them in parallel

Checking claims one at a time wastes most of the work, because a single page
often settles five claims at once. Group first, then dispatch.

**Cluster by the source that will settle them**, not merely by topic. All claims
about one organisation's history belong together because one archive answers
them; all figures from one study belong together because one paper answers them.
Aim for 3–8 claims per cluster and no more than about 10 clusters in flight.

If the harness offers subagents (a Task or Agent tool), send one cluster to each,
in a single batch so they run at once. If it doesn't, work cluster by cluster
yourself — the grouping still saves the repeated fetches.

Each brief carries: the path to this SKILL.md, the cluster's claims with their
IDs and locations, and the required output — completed table rows in the Stage 5
format, nothing else.

```
Read <path>/SKILL.md and follow it to check these claims.
Claims: [IDs, wording as written, location in the document]
Return: one table row per claim, in the Stage 5 format.
Non-negotiable: only cite pages you actually opened in your own session;
at least one primary source per verified row; two independent sources.
If you cannot source a claim, return "not confirmed" with what you searched.
```

Two things not to do: don't split one claim across two subagents, and don't send
the same claim to two subagents hoping they agree. Independence is a property of
*sources*, not of checkers — two agents reading the same page is one source.

### When the clusters come back

The lead's job is the part a subagent can't do:

- **Check the rows are real.** Any URL that looks constructed rather than
  retrieved — a tidy path, a guessable DOI, a deep link whose quote doesn't
  appear in the page you can see — gets re-fetched before it ships.
- **Re-test independence across the whole set.** Two clusters may have leaned on
  the same source without knowing.
- **Reconcile contradictions.** A figure confirmed one way in cluster A and
  another way in cluster B is a finding, not a merge conflict. Chase it down.
- **Even out the verdicts.** Different agents draw the *imprecise*/*incorrect*
  line differently; apply Stage 4's test yourself across every row.

## Stage 3 — Sourcing rules

Whoever does the checking — you or a subagent — follows these.

**Go to primary sources.** A primary source is the body that holds the fact:
a government department or agency, a court, a regulator, a research institution
or the paper it published, a foundation, an archive or register, a company's own
filings, or the website of the person or organisation the claim is about.
Encyclopedias are not primary sources — Wikipedia least of all. Neither are
tourism boards, news aggregators, listicles, or heritage-marketing pages.

| Rank | What it is | Use it to |
|---|---|---|
| **1 — Primary** | The record itself: the study, the statute or ruling, the filing, the charter, the register entry, the dataset, the archive scan, the body's or author's own published statement | Support any claim |
| **2 — Expert secondary** | Peer-reviewed scholarship, systematic reviews, official institutional histories, standard reference works in the field — work with its own research behind it | Support a claim alongside a primary source |
| **3 — Reported** | Journalism that names its sources and runs corrections; trade and specialist press | Back up ranks 1–2, or carry recent events where no record exists yet |
| **4 — Not a source** | Wikipedia and other crowd-edited encyclopedias, tourism and destination sites, content farms, an organisation's marketing copy, smooth unsigned pages that may be machine-written | **Find** primary sources by following their footnotes — never to hold up a row |

**Every verified row needs at least one rank 1 source.** Two rank-2 sources
agreeing is *not confirmed*, not verified. A body's own site is primary for facts
about itself — its charter date, its officers, its published policies, its
financials — and rank 4 for claiming it is the oldest, largest, or best.

| Subject | Primary source | Second source |
|---|---|---|
| Science, medicine, health | The paper (PubMed/DOI), trial registry entry, regulator decision | A systematic review, in preference to any single study |
| Statistics | The agency or team that produced the series | The original study — never the chart that reuses it |
| Laws, rulings, regulations | The court's own opinion, the statute or regulation itself | A textbook or practitioner note on whether it still stands |
| Government and policy | The department's own published document | An audit body or independent analysis |
| Organisations and companies | Registers, filings, annual reports, the charter | Reporting that names its sources |
| Institutions and historical events | Their own archive, national register, contemporaneous records | Scholarship on the period, in the local language |
| Named people | Employer's staff page, awarding body, professional register, their own site | Scholarship or reporting independent of them |
| Products and technical claims | The specification, standard, or certificate | Independent testing, not a review quoting the brochure |
| Events in the last few days | Two bylined reporters | Say plainly that the story may still change |

Search in the local language when the subject isn't English-speaking: one bad
translation spreads across the whole English-language web.

For claims about people who aren't public figures, stay with what they or their
institution have published. Fact-checking a bio is normal; assembling a profile
of a private individual from scattered sources isn't.

### What "two independent sources" means

| Test | Ask | Fails when |
|---|---|---|
| Different publisher | Different site *and* different organisation behind it? | Two pages on one site; a magazine and its parent |
| Different route to the fact | Could the second have got this from the first? | Encyclopedia copies; one agency story in six papers; a press release plus the trade write-up of it; two blogs citing each other |
| Not sharing the author's own source | Did the writer and my source both read the same popular book? | You've confirmed the book's reach, not the fact |
| One of them primary | Is anything here rank 1? | Two second-hand summaries agreeing is weak |

**The honest exception.** Some facts survive in only one document — a single
charter, one dataset, one study. Two sources then means two independent
*readings* of that record, which is legitimate, but say so in the note rather
than implying two separate origins. Anywhere a site reprints a primary document
wholesale — court opinions on Justia or CourtListener, press releases on a
newswire, a dataset mirror — you're confirming the transcription, not the fact.

Take one quote per source, under 15 words, only where the exact wording is what
settles it. Put everything else in your own words. Facts aren't copyrightable;
the paragraph they arrived in is.

### Make every link land on the sentence

A source the reader has to hunt through is a source they won't check. Add a text
fragment to the URL and the browser scrolls to the words and highlights them.
Use the quote you just took as the target, so the evidence and the link are the
same words:

```
https://example.org/page#:~:text=percent%2Dencoded%20phrase
```

| Need | Write |
|---|---|
| A short phrase | `#:~:text=short%20phrase` |
| A long sentence | `#:~:text=first%20few%20words,last%20few%20words` — start and end only, keeping the URL short |
| A phrase that appears several times | `#:~:text=words%20before-,the%20phrase,-words%20after` — the prefix ends `-,` and the suffix starts `,-` |
| Two places on one page | Join them with `&text=` |
| The page has a section anchor already | Put it first: `#section-id:~:text=…` |

Rules that bite:

- Percent-encode the text (spaces become `%20`), **and** encode any `-`, `,` or
  `&` inside it, since those characters are part of the syntax.
- Matching ignores capitals. Each part must sit inside one paragraph or heading,
  though the whole highlight may run across several.
- If the text doesn't match or the browser doesn't support fragments, the link
  simply opens the page at the top. It can never break a citation, only sharpen
  one — so use it by default.
- It works only on the main page, not inside embedded frames, and a few sites
  turn it off.
- Page wording changes over time, so a fragment is less durable than the URL
  itself. Keep the plain URL intact underneath it.
- Not for PDFs — give the page number in the note instead.

## Stage 4 — Give each claim a verdict

| Verdict | Meaning | Needs |
|---|---|---|
| **Verified** | True as written | 2 independent sources, at least one primary |
| **Imprecise** | The fact holds, but the sentence overstates it, omits a qualifier, or has drifted out of date | 2 sources **and** the qualifier to add |
| **Incorrect** | A fact in the sentence is wrong and has to be replaced | 2 sources **and** replacement wording |
| **Disputed** | Reliable sources genuinely disagree | 2 sources showing both sides, plus suggested hedging |
| **Not confirmed** | No qualifying sources found, or only rank 2–3 ones | A note on what you searched and where the gap is |
| **Author only** | Only the writer or someone present can settle it | A question back to the author |
| **Not checked** | Argument, opinion, prediction, metaphor — out of scope | Nothing; listed so the author sees the boundary |

**Telling *imprecise* from *incorrect*:** does the sentence survive with a
qualifier added, or does a fact inside it have to be swapped out? "Founded in
1088" where the year is a convention agreed centuries later is *imprecise* — add
four words. "Founded in 1188" is *incorrect* — change the number. If in doubt,
call it *incorrect*: overstating a problem costs the author a minute, understating
one costs them a correction after publication.

- **"Not confirmed" is a real answer.** Propping a row up with a weak source to
  avoid an empty cell is the exact failure this workflow exists to prevent. An
  honest gap tells the author where to spend their own time.
- **When sources disagree, don't split the difference.** Find out *why* — the
  disagreement is usually the actual finding.
- **Always write the replacement wording** for *imprecise* and *incorrect* rows.
  Don't just flag the problem.

## Stage 5 — Deliver

Coverage summary → table → corrections. The corrections section is what the
author works from; the table is the evidence behind it. Above ~15 claims, write
it to a file and present that, keeping the summary and corrections in the chat.

```markdown
| # | Claim (as written) | Kind | Verdict | Source 1 | Source 2 | Note |
```

Each source cell — the title carries the deep link, so one click lands on the
highlighted sentence:

```markdown
**Publisher** — [Page Title](https://url#:~:text=exact%20phrase) — retrieved 2026-08-07, rank 1 — "exact phrase"
```

Escape any `|` inside a cell as `\|`. If the table is going into plain text, print
or email, add the bare URL after the link so it survives the round trip. Never
leave a source cell empty on a **verified** row — with only one source, the
verdict is *not confirmed*.

Corrections, ordered incorrect → imprecise → disputed → not confirmed → author
only:

```markdown
### C12 — [short label] (§ "[section or page]")
**Currently:** [the document's wording]
**Suggested:** [wording the author can paste in]
**Why:** [one sentence, naming the source that settles it]
```

## Before you hand it over

- [ ] Every claim in the document has a verdict — none quietly dropped
- [ ] Every URL came from a page actually opened, and any that look constructed
      have been re-fetched
- [ ] Every link jumps to the sentence it's cited for, or the note says why not
- [ ] Every **verified** row has a primary source and passes all four
      independence tests
- [ ] Every quote is exact, under 15 words, and supports the claim rather than
      merely sitting near it on the page
- [ ] Every "current state" and number carries the date it was true
- [ ] Every **imprecise** and **incorrect** row suggests replacement wording
- [ ] The *imprecise*/*incorrect* line is drawn the same way across all rows
- [ ] You've said plainly which rows you're least sure about

Be a checker, not a defender — the job is finding what's wrong before a reader
does. Where the draft is right, say so briefly and move on.
