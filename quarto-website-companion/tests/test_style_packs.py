"""Structural tests for the website skill's style-pack system.

Same contract as the slides skill: packs complete, configs valid, bundled
examples clean under their own conventions, and no style leakage into the
engine layer.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

SKILL_ROOT = Path(__file__).resolve().parent.parent
STYLES_DIR = SKILL_ROOT / "styles"
sys.path.insert(0, str(SKILL_ROOT))

from scripts import lint_website  # noqa: E402
from scripts.lint_website import StyleConfig  # noqa: E402


def _packs() -> list[Path]:
    """All style-pack directories under ``styles/``."""
    return sorted(p for p in STYLES_DIR.iterdir() if p.is_dir())


class TestPackStructure:
    """Every pack is self-contained; fbb bundles excerpt example pages."""

    def test_bundled_packs_present(self):
        assert {"default", "fbb"} <= {p.name for p in _packs()}

    @pytest.mark.parametrize("required", ["style.md", "lint.json"])
    def test_required_files_present(self, required):
        for pack in _packs():
            assert (pack / required).exists(), f"{pack.name} missing {required}"

    def test_lint_json_loads(self):
        for pack in _packs():
            StyleConfig.from_style_config(str(pack / "lint.json"))

    def test_fbb_ships_example_pages(self):
        pack = STYLES_DIR / "fbb"
        for name in ("theme.scss", "_quarto.yml"):
            assert (pack / name).exists()
        for page in ("index.qmd", "about.qmd", "contact.qmd"):
            assert (pack / "examples" / page).exists()

    def test_pack_examples_lint_clean(self):
        """Bundled example pages must be clean under their own config."""
        for pack in _packs():
            examples = pack / "examples"
            if not examples.exists():
                continue
            cfg = StyleConfig.from_style_config(str(pack / "lint.json"))
            for page in sorted(examples.glob("*.qmd")):
                findings = lint_website.lint_file(str(page), cfg)
                hard = [f for f in findings
                        if f.severity in ("ERROR", "WARNING")]
                assert not hard, f"{pack.name}/{page.name}: {hard}"


class TestEngineStyleSeparation:
    """No identity leakage into the engine layer.

    The separation contract: SKILL.md and scripts stay style-agnostic;
    organisation identity (names, addresses, protected terms) lives only
    in packs.
    """

    def test_no_binding_conventions_hardcoded_in_linter(self):
        """The linter must get conventions from config, not constants."""
        text = (SKILL_ROOT / "scripts" / "lint_website.py").read_text()
        assert "info@flatbayband.ca" not in text
        assert "No'kmaq" not in text

    def test_skill_md_defers_conventions_to_packs(self):
        text = (SKILL_ROOT / "SKILL.md").read_text()
        assert "lint.json" in text and "style.md" in text
