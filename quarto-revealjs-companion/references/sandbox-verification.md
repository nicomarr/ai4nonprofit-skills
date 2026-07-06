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

**Screenshot the slides you just changed (default):**

```bash
export PLAYWRIGHT_SKIP_VALIDATE_HOST_REQUIREMENTS=1
export PLAYWRIGHT_BROWSERS_PATH=/tmp/pw-browsers

# Title slide
uvx shot-scraper /path/to/deck.html -o slide-0.png --wait 2000

# Specific slide (0-indexed)
uvx shot-scraper /path/to/deck.html \
  --javascript "Reveal.slide(5)" --wait 1000 -o slide-5.png
```

Each screenshot the agent views costs meaningful context; capture 1–3
changed slides per iteration, not the deck.

**No Chromium? Structural fallback:** when the Playwright CDN is blocked
(`check-env` says so), verify the render without a browser:

```bash
python -m scripts.sandbox_verification verify-html deck.html --expect-slides N
```

Stdlib-only checks: top-level `<section>` count (with the linter-count
guard: N linter slides should render as N+1 sections when the deck has a
frontmatter title), speaker-note blocks, tag balance with line numbers,
and `Reveal.initialize` presence. Exit 0/1 on verdict. It catches
structural breakage (merged slides from an unclosed fence, unbalanced
markup, a deck that never boots) but NOT visual problems, overflow,
layout, missing images; so ask the user to eyeball `quarto preview` for
those, and say so early.

**Slide numbering (linter vs. reveal.js):** the linter numbers body
slides **1-based** from the first `#`/`##` heading; reveal.js is
**0-based** and Quarto renders the frontmatter title as **slide 0**. So
for the usual case (deck has a frontmatter `title:`), linter slide *N* is
exactly `Reveal.slide(N)` / `screenshot_range(html, [N])`: the title
slide absorbs the off-by-one. **Precondition:** a title-less deck has no
slide 0 offset, and every screenshot index shifts down by one; check the
frontmatter before trusting the correspondence.

**Full-deck sweep (milestones only: all slides drafted, final sign-off):**

```bash
TOTAL=17
for i in $(seq 0 $((TOTAL - 1))); do
  uvx shot-scraper /path/to/deck.html \
    --javascript "Reveal.slide($i)" --wait 1000 -o "slide-$i.png"
done
```

**Fallback**: if bare paths fail, serve over localhost:

```bash
cd /path/to/deck-directory
python3 -m http.server 8765 &
uvx shot-scraper http://localhost:8765/deck.html -o slide-0.png --wait 2000
kill %1
```

---

## Python API

`scripts/sandbox_verification.py` wraps the above as importable functions:

```python
from scripts.sandbox_verification import (
    bootstrap_quarto, verify_checksum, extract_quarto,
    install_shot_scraper, fix_chromium_deps,
    render_deck, screenshot_slide, screenshot_range,
    check_env, render_env_report, verify_html,
)

# Incremental verify loop after editing slides 5-7:
html = render_deck(qmd_path, quarto_bin)           # renders IN PLACE by default
pngs = screenshot_range(html, [5, 6, 7], out_dir, env=env)
```

`render_deck` renders in the deck's own directory by default so the project
`_quarto.yml` and relative `assets/` resolve exactly as in the user's
`quarto preview`; pass `output_dir=` (or hit a read-only source dir) and it
copies the **whole** deck directory there first instead of the lone `.qmd`.

Also usable via CLI:

```bash
python -m scripts.sandbox_verification check-env
python -m scripts.sandbox_verification bootstrap
python -m scripts.sandbox_verification setup /path/to/quarto-*.tar.gz --sha256 <digest>
python -m scripts.sandbox_verification screenshot deck.html 0 slide-0.png
python -m scripts.sandbox_verification verify-html deck.html --expect-slides 10
```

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
