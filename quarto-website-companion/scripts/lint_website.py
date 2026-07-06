#!/usr/bin/env python3
"""Lightweight linter for Quarto website page source (.qmd) files.

Dependency-free (standard library only), meant to run frequently during
conversational co-authoring. Unlike a slide linter, the emphasis is on
COPY CONVENTIONS and cross-page structure rather than per-slide budgets;
house rules like "no em-dashes outside verbatim quotes" are mechanical and
binding, so they belong in a linter, not in prose the agent may forget.

Checks performed (severity in parentheses; config-gated checks noted):
    * YAML frontmatter sanity: unclosed block, tab indentation (ERROR);
      missing ``title``/``pagetitle`` (INFO).
    * Title separator convention (config ``title_separator``): compound
      page titles should join with the configured separator, e.g.
      ``About · Example Site``, never an em-dash (WARNING).
    * Em-dash ban (config ``em_dash_ban``): ``—`` in page prose is an
      ERROR, EXCEPT inside exempt containers (config
      ``em_dash_exempt_containers``, default ``details`` blocks) which hold
      verbatim quotes reproduced exactly.
    * Protected terms (config ``protected_terms``): each term must appear
      intact, flagged when split across a line break (WARNING) or when a
      near-miss variant appears, e.g. missing hyphen (WARNING).
    * Contact email (config ``contact_email``): any OTHER email address in
      page copy is flagged (WARNING).
    * No page-title H1 (config ``content_pages_no_h1``): a markdown ``# ``
      heading on a content page duplicates the navbar/page title (WARNING).
      Raw-HTML heroes (``<h1 class=...>`` inside ``{=html}`` blocks) are
      not markdown headings and are unaffected.
    * Heading hierarchy: ``###`` with no preceding ``##`` (INFO).
    * Balanced code fences / fenced divs / braces / link syntax (ERROR /
      WARNING); same CommonMark-aware fence tracking as the slides skill.
    * Internal link targets: ``[x](page.qmd)`` and local hrefs must exist
      on disk (WARNING). External URLs, mailto: and anchors are skipped.
    * Local image/asset references must exist on disk (WARNING).
    * Generated-file hygiene: a ``search.json`` next to the sources (rather
      than in the output dir) suggests a hand-copied render artifact
      (WARNING); Quarto regenerates it on every render; never hand-edit.

Usage:
    python lint_website.py page.qmd [more.qmd ...]
    python lint_website.py page.qmd --style-config styles/fbb/lint.json
    python lint_website.py --project path/to/site   # lint every page + project checks
    python lint_website.py page.qmd --json

Exit code is non-zero when any ERROR-level finding is present.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field
from typing import Iterable, Optional

SEVERITY_ORDER = {"ERROR": 0, "WARNING": 1, "INFO": 2}

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
EM_DASH = "\u2014"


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


@dataclass(frozen=True)
class StyleConfig:
    """House-style conventions, loaded from a style pack's ``lint.json``.

    All checks are off (or permissive) by default so the linter is useful
    on any Quarto website; a pack turns on the conventions it enforces.

    Attributes:
        em_dash_ban: Treat ``—`` in page prose as an ERROR.
        em_dash_exempt_containers: HTML container tags whose content is
            exempt from the ban (verbatim quotes), e.g. ``["details"]``.
        protected_terms: Terms that must appear intact and unbroken.
        contact_email: The only permitted contact address; other addresses
            in page copy are flagged.
        title_separator: Separator for compound page titles (e.g. ``·``).
        content_pages_no_h1: Flag markdown H1 headings on content pages.
    """

    em_dash_ban: bool = False
    em_dash_exempt_containers: tuple[str, ...] = ("details",)
    protected_terms: tuple[str, ...] = ()
    contact_email: Optional[str] = None
    title_separator: Optional[str] = None
    content_pages_no_h1: bool = False

    @classmethod
    def from_style_config(cls, path: str) -> "StyleConfig":
        """Load conventions from a style pack's ``lint.json``.

        Unknown keys are ignored (packs may carry future settings);
        missing keys keep their defaults.

        Args:
            path: Path to the JSON config, typically
                ``styles/<pack>/lint.json``.

        Returns:
            A populated :class:`StyleConfig`.

        Raises:
            FileNotFoundError: If the config file doesn't exist.
            ValueError: If the file isn't valid JSON.
        """
        with open(path, "r", encoding="utf-8") as handle:
            try:
                data = json.load(handle)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON in style config {path}: {exc}")
        kwargs: dict[str, object] = {}
        for key in ("em_dash_ban", "content_pages_no_h1"):
            if key in data:
                kwargs[key] = bool(data[key])
        for key in ("contact_email", "title_separator"):
            if key in data and data[key]:
                kwargs[key] = str(data[key])
        for key in ("protected_terms", "em_dash_exempt_containers"):
            if key in data:
                kwargs[key] = tuple(str(v) for v in data[key])
        return cls(**kwargs)


@dataclass
class Frontmatter:
    """The parsed-out YAML frontmatter block of a .qmd file.

    Attributes:
        present: Whether an opening ``---`` delimiter was found on line 1.
        unclosed: Whether the opening delimiter was never closed.
        lines: Raw lines between the delimiters (delimiters excluded).
        start_line: 1-based line number of the opening delimiter (0 if absent).
    """

    present: bool = False
    unclosed: bool = False
    lines: list[str] = field(default_factory=list)
    start_line: int = 0

    def value_of(self, key: str) -> Optional[str]:
        """Return the (unquoted) inline value of a top-level key, if any."""
        for raw in self.lines:
            m = re.match(rf"^{re.escape(key)}\s*:\s*(.+?)\s*$", raw)
            if m:
                return m.group(1).strip().strip("\"'")
        return None


def split_frontmatter(text: str) -> tuple[str, int, Frontmatter]:
    """Strip a leading YAML frontmatter block.

    Args:
        text: Full file contents.

    Returns:
        A tuple of (body_without_frontmatter, number_of_lines_consumed,
        frontmatter).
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
    """Compute per-line code-fence state (CommonMark rules).

    A fence opens with three or more backticks or tildes; it closes only on
    a fence of the same character at least as long, with no info string.

    Args:
        body_lines: Lines of the page body.
        offset: Line-number offset for accurate 1-based reporting.

    Returns:
        (states, unclosed_opener_line): per-line (lineno, raw, in_code)
        tuples, and the opener line of a fence still open at EOF (or None).
    """
    states: list[tuple[int, str, bool]] = []
    fence_char: Optional[str] = None
    fence_len = 0
    opener_line: Optional[int] = None
    for i, raw in enumerate(body_lines):
        lineno = offset + i + 1
        m = re.match(r"^(`{3,}|~{3,})(.*)$", raw.lstrip())
        if m:
            marker, info = m.group(1), m.group(2).strip()
            if fence_char is None:
                fence_char, fence_len, opener_line = marker[0], len(marker), lineno
                states.append((lineno, raw, True))
                continue
            if (marker[0] == fence_char and len(marker) >= fence_len
                    and not info):
                fence_char, opener_line = None, None
                states.append((lineno, raw, True))
                continue
            states.append((lineno, raw, True))
            continue
        states.append((lineno, raw, fence_char is not None))
    return states, opener_line


def compute_exempt_regions(
    body_lines: list[str],
    offset: int,
    containers: Iterable[str],
) -> set[int]:
    """Find line numbers inside exempt HTML containers (verbatim quotes).

    Tracks ``<tag ...>`` … ``</tag>`` regions for each configured container
    tag; single-line blocks (open and close on one line) are handled. Used
    to exempt reproduced-exactly quotes from copy-convention checks.

    Args:
        body_lines: Lines of the page body.
        offset: Line-number offset for accurate 1-based reporting.
        containers: Tag names whose content is exempt (e.g. ``details``).

    Returns:
        Set of 1-based line numbers that fall inside an exempt region.
    """
    exempt: set[int] = set()
    depth: dict[str, int] = {tag: 0 for tag in containers}
    for i, raw in enumerate(body_lines):
        lineno = offset + i + 1
        line_touches = False
        for tag in depth:
            opens = len(re.findall(rf"<{tag}\b", raw))
            closes = len(re.findall(rf"</{tag}\s*>", raw))
            if depth[tag] > 0 or opens:
                line_touches = True
            depth[tag] += opens - closes
            if depth[tag] < 0:
                depth[tag] = 0
        if line_touches or any(d > 0 for d in depth.values()):
            exempt.add(lineno)
    return exempt


def check_frontmatter(fm: Frontmatter, cfg: StyleConfig) -> list[Finding]:
    """Validate frontmatter structurally and against title conventions.

    Args:
        fm: Parsed frontmatter.
        cfg: Active style conventions.

    Returns:
        Findings with 1-based file line numbers.
    """
    findings: list[Finding] = []
    if not fm.present:
        return [Finding("INFO", 0,
                        "No YAML frontmatter; pages normally set at least "
                        "a title or pagetitle.")]
    if fm.unclosed:
        return [Finding("ERROR", fm.start_line,
                        "Frontmatter opened with '---' on line 1 is never "
                        "closed.")]
    for i, raw in enumerate(fm.lines):
        lineno = fm.start_line + 1 + i
        indent = len(raw) - len(raw.lstrip(" \t"))
        if raw[:indent].count("\t"):
            findings.append(Finding(
                "ERROR", lineno,
                "Tab character used for YAML indentation; use spaces."))

    title = fm.value_of("pagetitle") or fm.value_of("title")
    if title is None:
        findings.append(Finding(
            "INFO", fm.start_line,
            "No 'title' or 'pagetitle' in frontmatter; the browser tab "
            "will fall back to the site title."))
    elif cfg.title_separator:
        for bad in (EM_DASH, " - ", " \u2013 "):
            if bad in title:
                findings.append(Finding(
                    "WARNING", fm.start_line,
                    f"Page title '{title}' joins with '{bad.strip() or bad}' "
                    f"; the house convention is the '{cfg.title_separator}' "
                    f"separator (e.g. 'About {cfg.title_separator} Site')."))
                break
    return findings


def check_copy_conventions(
    body_lines: list[str],
    offset: int,
    cfg: StyleConfig,
) -> list[Finding]:
    """Enforce binding copy conventions (em-dash ban, terms, email).

    Args:
        body_lines: Lines of the page body.
        offset: Line-number offset for accurate reporting.
        cfg: Active style conventions.

    Returns:
        Findings for convention violations.
    """
    findings: list[Finding] = []
    states, _ = compute_fence_states(body_lines, offset)
    exempt = compute_exempt_regions(body_lines, offset,
                                    cfg.em_dash_exempt_containers)

    for lineno, raw, in_code in states:
        # {=html} raw blocks are page content too, conventions apply
        # there; executable/code fences are exempt (code may legitimately
        # contain anything).
        if cfg.em_dash_ban and EM_DASH in raw and lineno not in exempt:
            if not in_code or _in_html_raw_block(body_lines, offset, lineno):
                findings.append(Finding(
                    "ERROR", lineno,
                    "Em-dash in page copy; the house convention bans them "
                    "outside verbatim quotes; use a comma, colon, or "
                    "parentheses."))
        if cfg.contact_email and lineno not in exempt and not in_code:
            for match in EMAIL_RE.finditer(raw):
                if match.group(0).lower() != cfg.contact_email.lower():
                    findings.append(Finding(
                        "WARNING", lineno,
                        f"Email address '{match.group(0)}'; the only "
                        f"published contact is {cfg.contact_email}."))

    # Protected terms: intact on one line; near-miss variants flagged.
    text = "\n".join(body_lines)
    for term in cfg.protected_terms:
        first_words = term.split()
        # Split across a line break: first half at EOL, rest at next BOL.
        for split_at in range(1, len(first_words)):
            head = " ".join(first_words[:split_at])
            tail = " ".join(first_words[split_at:])
            pattern = re.compile(
                re.escape(head) + r"[ \t]*\n[ \t]*" + re.escape(tail))
            m = pattern.search(text)
            if m:
                lineno = offset + text[:m.start()].count("\n") + 1
                findings.append(Finding(
                    "WARNING", lineno,
                    f"Protected term '{term}' is broken across a line; "
                    f"keep it intact (wrap in a .nowrap span near line "
                    f"ends)."))
        # Hyphen-dropped variant, e.g. "resource limited settings".
        if "-" in term:
            variant = term.replace("-", " ")
            for i, raw in enumerate(body_lines):
                if variant in raw and term not in raw:
                    findings.append(Finding(
                        "WARNING", offset + i + 1,
                        f"'{variant}' looks like the protected term "
                        f"'{term}' with its hyphen dropped."))
    return findings


def _in_html_raw_block(body_lines: list[str], offset: int,
                       lineno: int) -> bool:
    """Whether a line sits inside a ``{=html}`` raw block (page content).

    Args:
        body_lines: Lines of the page body.
        offset: Line-number offset.
        lineno: 1-based line to classify.

    Returns:
        True when the enclosing fence is a raw-HTML block.
    """
    fence_char: Optional[str] = None
    fence_len = 0
    is_html = False
    for i, raw in enumerate(body_lines):
        current = offset + i + 1
        m = re.match(r"^(`{3,}|~{3,})(.*)$", raw.lstrip())
        if m:
            marker, info = m.group(1), m.group(2).strip()
            if fence_char is None:
                fence_char, fence_len = marker[0], len(marker)
                is_html = info == "{=html}"
            elif (marker[0] == fence_char and len(marker) >= fence_len
                    and not info):
                fence_char, is_html = None, False
        elif current == lineno:
            return fence_char is not None and is_html
        if current == lineno:
            return fence_char is not None and is_html
    return False


def check_structure(body_lines: list[str], offset: int,
                    cfg: StyleConfig) -> list[Finding]:
    """Heading structure: no-H1 rule and hierarchy sanity.

    Args:
        body_lines: Lines of the page body.
        offset: Line-number offset for accurate reporting.
        cfg: Active style conventions.

    Returns:
        Structural findings.
    """
    findings: list[Finding] = []
    states, _ = compute_fence_states(body_lines, offset)
    seen_h2 = False
    for lineno, raw, in_code in states:
        if in_code:
            continue
        m = re.match(r"^(#{1,6})\s+", raw)
        if not m:
            continue
        level = len(m.group(1))
        if level == 1 and cfg.content_pages_no_h1:
            findings.append(Finding(
                "WARNING", lineno,
                "Markdown H1 on a content page; the house convention "
                "omits page-title H1s (the navbar names the page); use "
                "'##' section headings."))
        if level == 2:
            seen_h2 = True
        if level == 3 and not seen_h2:
            findings.append(Finding(
                "INFO", lineno,
                "'###' heading before any '##'; check the hierarchy."))
    return findings


def check_balance(body_lines: list[str], offset: int) -> list[Finding]:
    """Unclosed fences, unbalanced fenced divs, brace/link typos.

    Args:
        body_lines: Lines of the page body.
        offset: Line-number offset for accurate reporting.

    Returns:
        Findings (fence issues are ERRORs; single-line typos WARNINGs).
    """
    findings: list[Finding] = []
    states, unclosed = compute_fence_states(body_lines, offset)
    if unclosed is not None:
        findings.append(Finding(
            "ERROR", unclosed,
            "Unbalanced code fence: the block opened here is never "
            "closed."))
    div_stack: list[tuple[int, int]] = []
    for lineno, raw, in_code in states:
        if in_code:
            continue
        m = re.match(r"^(:{3,})\s*(.*)$", raw.rstrip())
        if m:
            colons, rest = len(m.group(1)), m.group(2).strip()
            if rest:
                div_stack.append((colons, lineno))
            elif div_stack:
                div_stack.pop()
            else:
                findings.append(Finding(
                    "ERROR", lineno,
                    "Closing fenced div (:::) with no matching open "
                    "block."))
            continue
        if raw.lstrip().startswith("<"):
            continue
        if raw.count("{") != raw.count("}"):
            findings.append(Finding(
                "WARNING", lineno,
                "Unbalanced { } on this line; check attribute braces."))
        for link in re.finditer(r"\]\(", raw):
            depth = 1
            for ch in raw[link.end():]:
                depth += (ch == "(") - (ch == ")")
                if depth == 0:
                    break
            else:
                findings.append(Finding(
                    "WARNING", lineno,
                    "Markdown link '](' is missing its closing ')'."))
                break
    for _, lineno in div_stack:
        findings.append(Finding(
            "ERROR", lineno,
            "Fenced div opened here is never closed."))
    return findings


def check_links_and_assets(body_lines: list[str], offset: int,
                           qmd_dir: str) -> list[Finding]:
    """Internal link targets and local assets must exist on disk.

    Args:
        body_lines: Lines of the page body.
        offset: Line-number offset for accurate reporting.
        qmd_dir: Directory of the .qmd (relative paths resolve against it).

    Returns:
        WARNING findings for dangling references.
    """
    findings: list[Finding] = []
    link_re = re.compile(r"\]\(([^)#]+?)(?:#[^)]*)?\)")
    img_html_re = re.compile(r'<(?:img|source)[^>]*\bsrc=["\']([^"\']+)["\']')
    states, _ = compute_fence_states(body_lines, offset)
    for lineno, raw, in_code in states:
        if in_code and not _in_html_raw_block(body_lines, offset, lineno):
            continue
        refs = [m.group(1) for m in link_re.finditer(raw)]
        refs += [m.group(1) for m in img_html_re.finditer(raw)]
        for ref in refs:
            ref = ref.strip()
            if (not ref or ref.startswith(("http://", "https://", "mailto:",
                                           "data:", "#", "/"))):
                continue
            target = os.path.normpath(os.path.join(qmd_dir, ref))
            if not os.path.exists(target):
                kind = ("Internal link target" if ref.endswith((".qmd", ".md",
                                                                ".html"))
                        else "Referenced asset")
                findings.append(Finding(
                    "WARNING", lineno,
                    f"{kind} not found on disk: '{ref}'."))
    return findings


def check_project(project_dir: str) -> list[Finding]:
    """Project-level checks: navbar targets and generated-file hygiene.

    Args:
        project_dir: Directory containing ``_quarto.yml``.

    Returns:
        File-level findings (line numbers refer to ``_quarto.yml``).
    """
    findings: list[Finding] = []
    cfg_path = os.path.join(project_dir, "_quarto.yml")
    if not os.path.exists(cfg_path):
        cfg_path = os.path.join(project_dir, "_quarto.yaml")
    if os.path.exists(cfg_path):
        with open(cfg_path, "r", encoding="utf-8") as handle:
            for i, raw in enumerate(handle, start=1):
                m = re.match(r"^\s*-?\s*href\s*:\s*(\S+)", raw)
                if m and not m.group(1).startswith(("http", "#", "mailto:")):
                    target = os.path.join(project_dir, m.group(1))
                    if not os.path.exists(target):
                        findings.append(Finding(
                            "WARNING", i,
                            f"_quarto.yml navbar href target not found: "
                            f"'{m.group(1)}'."))
    if os.path.exists(os.path.join(project_dir, "search.json")):
        findings.append(Finding(
            "WARNING", 0,
            "search.json found next to the sources; it is a render "
            "artifact Quarto regenerates into the output dir; don't "
            "hand-edit or commit a stale copy at the project root."))
    return findings


def lint_file(path: str,
              cfg: Optional[StyleConfig] = None) -> list[Finding]:
    """Run all page-level checks against a single .qmd file.

    Args:
        path: Path to the .qmd file.
        cfg: Active style conventions (defaults: all conventions off).

    Returns:
        Sorted findings.
    """
    cfg = cfg or StyleConfig()
    with open(path, "r", encoding="utf-8") as handle:
        text = handle.read()
    body, offset, frontmatter = split_frontmatter(text)
    body_lines = body.split("\n")
    qmd_dir = os.path.dirname(os.path.abspath(path))

    findings: list[Finding] = []
    findings += check_frontmatter(frontmatter, cfg)
    findings += check_copy_conventions(body_lines, offset, cfg)
    findings += check_structure(body_lines, offset, cfg)
    findings += check_balance(body_lines, offset)
    findings += check_links_and_assets(body_lines, offset, qmd_dir)
    findings.sort(key=lambda f: (f.line, SEVERITY_ORDER[f.severity]))
    return findings


def render_report(path: str, findings: list[Finding]) -> str:
    """Build a human-readable report for one file.

    Args:
        path: File path (for the header).
        findings: All findings for the file.

    Returns:
        A formatted multi-line string.
    """
    lines = [f"\n=== {path} ==="]
    counts = {sev: sum(1 for f in findings if f.severity == sev)
              for sev in SEVERITY_ORDER}
    lines.append(f"{counts['ERROR']} errors, {counts['WARNING']} warnings, "
                 f"{counts['INFO']} info")
    if findings:
        for f in findings:
            loc = f"L{f.line}" if f.line else "file"
            lines.append(f"  [{f.severity:<7}] {loc:>6}: {f.message}")
    else:
        lines.append("No issues found. ✅")
    return "\n".join(lines)


def main(argv: Optional[list[str]] = None) -> int:
    """CLI entry point.

    Args:
        argv: Optional argument list (defaults to ``sys.argv``).

    Returns:
        Process exit code (non-zero if any ERROR-level finding).
    """
    parser = argparse.ArgumentParser(
        description="Lint Quarto website (.qmd) page source.")
    parser.add_argument("files", nargs="*", help="Page files to lint.")
    parser.add_argument("--project", default=None, metavar="DIR",
                        help="Lint every .qmd in DIR plus project-level "
                             "checks (_quarto.yml hrefs, generated files).")
    parser.add_argument("--style-config", default=None, metavar="LINT_JSON",
                        help="Style pack conventions, e.g. "
                             "styles/fbb/lint.json.")
    parser.add_argument("--json", action="store_true",
                        help="Machine-readable output.")
    args = parser.parse_args(argv)

    cfg = (StyleConfig.from_style_config(args.style_config)
           if args.style_config else StyleConfig())

    targets = list(args.files)
    project_findings: list[Finding] = []
    if args.project:
        targets += sorted(
            os.path.join(args.project, f) for f in os.listdir(args.project)
            if f.endswith(".qmd"))
        project_findings = check_project(args.project)
    if not targets and not args.project:
        parser.error("provide page files or --project DIR")

    had_error = any(f.severity == "ERROR" for f in project_findings)
    json_out: dict[str, object] = {}
    if project_findings:
        if args.json:
            json_out["_project"] = [vars(f) for f in project_findings]
        else:
            print(render_report(f"{args.project} (project)",
                                project_findings))
    for path in targets:
        if not os.path.exists(path):
            print(f"File not found: {path}", file=sys.stderr)
            had_error = True
            continue
        findings = lint_file(path, cfg)
        had_error = had_error or any(f.severity == "ERROR" for f in findings)
        if args.json:
            json_out[path] = [vars(f) for f in findings]
        else:
            print(render_report(path, findings))
    if args.json:
        print(json.dumps(json_out, indent=2))
    return 1 if had_error else 0


if __name__ == "__main__":
    raise SystemExit(main())
