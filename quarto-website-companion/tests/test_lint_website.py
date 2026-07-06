"""Tests for the website linter's copy-convention and structure checks.

The binding house conventions are the point of this linter, so every check
gets both a firing test (violation caught) and, where relevant, an
exemption test (verbatim quotes stay legal). Convention checks run against
a synthetic strict config (every convention enabled) so the behaviour is
tested independently of any one pack; the bundled fbb example pages
(excerpts derived from the live site) must additionally lint clean under
the fbb pack's own config, which pins the conventions to reality.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT))

from scripts import lint_website  # noqa: E402
from scripts.lint_website import StyleConfig  # noqa: E402

#: Synthetic config with every convention enabled — behaviour tests use
#: this so they don't depend on which conventions a bundled pack enables.
STRICT_CFG = StyleConfig(
    em_dash_ban=True,
    em_dash_exempt_containers=("details",),
    protected_terms=("community-led programmes",),
    contact_email="hello@example-org.ca",
    title_separator="·",
    content_pages_no_h1=True,
)

#: The bundled fbb pack's real config (acid-test fixture).
FBB_CFG = StyleConfig.from_style_config(
    str(SKILL_ROOT / "styles" / "fbb" / "lint.json"))


def _lint(tmp_path: Path, text: str,
          cfg: StyleConfig = STRICT_CFG) -> list:
    """Write a page and lint it with the given conventions.

    Args:
        tmp_path: pytest tmp directory.
        text: Page source.
        cfg: Conventions to apply (the strict synthetic config by default).

    Returns:
        The findings list.
    """
    page = tmp_path / "page.qmd"
    page.write_text(text, encoding="utf-8")
    return lint_website.lint_file(str(page), cfg)


def _messages(findings: list) -> str:
    return " | ".join(f.message for f in findings)


class TestEmDashBan:
    """Em-dashes are ERRORs in prose, legal inside verbatim quotes."""

    def test_em_dash_in_prose_is_error(self, tmp_path):
        text = ("---\npagetitle: \"T\"\n---\n\n## Section\n\n"
                "Our work — which matters — continues.\n")
        findings = _lint(tmp_path, text)
        assert any(f.severity == "ERROR" and "Em-dash" in f.message
                   for f in findings)

    def test_em_dash_inside_details_is_exempt(self, tmp_path):
        text = ("---\npagetitle: \"T\"\n---\n\n## Section\n\n"
                "<details class=\"bylaw\"><summary>Read</summary>"
                "<blockquote><p>research—regardless of location"
                "</p></blockquote></details>\n")
        findings = _lint(tmp_path, text)
        assert not any("Em-dash" in f.message for f in findings)

    def test_em_dash_in_html_hero_is_error(self, tmp_path):
        """Raw {=html} blocks are page copy; the ban applies there."""
        text = ("---\npagetitle: \"T\"\n---\n\n```{=html}\n"
                "<p class=\"subhead\">Capacity — not dependency</p>\n"
                "```\n")
        findings = _lint(tmp_path, text)
        assert any("Em-dash" in f.message for f in findings)

    def test_ban_off_by_default(self, tmp_path):
        text = "---\npagetitle: \"T\"\n---\n\nA — B.\n"
        findings = _lint(tmp_path, text, cfg=StyleConfig())
        assert not any("Em-dash" in f.message for f in findings)


class TestProtectedTerms:
    """Protected terms must stay intact and hyphenated."""

    def test_term_split_across_lines_flagged(self, tmp_path):
        text = ("---\npagetitle: \"T\"\n---\n\n## S\n\n"
                "supporting our community-led\n"
                "programmes everywhere.\n")
        findings = _lint(tmp_path, text)
        assert any("broken across a line" in f.message for f in findings)

    def test_hyphen_dropped_variant_flagged(self, tmp_path):
        text = ("---\npagetitle: \"T\"\n---\n\n## S\n\n"
                "supporting our community led programmes.\n")
        findings = _lint(tmp_path, text)
        assert any("hyphen dropped" in f.message for f in findings)

    def test_intact_term_clean(self, tmp_path):
        text = ("---\npagetitle: \"T\"\n---\n\n## S\n\n"
                "supporting our community-led programmes.\n")
        findings = _lint(tmp_path, text)
        assert not any("community-led" in f.message for f in findings)


class TestContactEmailAndTitles:
    """Only the published address; compound titles join with the separator."""

    def test_foreign_email_flagged(self, tmp_path):
        text = ("---\npagetitle: \"T\"\n---\n\n## S\n\n"
                "Reach us at hello@example.org for details.\n")
        findings = _lint(tmp_path, text)
        assert any("only" in f.message and "hello@example-org.ca" in f.message
                   for f in findings)

    def test_house_email_clean(self, tmp_path):
        text = ("---\npagetitle: \"T\"\n---\n\n## S\n\n"
                "Reach us at hello@example-org.ca.\n")
        findings = _lint(tmp_path, text)
        assert not any("Email address" in f.message for f in findings)

    def test_em_dash_title_separator_flagged(self, tmp_path):
        text = "---\npagetitle: \"About — Example Site\"\n---\n\n## S\n\nx.\n"
        findings = _lint(tmp_path, text)
        assert any("separator" in f.message for f in findings)


class TestStructure:
    """No-H1 rule and hierarchy sanity."""

    def test_markdown_h1_flagged(self, tmp_path):
        text = "---\npagetitle: \"T\"\n---\n\n# Big Title\n\n## S\n\nx.\n"
        findings = _lint(tmp_path, text)
        assert any("H1" in f.message for f in findings)

    def test_html_hero_h1_not_flagged(self, tmp_path):
        """The raw-HTML hero's <h1> is not a markdown heading."""
        text = ("---\npagetitle: \"T\"\n---\n\n```{=html}\n"
                "<h1 class=\"principle\">We build capacity</h1>\n```\n\n"
                "## S\n\nx.\n")
        findings = _lint(tmp_path, text)
        assert not any("H1" in f.message for f in findings)

    def test_h1_allowed_when_convention_off(self, tmp_path):
        """Packs whose pages carry on-page H1s (like fbb) don't flag them."""
        text = "---\ntitle: \"T\"\n---\n\n# Big Title\n\n## S\n\nx.\n"
        findings = _lint(tmp_path, text, cfg=FBB_CFG)
        assert not any("H1" in f.message for f in findings)

    def test_unclosed_fence_is_error(self, tmp_path):
        text = "---\npagetitle: \"T\"\n---\n\n## S\n\n```{=html}\n<p>x</p>\n"
        findings = _lint(tmp_path, text)
        assert any(f.severity == "ERROR" and "fence" in f.message.lower()
                   for f in findings)


class TestLinksAndProject:
    """Internal link targets, assets, and project-level checks."""

    def test_dangling_internal_link_flagged(self, tmp_path):
        text = ("---\npagetitle: \"T\"\n---\n\n## S\n\n"
                "[About us](missing-page.qmd)\n")
        findings = _lint(tmp_path, text)
        assert any("Internal link target" in f.message for f in findings)

    def test_existing_internal_link_clean(self, tmp_path):
        (tmp_path / "about.qmd").write_text("---\npagetitle: a\n---\n")
        text = "---\npagetitle: \"T\"\n---\n\n## S\n\n[About](about.qmd)\n"
        findings = _lint(tmp_path, text)
        assert not any("Internal link" in f.message for f in findings)

    def test_navbar_dangling_href_flagged(self, tmp_path):
        (tmp_path / "_quarto.yml").write_text(
            "website:\n  navbar:\n    left:\n      - href: gone.qmd\n")
        findings = lint_website.check_project(str(tmp_path))
        assert any("navbar href" in f.message for f in findings)

    def test_source_root_search_json_flagged(self, tmp_path):
        (tmp_path / "_quarto.yml").write_text("project:\n  type: website\n")
        (tmp_path / "search.json").write_text("[]")
        findings = lint_website.check_project(str(tmp_path))
        assert any("search.json" in f.message for f in findings)


class TestRealSitePages:
    """The bundled fbb example pages must lint clean under the fbb
    pack's own conventions: the acid-test fixture."""

    @pytest.mark.parametrize("page", ["index.qmd", "about.qmd",
                                      "contact.qmd"])
    def test_example_page_clean(self, page):
        path = SKILL_ROOT / "styles" / "fbb" / "examples" / page
        findings = lint_website.lint_file(str(path), FBB_CFG)
        hard = [f for f in findings if f.severity in ("ERROR", "WARNING")]
        assert not hard, f"{page}: {hard}"
