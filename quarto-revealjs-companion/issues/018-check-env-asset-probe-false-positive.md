# `check-env`: probe release assets end to end (fix `github_assets` false positive)

**Labels:** `bug`, `priority: high`
**Affects:** `scripts/sandbox_verification.py` (`_PROBE_URLS`, `check_env`), `references/sandbox-verification.md` — both skills (duplicated machinery)
**Found during:** a sandboxed working session, 2026-07-06, while populating the checksum registry

## Problem

`check_env()` probed the GitHub release-asset CDN by sending a HEAD to the
host root `objects.githubusercontent.com` and treating any real HTTP
response as "reachable". Two independent assumptions in that design have
drifted out of truth:

1. **Wrong host.** GitHub now serves release downloads via a 302 from
   `github.com/<owner>/<repo>/releases/download/...` to
   `release-assets.githubusercontent.com`. A sandbox allowlist can permit
   `objects.githubusercontent.com` while blocking the actual redirect
   target — observed live in a Cowork sandbox: probe ✓, real download 403.
2. **Header sniffing is proxy-specific.** Blocked-proxy detection relied on
   the `x-deny-reason` header; the Cowork egress proxy advertises blocks
   with `X-Proxy-Error: blocked-by-allowlist` instead. Even probing the
   right host root would have read that 403 as "real host responded".

Consequence: `check-env` recommends the GitHub bootstrap stage, the session
plans around it, and the install fails exactly the way the command exists
to preempt. A capability probe that can be wrong in the optimistic
direction is worse than none: `check-env`'s whole value is trustworthy
pessimism (see issue 016).

## Solution

Probe the asset path **end to end** with a real, tiny asset, and require
success — not merely a response:

- New `_probe_release_asset()`: requests the `checksums.txt` of a known
  release (newest entry in `references/quarto-checksums.json`, falling back
  to a pinned constant), following the full redirect chain.
- Success = final status 2xx. The asset is known to exist, so any non-2xx
  means the path is unusable for bootstrap — no header sniffing needed.
- Cheap by construction: HEAD first, one 1-byte ranged GET (`Range:
  bytes=0-0`) as the fallback for HEAD-hostile servers.
- `github_assets` in `check_env()` now comes from this probe; the three
  host-root probes (`pypi`, `github_api`, `playwright_cdn`) keep the old
  semantics, which remain correct for them.

## Acceptance criteria

- [x] In the sandbox that produced the false positive, `check-env` reports
      `github_assets ✗` and recommends the upload path. (Verified live.)
- [x] On a network where assets genuinely resolve, the probe returns True
      (2xx via HEAD or ranged GET; covered by monkeypatched tests).
- [x] The observed proxy signature (403 + `X-Proxy-Error`, no
      `x-deny-reason`) is a regression test.
- [x] Probe stays cheap (≤ 2 small requests) and works with an empty
      registry.

---

**Resolution (2026-07-06):** implemented as proposed in both skills'
copies of the machinery, with 7 new tests in this suite and 3 contract
re-tests in the sibling website skill's suite, including the observed
proxy signature as a regression case. Verified live in the sandbox that
produced the false positive: `check-env` now reports `github_assets` ✗
there and recommends the upload path.
