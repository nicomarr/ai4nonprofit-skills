#!/usr/bin/env python3
"""Lightweight linter for Quarto reveal.js presentation source (.qmd) files.

The linter is intentionally simple and dependency-free (standard library only).
It is meant to be run frequently during conversational co-authoring to catch the
small, easy-to-miss mistakes that break a Quarto render or quietly overflow a
slide. It does NOT render the deck and never touches HTML output.

Checks performed:
    * YAML frontmatter sanity (unclosed block, tab indentation, missing
      ``format: revealjs``, duplicate top-level keys, recommended keys).
      Structural, line-based checks only, no YAML dependency.
    * Words per slide (so slides stay readable). The threshold is context aware:
      slides marked ``{.smaller}`` are allowed more words than normal slides.
    * Unbalanced fenced code blocks (``` or ~~~), a very common cause of a
      deck that renders as one giant code block. Fence matching follows
      CommonMark rules (same fence character, closing fence at least as long
      as the opener, no info string), so a 4-backtick block may legitimately
      contain 3-backtick lines.
    * Unbalanced fenced divs (``:::`` / ``::::`` columns, notes, callouts).
    * Unbalanced attribute braces ``{ ... }`` and broken link syntax ``](`` on a
      single line (the usual "unclosed parenthesis/bracket" typos).
    * Suspicious code-chunk info strings / directives (e.g. empty ``{}``).
    * Local image / asset references that do not exist on disk.
    * Slide heading structure (empty slides, blank-title slides are reported as
      info because the house style uses them intentionally for .center slides).

Usage:
    python lint_qmd.py deck.qmd [more.qmd ...]
    python lint_qmd.py deck.qmd --max-words 60
    python lint_qmd.py deck.qmd --json
    python lint_qmd.py deck.qmd --slides 5-7      # scope findings to slides 5..7
    python lint_qmd.py deck.qmd --since-line 120  # scope findings to L120+

The ``--slides`` / ``--since-line`` flags support the incremental co-authoring
loop: after editing a few slides, lint only those slides instead of re-surfacing
findings for the whole deck. File-level findings (line 0) always pass through.

Exit code is non-zero when any ERROR-level finding is present, so the linter can
be wired into a pre-commit hook or CI step if desired.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field
from typing import Optional

# Word-count thresholds. Derived from the user's existing decks: the median slide has
# ~48 visible words and the 75th percentile ~72. Normal slides should stay tight;
# ".smaller" slides are explicitly designed to hold more.
DEFAULT_MAX_WORDS = 50          # warn above this on a normal slide
SMALLER_MAX_WORDS = 100         # warn above this on a {.smaller} slide
HARD_MAX_WORDS = 130            # always warn above this, regardless of .smaller

# Recognised leading tokens for code-chunk / raw info strings, e.g. ```{python}.
# Sources: Quarto/knitr engines (bare names), Pandoc raw-block formats (=name),
# and Pandoc classes (.name) commonly used for display-only code.
KNOWN_CHUNK_TOKENS = {
    # engines
    "python", "r", "bash", "sh", "julia", "ojs", "mermaid", "dot", "sql",
    "yaml", "json",
    # raw-block formats
    "=html", "=latex", "=typst", "=mermaid", "=dot",
    # display-only classes
    ".python", ".r", ".bash", ".sh", ".julia", ".sql", ".yaml", ".json",
    ".text", ".md", ".default", ".numberLines",
}

# Frontmatter keys the house style expects on every deck (reported as INFO
# when absent, advisory, not required for a successful render).
RECOMMENDED_FRONTMATTER_KEYS = ("title", "date", "author")

SEVERITY_ORDER = {"ERROR": 0, "WARNING": 1, "INFO": 2}


@dataclass(frozen=True)
class Thresholds:
    """Word-budget thresholds, overridable per style pack.

    The module-level constants are the defaults; a style pack may ship a
    ``lint.json`` (loaded via ``--style-config``) to override them, e.g.::

        {"max_words": 50, "smaller_max_words": 100, "hard_max_words": 130}

    Attributes:
        max_words: Ceiling for a normal slide.
        smaller_max_words: Ceiling for a ``{.smaller}`` slide.
        hard_max_words: Always-warn ceiling regardless of ``.smaller``.
    """

    max_words: int = DEFAULT_MAX_WORDS
    smaller_max_words: int = SMALLER_MAX_WORDS
    hard_max_words: int = HARD_MAX_WORDS

    @classmethod
    def from_style_config(cls, path: str) -> "Thresholds":
        """Load thresholds from a style pack's ``lint.json``.

        Unknown keys are ignored (packs may carry future settings);
        missing keys keep their defaults.

        Args:
            path: Path to the JSON config, typically
                ``styles/<pack>/lint.json``.

        Returns:
            A populated :class:`Thresholds`.

        Raises:
            FileNotFoundError: If the config file doesn't exist.
            ValueError: If the file isn't valid JSON or a field isn't an int.
        """
        with open(path, "r", encoding="utf-8") as handle:
            try:
                data = json.load(handle)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON in style config {path}: {exc}")
        kwargs = {}
        for field_name in ("max_words", "smaller_max_words", "hard_max_words"):
            if field_name in data:
                if not isinstance(data[field_name], int):
                    raise ValueError(
                        f"Style config {path}: '{field_name}' must be an "
                        f"integer, got {data[field_name]!r}")
                kwargs[field_name] = data[field_name]
        return cls(**kwargs)


@dataclass
class Finding:
    """A single linter result.

    Attributes:
        severity: One of ``"ERROR"``, ``"WARNING"`` or ``"INFO"``.
        line: 1-based line number the finding refers to (0 if file-level).
        message: Human-readable description of the issue.
    """

    severity: str
    line: int
    message: str


@dataclass
class Slide:
    """A single slide extracted from the deck body.

    Attributes:
        title: The raw heading line (without the leading ``#`` markers).
        start_line: 1-based line number of the heading.
        attrs: The ``{...}`` attribute string on the heading, if any.
        body_lines: Lines belonging to the slide (excluding the heading).
        word_count: Visible (rendered) word count, populated during analysis.
    """

    title: str
    start_line: int
    attrs: str = ""
    body_lines: list[str] = field(default_factory=list)
    word_count: int = 0


@dataclass
class Frontmatter:
    """The parsed-out YAML frontmatter block of a .qmd file.

    Attributes:
        present: Whether an opening ``---`` delimiter was found on line 1.
        unclosed: Whether the opening delimiter was never closed. When True,
            the whole file was treated as frontmatter-free body text.
        lines: Raw lines between the delimiters (delimiters excluded).
        start_line: 1-based line number of the opening delimiter (0 if absent).
    """

    present: bool = False
    unclosed: bool = False
    lines: list[str] = field(default_factory=list)
    start_line: int = 0


def split_frontmatter(text: str) -> tuple[str, int, Frontmatter]:
    """Strip a leading YAML frontmatter block.

    Args:
        text: Full file contents.

    Returns:
        A tuple of (body_without_frontmatter, number_of_lines_consumed,
        frontmatter). The line offset lets later code report accurate 1-based
        line numbers. When the opening ``---`` is never closed, the body is
        returned unchanged and ``frontmatter.unclosed`` is True so the caller
        can report it instead of silently mis-parsing the deck.
    """
    lines = text.split("\n")
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                fm = Frontmatter(present=True, lines=lines[1:i], start_line=1)
                return "\n".join(lines[i + 1:]), i + 1, fm
        return text, 0, Frontmatter(present=True, unclosed=True, start_line=1)
    return text, 0, Frontmatter()


def compute_fence_states(
    body_lines: list[str],
    offset: int,
) -> tuple[list[tuple[int, str, bool]], Optional[int]]:
    """Compute per-line code-fence state for the deck body.

    Implements CommonMark-style fence matching: a fence opens with three or
    more backticks or tildes; it closes only on a fence of the same character
    whose length is at least the opener's, with no info string. This means a
    4-backtick block may contain 3-backtick lines (e.g. a slide showing
    Markdown source), and ``~~~`` blocks are recognised alongside ``` blocks.

    Args:
        body_lines: Lines of the deck body.
        offset: Line-number offset for accurate 1-based reporting.

    Returns:
        A tuple of (states, unclosed_opener_line). ``states`` is a list of
        (lineno, raw_line, in_code) tuples covering every body line, where
        fence delimiter lines themselves are marked ``in_code=True``.
        ``unclosed_opener_line`` is the 1-based line of a fence still open at
        end of file, or None if all fences closed.
    """
    states: list[tuple[int, str, bool]] = []
    fence_char: Optional[str] = None   # "`" or "~" while inside a block
    fence_len = 0
    opener_line: Optional[int] = None
    for i, raw in enumerate(body_lines):
        lineno = offset + i + 1
        m = re.match(r"^(`{3,}|~{3,})(.*)$", raw.lstrip())
        if m:
            marker, info = m.group(1), m.group(2).strip()
            if fence_char is None:
                # Opening fence.
                fence_char, fence_len = marker[0], len(marker)
                opener_line = lineno
                states.append((lineno, raw, True))
                continue
            if (marker[0] == fence_char and len(marker) >= fence_len
                    and not info):
                # Closing fence.
                fence_char, opener_line = None, None
                states.append((lineno, raw, True))
                continue
            # A fence-like line INSIDE a block (different char, shorter, or
            # carrying an info string), plain content.
            states.append((lineno, raw, True))
            continue
        states.append((lineno, raw, fence_char is not None))
    return states, opener_line


def split_slides(body: str, line_offset: int) -> list[Slide]:
    """Split the deck body into slides on level-1/level-2 headings.

    In reveal.js a single ``#`` starts a section title slide and ``##`` starts a
    normal slide; both are treated as slide boundaries here. Headings inside
    code fences (``` or ~~~) are ignored.

    Args:
        body: Deck body with frontmatter removed.
        line_offset: Number of lines that preceded ``body`` in the original file.

    Returns:
        Ordered list of :class:`Slide` objects.
    """
    slides: list[Slide] = []
    current: Optional[Slide] = None
    states, _ = compute_fence_states(body.split("\n"), line_offset)
    for lineno, raw, in_code in states:
        heading = re.match(r"^(#{1,2})\s+(.*)$", raw)
        if heading and not in_code:
            title_part = heading.group(2)
            attr_match = re.search(r"\{([^}]*)\}\s*$", title_part)
            attrs = attr_match.group(1) if attr_match else ""
            title = re.sub(r"\s*\{[^}]*\}\s*$", "", title_part).strip()
            current = Slide(title=title, start_line=lineno, attrs=attrs)
            slides.append(current)
        elif current is not None:
            current.body_lines.append(raw)
    return slides


def count_visible_words(slide: Slide) -> int:
    """Estimate the number of words a viewer actually reads on a slide.

    Excludes code blocks, raw HTML ``<style>``/``<script>`` blocks, speaker notes
    (``::: {.notes}``), HTML tags, fenced-div markers and ``{...}`` attributes so
    that the count reflects on-screen prose rather than markup.

    Args:
        slide: The slide to measure.

    Returns:
        Approximate visible word count.
    """
    text = "\n".join(slide.body_lines)
    # Drop speaker notes entirely.
    text = re.sub(r":::+\s*\{\.notes\}.*?(?:\n:::+\s*$)", "", text,
                  flags=re.S | re.M)
    text = re.sub(r"```.*?```", "", text, flags=re.S)        # code fences
    text = re.sub(r"~~~.*?~~~", "", text, flags=re.S)        # tilde fences
    text = re.sub(r"<style.*?</style>", "", text, flags=re.S)
    text = re.sub(r"<script.*?</script>", "", text, flags=re.S)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)        # html comments
    text = re.sub(r"^:::+.*$", "", text, flags=re.M)          # div markers
    text = re.sub(r"<[^>]+>", " ", text)                      # html tags
    text = re.sub(r"\{[^}]*\}", " ", text)                    # attributes
    words = re.findall(r"[A-Za-z][A-Za-z'\-]+", text)
    return len(words)


def _in_quarto_project(qmd_dir: str) -> bool:
    """Return True if a ``_quarto.yml``/``_quarto.yaml`` governs this deck.

    Walks from the deck's directory up to the filesystem root looking for a
    project config file. Decks inside a project legitimately omit ``format:``
    from their own frontmatter because the project file carries it.

    Args:
        qmd_dir: Absolute directory of the .qmd file.

    Returns:
        Whether a Quarto project config was found.
    """
    current = os.path.abspath(qmd_dir)
    while True:
        for name in ("_quarto.yml", "_quarto.yaml"):
            if os.path.exists(os.path.join(current, name)):
                return True
        parent = os.path.dirname(current)
        if parent == current:
            return False
        current = parent


def check_frontmatter(fm: Frontmatter, qmd_dir: str = ".") -> list[Finding]:
    """Validate the YAML frontmatter block structurally (no YAML dependency).

    Checks performed:
        * ERROR  : opening ``---`` never closed (the render will treat the
          whole file as YAML or fail outright).
        * ERROR  : tab characters used for indentation (invalid YAML).
        * WARNING: no ``format:`` key, or a ``format:`` block with no
          ``revealjs`` beneath/inline (deck won't render as slides). Reported
          as INFO instead when a project-level ``_quarto.yml`` exists, since
          the project config normally carries the format there.
        * WARNING: duplicate top-level keys (later value silently wins).
        * INFO   : recommended house-style keys missing (title, date, author).
        * INFO   : no frontmatter at all.

    Args:
        fm: Parsed frontmatter from :func:`split_frontmatter`.
        qmd_dir: Directory of the .qmd file (used to look for a project-level
            ``_quarto.yml`` that may supply the format).

    Returns:
        Findings for the frontmatter, with 1-based file line numbers.
    """
    findings: list[Finding] = []
    if not fm.present:
        return [Finding(
            "INFO", 0,
            "No YAML frontmatter found; a deck normally opens with a "
            "'---' block carrying title/format options.")]
    if fm.unclosed:
        return [Finding(
            "ERROR", fm.start_line,
            "Frontmatter opened with '---' on line 1 is never closed. Add a "
            "closing '---' line; otherwise the whole file is parsed as YAML.")]

    top_level_keys: list[tuple[str, int]] = []   # (key, lineno)
    format_value = ""            # inline value of `format:`, if any
    format_indent: Optional[int] = None
    has_revealjs = False
    for i, raw in enumerate(fm.lines):
        lineno = fm.start_line + 1 + i           # first fm line is file line 2
        indent = len(raw) - len(raw.lstrip(" \t"))
        if raw.lstrip(" ").startswith("\t") or raw[:indent].count("\t"):
            findings.append(Finding(
                "ERROR", lineno,
                "Tab character used for YAML indentation; YAML requires "
                "spaces. Replace tabs with spaces."))
        m = re.match(r"^(\s*)([A-Za-z_][\w-]*)\s*:(.*)$", raw)
        if not m:
            continue
        key_indent, key, value = len(m.group(1)), m.group(2), m.group(3).strip()
        if key_indent == 0:
            top_level_keys.append((key, lineno))
            if key == "format":
                format_value = value
                format_indent = 0
        elif format_indent is not None and key_indent > format_indent:
            if key == "revealjs":
                has_revealjs = True

    keys_only = [k for k, _ in top_level_keys]
    if "format" not in keys_only:
        in_project = _in_quarto_project(qmd_dir)
        findings.append(Finding(
            "INFO" if in_project else "WARNING", fm.start_line,
            "Frontmatter has no 'format:' key"
            + (", fine if the project-level _quarto.yml sets revealjs."
               if in_project else
               "; the deck will render with Quarto's default HTML format, "
               "not reveal.js slides. Add 'format: revealjs' (or a "
               "'format:\\n  revealjs:' block).")))
    elif "revealjs" not in format_value and not has_revealjs:
        fmt_line = next(ln for k, ln in top_level_keys if k == "format")
        findings.append(Finding(
            "WARNING", fmt_line,
            "'format:' block does not mention 'revealjs'; the deck will not "
            "render as slides."))

    seen: dict[str, int] = {}
    for key, lineno in top_level_keys:
        if key in seen:
            findings.append(Finding(
                "WARNING", lineno,
                f"Duplicate top-level frontmatter key '{key}' (first defined "
                f"on line {seen[key]}); the later value silently wins."))
        else:
            seen[key] = lineno

    missing = [k for k in RECOMMENDED_FRONTMATTER_KEYS if k not in keys_only]
    if missing:
        findings.append(Finding(
            "INFO", fm.start_line,
            f"Recommended frontmatter key(s) missing: {', '.join(missing)}."))
    return findings


def check_word_counts(slides: list[Slide],
                      thresholds: Thresholds) -> list[Finding]:
    """Flag slides whose visible word count is likely too high to read.

    Args:
        slides: Parsed slides.
        thresholds: Word-budget ceilings (defaults or a style pack's
            ``lint.json`` overrides).

    Returns:
        Findings (WARNING level) for slides over their applicable threshold.
    """
    findings: list[Finding] = []
    for slide in slides:
        slide.word_count = count_visible_words(slide)
        is_smaller = ".smaller" in slide.attrs
        ceiling = (thresholds.smaller_max_words if is_smaller
                   else thresholds.max_words)
        label = slide.title or "(untitled slide)"
        if slide.word_count > thresholds.hard_max_words:
            findings.append(Finding(
                "WARNING", slide.start_line,
                f"Slide '{label}' has ~{slide.word_count} visible words "
                f"(> {thresholds.hard_max_words}). Strongly consider "
                f"splitting it across two slides."))
        elif slide.word_count > ceiling:
            hint = ("consider splitting it" if is_smaller
                    else "add {.smaller} or split it")
            findings.append(Finding(
                "WARNING", slide.start_line,
                f"Slide '{label}' has ~{slide.word_count} visible words "
                f"(> {ceiling}); {hint}."))
    return findings


def check_code_fences(body_lines: list[str], offset: int) -> list[Finding]:
    """Detect a code fence that is opened but never closed.

    Args:
        body_lines: Lines of the deck body.
        offset: Line-number offset for accurate reporting.

    Returns:
        A single ERROR finding pointing at the OPENING fence line if a block
        is left unclosed at end of file, otherwise empty.
    """
    _, unclosed_opener = compute_fence_states(body_lines, offset)
    if unclosed_opener is not None:
        return [Finding("ERROR", unclosed_opener,
                        "Unbalanced code fence: the code block opened here is "
                        "never closed. Every opening ``` (or ~~~) needs a "
                        "matching closing fence of the same kind.")]
    return []


def check_fenced_divs(body_lines: list[str], offset: int) -> list[Finding]:
    """Check that fenced-div blocks (``:::`` / ``::::``) open and close cleanly.

    Quarto matches a closing fence to an opening fence by the number of colons.
    An opening fence has content after the colons (a class, attributes or text);
    a closing fence is just colons. Lines inside code fences are ignored.

    Args:
        body_lines: Lines of the deck body.
        offset: Line-number offset for accurate reporting.

    Returns:
        ERROR findings for unmatched openings or stray closings.
    """
    findings: list[Finding] = []
    stack: list[tuple[int, int, str]] = []  # (colon_count, lineno, label)
    states, _ = compute_fence_states(body_lines, offset)
    for lineno, raw, in_code in states:
        if in_code:
            continue
        m = re.match(r"^(:{3,})\s*(.*)$", raw.rstrip())
        if not m:
            continue
        colons, rest = len(m.group(1)), m.group(2).strip()
        if rest:  # opening fence
            stack.append((colons, lineno, rest[:40]))
        else:      # closing fence
            if not stack:
                findings.append(Finding(
                    "ERROR", lineno,
                    "Closing fenced div (:::) with no matching open block."))
            else:
                stack.pop()
    for colons, lineno, label in stack:
        findings.append(Finding(
            "ERROR", lineno,
            f"Fenced div opened here ('{':' * colons} {label}') is never "
            f"closed. Add a matching '{':' * colons}'."))
    return findings


def check_inline_balance(body_lines: list[str], offset: int) -> list[Finding]:
    """Catch single-line bracket/brace/link typos.

    Looks for unbalanced ``{ }`` on a line (attribute typos) and a markdown link
    opener ``](`` whose URL parenthesis is not closed on the same line. Lines
    inside code fences are ignored.

    Args:
        body_lines: Lines of the deck body.
        offset: Line-number offset for accurate reporting.

    Returns:
        WARNING findings for likely typos.
    """
    findings: list[Finding] = []
    states, _ = compute_fence_states(body_lines, offset)
    for lineno, raw, in_code in states:
        if in_code or raw.lstrip().startswith("<"):
            continue
        if raw.count("{") != raw.count("}"):
            findings.append(Finding(
                "WARNING", lineno,
                "Unbalanced { } on this line; check the attribute/directive "
                "braces."))
        for link in re.finditer(r"\]\(", raw):
            tail = raw[link.end():]
            depth = 1
            closed = False
            for ch in tail:
                if ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                    if depth == 0:
                        closed = True
                        break
            if not closed:
                findings.append(Finding(
                    "WARNING", lineno,
                    "Markdown link '](' is missing its closing ')'."))
                break
    return findings


def check_chunk_directives(body_lines: list[str], offset: int) -> list[Finding]:
    """Flag obviously malformed code-chunk / raw-block info strings.

    Args:
        body_lines: Lines of the deck body.
        offset: Line-number offset for accurate reporting.

    Returns:
        WARNING findings for empty ``{}`` or unrecognised leading tokens.
    """
    findings: list[Finding] = []
    for i, raw in enumerate(body_lines):
        lineno = offset + i + 1
        m = re.match(r"^(?:`{3,}|~{3,})\s*\{(.*)\}\s*$", raw.strip())
        if not m:
            continue
        inner = m.group(1).strip()
        if not inner:
            findings.append(Finding(
                "WARNING", lineno,
                "Empty code-chunk directive '```{}'; specify a language, e.g. "
                "```{python} or a class like ```{.python}."))
            continue
        token = inner.split()[0].rstrip(",")
        if token not in KNOWN_CHUNK_TOKENS:
            # A trailing dot/comma is a frequent near-miss typo, say so.
            normalised = token.rstrip(".")
            hint = (f", did you mean '{normalised}'?"
                    if normalised != token and normalised in KNOWN_CHUNK_TOKENS
                    else "; double-check it is intended.")
            findings.append(Finding(
                "INFO", lineno,
                f"Code-chunk directive starts with '{token}', which is not a "
                f"commonly used engine/class{hint}"))
    return findings


def check_assets(body_lines: list[str], offset: int,
                 qmd_dir: str) -> list[Finding]:
    """Warn when a referenced local image/asset cannot be found on disk.

    Args:
        body_lines: Lines of the deck body.
        offset: Line-number offset for accurate reporting.
        qmd_dir: Directory of the .qmd file (relative paths resolve against it).

    Returns:
        WARNING findings for missing local files.
    """
    findings: list[Finding] = []
    patterns = [
        re.compile(r"!\[[^\]]*\]\(([^)]+)\)"),          # ![](path)
        re.compile(r'<img[^>]*\bsrc=["\']([^"\']+)["\']'),  # <img src="">
        re.compile(r'background-image=["\']([^"\']+)["\']'),
    ]
    for i, raw in enumerate(body_lines):
        lineno = offset + i + 1
        for pat in patterns:
            for match in pat.finditer(raw):
                ref = match.group(1).split(" ")[0].strip()
                if ref.startswith(("http://", "https://", "data:", "#")):
                    continue
                if not ref:
                    continue
                target = os.path.normpath(os.path.join(qmd_dir, ref))
                if not os.path.exists(target):
                    findings.append(Finding(
                        "WARNING", lineno,
                        f"Referenced asset not found on disk: '{ref}'."))
    return findings


def check_structure(slides: list[Slide]) -> list[Finding]:
    """Report structural oddities: no slides, empty slides, blank titles.

    Blank-title slides are reported at INFO level only, because the house style
    deliberately uses them for ``{.center}`` closing/section slides.

    Args:
        slides: Parsed slides.

    Returns:
        Structural findings.
    """
    findings: list[Finding] = []
    if not slides:
        return [Finding("ERROR", 0,
                        "No slides found (no level-1/2 headings). A reveal.js "
                        "deck needs '##' headings to delimit slides.")]
    # Deck-length guidance: a typical lesson runs ~10-20 slides (~15 is the
    # sweet spot for a ~20-minute lecture). This is advisory, not a rule.
    if len(slides) < 10:
        findings.append(Finding(
            "INFO", 0,
            f"Deck has {len(slides)} slides, on the short side of the usual "
            f"10-20 range (fine for a focused single-topic talk)."))
    elif len(slides) > 20:
        findings.append(Finding(
            "INFO", 0,
            f"Deck has {len(slides)} slides, above the usual 10-20 range; "
            f"consider whether it could be tightened."))
    for slide in slides:
        non_empty = [ln for ln in slide.body_lines if ln.strip()]
        if not non_empty:
            findings.append(Finding(
                "WARNING", slide.start_line,
                f"Slide '{slide.title or '(untitled)'}' has no body content."))
        if not slide.title:
            findings.append(Finding(
                "INFO", slide.start_line,
                "Slide has a blank title (fine for a .center/section slide; "
                "otherwise add a title)."))
    return findings


def filter_findings_scope(
    findings: list[Finding],
    slides: list[Slide],
    slide_range: Optional[tuple[int, int]] = None,
    since_line: Optional[int] = None,
) -> list[Finding]:
    """Restrict findings to a slide range and/or a starting line.

    Supports the incremental co-authoring loop: after editing slides 5-7,
    ``slide_range=(5, 7)`` re-surfaces only their findings. File-level
    findings (line 0) always pass through, since they concern the whole deck.

    Args:
        findings: All findings for the file.
        slides: Parsed slides (1-based ordering matches user-visible numbering).
        slide_range: Inclusive (first, last) 1-based slide numbers to keep,
            or None for no slide filtering.
        since_line: Keep only findings at/after this 1-based line, or None.

    Returns:
        The filtered findings list (order preserved).
    """
    if slide_range is None and since_line is None:
        return findings

    keep_spans: list[tuple[int, float]] = []
    if slide_range is not None:
        first, last = slide_range
        for idx, slide in enumerate(slides, start=1):
            if first <= idx <= last:
                end = (slides[idx].start_line - 1 if idx < len(slides)
                       else float("inf"))
                keep_spans.append((slide.start_line, end))

    def _keep(f: Finding) -> bool:
        if f.line == 0:
            return True
        if since_line is not None and f.line < since_line:
            return False
        if slide_range is not None:
            return any(lo <= f.line <= hi for lo, hi in keep_spans)
        return True

    return [f for f in findings if _keep(f)]


def lint_file(
    path: str,
    max_words: int,
    slide_range: Optional[tuple[int, int]] = None,
    since_line: Optional[int] = None,
    thresholds: Optional[Thresholds] = None,
) -> tuple[list[Finding], list[Slide]]:
    """Run all checks against a single .qmd file.

    Args:
        path: Path to the .qmd file.
        max_words: Word ceiling for normal slides (kept for backwards
            compatibility; folded into ``thresholds`` when that is None).
        slide_range: Optional inclusive (first, last) 1-based slide numbers to
            scope findings to (see :func:`filter_findings_scope`).
        since_line: Optional 1-based line number to scope findings to.
        thresholds: Full word-budget set (e.g. from a style pack's
            ``lint.json``). When provided it wins over ``max_words``.

    Returns:
        Tuple of (findings, slides). ``slides`` always covers the whole deck;
        only ``findings`` are scoped.
    """
    if thresholds is None:
        thresholds = Thresholds(max_words=max_words)
    with open(path, "r", encoding="utf-8") as handle:
        text = handle.read()
    body, offset, frontmatter = split_frontmatter(text)
    body_lines = body.split("\n")
    slides = split_slides(body, offset)
    qmd_dir = os.path.dirname(os.path.abspath(path))

    findings: list[Finding] = []
    findings += check_frontmatter(frontmatter, qmd_dir)
    findings += check_structure(slides)
    findings += check_word_counts(slides, thresholds)
    findings += check_code_fences(body_lines, offset)
    findings += check_fenced_divs(body_lines, offset)
    findings += check_inline_balance(body_lines, offset)
    findings += check_chunk_directives(body_lines, offset)
    findings += check_assets(body_lines, offset, qmd_dir)
    findings.sort(key=lambda f: (f.line, SEVERITY_ORDER[f.severity]))
    findings = filter_findings_scope(findings, slides, slide_range, since_line)
    return findings, slides


def render_report(path: str, findings: list[Finding],
                  slides: list[Slide], scope_note: str = "") -> str:
    """Build a human-readable report for one file.

    Args:
        path: File path (for the header).
        findings: All (possibly scope-filtered) findings for the file.
        slides: Parsed slides (for the word-count summary table).
        scope_note: Optional note describing an active --slides/--since-line
            scope, shown under the header.

    Returns:
        A formatted multi-line string.
    """
    lines = [f"\n=== {path} ==="]
    counts = {sev: sum(1 for f in findings if f.severity == sev)
              for sev in SEVERITY_ORDER}
    lines.append(
        f"{len(slides)} slides | "
        f"{counts['ERROR']} errors, {counts['WARNING']} warnings, "
        f"{counts['INFO']} info")
    if scope_note:
        lines.append(f"(findings scoped to {scope_note})")

    lines.append("\nWords per slide:")
    for slide in slides:
        flag = "" if slide.word_count <= SMALLER_MAX_WORDS else "  <-- dense"
        tag = " [.smaller]" if ".smaller" in slide.attrs else ""
        title = (slide.title or "(untitled)")[:48]
        lines.append(f"  L{slide.start_line:<4} {slide.word_count:>4}w "
                     f"{title}{tag}{flag}")

    if findings:
        lines.append("\nFindings:")
        for f in findings:
            loc = f"L{f.line}" if f.line else "file"
            lines.append(f"  [{f.severity:<7}] {loc:>6}: {f.message}")
    else:
        lines.append("\nNo issues found. ✅")
    return "\n".join(lines)


def parse_slide_range(spec: str) -> tuple[int, int]:
    """Parse a ``--slides`` argument like ``"5"`` or ``"5-7"``.

    Args:
        spec: Single slide number or an inclusive ``first-last`` range,
            1-based.

    Returns:
        The (first, last) tuple.

    Raises:
        argparse.ArgumentTypeError: If the spec is malformed or reversed.
    """
    m = re.match(r"^(\d+)(?:-(\d+))?$", spec.strip())
    if not m:
        raise argparse.ArgumentTypeError(
            f"Invalid --slides value '{spec}' (expected N or N-M).")
    first = int(m.group(1))
    last = int(m.group(2)) if m.group(2) else first
    if first < 1 or last < first:
        raise argparse.ArgumentTypeError(
            f"Invalid --slides range '{spec}' (must be 1-based, first <= last).")
    return first, last


def main(argv: Optional[list[str]] = None) -> int:
    """CLI entry point.

    Args:
        argv: Optional argument list (defaults to ``sys.argv``).

    Returns:
        Process exit code (non-zero if any ERROR-level finding was produced).
    """
    parser = argparse.ArgumentParser(
        description="Lint Quarto reveal.js (.qmd) presentation source.")
    parser.add_argument("files", nargs="+", help="One or more .qmd files.")
    parser.add_argument("--max-words", type=int, default=None,
                        help=f"Word ceiling for a normal slide "
                             f"(default {DEFAULT_MAX_WORDS}; .smaller slides "
                             f"are allowed up to {SMALLER_MAX_WORDS}). "
                             f"Overrides --style-config when both are given.")
    parser.add_argument("--style-config", default=None, metavar="LINT_JSON",
                        help="Path to a style pack's lint.json with "
                             "word-budget overrides (max_words, "
                             "smaller_max_words, hard_max_words), e.g. "
                             "styles/fbb/lint.json.")
    parser.add_argument("--slides", type=parse_slide_range, default=None,
                        metavar="N[-M]",
                        help="Scope findings to slide N, or slides N-M "
                             "(1-based, inclusive). File-level findings are "
                             "always shown.")
    parser.add_argument("--since-line", type=int, default=None, metavar="L",
                        help="Scope findings to line L onward (1-based). "
                             "File-level findings are always shown.")
    parser.add_argument("--json", action="store_true",
                        help="Emit machine-readable JSON instead of a report.")
    args = parser.parse_args(argv)

    thresholds = (Thresholds.from_style_config(args.style_config)
                  if args.style_config else Thresholds())
    if args.max_words is not None:   # explicit flag beats the style config
        thresholds = Thresholds(
            max_words=args.max_words,
            smaller_max_words=thresholds.smaller_max_words,
            hard_max_words=thresholds.hard_max_words)

    scope_bits = []
    if args.slides:
        scope_bits.append(f"slides {args.slides[0]}-{args.slides[1]}")
    if args.since_line:
        scope_bits.append(f"line {args.since_line}+")
    scope_note = ", ".join(scope_bits)

    had_error = False
    json_out: dict[str, object] = {}
    for path in args.files:
        if not os.path.exists(path):
            print(f"File not found: {path}", file=sys.stderr)
            had_error = True
            continue
        findings, slides = lint_file(path, thresholds.max_words,
                                     slide_range=args.slides,
                                     since_line=args.since_line,
                                     thresholds=thresholds)
        had_error = had_error or any(f.severity == "ERROR" for f in findings)
        if args.json:
            json_out[path] = {
                "slides": len(slides),
                "scope": scope_note or None,
                "findings": [vars(f) for f in findings],
                "words_per_slide": [
                    {"line": s.start_line, "title": s.title,
                     "words": s.word_count} for s in slides],
            }
        else:
            print(render_report(path, findings, slides, scope_note))

    if args.json:
        print(json.dumps(json_out, indent=2))
    return 1 if had_error else 0


if __name__ == "__main__":
    raise SystemExit(main())
