# Quarto + shot-scraper setup

How to set up rendering and screenshots in a sandboxed LLM-agent
environment. Non-persistent, repeat each session (~30 seconds).

---

## 0. Probe the environment first

```bash
python -m scripts.sandbox_verification check-env   # ~1 s
```

Cheap probes (PATH binaries, /tmp, PyPI, GitHub API, GitHub asset CDN,
Playwright CDN) that answer the two planning questions up front: which
Quarto install stage can work here, and whether the screenshot leg exists.
The alternative is discovering each blocked channel through a full-size
failure, a multi-minute pip build, a 60 s Chromium attempt. Blocked-proxy
detection uses the egress proxy's `x-deny-reason` header where present;
a plain HTTP error from the real host still counts as reachable, except
for `github_assets`, which is probed end to end with a real (tiny) release
asset and requires a 2xx: release downloads redirect from `github.com` to
`release-assets.githubusercontent.com`, so a bare host probe can pass on an
allowlist that blocks the redirect target, and proxies advertise blocks
inconsistently (issue 018).

## 1. Quarto

Network availability varies by environment; try the automated chain
**before** asking the user for anything:

```bash
python -m scripts.sandbox_verification bootstrap
```

Stages, in order (each fails fast and falls through):

1. **PATH**: `quarto` already installed (user's machine, pre-provisioned
   sandbox).
2. **GitHub releases**: downloads the tarball **and** the release's
   `checksums.txt` from the same trusted origin, verifies the digest, then
   extracts. Cross-checked against `references/quarto-checksums.json` when
   that registry has an entry for the version. The version to fetch is
   resolved from `--version` → the registry's newest entry → the GitHub
   API's latest-release lookup (rate-limit-tolerant), so the stage works
   out of the box even with an empty registry.
3. **PyPI**: `pip install quarto-cli`, kept as the last automated resort:
   the project ships no wheels, and its sdist build downloads the same
   GitHub release tarball as stage 2; so it only helps in exotic cases
   (e.g. a warm local pip cache).

**Fallback: user-uploaded tarball** (when all stages fail):

1. Go to <https://quarto.org/docs/download/>
2. Download the **Linux** tarball matching `uname -m`:
   - `aarch64` → `quarto-*-linux-arm64.tar.gz`
   - `x86_64` → `quarto-*-linux-amd64.tar.gz`
3. Copy the **SHA-256 checksum** from the download page and paste it to the
   agent.

```bash
python -m scripts.sandbox_verification setup \
  /path/to/uploads/quarto-*-linux-*.tar.gz --sha256 <pasted-checksum>
export PATH="$(ls -d /tmp/quarto-*/bin | head -1):$PATH"
quarto --version
```

Verification is a **hard gate**: `setup` refuses to extract on a mismatch
or when no checksum is available (the `--insecure-skip-verify` override
exists but should not be used; re-download instead). Extraction itself is
hardened against path-traversal archive members.

## 2. shot-scraper + Chromium

```bash
export PLAYWRIGHT_SKIP_VALIDATE_HOST_REQUIREMENTS=1
export PLAYWRIGHT_BROWSERS_PATH=/tmp/pw-browsers
uvx shot-scraper install
```

## 3. libXdamage stub (if needed)

Chromium links against `libXdamage.so.1` but doesn't need it in headless mode.
If missing, compile a no-op stub:

```bash
CHROME_BIN=$(find /tmp/pw-browsers -name headless_shell -type f | head -1)
if ldd "$CHROME_BIN" 2>&1 | grep -q "libXdamage.so.1 => not found"; then
  cat > /tmp/xdamage_stub.c << 'EOF'
void XDamageQueryExtension() {}
void XDamageCreate() {}
void XDamageDestroy() {}
void XDamageSubtract() {}
EOF
  CHROME_DIR=$(dirname "$CHROME_BIN")
  gcc -shared -o "$CHROME_DIR/libXdamage.so.1" /tmp/xdamage_stub.c
  export LD_LIBRARY_PATH="$CHROME_DIR"
fi
```

Requires `gcc`. If unavailable, screenshots won't work; fall back to the
user running `quarto preview` locally and sharing screenshots.

---

## Render and screenshot

**Render:**

```bash
quarto render deck.qmd --to revealjs
```

**Screenshot the pages you just changed (default):**

```bash
export PLAYWRIGHT_SKIP_VALIDATE_HOST_REQUIREMENTS=1
export PLAYWRIGHT_BROWSERS_PATH=/tmp/pw-browsers

# Full-page capture (default; pages scroll)
uvx shot-scraper _site/about.html -o about.png --wait 1000 --width 1280
```

Capture 1–3 changed pages per iteration, not the site; full-site sweeps
at milestones only. Above-the-fold only: add `--height 800`.

**No Chromium? Structural fallback:** when the Playwright CDN is blocked
(`check-env` says so), verify without a browser:

```bash
python -m scripts.sandbox_verification verify-page _site/about.html \
  --expect-in-footer "<legal line>" --expect-title-contains "·"
```

Checks `<title>` (and its separator convention), `lang`, meta
description, `<nav>` links, footer content, and tag balance. It catches
structural breakage but NOT visual problems (layout, spacing, fonts),
so ask the user to eyeball `quarto preview` for those, and say so early.

## Python API

```python
from scripts.sandbox_verification import (
    bootstrap_quarto, verify_checksum, extract_quarto,
    install_shot_scraper, fix_chromium_deps,
    render_site, render_page, screenshot_page, verify_page,
    check_env, render_env_report,
)

out_dir = render_site(project_dir, quarto_bin)      # whole project
html = render_page(project_dir / "about.qmd", quarto_bin)  # one page
report = verify_page(html, expect_in_footer="EIN 33-2886604")
```

`render_site`/`render_page` run with the project as cwd so `_quarto.yml`,
the theme, and relative assets resolve exactly as in `quarto preview`.

**Unverified-theme handoff:** if a pack's `theme.scss` was created or
edited in a session where Quarto never compiled it (check-env tells you),
say so at handoff and give the user a ready-to-render folder with the
one-minute check: `quarto render`, then eyeball typography, link hover,
and component styling. Silent no-ops are the likely failure, not a loud
compile error.

## Maintaining `references/quarto-checksums.json`

Optional registry of known-good tarball digests. Populate entries from the
official release asset
`https://github.com/quarto-dev/quarto-cli/releases/download/v{VERSION}/quarto-{VERSION}-checksums.txt`.
When populated, the `setup` command can resolve an uploaded tarball's
expected digest by filename, and the GitHub bootstrap stage cross-checks the
live `checksums.txt` against it. An empty registry disables only these
conveniences; the GitHub stage still verifies against the release's own
`checksums.txt`, and `setup` still accepts a pasted `--sha256`.

## Limitations

- Non-persistent: `/tmp` is wiped between sessions.
- No `sudo`: stub compilation needs `gcc` in a writable `/tmp`.
- Network: varies by sandbox; some allow PyPI but block the GitHub asset
  CDN, some the reverse; some block the Playwright CDN (then screenshots
  are unavailable, fall back to the user's local `quarto preview`). This
  is why `bootstrap` tries every stage before asking for an upload.
- `file://` URLs: Chromium may reject triple-slash; shot-scraper handles bare
  paths. Fall back to `python3 -m http.server` if needed.
- Architecture: tarball must match `uname -m`.
