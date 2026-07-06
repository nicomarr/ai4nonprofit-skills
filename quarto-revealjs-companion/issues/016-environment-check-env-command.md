# Add a `check-env` command: probe the environment's capabilities up front

> **Naming:** originally proposed as `doctor` (Homebrew/Flutter prior
> art); renamed to `check-env` per review — literal about what it does
> (probe and report) without `doctor`'s implied diagnose-and-fix scope.

**Labels:** `enhancement`, `ux`, `priority: medium`
**Affects:** `scripts/sandbox_verification.py` (CLI), `SKILL.md` (Step 0), `references/sandbox-verification.md`
**Found during:** live demo (v0.2.0)

## Problem

The demo spent real time discovering the environment's capabilities one
failure at a time: PATH ✗ (instant), PyPI ✗ (~4 min sdist build), GitHub
release assets ✗ (403 after redirect), GitHub API ✗ (rate-limited),
Playwright CDN ✗ (60 s install attempt), npm registry ✓ (found by
improvisation). Each discovery cost a full-size attempt. The agent should
be able to learn all of this in ~15 seconds and plan the session — which
install stage will work, and whether screenshots will exist at all —
before drafting a single slide.

## Proposed solution

Add `python -m scripts.sandbox_verification check-env`:

```python
def check_env(timeout: int = 15) -> dict[str, bool]:
    """Probe environment capabilities with cheap, fast checks.

    Probes (each a HEAD/small GET or subprocess with a short timeout):
        * quarto on PATH; uvx/gcc present
        * pypi.org reachable
        * GitHub API reachable and not rate-limited
        * GitHub release-asset CDN reachable (tiny known asset, or a
          ranged GET on a checksums.txt)
        * Playwright CDN reachable
        * write access to /tmp

    Returns:
        Capability name -> availability. Also prints a human-readable
        report with the recommended install stage and whether the
        screenshot leg or the verify_html() fallback (issue 015) applies.
    """
```

SKILL.md Step 0 gains one line: run `check-env` first; its output decides
whether to expect screenshots (and to say so to the user early rather
than at slide 5).

Design constraint: probes must be *cheap* — no full downloads, no sdist
builds; a probe that can't be made cheap should be reported as
"unknown" rather than slow.

## Acceptance criteria

- [ ] `check-env` completes in well under 30 s in a fully-blocked sandbox.
- [ ] Output names the recommended Quarto stage and the screenshot
      availability, in plain language.
- [ ] Tests cover the report assembly with monkeypatched probes (no live
      network in tests).

---

**Resolution (v0.2.2):** implemented as `check_env()` + `render_env_report()` and the **`check-env`** CLI subcommand (see naming note above). Probes run in ~0.3 s live; blocked-proxy detection uses the egress proxy's `x-deny-reason` header. The npm probe was dropped from the proposal (the skill itself doesn't use npm).
