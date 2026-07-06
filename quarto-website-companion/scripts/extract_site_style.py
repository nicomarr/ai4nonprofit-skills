"""Mechanical design-token inventory for the style-from-website workflow.

Feeds ``references/style-from-website.md``: given the CSS of an existing
website (files, URLs, or stdin), report the raw material a style pack is
built from, colors ranked by frequency, font stacks, font weights, and
CSS custom properties. The output is an *inventory*, not a theme: a human
(or agent) still interprets which tokens are identity and which are
framework noise before writing ``theme.scss``.

Stdlib only. Network access is optional: pass local files or piped CSS in
sandboxed environments; URLs work where the environment allows them.

Usage:
    python -m scripts.extract_site_style styles.css [more.css ...]
    python -m scripts.extract_site_style https://example.org/theme/style.css
    curl -s https://example.org/style.css | python -m scripts.extract_site_style -
    python -m scripts.extract_site_style styles.css --json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from collections import Counter
from dataclasses import dataclass, field

#: Hex colors (#abc, #aabbcc) and rgb()/rgba() calls.
_HEX_RE = re.compile(r"#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")
_RGB_RE = re.compile(r"rgba?\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})")
_FONT_RE = re.compile(r"font-family\s*:\s*([^;}]+)", re.IGNORECASE)
_WEIGHT_RE = re.compile(r"font-weight\s*:\s*(\d{3})\b", re.IGNORECASE)
_CUSTOM_PROP_RE = re.compile(r"(--[\w-]+)\s*:\s*([^;}]+)")


@dataclass
class TokenInventory:
    """Ranked design tokens harvested from CSS.

    Attributes:
        colors: Normalized 6-digit lowercase hex → occurrence count,
            most frequent first (rgb()/rgba() calls are folded in).
        font_stacks: Normalized ``font-family`` values → count.
        font_weights: Numeric weights used → count.
        custom_properties: ``--name`` → last-seen value.
    """

    colors: dict[str, int] = field(default_factory=dict)
    font_stacks: dict[str, int] = field(default_factory=dict)
    font_weights: dict[str, int] = field(default_factory=dict)
    custom_properties: dict[str, str] = field(default_factory=dict)


def _normalize_hex(raw: str) -> str:
    """Expand 3-digit hex to 6 digits, lowercase.

    Args:
        raw: Hex digits without the leading ``#``.

    Returns:
        Lowercase 6-digit hex with leading ``#``.
    """
    raw = raw.lower()
    if len(raw) == 3:
        raw = "".join(ch * 2 for ch in raw)
    return f"#{raw}"


def parse_css_tokens(css: str) -> TokenInventory:
    """Inventory the design tokens in a CSS document.

    Args:
        css: Raw stylesheet text (comments included; they are stripped).

    Returns:
        A :class:`TokenInventory` with colors/fonts/weights ranked by
        frequency and custom properties collected.
    """
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)

    colors: Counter[str] = Counter()
    for m in _HEX_RE.finditer(css):
        colors[_normalize_hex(m.group(1))] += 1
    for m in _RGB_RE.finditer(css):
        r, g, b = (min(int(v), 255) for v in m.groups())
        colors[f"#{r:02x}{g:02x}{b:02x}"] += 1

    fonts: Counter[str] = Counter()
    for m in _FONT_RE.finditer(css):
        stack = re.sub(r"\s+", " ", m.group(1)).strip().rstrip("!important").strip()
        fonts[stack] += 1

    weights: Counter[str] = Counter(
        m.group(1) for m in _WEIGHT_RE.finditer(css))

    props = {m.group(1): m.group(2).strip()
             for m in _CUSTOM_PROP_RE.finditer(css)}

    def ranked(counter: Counter[str]) -> dict[str, int]:
        return dict(counter.most_common())

    return TokenInventory(
        colors=ranked(colors),
        font_stacks=ranked(fonts),
        font_weights=ranked(weights),
        custom_properties=props,
    )


def _read_source(source: str, timeout: int = 20) -> str:
    """Read CSS from a path, URL, or ``-`` (stdin).

    Args:
        source: File path, http(s) URL, or ``-``.
        timeout: Socket timeout for URL sources.

    Returns:
        The CSS text.
    """
    if source == "-":
        return sys.stdin.read()
    if source.startswith(("http://", "https://")):
        request = urllib.request.Request(
            source, headers={"User-Agent": "qmd-skill-style-inventory"})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read().decode("utf-8", errors="replace")
    with open(source, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def render_report(inv: TokenInventory, top: int = 15) -> str:
    """Human-readable inventory report.

    Args:
        inv: Parsed token inventory.
        top: How many of each ranked list to show.

    Returns:
        Multi-line report text.
    """
    lines = ["Design-token inventory", "======================", ""]
    lines.append(f"Colors (top {top} of {len(inv.colors)}):")
    for color, n in list(inv.colors.items())[:top]:
        lines.append(f"  {color}  x{n}")
    lines.append("")
    lines.append(f"Font stacks (top {top} of {len(inv.font_stacks)}):")
    for stack, n in list(inv.font_stacks.items())[:top]:
        lines.append(f"  x{n}  {stack}")
    lines.append("")
    lines.append("Font weights: " + (", ".join(
        f"{w} (x{n})" for w, n in inv.font_weights.items()) or "none found"))
    if inv.custom_properties:
        lines.append("")
        lines.append(f"Custom properties ({len(inv.custom_properties)}):")
        for name, value in inv.custom_properties.items():
            lines.append(f"  {name}: {value}")
    lines.append("")
    lines.append("Interpretation is a separate step: framework resets and "
                 "vendor CSS inflate gray counts; see "
                 "references/style-from-website.md.")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Inventory design tokens (colors, fonts, weights, "
                    "custom properties) from website CSS.")
    parser.add_argument("sources", nargs="+",
                        help="CSS file paths, URLs, or '-' for stdin.")
    parser.add_argument("--json", action="store_true",
                        help="Emit the full inventory as JSON.")
    parser.add_argument("--top", type=int, default=15,
                        help="Rows per ranked list in the text report.")
    args = parser.parse_args(argv)

    css = "\n".join(_read_source(s) for s in args.sources)
    inv = parse_css_tokens(css)

    if args.json:
        print(json.dumps({
            "colors": inv.colors,
            "font_stacks": inv.font_stacks,
            "font_weights": inv.font_weights,
            "custom_properties": inv.custom_properties,
        }, indent=2))
    else:
        print(render_report(inv, top=args.top))
    return 0


if __name__ == "__main__":
    sys.exit(main())
