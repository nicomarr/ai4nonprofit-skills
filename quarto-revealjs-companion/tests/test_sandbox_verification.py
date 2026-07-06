"""Smoke tests for the sandbox verification pipeline.

Red-green TDD: this test was written BEFORE scripts/sandbox_verification.py
existed. It should fail with ImportError initially, then pass once the module
is implemented.

These tests require a sandboxed Linux environment with:
- A Quarto Linux tarball uploaded by the user
- Network access to download Playwright's Chromium
- gcc for the libXdamage stub (if needed)

Tests are skipped automatically when prerequisites are missing.
"""

import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

# ── Skip conditions ──────────────────────────────────────────────────────────

SKILL_ROOT = Path(__file__).resolve().parent.parent
EXAMPLE_DECK = SKILL_ROOT / "styles" / "default" / "examples" / "example-board-meeting.qmd"

# Find an uploaded Quarto tarball (glob for any version)
_tarball_candidates = list(Path("/tmp").glob("quarto-*-linux-*.tar.gz"))
if not _tarball_candidates:
    # Also check common upload paths
    for upload_dir in [Path.home() / "uploads", Path("/uploads")]:
        if upload_dir.exists():
            _tarball_candidates.extend(upload_dir.glob("quarto-*-linux-*.tar.gz"))

QUARTO_TARBALL = _tarball_candidates[0] if _tarball_candidates else None

skip_not_linux = pytest.mark.skipif(
    platform.system() != "Linux",
    reason="Sandbox verification only runs on Linux",
)
skip_no_tarball = pytest.mark.skipif(
    QUARTO_TARBALL is None,
    reason="No Quarto Linux tarball found; upload one to /tmp or ~/uploads",
)
skip_no_gcc = pytest.mark.skipif(
    shutil.which("gcc") is None,
    reason="gcc not available; can't build libXdamage stub if needed",
)
skip_no_uvx = pytest.mark.skipif(
    shutil.which("uvx") is None,
    reason="uvx not available; can't install shot-scraper",
)


# ── Import the module under test ─────────────────────────────────────────────

# This is the RED step: the module doesn't exist yet, so this import fails.
from scripts.sandbox_verification import (
    ChecksumMismatchError,
    QuartoUnavailableError,
    bootstrap_quarto,
    verify_checksum,
    extract_quarto,
    install_shot_scraper,
    fix_chromium_deps,
    load_known_checksums,
    render_deck,
    screenshot_slide,
    screenshot_range,
)


def _install_or_skip(browsers_path):
    """Run install_shot_scraper, skipping the test if the CDN is blocked.

    Several sandboxes allowlist PyPI but block the Playwright browser CDN;
    that is an environment property, not a code defect, so the dependent
    tests skip rather than fail.

    Args:
        browsers_path: Passed through to install_shot_scraper.

    Returns:
        The environment dict from install_shot_scraper.
    """
    try:
        return install_shot_scraper(browsers_path=browsers_path)
    except RuntimeError as exc:
        pytest.skip(f"Playwright Chromium not installable here: {exc}")


# ── Tests ────────────────────────────────────────────────────────────────────


class TestVerifyChecksum:
    """Test SHA-256 verification of the uploaded tarball."""

    @skip_no_tarball
    def test_checksum_returns_hex_string(self):
        """verify_checksum should return a 64-char hex SHA-256 digest."""
        digest = verify_checksum(QUARTO_TARBALL)
        assert isinstance(digest, str)
        assert len(digest) == 64
        assert all(c in "0123456789abcdef" for c in digest)

    @skip_no_tarball
    def test_checksum_matches_known_value(self):
        """Running verify_checksum twice should return the same digest."""
        digest1 = verify_checksum(QUARTO_TARBALL)
        digest2 = verify_checksum(QUARTO_TARBALL)
        assert digest1 == digest2

    def test_checksum_raises_on_missing_file(self):
        """verify_checksum should raise FileNotFoundError for a bad path."""
        with pytest.raises(FileNotFoundError):
            verify_checksum(Path("/tmp/nonexistent-quarto-tarball.tar.gz"))


@skip_not_linux
@skip_no_tarball
class TestExtractQuarto:
    """Test Quarto tarball extraction."""

    def test_extract_returns_quarto_path(self, tmp_path):
        """extract_quarto should return the path to the quarto binary."""
        quarto_bin = extract_quarto(QUARTO_TARBALL, install_dir=tmp_path)
        assert quarto_bin.exists()
        assert quarto_bin.name == "quarto"

    def test_quarto_runs(self, tmp_path):
        """The extracted quarto binary should print a version string."""
        quarto_bin = extract_quarto(QUARTO_TARBALL, install_dir=tmp_path)
        result = subprocess.run(
            [str(quarto_bin), "--version"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert result.returncode == 0
        # Version string should be digits and dots
        version = result.stdout.strip()
        assert all(c in "0123456789." for c in version), f"Unexpected version: {version}"


@skip_not_linux
@skip_no_uvx
class TestInstallShotScraper:
    """Test shot-scraper + Chromium installation."""

    def test_install_returns_shot_scraper_path(self, tmp_path):
        """install_shot_scraper should return a working shot-scraper command."""
        env = _install_or_skip(tmp_path / "pw-browsers")
        # env should be a dict of environment variables needed for shot-scraper
        assert isinstance(env, dict)
        assert "PLAYWRIGHT_BROWSERS_PATH" in env
        assert "PLAYWRIGHT_SKIP_VALIDATE_HOST_REQUIREMENTS" in env


@skip_not_linux
@skip_no_uvx
@skip_no_gcc
class TestFixChromiumDeps:
    """Test libXdamage stub creation."""

    def test_fix_deps_succeeds(self, tmp_path):
        """fix_chromium_deps should succeed (building stub if needed)."""
        # First install shot-scraper to get Chromium
        env = _install_or_skip(tmp_path / "pw-browsers")
        result = fix_chromium_deps(browsers_path=tmp_path / "pw-browsers")
        # result should be a (possibly updated) env dict
        assert isinstance(result, dict)


@skip_not_linux
@skip_no_tarball
@skip_no_uvx
@skip_no_gcc
class TestRenderDeck:
    """Test Quarto rendering."""

    def test_render_produces_html(self, tmp_path):
        """render_deck should produce an HTML file."""
        quarto_bin = extract_quarto(QUARTO_TARBALL, install_dir=tmp_path / "quarto")
        html_path = render_deck(
            qmd_path=EXAMPLE_DECK,
            quarto_bin=quarto_bin,
            output_dir=tmp_path / "output",
        )
        assert html_path.exists()
        assert html_path.suffix == ".html"
        assert html_path.stat().st_size > 10_000  # should be substantial


@skip_not_linux
@skip_no_tarball
@skip_no_uvx
@skip_no_gcc
class TestScreenshotSlide:
    """Test the full render → screenshot pipeline."""

    def test_screenshot_produces_png(self, tmp_path):
        """screenshot_slide should produce a non-trivial PNG file."""
        # Setup
        quarto_bin = extract_quarto(QUARTO_TARBALL, install_dir=tmp_path / "quarto")
        env = _install_or_skip(tmp_path / "pw-browsers")
        env.update(fix_chromium_deps(browsers_path=tmp_path / "pw-browsers"))

        # Render
        html_path = render_deck(
            qmd_path=EXAMPLE_DECK,
            quarto_bin=quarto_bin,
            output_dir=tmp_path / "output",
        )

        # Screenshot title slide
        png_path = tmp_path / "slide-0.png"
        screenshot_slide(
            html_path=html_path,
            slide_number=0,
            output_path=png_path,
            env=env,
        )
        assert png_path.exists()
        assert png_path.stat().st_size > 5_000  # a real slide screenshot is >5KB

    def test_screenshot_specific_slide(self, tmp_path):
        """screenshot_slide should navigate to the requested slide number."""
        # Setup
        quarto_bin = extract_quarto(QUARTO_TARBALL, install_dir=tmp_path / "quarto")
        env = _install_or_skip(tmp_path / "pw-browsers")
        env.update(fix_chromium_deps(browsers_path=tmp_path / "pw-browsers"))

        # Render
        html_path = render_deck(
            qmd_path=EXAMPLE_DECK,
            quarto_bin=quarto_bin,
            output_dir=tmp_path / "output",
        )

        # Screenshot slide 0 and slide 5, they should differ
        png_0 = tmp_path / "slide-0.png"
        png_5 = tmp_path / "slide-5.png"
        screenshot_slide(html_path, 0, png_0, env=env)
        screenshot_slide(html_path, 5, png_5, env=env)

        assert png_0.stat().st_size != png_5.stat().st_size, (
            "Slide 0 and slide 5 produced identical files; navigation may not be working"
        )


# ── Checksum enforcement & safe extraction (issue 002) ───────────────────────


class TestChecksumEnforcement:
    """verify_checksum with an expected digest must be a hard gate."""

    def test_matching_expected_digest_passes(self, tmp_path):
        """A correct expected digest should return normally."""
        f = tmp_path / "blob.bin"
        f.write_bytes(b"hello quarto")
        digest = verify_checksum(f)
        assert verify_checksum(f, expected=digest) == digest

    def test_expected_digest_is_case_insensitive(self, tmp_path):
        """Uppercase pasted digests should still match."""
        f = tmp_path / "blob.bin"
        f.write_bytes(b"hello quarto")
        digest = verify_checksum(f)
        assert verify_checksum(f, expected=digest.upper()) == digest

    def test_mismatched_digest_raises(self, tmp_path):
        """A wrong expected digest must raise ChecksumMismatchError."""
        f = tmp_path / "blob.bin"
        f.write_bytes(b"hello quarto")
        with pytest.raises(ChecksumMismatchError):
            verify_checksum(f, expected="0" * 64)

    def test_extract_quarto_verifies_before_extraction(self, tmp_path):
        """extract_quarto(expected_sha256=...) must refuse a bad tarball."""
        import tarfile
        tarball = tmp_path / "quarto-9.9.9-linux-amd64.tar.gz"
        src = tmp_path / "quarto-9.9.9" / "bin"
        src.mkdir(parents=True)
        (src / "quarto").write_text("#!/bin/sh\necho 9.9.9\n")
        with tarfile.open(tarball, "w:gz") as tar:
            tar.add(tmp_path / "quarto-9.9.9", arcname="quarto-9.9.9")
        with pytest.raises(ChecksumMismatchError):
            extract_quarto(tarball, install_dir=tmp_path / "out",
                           expected_sha256="0" * 64)
        assert not (tmp_path / "out").exists()  # nothing extracted


class TestSafeExtraction:
    """Malicious tar members must never escape the install directory."""

    def test_path_traversal_member_is_rejected(self, tmp_path):
        """A '../evil' member must abort extraction."""
        import io
        import tarfile
        tarball = tmp_path / "evil.tar.gz"
        with tarfile.open(tarball, "w:gz") as tar:
            data = b"pwned"
            info = tarfile.TarInfo(name="../evil.txt")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        with pytest.raises(Exception):  # tarfile filter or manual check
            extract_quarto(tarball, install_dir=tmp_path / "out")
        assert not (tmp_path / "evil.txt").exists()


# ── Bootstrap chain (issue 003) ──────────────────────────────────────────────


class TestBootstrapQuarto:
    """bootstrap_quarto should try PATH, then PyPI, then GitHub, then raise."""

    def test_path_stage_short_circuits(self, tmp_path, monkeypatch):
        """A quarto already on PATH must be returned without network calls."""
        fake = tmp_path / "quarto"
        fake.write_text("#!/bin/sh\n")
        fake.chmod(0o755)
        monkeypatch.setattr("shutil.which",
                            lambda name: str(fake) if name == "quarto" else None)
        called = []
        monkeypatch.setattr(
            "scripts.sandbox_verification._quarto_from_pypi",
            lambda **kw: called.append("pypi"))
        assert bootstrap_quarto() == fake
        assert called == []

    def test_all_stages_failing_raises_with_instructions(self, monkeypatch):
        """When every stage fails, the error must carry upload instructions."""
        monkeypatch.setattr("shutil.which", lambda name: None)
        monkeypatch.setattr(
            "scripts.sandbox_verification._quarto_from_pypi",
            lambda **kw: None)
        monkeypatch.setattr(
            "scripts.sandbox_verification._quarto_from_github",
            lambda *a, **kw: None)
        with pytest.raises(QuartoUnavailableError) as excinfo:
            bootstrap_quarto(version="1.0.0")
        assert "quarto.org/docs/download" in str(excinfo.value)

    def test_empty_registry_loads_as_empty_dict(self, tmp_path):
        """A registry file with null/absent digests should load as empty."""
        reg = tmp_path / "quarto-checksums.json"
        reg.write_text('{"releases": {"1.0.0": {"linux-amd64": null}}}')
        assert load_known_checksums(reg) == {"1.0.0": {}}

    def test_missing_registry_loads_as_empty_dict(self, tmp_path):
        """A missing registry file should not raise."""
        assert load_known_checksums(tmp_path / "nope.json") == {}


# ── Incremental screenshots (issue 001) & timeouts (issue 010) ───────────────


class TestNewApiSurface:
    """Signature-level checks that don't need Quarto or Chromium."""

    def test_screenshot_range_is_exposed(self):
        """screenshot_range should accept (html, numbers, dir, env, wait)."""
        import inspect
        params = list(inspect.signature(screenshot_range).parameters)
        assert params[:3] == ["html_path", "slide_numbers", "output_dir"]

    def test_install_timeout_default_is_generous(self):
        """Cold Chromium downloads need > 120 s (issue 010)."""
        import inspect
        sig = inspect.signature(install_shot_scraper)
        assert sig.parameters["timeout"].default >= 300

    def test_render_deck_defaults_to_in_place(self, tmp_path):
        """With no output_dir and a writable source dir, render is in place.

        Uses a fake 'quarto' that just records its cwd, so no real Quarto is
        needed.
        """
        deck_dir = tmp_path / "proj"
        deck_dir.mkdir()
        deck = deck_dir / "deck.qmd"
        deck.write_text("---\ntitle: t\n---\n\n## S\n\n- a\n")
        html = deck_dir / "deck.html"
        fake_quarto = tmp_path / "quarto"
        fake_quarto.write_text(
            "#!/bin/sh\n"
            f"pwd > {tmp_path}/cwd.txt\n"
            f"echo body > {html}\n"
            "echo 'Output created: deck.html'\n"
        )
        fake_quarto.chmod(0o755)
        result = render_deck(deck, fake_quarto)
        assert result == html.resolve()
        recorded_cwd = (tmp_path / "cwd.txt").read_text().strip()
        assert Path(recorded_cwd).resolve() == deck_dir.resolve()

    def test_render_deck_output_dir_copies_whole_project(self, tmp_path):
        """With output_dir set, _quarto.yml and assets/ must come along."""
        deck_dir = tmp_path / "proj"
        (deck_dir / "assets").mkdir(parents=True)
        (deck_dir / "_quarto.yml").write_text("format:\n  revealjs: default\n")
        (deck_dir / "assets" / "img.png").write_bytes(b"\x89PNG")
        deck = deck_dir / "deck.qmd"
        deck.write_text("---\ntitle: t\n---\n\n## S\n\n- a\n")
        out = tmp_path / "render-out"
        fake_quarto = tmp_path / "quarto"
        fake_quarto.write_text(
            "#!/bin/sh\n"
            "echo body > deck.html\n"
            "echo 'Output created: deck.html'\n"
        )
        fake_quarto.chmod(0o755)
        result = render_deck(deck, fake_quarto, output_dir=out)
        work = out / "proj"
        assert result == (work / "deck.html").resolve()
        assert (work / "_quarto.yml").exists()
        assert (work / "assets" / "img.png").exists()


# ── Bootstrap reordering & version discovery (issues 012-014) ────────────────


class TestBootstrapOrderAndDiscovery:
    """v0.2.1: GitHub before PyPI; version self-discovery; clean CLI failure."""

    def test_github_stage_attempted_before_pypi(self, monkeypatch):
        """The chain must try GitHub before falling back to PyPI."""
        calls: list[str] = []
        monkeypatch.setattr("shutil.which", lambda name: None)
        monkeypatch.setattr(
            "scripts.sandbox_verification._quarto_from_github",
            lambda *a, **kw: calls.append("github"))
        monkeypatch.setattr(
            "scripts.sandbox_verification._quarto_from_pypi",
            lambda **kw: calls.append("pypi"))
        with pytest.raises(QuartoUnavailableError):
            bootstrap_quarto(version="1.0.0")
        assert calls == ["github", "pypi"]

    def test_version_discovery_used_when_registry_empty(self, monkeypatch, tmp_path):
        """With no pin and an empty registry, the API lookup feeds GitHub."""
        seen: dict[str, str] = {}
        monkeypatch.setattr("shutil.which", lambda name: None)
        monkeypatch.setattr(
            "scripts.sandbox_verification._latest_quarto_version",
            lambda timeout=15: "9.9.9")

        def fake_github(version, download_dir, known, timeout=300):
            seen["version"] = version
            fake = tmp_path / "quarto"
            fake.write_text("#!/bin/sh\n")
            return fake

        monkeypatch.setattr(
            "scripts.sandbox_verification._quarto_from_github", fake_github)
        empty_registry = tmp_path / "quarto-checksums.json"
        empty_registry.write_text('{"releases": {}}')
        result = bootstrap_quarto(checksums_file=empty_registry)
        assert seen["version"] == "9.9.9"
        assert result.name == "quarto"

    def test_latest_version_parses_tag(self, monkeypatch):
        """A normal API payload yields the version with 'v' stripped."""
        import io
        from scripts import sandbox_verification as sv

        class FakeResponse(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        monkeypatch.setattr(
            "urllib.request.urlopen",
            lambda req, timeout=15: FakeResponse(b'{"tag_name": "v1.7.32"}'))
        assert sv._latest_quarto_version() == "1.7.32"

    def test_latest_version_rate_limited_returns_none(self, monkeypatch):
        """A rate-limit payload (no tag_name) must degrade to None."""
        import io
        from scripts import sandbox_verification as sv

        class FakeResponse(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        monkeypatch.setattr(
            "urllib.request.urlopen",
            lambda req, timeout=15: FakeResponse(
                b'{"message": "API rate limit exceeded"}'))
        assert sv._latest_quarto_version() is None

    def test_latest_version_network_error_returns_none(self, monkeypatch):
        """A URLError must degrade to None, not raise."""
        import urllib.error
        from scripts import sandbox_verification as sv

        def boom(req, timeout=15):
            raise urllib.error.URLError("blocked")

        monkeypatch.setattr("urllib.request.urlopen", boom)
        assert sv._latest_quarto_version() is None

    def test_bootstrap_cli_prints_instructions_not_traceback(
            self, monkeypatch, capsys):
        """The bootstrap subcommand must exit 3 with clean instructions."""
        from scripts import sandbox_verification as sv

        def unavailable(version=None):
            raise QuartoUnavailableError(
                "Go to https://quarto.org/docs/download/ ...")

        monkeypatch.setattr(sv, "bootstrap_quarto", unavailable)
        rc = sv._cli(["bootstrap"])
        captured = capsys.readouterr()
        assert rc == 3
        assert "quarto.org/docs/download" in captured.err
        assert "Traceback" not in captured.err


# ── Screenshot-less HTML verification (issue 015) ────────────────────────────


def _minimal_deck(sections: int, init: bool = True, notes: int = 0) -> str:
    """Build a minimal reveal.js HTML string for verify_html tests.

    Args:
        sections: Number of top-level slide sections.
        init: Whether to include the Reveal.initialize call.
        notes: How many sections get a speaker-notes aside.

    Returns:
        A complete HTML document string.
    """
    body = ""
    for i in range(sections):
        aside = ('<aside class="notes">n</aside>' if i < notes else "")
        body += f"<section><h2>S{i}</h2><p>x</p>{aside}</section>\n"
    script = "<script>Reveal.initialize({});</script>" if init else ""
    return (f"<!DOCTYPE html><html><head><title>t</title></head><body>"
            f"<div class='reveal'><div class='slides'>{body}</div></div>"
            f"{script}</body></html>")


class TestVerifyHtml:
    """Structural verification must work with no browser at all."""

    def test_clean_deck_is_ok(self, tmp_path):
        """A well-formed deck passes with correct counts."""
        from scripts.sandbox_verification import verify_html
        f = tmp_path / "deck.html"
        f.write_text(_minimal_deck(sections=5, notes=3))
        report = verify_html(f)
        assert report.ok
        assert report.sections == 5
        assert report.notes == 3

    def test_nested_sections_count_once(self, tmp_path):
        """A vertical stack (section in section) is one top-level slide."""
        from scripts.sandbox_verification import verify_html
        html = _minimal_deck(sections=2).replace(
            "<section><h2>S0</h2><p>x</p></section>",
            "<section><section><h2>a</h2></section>"
            "<section><h2>b</h2></section></section>")
        f = tmp_path / "deck.html"
        f.write_text(html)
        assert verify_html(f).sections == 2

    def test_mismatched_tag_reported(self, tmp_path):
        """Unbalanced markup must fail the verdict with a located error."""
        from scripts.sandbox_verification import verify_html
        f = tmp_path / "deck.html"
        f.write_text(_minimal_deck(3).replace("</p></section>", "</section>", 1))
        report = verify_html(f)
        assert not report.ok
        assert any("mismatched" in e for e in report.tag_errors)

    def test_missing_reveal_init_fails(self, tmp_path):
        """A deck that never boots reveal.js must fail the verdict."""
        from scripts.sandbox_verification import verify_html
        f = tmp_path / "deck.html"
        f.write_text(_minimal_deck(3, init=False))
        report = verify_html(f)
        assert not report.ok
        assert any("Reveal.initialize" in w for w in report.warnings)

    def test_slide_count_guard_title_offset(self, tmp_path):
        """linter slides + 1 (title) sections → guard passes cleanly."""
        from scripts.sandbox_verification import verify_html
        f = tmp_path / "deck.html"
        f.write_text(_minimal_deck(11))
        report = verify_html(f, expected_slides=10)
        assert report.slide_count_matches is True
        assert report.ok and not report.warnings

    def test_slide_count_guard_titleless_warns(self, tmp_path):
        """Exactly linter-count sections → pass, but warn about the offset."""
        from scripts.sandbox_verification import verify_html
        f = tmp_path / "deck.html"
        f.write_text(_minimal_deck(10))
        report = verify_html(f, expected_slides=10)
        assert report.slide_count_matches is True
        assert any("offset by one" in w for w in report.warnings)

    def test_slide_count_guard_mismatch_fails(self, tmp_path):
        """Any other section count must fail the guard and the verdict."""
        from scripts.sandbox_verification import verify_html
        f = tmp_path / "deck.html"
        f.write_text(_minimal_deck(7))
        report = verify_html(f, expected_slides=10)
        assert report.slide_count_matches is False
        assert not report.ok


# ── Environment capability probe (issue 016) ─────────────────────────────────


class TestCheckEnv:
    """check_env report assembly (probes monkeypatched, no live network)."""

    def test_report_keys_complete(self, monkeypatch):
        """Every documented capability key must be present."""
        from scripts import sandbox_verification as sv
        monkeypatch.setattr(sv, "_probe_url", lambda url, timeout=5: True)
        monkeypatch.setattr(
            sv, "_probe_release_asset", lambda timeout=5: True)
        caps = sv.check_env()
        assert set(caps) == {"quarto_on_path", "uvx", "gcc", "tmp_writable",
                             "pypi", "github_api", "github_assets",
                             "playwright_cdn"}

    def test_blocked_assets_recommends_upload(self, monkeypatch):
        """No PATH quarto + blocked asset CDN → upload recommendation."""
        from scripts import sandbox_verification as sv
        caps = {"quarto_on_path": False, "uvx": True, "gcc": True,
                "tmp_writable": True, "pypi": True, "github_api": False,
                "github_assets": False, "playwright_cdn": False}
        report = sv.render_env_report(caps)
        assert "user-uploaded tarball" in report
        assert "verify_html()" in report  # screenshot fallback named

    def test_reachable_assets_recommends_github_stage(self, monkeypatch):
        """Reachable asset CDN → GitHub stage recommendation."""
        from scripts import sandbox_verification as sv
        caps = {"quarto_on_path": False, "uvx": True, "gcc": True,
                "tmp_writable": True, "pypi": True, "github_api": True,
                "github_assets": True, "playwright_cdn": True}
        report = sv.render_env_report(caps)
        assert "GitHub stage" in report
        assert "Screenshots: available" in report

    def test_probe_deny_reason_header_means_blocked(self, monkeypatch):
        """An HTTP response carrying x-deny-reason is a proxy block."""
        import urllib.error
        from scripts import sandbox_verification as sv

        def fake_urlopen(req, timeout=5):
            raise urllib.error.HTTPError(
                req.full_url, 403, "Forbidden",
                hdrs={"x-deny-reason": "domain_not_allowed"}, fp=None)

        monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
        assert sv._probe_url("https://example.com/") is False

    def test_check_env_assets_use_end_to_end_probe(self, monkeypatch):
        """github_assets must come from the asset probe, not a host probe."""
        from scripts import sandbox_verification as sv
        monkeypatch.setattr(sv, "_probe_url", lambda url, timeout=5: True)
        monkeypatch.setattr(
            sv, "_probe_release_asset", lambda timeout=5: False)
        caps = sv.check_env()
        assert caps["github_assets"] is False   # despite hosts probing ✓
        assert caps["pypi"] is True

    def test_probe_plain_http_error_means_reachable(self, monkeypatch):
        """A 404 from the real host still proves the network path works."""
        import email
        import urllib.error
        from scripts import sandbox_verification as sv

        def fake_urlopen(req, timeout=5):
            raise urllib.error.HTTPError(
                req.full_url, 404, "Not Found",
                hdrs=email.message_from_string(""), fp=None)

        monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
        assert sv._probe_url("https://example.com/") is True


# ── End-to-end release-asset probe (issue 018) ───────────────────────────────


class _FakeResponse:
    """Minimal stand-in for the urlopen context-manager response."""

    def __init__(self, status: int = 200):
        import email
        self.status = status
        self.headers = email.message_from_string("")

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class TestProbeReleaseAsset:
    """_probe_release_asset (issue 018), urlopen monkeypatched throughout."""

    def test_requests_a_real_release_asset(self, monkeypatch):
        """The probe must exercise the actual download URL, not a host root."""
        from scripts import sandbox_verification as sv
        seen = {}

        def fake_urlopen(req, timeout=5):
            seen["url"] = req.full_url
            seen["method"] = req.get_method()
            return _FakeResponse(200)

        monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
        assert sv._probe_release_asset(version="1.9.38") is True
        assert "releases/download/v1.9.38" in seen["url"]
        assert seen["url"].endswith("checksums.txt")
        assert seen["method"] == "HEAD"   # cheap first attempt

    def test_version_defaults_to_newest_registry_entry(self, monkeypatch):
        """Registry-driven version choice keeps the probe asset real."""
        from scripts import sandbox_verification as sv
        seen = {}

        def fake_urlopen(req, timeout=5):
            seen["url"] = req.full_url
            return _FakeResponse(200)

        monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
        monkeypatch.setattr(
            sv, "load_known_checksums",
            lambda checksums_file=None: {"1.7.31": {}, "1.9.38": {}})
        assert sv._probe_release_asset() is True
        assert "v1.9.38" in seen["url"]

    def test_version_falls_back_when_registry_empty(self, monkeypatch):
        """An empty registry must not break the probe."""
        from scripts import sandbox_verification as sv
        seen = {}

        def fake_urlopen(req, timeout=5):
            seen["url"] = req.full_url
            return _FakeResponse(200)

        monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
        monkeypatch.setattr(
            sv, "load_known_checksums", lambda checksums_file=None: {})
        assert sv._probe_release_asset() is True
        assert f"v{sv._PROBE_ASSET_FALLBACK_VERSION}" in seen["url"]

    def test_proxy_403_means_blocked_regardless_of_headers(self, monkeypatch):
        """Issue 018 regression: the observed Cowork-sandbox signature.

        The egress proxy answered 403 with an ``X-Proxy-Error`` header (not
        ``x-deny-reason``) on the redirect target; header-agnostic
        strictness, non-2xx on an asset known to exist, must read it as
        blocked.
        """
        import email
        import urllib.error
        from scripts import sandbox_verification as sv

        def fake_urlopen(req, timeout=5):
            raise urllib.error.HTTPError(
                req.full_url, 403, "Forbidden",
                hdrs=email.message_from_string(
                    "X-Proxy-Error: blocked-by-allowlist"),
                fp=None)

        monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
        assert sv._probe_release_asset(version="1.9.38") is False

    def test_head_rejection_falls_back_to_ranged_get(self, monkeypatch):
        """A HEAD-hostile server gets one 1-byte ranged GET before verdict."""
        import email
        import urllib.error
        from scripts import sandbox_verification as sv
        calls = []

        def fake_urlopen(req, timeout=5):
            calls.append(req.get_method())
            if req.get_method() == "HEAD":
                raise urllib.error.HTTPError(
                    req.full_url, 405, "Method Not Allowed",
                    hdrs=email.message_from_string(""), fp=None)
            return _FakeResponse(206)   # partial content for Range: 0-0

        monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
        assert sv._probe_release_asset(version="1.9.38") is True
        assert calls == ["HEAD", "GET"]

    def test_network_failure_means_blocked(self, monkeypatch):
        """DNS/connection-level failure short-circuits to False."""
        import urllib.error
        from scripts import sandbox_verification as sv

        def fake_urlopen(req, timeout=5):
            raise urllib.error.URLError("no route to host")

        monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
        assert sv._probe_release_asset(version="1.9.38") is False
