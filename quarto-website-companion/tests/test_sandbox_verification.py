"""Tests for the website skill's sandbox verification pipeline.

The Quarto bootstrap chain and checksum gating are inherited from the
quarto-revealjs-companion skill and re-tested here at the contract level;
the website-shaped pieces (render_site, render_page, screenshot_page,
verify_page) get their own coverage with fake binaries and synthetic HTML
so no live Quarto or Chromium is required.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT))

from scripts.sandbox_verification import (  # noqa: E402
    ChecksumMismatchError,
    QuartoUnavailableError,
    bootstrap_quarto,
    verify_checksum,
    extract_quarto,
    render_site,
    render_page,
    screenshot_page,
    verify_page,
    _project_output_dir,
)
from scripts import sandbox_verification as sv  # noqa: E402


class TestChecksumGate:
    """Verification stays a hard gate in the adapted module."""

    def test_mismatch_raises(self, tmp_path):
        f = tmp_path / "blob.bin"
        f.write_bytes(b"quarto site")
        with pytest.raises(ChecksumMismatchError):
            verify_checksum(f, expected="0" * 64)

    def test_traversal_member_rejected(self, tmp_path):
        import io
        import tarfile
        tarball = tmp_path / "evil.tar.gz"
        with tarfile.open(tarball, "w:gz") as tar:
            info = tarfile.TarInfo(name="../evil.txt")
            info.size = 5
            tar.addfile(info, io.BytesIO(b"pwned"))
        with pytest.raises(Exception):
            extract_quarto(tarball, install_dir=tmp_path / "out")
        assert not (tmp_path / "evil.txt").exists()


class TestBootstrapContract:
    """Chain order and clean failure carry over unchanged."""

    def test_github_before_pypi(self, monkeypatch):
        calls: list[str] = []
        monkeypatch.setattr("shutil.which", lambda name: None)
        monkeypatch.setattr(sv, "_quarto_from_github",
                            lambda *a, **kw: calls.append("github"))
        monkeypatch.setattr(sv, "_quarto_from_pypi",
                            lambda **kw: calls.append("pypi"))
        with pytest.raises(QuartoUnavailableError):
            bootstrap_quarto(version="1.0.0")
        assert calls == ["github", "pypi"]

    def test_cli_bootstrap_clean_failure(self, monkeypatch, capsys):
        def unavailable(version=None):
            raise QuartoUnavailableError("Go to https://quarto.org/... ")
        monkeypatch.setattr(sv, "bootstrap_quarto", unavailable)
        rc = sv._cli(["bootstrap"])
        captured = capsys.readouterr()
        assert rc == 3
        assert "quarto.org" in captured.err
        assert "Traceback" not in captured.err


class TestRenderSite:
    """Whole-project renders resolve the configured output dir."""

    def _fake_quarto(self, tmp_path: Path, script: str) -> Path:
        fake = tmp_path / "quarto"
        fake.write_text(f"#!/bin/sh\n{script}\n")
        fake.chmod(0o755)
        return fake

    def test_render_site_returns_output_dir(self, tmp_path):
        proj = tmp_path / "site"
        proj.mkdir()
        (proj / "_quarto.yml").write_text(
            "project:\n  type: website\n  output-dir: _site\n")
        fake = self._fake_quarto(tmp_path, "mkdir -p _site && echo ok")
        out = render_site(proj, fake)
        assert out == (proj / "_site").resolve()

    def test_output_dir_respects_config(self, tmp_path):
        proj = tmp_path / "site"
        proj.mkdir()
        (proj / "_quarto.yml").write_text(
            "project:\n  output-dir: public\n")
        assert _project_output_dir(proj) == (proj / "public").resolve()

    def test_output_dir_defaults_to_site(self, tmp_path):
        assert _project_output_dir(tmp_path) == (tmp_path / "_site").resolve()

    def test_render_page_parses_output_created(self, tmp_path):
        proj = tmp_path / "site"
        proj.mkdir()
        page = proj / "about.qmd"
        page.write_text("---\npagetitle: t\n---\n")
        html = proj / "_site" / "about.html"
        fake = self._fake_quarto(
            tmp_path,
            "mkdir -p _site && echo body > _site/about.html && "
            "echo 'Output created: _site/about.html'")
        assert render_page(page, fake) == html.resolve()

    def test_render_failure_raises(self, tmp_path):
        proj = tmp_path / "site"
        proj.mkdir()
        fake = self._fake_quarto(tmp_path, "echo boom >&2; exit 1")
        with pytest.raises(RuntimeError):
            render_site(proj, fake)


def _page_html(title="About · Example Site", lang=' lang="en"', meta=True,
               nav=True, footer="© Example Community Organisation",
               broken=False) -> str:
    """Build a minimal website page for verify_page tests."""
    meta_tag = ('<meta name="description" content="d">' if meta else "")
    nav_html = ('<nav><a href="about.html">About</a>'
                '<a href="contact.html">Contact</a></nav>' if nav else "")
    body_close = "" if broken else "</div>"
    return (f'<!DOCTYPE html><html{lang}><head><title>{title}</title>'
            f'{meta_tag}</head><body>{nav_html}<div><p>content</p>'
            f'{body_close}<footer>{footer}</footer></body></html>')


class TestVerifyPage:
    """Browser-free structural checks for rendered pages."""

    def test_clean_page_ok(self, tmp_path):
        f = tmp_path / "about.html"
        f.write_text(_page_html())
        report = verify_page(f, expect_in_footer="Example Community",
                             expect_title_contains="·")
        assert report.ok
        assert report.lang == "en"
        assert len(report.nav_links) == 2

    def test_missing_footer_text_warns(self, tmp_path):
        f = tmp_path / "about.html"
        f.write_text(_page_html(footer="wrong"))
        report = verify_page(f, expect_in_footer="Example Community")
        assert not report.ok
        assert any("footer" in w for w in report.warnings)

    def test_missing_nav_warns(self, tmp_path):
        f = tmp_path / "p.html"
        f.write_text(_page_html(nav=False))
        report = verify_page(f)
        assert any("nav" in w for w in report.warnings)
        assert verify_page(f, expect_nav=False).ok

    def test_title_convention_checked(self, tmp_path):
        f = tmp_path / "p.html"
        f.write_text(_page_html(title="About - Example Site"))
        report = verify_page(f, expect_title_contains="·")
        assert any("<title>" in w for w in report.warnings)

    def test_mismatched_tags_fail(self, tmp_path):
        f = tmp_path / "p.html"
        f.write_text(_page_html(broken=True))
        report = verify_page(f)
        assert not report.ok and report.tag_errors

    def test_missing_lang_and_meta_warn(self, tmp_path):
        f = tmp_path / "p.html"
        f.write_text(_page_html(lang="", meta=False))
        report = verify_page(f)
        joined = " ".join(report.warnings)
        assert "lang" in joined and "meta description" in joined


class TestNewApiSurface:
    """Signature-level checks (no Chromium needed)."""

    def test_screenshot_page_signature(self):
        import inspect
        params = list(inspect.signature(screenshot_page).parameters)
        assert params[:2] == ["html_path", "output_path"]
        assert "full_page" in params

    def test_check_env_recommends_verify_page(self):
        caps = {"quarto_on_path": True, "uvx": False, "gcc": True,
                "tmp_writable": True, "pypi": True, "github_api": True,
                "github_assets": True, "playwright_cdn": False}
        assert "verify_page()" in sv.render_env_report(caps)


# ── End-to-end release-asset probe (issue 018; contract re-test of the ──────
# ── machinery shared with quarto-revealjs-companion) ───────────────────────────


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

    def test_proxy_403_means_blocked_regardless_of_headers(self, monkeypatch):
        """Issue 018 regression: the observed Cowork-sandbox signature.

        The egress proxy answered 403 with an ``X-Proxy-Error`` header (not
        ``x-deny-reason``) on the redirect target; header-agnostic
        strictness, non-2xx on an asset known to exist, must read it as
        blocked.
        """
        import email
        import urllib.error

        def fake_urlopen(req, timeout=5):
            raise urllib.error.HTTPError(
                req.full_url, 403, "Forbidden",
                hdrs=email.message_from_string(
                    "X-Proxy-Error: blocked-by-allowlist"),
                fp=None)

        monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
        assert sv._probe_release_asset(version="1.9.38") is False

    def test_check_env_assets_use_end_to_end_probe(self, monkeypatch):
        """github_assets must come from the asset probe, not a host probe."""
        monkeypatch.setattr(sv, "_probe_url", lambda url, timeout=5: True)
        monkeypatch.setattr(
            sv, "_probe_release_asset", lambda timeout=5: False)
        caps = sv.check_env()
        assert caps["github_assets"] is False   # despite hosts probing ✓
        assert caps["pypi"] is True
