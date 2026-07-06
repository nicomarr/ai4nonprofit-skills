"""Structural tests for the style-pack system (issue 004).

Validates that every pack under ``styles/`` is complete and internally
consistent, that pack lint configs are honoured by the linter, and that the
engine layer carries no personal identifiers (the core acceptance criterion
of the engine/style separation).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

SKILL_ROOT = Path(__file__).resolve().parent.parent
STYLES_DIR = SKILL_ROOT / "styles"

sys.path.insert(0, str(SKILL_ROOT))

from scripts import lint_qmd  # noqa: E402
from scripts.lint_qmd import Thresholds  # noqa: E402


def _packs() -> list[Path]:
    """Return all style-pack directories.

    Returns:
        Sorted list of subdirectories of ``styles/``.
    """
    return sorted(p for p in STYLES_DIR.iterdir() if p.is_dir())


class TestPackStructure:
    """Every pack must be self-contained and complete."""

    def test_at_least_two_packs_ship(self):
        """The skill bundles default and fbb."""
        names = {p.name for p in _packs()}
        assert {"default", "fbb"} <= names

    @pytest.mark.parametrize("required", ["style.md", "layouts.qmd", "lint.json"])
    def test_required_files_present(self, required: str):
        """style.md, layouts.qmd and lint.json are mandatory per pack."""
        for pack in _packs():
            assert (pack / required).exists(), f"{pack.name} missing {required}"

    def test_lint_json_parses_with_known_keys(self):
        """Each pack's lint.json must load into Thresholds without error."""
        for pack in _packs():
            thresholds = Thresholds.from_style_config(str(pack / "lint.json"))
            assert 0 < thresholds.max_words <= thresholds.smaller_max_words
            assert thresholds.smaller_max_words <= thresholds.hard_max_words

    def test_pack_layouts_lint_clean(self):
        """Every pack's layout gallery lints with zero errors under its own
        config. Missing-asset warnings are tolerated: galleries reference
        placeholder image paths (``assets/your-image.png``) by design. Any
        other warning is a defect."""
        for pack in _packs():
            thresholds = Thresholds.from_style_config(str(pack / "lint.json"))
            findings, _ = lint_qmd.lint_file(
                str(pack / "layouts.qmd"), thresholds.max_words,
                thresholds=thresholds)
            hard = [f for f in findings
                    if f.severity == "ERROR"
                    or (f.severity == "WARNING"
                        and "asset not found" not in f.message)]
            assert not hard, f"{pack.name}/layouts.qmd: {hard}"


class TestEngineStyleSeparation:
    """Issue 004 acceptance: no personal identifiers in engine files."""

    def test_no_author_name_in_engine_layer(self):
        """The engine (SKILL.md, references/, scripts/) must not name the
        original author; identity belongs in packs. (The README's license
        line is ownership, not style, and is exempt.)"""
        engine_files = [SKILL_ROOT / "SKILL.md"]
        engine_files += list((SKILL_ROOT / "references").glob("*.md"))
        engine_files += list((SKILL_ROOT / "scripts").glob("*.py"))
        offenders = [f.name for f in engine_files
                     if "nico marr" in f.read_text(encoding="utf-8").lower()]
        assert not offenders, f"personal identifier in engine files: {offenders}"

    def test_skill_md_carries_no_style_numbers(self):
        """SKILL.md must defer word budgets to packs (no hardcoded ~40–50)."""
        text = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
        assert "40–50 words" not in text and "40-50 words" not in text


class TestStyleConfigFlag:
    """--style-config / Thresholds behaviour."""

    def test_overrides_change_warning_boundary(self, tmp_path: Path):
        """A pack config with a low ceiling must trip where defaults don't."""
        deck = tmp_path / "deck.qmd"
        words = " ".join(["word"] * 30)  # 30 words: under 50, over 20
        deck.write_text(
            f"---\ntitle: t\nformat: revealjs\n---\n\n## S\n\n{words}\n",
            encoding="utf-8")
        default_findings, _ = lint_qmd.lint_file(str(deck), 50)
        assert not any("visible words" in f.message for f in default_findings)
        tight = tmp_path / "lint.json"
        tight.write_text('{"max_words": 20}')
        thresholds = Thresholds.from_style_config(str(tight))
        tight_findings, _ = lint_qmd.lint_file(
            str(deck), thresholds.max_words, thresholds=thresholds)
        assert any("visible words" in f.message for f in tight_findings)

    def test_partial_config_keeps_other_defaults(self, tmp_path: Path):
        """Missing keys fall back to module defaults."""
        cfg = tmp_path / "lint.json"
        cfg.write_text('{"max_words": 33}')
        thresholds = Thresholds.from_style_config(str(cfg))
        assert thresholds.max_words == 33
        assert thresholds.smaller_max_words == lint_qmd.SMALLER_MAX_WORDS
        assert thresholds.hard_max_words == lint_qmd.HARD_MAX_WORDS

    def test_invalid_json_raises_value_error(self, tmp_path: Path):
        """Malformed config must fail loudly, not silently use defaults."""
        cfg = tmp_path / "lint.json"
        cfg.write_text("{not json")
        with pytest.raises(ValueError):
            Thresholds.from_style_config(str(cfg))

    def test_missing_config_raises(self, tmp_path: Path):
        """A nonexistent config path must raise FileNotFoundError."""
        with pytest.raises(FileNotFoundError):
            Thresholds.from_style_config(str(tmp_path / "nope.json"))

    def test_non_integer_value_raises(self, tmp_path: Path):
        """Type errors in the config must be caught at load time."""
        cfg = tmp_path / "lint.json"
        cfg.write_text('{"max_words": "fifty"}')
        with pytest.raises(ValueError):
            Thresholds.from_style_config(str(cfg))
