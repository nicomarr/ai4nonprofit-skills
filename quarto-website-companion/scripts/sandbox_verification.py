"""Sandbox verification pipeline for Quarto websites.

Adapted from the quarto-revealjs-companion skill: the Quarto bootstrap chain,
checksum gating, and shot-scraper setup are identical; rendering and
verification are website-shaped (whole-project renders, full-page
screenshots, page-structure checks instead of slide counts).



Usage as a library (from tests or other scripts):

    from scripts.sandbox_verification import (
        bootstrap_quarto,
        verify_checksum,
        extract_quarto,
        install_shot_scraper,
        fix_chromium_deps,
        render_site,
        render_page,
        screenshot_page,
    )

Usage from the command line:

    python -m scripts.sandbox_verification bootstrap
    python -m scripts.sandbox_verification setup /path/to/quarto-*.tar.gz --sha256 <digest>
    python -m scripts.sandbox_verification screenshot page.html page.png
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Optional, Sequence

#: Bundled registry of known-good SHA-256 digests for Quarto release tarballs.
#: See references/quarto-checksums.md for how to maintain it.
DEFAULT_CHECKSUMS_FILE = (
    Path(__file__).resolve().parent.parent / "references" / "quarto-checksums.json"
)

#: GitHub release URL templates for the network install path.
_GITHUB_TARBALL_URL = (
    "https://github.com/quarto-dev/quarto-cli/releases/download/"
    "v{version}/quarto-{version}-linux-{arch}.tar.gz"
)
_GITHUB_CHECKSUMS_URL = (
    "https://github.com/quarto-dev/quarto-cli/releases/download/"
    "v{version}/quarto-{version}-checksums.txt"
)

#: Instructions surfaced when every automated install strategy fails.
UPLOAD_INSTRUCTIONS = (
    "Automated Quarto installation failed (no binary on PATH, and the "
    "network paths, PyPI 'quarto-cli' and GitHub releases, were "
    "unreachable or blocked). Please:\n"
    "  1. Go to https://quarto.org/docs/download/\n"
    "  2. Download the Linux tarball matching this machine ({arch}):\n"
    "     quarto-*-linux-{gh_arch}.tar.gz\n"
    "  3. Note the SHA-256 checksum shown on the download page\n"
    "  4. Upload the tarball to this session, then run:\n"
    "     python -m scripts.sandbox_verification setup <tarball> --sha256 <checksum>"
)


class ChecksumMismatchError(RuntimeError):
    """Raised when a file's SHA-256 digest does not match the expected value."""


class QuartoUnavailableError(RuntimeError):
    """Raised when no installation strategy could produce a quarto binary."""


def _github_arch() -> str:
    """Map ``uname -m`` output to Quarto's release-asset architecture label.

    Returns:
        ``"arm64"`` or ``"amd64"``.

    Raises:
        RuntimeError: For architectures Quarto does not ship Linux builds for.
    """
    machine = platform.machine()
    mapping = {"aarch64": "arm64", "arm64": "arm64",
               "x86_64": "amd64", "amd64": "amd64"}
    if machine not in mapping:
        raise RuntimeError(f"No Quarto Linux build for architecture: {machine}")
    return mapping[machine]


def verify_checksum(tarball_path: Path, expected: Optional[str] = None) -> str:
    """Compute the SHA-256 checksum of a file, optionally enforcing a match.

    Args:
        tarball_path: Path to the file to hash.
        expected: Expected lowercase hex digest. When provided, a mismatch
            raises instead of returning; callers use this to make
            verification a hard gate rather than an advisory print.

    Returns:
        The lowercase hex SHA-256 digest (64 characters).

    Raises:
        FileNotFoundError: If the file doesn't exist.
        ChecksumMismatchError: If ``expected`` is given and differs from the
            computed digest.
    """
    tarball_path = Path(tarball_path)
    if not tarball_path.exists():
        raise FileNotFoundError(f"File not found: {tarball_path}")

    sha256 = hashlib.sha256()
    with open(tarball_path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            sha256.update(chunk)
    digest = sha256.hexdigest()

    if expected is not None and digest != expected.strip().lower():
        raise ChecksumMismatchError(
            f"SHA-256 mismatch for {tarball_path.name}:\n"
            f"  computed: {digest}\n"
            f"  expected: {expected.strip().lower()}\n"
            f"Do not use this file; re-download it and try again."
        )
    return digest


def _safe_extractall(tar: tarfile.TarFile, path: Path) -> None:
    """Extract a tar archive, refusing members that escape the target dir.

    Uses the stdlib ``filter="data"`` protection on Python >= 3.12 and falls
    back to a manual member-path sanity check on older interpreters
    (CVE-2007-4559 class path traversal).

    Args:
        tar: An open tarfile.
        path: Extraction target directory.

    Raises:
        RuntimeError: If a member path would escape ``path``.
    """
    try:
        tar.extractall(path=path, filter="data")
        return
    except TypeError:
        pass  # Python < 3.12, no filter support; validate manually.

    resolved_root = path.resolve()
    for member in tar.getmembers():
        target = (resolved_root / member.name).resolve()
        if not str(target).startswith(str(resolved_root) + os.sep):
            raise RuntimeError(
                f"Refusing to extract archive member outside target dir: "
                f"{member.name!r}")
        if member.issym() or member.islnk():
            raise RuntimeError(
                f"Refusing to extract link member from untrusted archive: "
                f"{member.name!r}")
    tar.extractall(path=path)


def load_known_checksums(
    checksums_file: Optional[Path] = None,
) -> dict[str, dict[str, str]]:
    """Load the bundled registry of known-good Quarto tarball digests.

    Args:
        checksums_file: Path to the JSON registry. Defaults to
            ``references/quarto-checksums.json`` inside the skill.

    Returns:
        Mapping of version → {``"linux-amd64"``/``"linux-arm64"`` → digest}.
        Empty when the file is missing or has no populated entries.
    """
    checksums_file = Path(checksums_file or DEFAULT_CHECKSUMS_FILE)
    if not checksums_file.exists():
        return {}
    try:
        data = json.loads(checksums_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    releases = data.get("releases", {})
    # Drop null/placeholder digests.
    return {
        version: {plat: digest for plat, digest in platforms.items() if digest}
        for version, platforms in releases.items()
    }


def extract_quarto(
    tarball_path: Path,
    install_dir: Optional[Path] = None,
    expected_sha256: Optional[str] = None,
) -> Path:
    """Extract a Quarto Linux tarball and return the path to the quarto binary.

    Args:
        tarball_path: Path to ``quarto-*-linux-*.tar.gz``.
        install_dir: Directory to extract into. Defaults to ``/tmp``.
        expected_sha256: When provided, the tarball's SHA-256 is verified
            BEFORE extraction and a mismatch aborts. The documented setup
            paths (CLI ``setup``, :func:`bootstrap_quarto`) always provide
            this; passing None is for callers that verified separately.

    Returns:
        Path to the ``quarto`` binary inside the extracted directory.

    Raises:
        FileNotFoundError: If the tarball doesn't exist.
        ChecksumMismatchError: If ``expected_sha256`` is given and differs.
        RuntimeError: If extraction fails or the binary isn't found.
    """
    tarball_path = Path(tarball_path)
    if not tarball_path.exists():
        raise FileNotFoundError(f"Tarball not found: {tarball_path}")

    if expected_sha256 is not None:
        verify_checksum(tarball_path, expected=expected_sha256)

    install_dir = Path(install_dir or "/tmp")
    install_dir.mkdir(parents=True, exist_ok=True)

    with tarfile.open(tarball_path, "r:gz") as tar:
        _safe_extractall(tar, install_dir)

    # Find the quarto binary, the tarball extracts to quarto-{version}/
    quarto_dirs = sorted(install_dir.glob("quarto-*/bin/quarto"))
    if not quarto_dirs:
        raise RuntimeError(
            f"No quarto binary found after extracting {tarball_path} to {install_dir}"
        )

    quarto_bin = quarto_dirs[-1]  # latest version if multiple
    quarto_bin.chmod(0o755)
    return quarto_bin


def _download(url: str, dest: Path, timeout: int = 60) -> Path:
    """Download a URL to a local file.

    Args:
        url: HTTPS URL to fetch.
        dest: Local destination path (parent dirs created).
        timeout: Socket timeout in seconds.

    Returns:
        ``dest`` on success.

    Raises:
        urllib.error.URLError: On network failure or HTTP error status.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={"User-Agent": "qmd-skill"})
    with urllib.request.urlopen(request, timeout=timeout) as response, \
            open(dest, "wb") as out:
        shutil.copyfileobj(response, out)
    return dest


def _parse_checksums_txt(text: str, filename: str) -> Optional[str]:
    """Extract the digest for ``filename`` from a ``sha256sum``-style listing.

    Args:
        text: Contents of a ``quarto-{VERSION}-checksums.txt`` file.
        filename: Release asset filename to look up.

    Returns:
        The lowercase hex digest, or None if the filename isn't listed.
    """
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[-1].lstrip("*") == filename:
            return parts[0].lower()
    return None


def _latest_quarto_version(timeout: int = 15) -> Optional[str]:
    """Discover the latest stable Quarto version from the GitHub API.

    Queries ``/repos/quarto-dev/quarto-cli/releases/latest``. Any failure,
    network blocked, API rate-limited (a 403 with a JSON message and no
    ``tag_name``), malformed response, returns None so the bootstrap chain
    falls through to the next strategy instead of aborting. Discovery only
    picks WHICH release to fetch; integrity still comes from the release's
    own ``checksums.txt`` (and the bundled registry when populated).

    Args:
        timeout: Socket timeout in seconds (kept short, this is a probe).

    Returns:
        Version string like ``"1.7.32"`` (leading ``v`` stripped), or None.
    """
    url = "https://api.github.com/repos/quarto-dev/quarto-cli/releases/latest"
    request = urllib.request.Request(
        url, headers={"User-Agent": "qmd-skill",
                      "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, json.JSONDecodeError, OSError, TimeoutError):
        return None
    tag = data.get("tag_name")
    if not isinstance(tag, str) or not tag:
        return None  # rate-limited or unexpected payload
    return tag.lstrip("v")


def _quarto_from_path() -> Optional[Path]:
    """Return the quarto binary from PATH, if any."""
    found = shutil.which("quarto")
    return Path(found) if found else None


def _quarto_from_pypi(timeout: int = 300) -> Optional[Path]:
    """Try installing Quarto from PyPI (package ``quarto-cli``).

    pip verifies package hashes against PyPI metadata, so this path has its
    own integrity guarantee. Note the sdist build may itself download the
    Quarto bundle from GitHub, so this can fail in sandboxes that only
    allowlist PyPI.

    Args:
        timeout: Seconds to allow for the install.

    Returns:
        Path to the installed quarto binary, or None if the install failed.
    """
    cmd = [sys.executable, "-m", "pip", "install", "quarto-cli", "-q",
           "--break-system-packages"]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True,
                                timeout=timeout)
        if result.returncode != 0 and "--break-system-packages" in result.stderr:
            # Older pip without the flag, retry without it.
            result = subprocess.run(cmd[:-1], capture_output=True, text=True,
                                    timeout=timeout)
        if result.returncode != 0:
            return None
    except (subprocess.TimeoutExpired, OSError):
        return None
    return _quarto_from_path()


def _quarto_from_github(
    version: str,
    download_dir: Path,
    known_checksums: dict[str, dict[str, str]],
    timeout: int = 300,
) -> Optional[Path]:
    """Try downloading and installing a Quarto release from GitHub.

    The release's own ``checksums.txt`` (fetched from the same trusted
    origin) is the primary integrity source; when the bundled registry also
    has an entry for this version, the two must agree.

    Args:
        version: Quarto version, e.g. ``"1.7.32"``.
        download_dir: Where to store the downloaded tarball.
        known_checksums: Registry from :func:`load_known_checksums`.
        timeout: Seconds to allow for the tarball download.

    Returns:
        Path to the extracted quarto binary, or None if download failed.

    Raises:
        ChecksumMismatchError: If the download does not match its published
            digest, or the published digest contradicts the bundled registry.
    """
    arch = _github_arch()
    filename = f"quarto-{version}-linux-{arch}.tar.gz"
    try:
        checksums_txt = _download(
            _GITHUB_CHECKSUMS_URL.format(version=version),
            download_dir / f"quarto-{version}-checksums.txt",
            timeout=60,
        ).read_text(encoding="utf-8")
    except (urllib.error.URLError, OSError):
        return None

    expected = _parse_checksums_txt(checksums_txt, filename)
    if expected is None:
        return None

    registry_digest = known_checksums.get(version, {}).get(f"linux-{arch}")
    if registry_digest and registry_digest.lower() != expected:
        raise ChecksumMismatchError(
            f"GitHub-published digest for {filename} contradicts the bundled "
            f"registry (references/quarto-checksums.json); refusing to "
            f"install. Investigate before proceeding.")

    try:
        tarball = _download(
            _GITHUB_TARBALL_URL.format(version=version, arch=arch),
            download_dir / filename,
            timeout=timeout,
        )
    except (urllib.error.URLError, OSError):
        return None

    return extract_quarto(tarball, expected_sha256=expected)


def bootstrap_quarto(
    version: Optional[str] = None,
    checksums_file: Optional[Path] = None,
    download_dir: Optional[Path] = None,
    timeout: int = 300,
) -> Path:
    """Locate or install Quarto, trying PATH, GitHub, then PyPI, in order.

    This implements Step 0 of the skill as a single call, so the tarball
    upload is a last resort rather than the default. Each strategy fails
    fast and falls through to the next; the log line states which one
    succeeded.

    GitHub is tried BEFORE PyPI because the ``quarto-cli`` PyPI project
    ships no wheels: its sdist build downloads the same GitHub release
    tarball this chain fetches directly; so PyPI can only succeed where
    GitHub would too, but slower and without our checksum cross-check.
    PyPI is kept as a last automated resort for exotic cases (e.g. a warm
    local pip cache).

    Args:
        version: Quarto version to pin for the network installers. When
            None, resolved from (in order) the newest entry in the bundled
            checksum registry, then the GitHub API's latest-release lookup;
            the GitHub stage is skipped only if all of these come up empty.
        checksums_file: Override the bundled checksum registry path.
        download_dir: Where the GitHub stage stores downloads. Defaults to
            ``/tmp/quarto-download``.
        timeout: Seconds allowed per network stage.

    Returns:
        Path to a working ``quarto`` binary.

    Raises:
        QuartoUnavailableError: If every strategy fails. The message contains
            the exact user-facing tarball-upload instructions.
    """
    quarto_bin = _quarto_from_path()
    if quarto_bin is not None:
        print(f"bootstrap_quarto: found on PATH: {quarto_bin}")
        return quarto_bin

    known = load_known_checksums(checksums_file)
    if version is None and known:
        # Newest registry version by numeric components.
        version = max(known, key=lambda v: [int(p) for p in v.split(".")])
    if version is None:
        version = _latest_quarto_version()
    if version is not None:
        quarto_bin = _quarto_from_github(
            version,
            Path(download_dir or "/tmp/quarto-download"),
            known,
            timeout=timeout,
        )
        if quarto_bin is not None:
            print(f"bootstrap_quarto: installed from GitHub: {quarto_bin}")
            return quarto_bin

    quarto_bin = _quarto_from_pypi(timeout=timeout)
    if quarto_bin is not None:
        print(f"bootstrap_quarto: installed from PyPI: {quarto_bin}")
        return quarto_bin

    raise QuartoUnavailableError(
        UPLOAD_INSTRUCTIONS.format(arch=platform.machine(),
                                   gh_arch=_github_arch()))


def install_shot_scraper(
    browsers_path: Optional[Path] = None,
    timeout: int = 300,
) -> dict[str, str]:
    """Install shot-scraper and Playwright Chromium.

    Args:
        browsers_path: Where to store Chromium. Defaults to ``/tmp/pw-browsers``.
        timeout: Seconds to allow for package + browser download. A cold
            Chromium download is ~100-160 MB, so the default is generous;
            a retry after a timeout reuses the partial uv cache and is
            usually much faster.

    Returns:
        Dict of environment variables needed for subsequent shot-scraper calls.

    Raises:
        RuntimeError: If installation fails or times out (the message
            distinguishes the two and suggests a retry for timeouts).
    """
    browsers_path = Path(browsers_path or "/tmp/pw-browsers")
    browsers_path.mkdir(parents=True, exist_ok=True)

    env = {
        "PLAYWRIGHT_SKIP_VALIDATE_HOST_REQUIREMENTS": "1",
        "PLAYWRIGHT_BROWSERS_PATH": str(browsers_path),
    }
    full_env = {**os.environ, **env}

    try:
        result = subprocess.run(
            ["uvx", "shot-scraper", "install"],
            capture_output=True,
            text=True,
            env=full_env,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(
            f"shot-scraper install timed out after {timeout}s. The Chromium "
            f"download is large; retrying usually succeeds because the "
            f"package cache is kept. Retry, or pass a larger timeout."
        ) from exc
    if result.returncode != 0:
        raise RuntimeError(
            f"shot-scraper install failed (exit {result.returncode}):\n{result.stderr}"
        )

    return env


def _find_chromium_binary(browsers_path: Path) -> Optional[Path]:
    """Locate the headless_shell binary inside the Playwright browsers dir."""
    candidates = list(browsers_path.rglob("headless_shell"))
    if not candidates:
        candidates = list(browsers_path.rglob("chrome"))
    return candidates[0] if candidates else None


def fix_chromium_deps(
    browsers_path: Optional[Path] = None,
) -> dict[str, str]:
    """Build a libXdamage stub if Chromium needs it.

    Checks whether the Chromium binary has unresolved libXdamage.so.1
    dependency. If so, compiles a no-op stub and places it next to the
    binary.

    Args:
        browsers_path: Where Chromium is installed. Defaults to ``/tmp/pw-browsers``.

    Returns:
        Dict of additional environment variables (e.g. LD_LIBRARY_PATH).
        Empty dict if no stub was needed.

    Raises:
        RuntimeError: If the stub is needed but can't be built (no gcc).
    """
    browsers_path = Path(browsers_path or "/tmp/pw-browsers")
    chrome_bin = _find_chromium_binary(browsers_path)
    if chrome_bin is None:
        raise RuntimeError(f"No Chromium binary found in {browsers_path}")

    # Check if libXdamage is missing
    result = subprocess.run(
        ["ldd", str(chrome_bin)],
        capture_output=True,
        text=True,
        timeout=10,
    )
    if "libXdamage.so.1 => not found" not in result.stdout:
        return {}  # no stub needed

    # Build the stub
    if shutil.which("gcc") is None:
        raise RuntimeError(
            "libXdamage.so.1 is missing and gcc is not available to build a stub"
        )

    # Compile the stub next to the Chromium binary (avoids /tmp permission
    # conflicts from prior sessions).
    chrome_dir = chrome_bin.parent
    stub_source = chrome_dir / "xdamage_stub.c"
    stub_lib = chrome_dir / "libXdamage.so.1"

    stub_source.write_text(
        "/* No-op stub for headless Chromium */\n"
        "void XDamageQueryExtension() {}\n"
        "void XDamageCreate() {}\n"
        "void XDamageDestroy() {}\n"
        "void XDamageSubtract() {}\n"
    )

    result = subprocess.run(
        ["gcc", "-shared", "-o", str(stub_lib), str(stub_source)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Failed to compile libXdamage stub:\n{result.stderr}")

    # Clean up source file
    stub_source.unlink(missing_ok=True)

    return {"LD_LIBRARY_PATH": str(chrome_dir)}


def render_site(
    project_dir: Path,
    quarto_bin: Path,
    timeout: int = 300,
) -> Path:
    """Render a whole Quarto website project.

    Runs ``quarto render`` with the project directory as cwd, so
    ``_quarto.yml``, the theme, and relative assets resolve exactly as in
    the user's own ``quarto preview``.

    Args:
        project_dir: Directory containing ``_quarto.yml``.
        quarto_bin: Path to the quarto binary.
        timeout: Seconds to allow (a first render downloads resources).

    Returns:
        Path to the output directory (``output-dir`` from ``_quarto.yml``,
        default ``_site``).

    Raises:
        FileNotFoundError: If the project dir doesn't exist.
        RuntimeError: If rendering fails or times out.
    """
    project_dir = Path(project_dir).resolve()
    if not project_dir.exists():
        raise FileNotFoundError(f"Project dir not found: {project_dir}")
    try:
        result = subprocess.run(
            [str(quarto_bin), "render"],
            capture_output=True, text=True, cwd=str(project_dir),
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(
            f"quarto render timed out after {timeout}s; retry or raise the "
            f"timeout.") from exc
    if result.returncode != 0:
        raise RuntimeError(
            f"quarto render failed (exit {result.returncode}):\n{result.stderr}")
    out_dir = _project_output_dir(project_dir)
    if not out_dir.exists():
        raise RuntimeError(f"Expected output dir not found: {out_dir}")
    return out_dir


def render_page(
    qmd_path: Path,
    quarto_bin: Path,
    timeout: int = 300,
) -> Path:
    """Render a single page inside its website project (incremental loop).

    Args:
        qmd_path: Path to the ``.qmd`` page.
        quarto_bin: Path to the quarto binary.
        timeout: Seconds to allow.

    Returns:
        Path to the rendered ``.html`` (parsed from Quarto's
        "Output created:" line, falling back to the conventional location
        in the output dir).

    Raises:
        FileNotFoundError: If the page doesn't exist.
        RuntimeError: If rendering fails.
    """
    qmd_path = Path(qmd_path).resolve()
    if not qmd_path.exists():
        raise FileNotFoundError(f"Page not found: {qmd_path}")
    cwd = qmd_path.parent
    try:
        result = subprocess.run(
            [str(quarto_bin), "render", qmd_path.name],
            capture_output=True, text=True, cwd=str(cwd), timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(
            f"quarto render timed out after {timeout}s; retry or raise the "
            f"timeout.") from exc
    if result.returncode != 0:
        raise RuntimeError(
            f"quarto render failed (exit {result.returncode}):\n{result.stderr}")
    match = re.search(r"Output created:\s*(.+)", result.stdout + result.stderr)
    if match:
        candidate = (cwd / match.group(1).strip()).resolve()
        if candidate.exists():
            return candidate
    fallback = _project_output_dir(cwd) / qmd_path.with_suffix(".html").name
    if fallback.exists():
        return fallback
    raise RuntimeError("Rendered HTML not found after quarto render.")


def _project_output_dir(project_dir: Path) -> Path:
    """Resolve a project's output directory from ``_quarto.yml``.

    Args:
        project_dir: Directory containing the project config.

    Returns:
        The configured ``output-dir`` (default ``_site``), absolute.
    """
    for name in ("_quarto.yml", "_quarto.yaml"):
        cfg = project_dir / name
        if cfg.exists():
            m = re.search(r"^\s*output-dir\s*:\s*(\S+)", cfg.read_text(),
                          re.M)
            if m:
                return (project_dir / m.group(1)).resolve()
    return (project_dir / "_site").resolve()


def screenshot_page(
    html_path: Path,
    output_path: Path,
    env: Optional[dict[str, str]] = None,
    width: int = 1280,
    wait_ms: int = 1000,
    full_page: bool = True,
) -> Path:
    """Screenshot a rendered page (full scroll height by default).

    Args:
        html_path: Path to the rendered ``.html`` file.
        output_path: Where to write the PNG.
        env: Environment variables from the setup helpers.
        width: Viewport width in pixels.
        wait_ms: Milliseconds to wait before capture (font loading).
        full_page: Capture the full page height (shot-scraper default);
            set False for an above-the-fold 1280x800 viewport shot.

    Returns:
        The output path (for chaining).

    Raises:
        RuntimeError: If the screenshot fails.
    """
    html_path = Path(html_path)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    full_env = {**os.environ, **(env or {})}
    cmd = ["uvx", "shot-scraper", str(html_path), "-o", str(output_path),
           "--wait", str(wait_ms), "--width", str(width)]
    if not full_page:
        cmd += ["--height", "800"]
    result = subprocess.run(cmd, capture_output=True, text=True,
                            env=full_env, timeout=60)
    if result.returncode != 0:
        raise RuntimeError(
            f"shot-scraper failed (exit {result.returncode}):\n{result.stderr}")
    if not output_path.exists():
        raise RuntimeError(f"Screenshot not written: {output_path}")
    return output_path


# ── Degraded-mode verification: no browser required (issue 015) ─────────────


@dataclass
class PageReport:
    """Structural facts about a rendered website page (no browser needed).

    Degraded-mode replacement for screenshots when Chromium is
    unavailable. Catches structural breakage, missing nav/footer,
    unbalanced markup, absent metadata, but NOT visual problems, so the
    user should still eyeball ``quarto preview`` for those.

    Attributes:
        title: Contents of ``<title>`` (empty if absent).
        lang: The ``<html lang>`` attribute value (empty if absent).
        has_meta_description: Whether a description meta tag is present.
        nav_links: hrefs found inside the first ``<nav>`` element.
        footer_text: Text content of the page footer (normalised spaces).
        tag_errors: Mismatched-tag messages (empty when balanced).
        warnings: Advisory findings (expected-content misses).
    """

    title: str = ""
    lang: str = ""
    has_meta_description: bool = False
    nav_links: list[str] = field(default_factory=list)
    footer_text: str = ""
    tag_errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """Whether the page passes every hard structural check."""
        return bool(self.title) and not self.tag_errors and not self.warnings


class _PageParser(HTMLParser):
    """Stdlib HTML parser collecting page structure for verify_page."""

    _VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input",
             "link", "meta", "source", "track", "wbr"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[str] = []
        self.title = ""
        self.lang = ""
        self.has_meta_description = False
        self.nav_links: list[str] = []
        self.footer_text_parts: list[str] = []
        self.tag_errors: list[str] = []
        self._in_title = False
        self._nav_depth = 0
        self._footer_depth = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html" and "lang" in a:
            self.lang = a["lang"] or ""
        if tag == "meta" and a.get("name") == "description":
            self.has_meta_description = True
        if tag == "title":
            self._in_title = True
        if tag == "nav" or (self._nav_depth and tag not in self._VOID):
            if tag == "nav":
                self._nav_depth += 1
        if self._nav_depth and tag == "a" and "href" in a:
            self.nav_links.append(a["href"])
        if tag == "footer":
            self._footer_depth += 1
        if tag in self._VOID:
            return
        self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag == "nav" and self._nav_depth:
            self._nav_depth -= 1
        if tag == "footer" and self._footer_depth:
            self._footer_depth -= 1
        if tag in self._VOID:
            return
        if not self.stack or self.stack[-1] != tag:
            self.tag_errors.append(
                f"mismatched </{tag}> near line {self.getpos()[0]}")
        else:
            self.stack.pop()

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if self._footer_depth:
            self.footer_text_parts.append(data)


def verify_page(
    html_path: Path,
    expect_in_footer: Optional[str] = None,
    expect_nav: bool = True,
    expect_title_contains: Optional[str] = None,
) -> PageReport:
    """Structurally verify a rendered website page without a browser.

    Args:
        html_path: Path to the rendered ``.html``.
        expect_in_footer: Substring the footer must contain (e.g. the
            legal line); a miss becomes a warning.
        expect_nav: Whether a ``<nav>`` with links is expected.
        expect_title_contains: Substring the ``<title>`` must contain
            (e.g. the middle-dot separator or site name).

    Returns:
        A :class:`PageReport`; inspect ``report.ok`` for the verdict.

    Raises:
        FileNotFoundError: If the HTML file doesn't exist.
    """
    html_path = Path(html_path)
    if not html_path.exists():
        raise FileNotFoundError(f"HTML file not found: {html_path}")
    parser = _PageParser()
    parser.feed(html_path.read_text(encoding="utf-8", errors="replace"))

    report = PageReport(
        title=parser.title.strip(),
        lang=parser.lang,
        has_meta_description=parser.has_meta_description,
        nav_links=parser.nav_links,
        footer_text=" ".join(" ".join(parser.footer_text_parts).split()),
        tag_errors=parser.tag_errors,
    )
    if not report.title:
        report.warnings.append("no <title> element")
    if not report.lang:
        report.warnings.append("<html> has no lang attribute")
    if not report.has_meta_description:
        report.warnings.append("no meta description")
    if expect_nav and not report.nav_links:
        report.warnings.append("no <nav> links found")
    if expect_in_footer and expect_in_footer not in report.footer_text:
        report.warnings.append(
            f"footer does not contain expected text: '{expect_in_footer}'")
    if (expect_title_contains
            and expect_title_contains not in report.title):
        report.warnings.append(
            f"<title> does not contain '{expect_title_contains}' "
            f"(got: '{report.title}')")
    return report


# ── Environment capability probe (issue 016) ────────────────────────────────

#: Host-level probe targets: what matters is that the network path works,
#: not the HTTP status of a bare request to the host root. The GitHub
#: release-asset CDN is deliberately NOT probed this way (issue 018):
#: release downloads 302 from github.com to
#: release-assets.githubusercontent.com, and a sandbox allowlist can pass a
#: bare host probe while blocking that redirect target, only a request for
#: a real asset proves the path end to end. See _probe_release_asset.
_PROBE_URLS = {
    "pypi": "https://pypi.org/simple/",
    "github_api": "https://api.github.com/rate_limit",
    "playwright_cdn": "https://cdn.playwright.dev/",
}

#: Version whose checksums.txt the asset probe requests when the bundled
#: registry has no entries. Any version with a published release works; the
#: probe checks retrievability, not digests.
_PROBE_ASSET_FALLBACK_VERSION = "1.9.38"


def _probe_url(url: str, timeout: int = 5) -> Optional[bool]:
    """Cheaply probe whether an HTTPS endpoint is reachable.

    Sends a HEAD request. Interpretation:
        * Any HTTP response (2xx-5xx) WITHOUT an ``x-deny-reason`` header →
          reachable (a 403/404 from the real host still proves the network
          path works; sandbox egress proxies advertise blocks via that
          header).
        * An ``x-deny-reason`` header, or a network-level failure
          (connection refused/reset, DNS, timeout) → blocked.

    Args:
        url: HTTPS URL to probe.
        timeout: Socket timeout in seconds (probes must stay cheap).

    Returns:
        True if reachable, False if blocked/unreachable, None if the
        outcome is genuinely ambiguous.
    """
    request = urllib.request.Request(
        url, method="HEAD", headers={"User-Agent": "qmd-skill"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            if response.headers.get("x-deny-reason"):
                return False
            return True
    except urllib.error.HTTPError as exc:
        # An HTTP error is still a response, unless the egress proxy says
        # it denied the request.
        if exc.headers.get("x-deny-reason"):
            return False
        return True
    except (urllib.error.URLError, OSError, TimeoutError):
        return False


def _probe_release_asset(
    timeout: int = 5,
    version: Optional[str] = None,
) -> bool:
    """Probe whether GitHub release assets are actually downloadable.

    Unlike :func:`_probe_url`, this follows the full redirect chain for a
    real (tiny) release asset, a release's ``checksums.txt``, and counts
    only a 2xx as success. Rationale (issue 018): release downloads
    redirect from ``github.com`` to ``release-assets.githubusercontent.com``,
    so a bare host probe can pass while the redirect target is blocked; and
    egress proxies advertise blocks inconsistently (``x-deny-reason``,
    ``X-Proxy-Error``, or no header at all), so header sniffing cannot be
    trusted here. The asset is known to exist, so any non-2xx outcome
    means the path is unusable for bootstrap purposes.

    Args:
        timeout: Socket timeout in seconds (the probe must stay cheap:
            HEAD first, then a 1-byte ranged GET for HEAD-hostile servers).
        version: Quarto version whose ``checksums.txt`` to request.
            Defaults to the newest entry in the bundled registry, falling
            back to ``_PROBE_ASSET_FALLBACK_VERSION``.

    Returns:
        True if a real asset is retrievable end to end, False otherwise.
    """
    if version is None:
        known = load_known_checksums()
        if known:
            version = max(known, key=lambda v: [int(p) for p in v.split(".")])
        else:
            version = _PROBE_ASSET_FALLBACK_VERSION
    url = _GITHUB_CHECKSUMS_URL.format(version=version)
    attempts = (
        {"method": "HEAD", "headers": {"User-Agent": "qmd-skill"}},
        {"method": "GET",
         "headers": {"User-Agent": "qmd-skill", "Range": "bytes=0-0"}},
    )
    for attempt in attempts:
        request = urllib.request.Request(url, **attempt)
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                if 200 <= response.status < 300:
                    return True
        except urllib.error.HTTPError:
            # Non-2xx for an asset that exists: blocked path or a rejected
            # method, the ranged-GET attempt disambiguates the latter.
            continue
        except (urllib.error.URLError, OSError, TimeoutError):
            return False
    return False


def check_env(timeout: int = 5) -> dict[str, Optional[bool]]:
    """Probe the environment's capabilities with cheap, fast checks.

    Learns in seconds what otherwise emerges one full-size failure at a
    time (a multi-minute pip build, a 60 s Chromium install attempt): which
    Quarto install stage can work here, and whether the screenshot leg of
    the verify loop exists at all. Run it at Step 0 and plan the session.

    Args:
        timeout: Per-probe socket timeout in seconds. Total runtime is
            bounded by roughly ``5 * timeout`` plus a few subprocess calls
            (three host probes + the end-to-end asset probe, which may
            attempt twice).

    Returns:
        Capability name → True (available) / False (unavailable) / None
        (unknown). Keys: ``quarto_on_path``, ``uvx``, ``gcc``,
        ``tmp_writable``, ``pypi``, ``github_api``, ``github_assets``,
        ``playwright_cdn``.
    """
    caps: dict[str, Optional[bool]] = {
        "quarto_on_path": shutil.which("quarto") is not None,
        "uvx": shutil.which("uvx") is not None,
        "gcc": shutil.which("gcc") is not None,
    }
    try:
        with tempfile.NamedTemporaryFile(dir="/tmp"):
            caps["tmp_writable"] = True
    except OSError:
        caps["tmp_writable"] = False
    for name, url in _PROBE_URLS.items():
        caps[name] = _probe_url(url, timeout=timeout)
    # The asset CDN is probed end to end via a real release asset: a bare
    # host probe passes on allowlists that block the actual download
    # redirect target (issue 018).
    caps["github_assets"] = _probe_release_asset(timeout=timeout)
    return caps


def render_env_report(caps: dict[str, Optional[bool]]) -> str:
    """Turn a capability map into a plain-language plan for the session.

    Args:
        caps: Output of :func:`check_env`.

    Returns:
        Human-readable multi-line report naming the recommended Quarto
        install stage and the screenshot availability.
    """
    def mark(value: Optional[bool]) -> str:
        return {True: "✓", False: "✗", None: "?"}[value]

    lines = ["Environment capabilities:"]
    for name, value in caps.items():
        lines.append(f"  [{mark(value)}] {name}")

    # Quarto plan. Note the demo finding baked in here: the PyPI sdist
    # build downloads the same GitHub release asset, so PyPI effectively
    # needs the asset CDN too.
    if caps.get("quarto_on_path"):
        quarto_plan = "already on PATH, no install needed."
    elif caps.get("github_assets"):
        quarto_plan = ("use the GitHub stage of `bootstrap` (asset CDN "
                       "reachable).")
    else:
        quarto_plan = ("network installs will fail (asset CDN blocked; the "
                       "PyPI build needs the same CDN); plan on the "
                       "user-uploaded tarball with a pasted --sha256.")
    lines.append(f"Quarto: {quarto_plan}")

    if caps.get("uvx") and caps.get("playwright_cdn"):
        shot_plan = "available (uvx + Playwright CDN reachable)."
    else:
        shot_plan = ("UNAVAILABLE; use verify_page() for structural "
                     "checks and ask the user to eyeball `quarto preview` "
                     "for visual issues; say so before drafting begins.")
    lines.append(f"Screenshots: {shot_plan}")
    return "\n".join(lines)


# ── CLI entry point ──────────────────────────────────────────────────────────

def _cli(argv: list[str]) -> int:
    """Command-line interface.

    Args:
        argv: Arguments after the program name.

    Returns:
        Process exit code.
    """
    import argparse

    parser = argparse.ArgumentParser(
        prog="python -m scripts.sandbox_verification",
        description="Set up Quarto + shot-scraper and screenshot slides.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_boot = sub.add_parser(
        "bootstrap",
        help="Locate or install Quarto (PATH -> PyPI -> GitHub).")
    p_boot.add_argument("--version", default=None,
                        help="Pin a Quarto version for the network installers.")

    p_setup = sub.add_parser(
        "setup",
        help="Verify, extract and set up an uploaded Quarto tarball.")
    p_setup.add_argument("tarball", type=Path)
    p_setup.add_argument("--sha256", default=None,
                         help="Expected SHA-256 from the download page. "
                              "REQUIRED unless --insecure-skip-verify is set.")
    p_setup.add_argument("--insecure-skip-verify", action="store_true",
                         help="Extract without checksum verification. "
                              "NOT RECOMMENDED.")

    p_shot = sub.add_parser("screenshot",
                            help="Full-page screenshot of a rendered page.")
    p_shot.add_argument("html", type=Path)
    p_shot.add_argument("output", type=Path)

    sub.add_parser(
        "check-env",
        help="Probe environment capabilities (~seconds) and print a plan.")

    p_verify = sub.add_parser(
        "verify-page",
        help="Structurally verify a rendered page without a browser.")
    p_verify.add_argument("html", type=Path)
    p_verify.add_argument("--expect-in-footer", default=None,
                          help="Substring the footer must contain.")
    p_verify.add_argument("--expect-title-contains", default=None,
                          help="Substring the <title> must contain.")
    p_verify.add_argument("--no-nav", action="store_true",
                          help="Do not require <nav> links.")

    args = parser.parse_args(argv)

    if args.command == "bootstrap":
        try:
            quarto_bin = bootstrap_quarto(version=args.version)
        except QuartoUnavailableError as exc:
            # The exception message IS the user-facing instructions;
            # print it cleanly instead of a traceback. Exit 3 (distinct
            # from setup's checksum refusal, which is 2).
            print(exc, file=sys.stderr)
            return 3
        print(f"Quarto: {quarto_bin}")
        return 0

    if args.command == "setup":
        expected = args.sha256
        if expected is None:
            # The bundled registry may know this file's version.
            known = load_known_checksums()
            m = re.match(r"quarto-([\d.]+)-linux-(\w+)\.tar\.gz",
                         args.tarball.name)
            if m:
                expected = known.get(m.group(1), {}).get(f"linux-{m.group(2)}")
        if expected is None and not args.insecure_skip_verify:
            print(
                "Refusing to extract without checksum verification.\n"
                "Pass --sha256 <digest> (from https://quarto.org/docs/download/ "
                "or the release's checksums.txt), or --insecure-skip-verify "
                "to override (NOT recommended).",
                file=sys.stderr)
            return 2
        if expected is None:
            print("WARNING: extracting WITHOUT checksum verification "
                  "(--insecure-skip-verify).", file=sys.stderr)
            digest = verify_checksum(args.tarball)
            print(f"SHA-256 (unverified): {digest}")
            quarto_bin = extract_quarto(args.tarball)
        else:
            digest = verify_checksum(args.tarball, expected=expected)
            print(f"SHA-256 verified: {digest}")
            quarto_bin = extract_quarto(args.tarball)
        print(f"Quarto: {quarto_bin}")
        env = install_shot_scraper()
        env.update(fix_chromium_deps())
        print(f"Environment: {env}")
        print("Ready.")
        return 0

    if args.command == "screenshot":
        screenshot_page(args.html, args.output)
        print(f"Screenshot written to {args.output}")
        return 0

    if args.command == "check-env":
        print(render_env_report(check_env()))
        return 0

    if args.command == "verify-page":
        report = verify_page(
            args.html,
            expect_in_footer=args.expect_in_footer,
            expect_nav=not args.no_nav,
            expect_title_contains=args.expect_title_contains)
        print(f"title: '{report.title}'  lang: '{report.lang}'  "
              f"meta description: "
              f"{'yes' if report.has_meta_description else 'NO'}")
        print(f"nav links: {len(report.nav_links)}  footer: "
              f"'{report.footer_text[:60]}'")
        print(f"tag balance: "
              f"{'OK' if not report.tag_errors else '; '.join(report.tag_errors)}")
        for warning in report.warnings:
            print(f"  [warning] {warning}")
        print("verdict:", "OK ✅" if report.ok else "PROBLEMS FOUND ❌")
        print("(structural check only, layout/visual issues need "
              "screenshots or the user's `quarto preview`)")
        return 0 if report.ok else 1

    return 1


if __name__ == "__main__":
    raise SystemExit(_cli(sys.argv[1:]))
