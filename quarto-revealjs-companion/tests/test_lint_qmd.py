"""Tests for the .qmd linter (``scripts/lint_qmd.py``).

Run from the skill root with ``pytest``. The suite is intentionally small and
focused: one test per check, each writing a tiny throwaway .qmd to pytest's
``tmp_path`` and asserting on the findings the linter returns.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

# Make the linter importable regardless of where pytest is invoked from.
SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

import lint_qmd  # noqa: E402  (import after sys.path tweak)


def _lint(tmp_path: Path, text: str, max_words: int = lint_qmd.DEFAULT_MAX_WORDS):
    """Write ``text`` to a temp .qmd and return (findings, slides).

    Args:
        tmp_path: pytest-provided temporary directory.
        text: The .qmd contents to lint.
        max_words: Normal-slide word ceiling to pass through to the linter.

    Returns:
        The ``(findings, slides)`` tuple from :func:`lint_qmd.lint_file`.
    """
    deck = tmp_path / "deck.qmd"
    deck.write_text(text, encoding="utf-8")
    return lint_qmd.lint_file(str(deck), max_words)


def _severities(findings) -> set[str]:
    """Return the set of severity levels present in ``findings``."""
    return {f.severity for f in findings}


def _messages(findings) -> str:
    """Join all finding messages into one searchable string."""
    return " ".join(f.message for f in findings)


def test_clean_slide_has_no_errors(tmp_path: Path):
    """A well-formed, short slide should produce no ERROR findings."""
    text = (
        "---\ntitle: t\n---\n\n"
        "## A tidy slide {.smaller}\n\n"
        "- A short **bolded** point\n- Another point\n"
    )
    findings, slides = _lint(tmp_path, text)
    assert len(slides) == 1
    assert "ERROR" not in _severities(findings)


def test_unclosed_code_fence_is_error(tmp_path: Path):
    """An odd number of ``` fences should be flagged as an ERROR."""
    text = "---\ntitle: t\n---\n\n## Slide\n\n```python\nx = 1\n"
    findings, _ = _lint(tmp_path, text)
    assert "ERROR" in _severities(findings)
    assert "code fence" in _messages(findings).lower()


def test_unclosed_fenced_div_is_error(tmp_path: Path):
    """A column div opened but never closed should be an ERROR."""
    text = (
        "---\ntitle: t\n---\n\n## Slide\n\n"
        ":::: {.columns}\n::: {.column width=\"50%\"}\n- a\n"
    )
    findings, _ = _lint(tmp_path, text)
    assert "ERROR" in _severities(findings)
    assert "fenced div" in _messages(findings).lower()


def test_balanced_fenced_divs_ok(tmp_path: Path):
    """Properly opened and closed divs should not raise a div ERROR."""
    text = (
        "---\ntitle: t\n---\n\n## Slide\n\n"
        ":::: {.columns}\n::: {.column width=\"50%\"}\n- a\n:::\n::::\n"
    )
    findings, _ = _lint(tmp_path, text)
    assert "fenced div" not in _messages(findings).lower()


def test_broken_link_is_warning(tmp_path: Path):
    """A markdown link missing its closing paren should warn."""
    text = (
        "---\ntitle: t\n---\n\n## Slide\n\n"
        "See [the docs](https://example.com for details\n"
    )
    findings, _ = _lint(tmp_path, text)
    assert "WARNING" in _severities(findings)
    assert "link" in _messages(findings).lower()


def test_empty_chunk_directive_is_warning(tmp_path: Path):
    """An empty ```{} info string should warn."""
    text = "---\ntitle: t\n---\n\n## Slide\n\n```{}\nx = 1\n```\n"
    findings, _ = _lint(tmp_path, text)
    assert "WARNING" in _severities(findings)


def test_word_count_warns_on_dense_normal_slide(tmp_path: Path):
    """A normal slide over the word ceiling should warn."""
    body = " ".join(["word"] * 80)
    text = f"---\ntitle: t\n---\n\n## Dense slide\n\n{body}\n"
    findings, _ = _lint(tmp_path, text, max_words=50)
    assert any(f.severity == "WARNING" and "visible words" in f.message
               for f in findings)


def test_smaller_raises_word_threshold(tmp_path: Path):
    """The same dense body under {.smaller} should not warn (higher ceiling)."""
    body = " ".join(["word"] * 80)
    text = f"---\ntitle: t\n---\n\n## Dense slide {{.smaller}}\n\n{body}\n"
    findings, _ = _lint(tmp_path, text, max_words=50)
    assert not any("visible words" in f.message for f in findings)


def test_missing_asset_is_warning(tmp_path: Path):
    """A referenced local image that does not exist should warn."""
    text = (
        "---\ntitle: t\n---\n\n## Slide\n\n"
        "![](assets/does-not-exist.png){width=\"300\"}\n"
    )
    findings, _ = _lint(tmp_path, text)
    assert any("not found" in f.message.lower() for f in findings)


def test_existing_asset_not_flagged(tmp_path: Path):
    """A referenced image that DOES exist should not warn."""
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "real.png").write_bytes(b"\x89PNG")
    text = (
        "---\ntitle: t\n---\n\n## Slide\n\n"
        "![](assets/real.png){width=\"300\"}\n"
    )
    findings, _ = _lint(tmp_path, text)
    assert not any("not found" in f.message.lower() for f in findings)


def test_short_deck_gets_length_info(tmp_path: Path):
    """A deck with fewer than 10 slides should get an advisory INFO."""
    text = "---\ntitle: t\n---\n\n## Only slide\n\n- a\n"
    findings, _ = _lint(tmp_path, text)
    assert any(f.severity == "INFO" and "10-20" in f.message for f in findings)


def test_no_slides_is_error(tmp_path: Path):
    """A file with no headings should error (no slides to render)."""
    text = "---\ntitle: t\n---\n\nJust some prose, no headings.\n"
    findings, slides = _lint(tmp_path, text)
    assert slides == []
    assert "ERROR" in _severities(findings)


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))


# ── Fence-tracking robustness (issue 006) ────────────────────────────────────


def test_heading_inside_tilde_fence_is_not_a_slide(tmp_path: Path):
    """A '##' line inside a ~~~ block must not be treated as a slide."""
    text = (
        "---\ntitle: t\nformat: revealjs\n---\n\n## Real slide\n\n"
        "~~~\n## not a slide\n~~~\n\n- a bullet\n"
    )
    findings, slides = _lint(tmp_path, text)
    assert len(slides) == 1
    assert slides[0].title == "Real slide"
    assert "ERROR" not in _severities(findings)


def test_nested_fence_lengths_are_not_unbalanced(tmp_path: Path):
    """A 4-backtick block containing 3-backtick lines is legal CommonMark."""
    text = (
        "---\ntitle: t\nformat: revealjs\n---\n\n## Showing markdown\n\n"
        "````markdown\n```python\nx = 1\n```\n````\n"
    )
    findings, _ = _lint(tmp_path, text)
    assert "code fence" not in _messages(findings).lower()
    assert "ERROR" not in _severities(findings)


def test_unclosed_fence_reports_opener_line(tmp_path: Path):
    """The unbalanced-fence ERROR should point at the OPENING fence line."""
    text = "---\ntitle: t\nformat: revealjs\n---\n\n## Slide\n\n```python\nx = 1\n"
    findings, _ = _lint(tmp_path, text)
    fence_errors = [f for f in findings
                    if f.severity == "ERROR" and "fence" in f.message.lower()]
    assert len(fence_errors) == 1
    assert fence_errors[0].line == 8  # the ```python line


# ── Frontmatter validation (issue 005) ───────────────────────────────────────


def test_unclosed_frontmatter_is_error(tmp_path: Path):
    """An opening '---' that is never closed should be an ERROR."""
    text = "---\ntitle: t\n\n## Slide\n\n- a\n"
    findings, _ = _lint(tmp_path, text)
    assert any(f.severity == "ERROR" and "frontmatter" in f.message.lower()
               for f in findings)


def test_missing_format_is_warning_outside_project(tmp_path: Path):
    """No 'format:' key (and no _quarto.yml) should warn."""
    text = "---\ntitle: t\n---\n\n## Slide\n\n- a\n"
    findings, _ = _lint(tmp_path, text)
    assert any(f.severity == "WARNING" and "'format:'" in f.message
               for f in findings)


def test_missing_format_is_info_inside_project(tmp_path: Path):
    """No 'format:' key is fine (INFO) when a _quarto.yml governs the deck."""
    (tmp_path / "_quarto.yml").write_text("format:\n  revealjs: default\n")
    text = "---\ntitle: t\n---\n\n## Slide\n\n- a\n"
    findings, _ = _lint(tmp_path, text)
    fmt = [f for f in findings if "'format:'" in f.message]
    assert fmt and all(f.severity == "INFO" for f in fmt)


def test_tab_indented_frontmatter_is_error(tmp_path: Path):
    """Tab indentation inside the YAML block is invalid and should ERROR."""
    text = "---\ntitle: t\nformat:\n\trevealjs: default\n---\n\n## Slide\n\n- a\n"
    findings, _ = _lint(tmp_path, text)
    assert any(f.severity == "ERROR" and "tab" in f.message.lower()
               for f in findings)


def test_duplicate_top_level_key_is_warning(tmp_path: Path):
    """The same top-level key twice should warn (later value silently wins)."""
    text = "---\ntitle: a\ntitle: b\nformat: revealjs\n---\n\n## Slide\n\n- a\n"
    findings, _ = _lint(tmp_path, text)
    assert any("duplicate" in f.message.lower() for f in findings)


def test_format_revealjs_inline_is_accepted(tmp_path: Path):
    """'format: revealjs' inline should satisfy the format check."""
    text = "---\ntitle: t\ndate: d\nauthor: a\nformat: revealjs\n---\n\n## Slide\n\n- a\n"
    findings, _ = _lint(tmp_path, text)
    assert not any("format" in f.message.lower() and f.severity == "WARNING"
                   for f in findings)


# ── Chunk tokens (issue 009) ─────────────────────────────────────────────────


def test_common_display_classes_are_accepted(tmp_path: Path):
    """Legit display-only classes like .yaml must not produce findings."""
    text = (
        "---\ntitle: t\nformat: revealjs\n---\n\n## Slide\n\n"
        "```{.yaml}\nkey: value\n```\n\n```{.julia}\nx = 1\n```\n"
    )
    findings, _ = _lint(tmp_path, text)
    assert not any("not a commonly used" in f.message for f in findings)


def test_unknown_chunk_token_still_flagged(tmp_path: Path):
    """A genuinely unknown token should still produce the INFO finding."""
    text = (
        "---\ntitle: t\nformat: revealjs\n---\n\n## Slide\n\n"
        "```{pythn}\nx = 1\n```\n"
    )
    findings, _ = _lint(tmp_path, text)
    assert any("not a commonly used" in f.message for f in findings)


def test_trailing_dot_typo_gets_hint(tmp_path: Path):
    """A near-miss like '.python.' should suggest the intended token."""
    text = (
        "---\ntitle: t\nformat: revealjs\n---\n\n## Slide\n\n"
        "```{.python.}\nx = 1\n```\n"
    )
    findings, _ = _lint(tmp_path, text)
    assert any("did you mean '.python'" in f.message for f in findings)


# ── Scope filtering (issue 001) ──────────────────────────────────────────────


def _three_dense_slides() -> str:
    """Build a deck whose three slides each trip the word-count warning."""
    dense = " ".join(["word"] * 80)
    return (
        "---\ntitle: t\nformat: revealjs\ndate: d\nauthor: a\n---\n\n"
        f"## One\n\n{dense}\n\n"
        f"## Two\n\n{dense}\n\n"
        f"## Three\n\n{dense}\n"
    )


def test_slide_range_scopes_findings(tmp_path: Path):
    """slide_range=(2, 2) should keep slide 2's warning and drop 1 and 3."""
    deck = tmp_path / "deck.qmd"
    deck.write_text(_three_dense_slides(), encoding="utf-8")
    findings, slides = lint_qmd.lint_file(str(deck), 50, slide_range=(2, 2))
    assert len(slides) == 3  # slide table always covers the whole deck
    word_warnings = [f for f in findings if "visible words" in f.message]
    assert len(word_warnings) == 1
    assert "'Two'" in word_warnings[0].message
    # File-level findings (line 0) always pass through.
    assert any(f.line == 0 for f in findings)


def test_since_line_scopes_findings(tmp_path: Path):
    """since_line should drop findings before the given line."""
    deck = tmp_path / "deck.qmd"
    deck.write_text(_three_dense_slides(), encoding="utf-8")
    _, slides = lint_qmd.lint_file(str(deck), 50)
    third_start = slides[2].start_line
    findings, _ = lint_qmd.lint_file(str(deck), 50, since_line=third_start)
    word_warnings = [f for f in findings if "visible words" in f.message]
    assert len(word_warnings) == 1
    assert "'Three'" in word_warnings[0].message


def test_parse_slide_range():
    """The --slides argument parser should accept N and N-M forms."""
    assert lint_qmd.parse_slide_range("5") == (5, 5)
    assert lint_qmd.parse_slide_range("5-7") == (5, 7)
    with pytest.raises(Exception):
        lint_qmd.parse_slide_range("7-5")
    with pytest.raises(Exception):
        lint_qmd.parse_slide_range("abc")
