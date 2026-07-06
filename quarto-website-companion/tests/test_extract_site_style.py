"""Tests for the style-from-website token inventory (offline: fixture CSS)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT))

from scripts.extract_site_style import (  # noqa: E402
    main,
    parse_css_tokens,
    render_report,
)

FIXTURE_CSS = """
/* comment with a decoy color #123456 inside */
:root { --brand-ink: #222; --brand-rule: #ddd; }
body { color: #333; font-family: "Libre Franklin", helvetica, sans-serif; }
h1, h2 { color: #222222; font-weight: 700; }
h1 { font-weight: 300; }
a { color: #222; }
.meta { color: rgb(118, 118, 118); font-family: "Libre Franklin",   helvetica, sans-serif; }
.wash { background: #FAFAFA; }
"""


class TestParseCssTokens:
    """Color/font/weight/custom-property harvesting."""

    def test_hex_normalized_and_ranked(self):
        inv = parse_css_tokens(FIXTURE_CSS)
        # #222 appears 3x (two shorthand + one 6-digit), all normalized.
        assert next(iter(inv.colors)) == "#222222"
        assert inv.colors["#222222"] == 3
        assert "#fafafa" in inv.colors           # lowercased
        assert "#123456" not in inv.colors       # comments stripped

    def test_rgb_folded_into_hex(self):
        inv = parse_css_tokens(FIXTURE_CSS)
        assert inv.colors["#767676"] == 1

    def test_font_stacks_whitespace_normalized(self):
        inv = parse_css_tokens(FIXTURE_CSS)
        stacks = list(inv.font_stacks)
        assert stacks[0] == '"Libre Franklin", helvetica, sans-serif'
        assert inv.font_stacks[stacks[0]] == 2   # both spellings merged

    def test_weights_and_custom_properties(self):
        inv = parse_css_tokens(FIXTURE_CSS)
        assert set(inv.font_weights) == {"700", "300"}
        assert inv.custom_properties["--brand-ink"] == "#222"


class TestReportAndCli:
    """Rendering and the file-input CLI path (no network)."""

    def test_report_mentions_interpretation_step(self):
        report = render_report(parse_css_tokens(FIXTURE_CSS))
        assert "#222222" in report
        assert "style-from-website" in report

    def test_cli_json_roundtrip(self, tmp_path, capsys):
        css = tmp_path / "site.css"
        css.write_text(FIXTURE_CSS, encoding="utf-8")
        assert main([str(css), "--json"]) == 0
        data = json.loads(capsys.readouterr().out)
        assert data["colors"]["#222222"] == 3
        assert data["custom_properties"]["--brand-rule"] == "#ddd"
