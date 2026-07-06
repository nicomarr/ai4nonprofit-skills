# quarto-revealjs-companion: selected design-decision records

Five write-ups selected from the skill's private development cycle
(eighteen issues, 2026-07-03 → 2026-07-06), chosen for what they teach
about building and iterating agent skills. Numbering is preserved from
the original series, so the gaps are deliberate, not missing files.
Version numbers in resolutions refer to the private lineage this public
release was derived from.

| # | File | Title | Why it's here |
|---|------|-------|---------------|
| 002 | `002-enforce-checksum-verification-and-safe-extraction.md` | Enforceable checksums; safe `tar` extraction | Security thinking: an advisory check is theater; make the gate hard, and treat every uploaded blob as untrusted |
| 004 | `004-separate-generic-engine-from-personal-style-pack.md` | Engine / style-pack separation | The architecture that makes this skill forkable: identity lives in packs, genre knowledge in the engine (the "re-ground for your organisation" pattern) |
| 008 | `008-ship-evals-or-remove-readme-claim.md` | Ship advertised evals | Honesty as a quality gate: documentation that describes artifacts that don't exist is a bug, and the prompt layer needs regression coverage too |
| 016 | `016-environment-check-env-command.md` | `check-env` capability-probe command | Degraded-mode philosophy: learn the environment's limits in seconds, not one full-size failure at a time; also a naming lesson (`doctor` → `check-env`) |
| 018 | `018-check-env-asset-probe-false-positive.md` | End-to-end release-asset probe | A full find–fix–record arc in one day, and the principle that capability probes must fail pessimistic: a probe wrong in the optimistic direction is worse than none |

All five are closed; each file carries its resolution. Reading order for
newcomers: 004 first (the architecture), then 016 → 018 (a design and its
real-world correction), then 002 and 008.
