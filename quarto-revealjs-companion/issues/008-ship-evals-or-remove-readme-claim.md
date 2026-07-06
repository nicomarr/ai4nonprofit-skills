# Ship the advertised evals (or remove the README claim)

**Labels:** `bug`, `documentation`, `quality`, `priority: medium`
**Affects:** `README.md`, `evals/` (missing), skill packaging

## Problem

`README.md` documents this layout:

```
└── evals/
    └── evals.json                        # skill eval cases (5)
```

but the installed skill contains no `evals/` directory. Consequences:

- The README misdescribes the package — anyone auditing or reinstalling the skill hits a discrepancy.
- More importantly, there is no regression harness for the **prompt** layer. The pytest suites protect the two Python scripts, but SKILL.md and the reference docs — the parts most likely to be edited — have zero coverage. A wording change that stops the skill from triggering on "board meeting slides," or that breaks the incremental-drafting behaviour, would ship silently.

## Proposed solution

Preferred: **ship the evals.**

1. Create `evals/evals.json` with at least the 5 advertised cases, covering:
   - trigger phrasing without the word "Quarto" ("rework these slides", "a lesson on X");
   - new teaching deck → agent asks elicitation questions and proposes an outline **before** writing slide bodies;
   - new board deck → board anatomy used, no teaching anti-patterns (no roadmap/objectives slides);
   - edit to an existing deck → agent reads the file first and mirrors its frontmatter/tone;
   - post-edit behaviour → agent runs the linter and surfaces findings.
2. Use the eval format supported by the `skill-creator` tooling so the cases are runnable, and document the invocation in the README ("Running evals" section next to "Running tests").
3. Ensure the packaging step (zip → `.skill`) includes `evals/`.

Fallback (if evals are intentionally private): delete the `evals/` entry from the README layout diagram so the documentation matches the artifact.

## Acceptance criteria

- [ ] `evals/evals.json` exists in the packaged skill with ≥ 5 cases, or the README no longer mentions it.
- [ ] If shipped: README documents how to run the evals, and at least the trigger + outline-first cases pass against the current SKILL.md.
