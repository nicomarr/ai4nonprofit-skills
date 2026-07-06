"""Sandbox verification pipeline for Quarto reveal.js decks.

Provides functions to set up and run the render → screenshot → verify loop
inside a sandboxed Linux environment operated by an LLM agent.

Usage as a library (from tests or other scripts):

    from scripts.sandbox_verification import (
        bootstrap_quarto,
        verify_checksum,
        extract_quarto,
        install_shot_scraper,
        fix_chromium_deps,
        render_deck,
        screenshot_slide,
        screenshot_range,
    )

Usage from the command line:

    python -m scripts.sandbox_verification bootstrap
    python -m scripts.sandbox_verification setup /path/to/quarto-*.tar.gz --sha256 <digest>
    python -m scripts.sandbox_verification screenshot deck.html 0 slide-0.png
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


def _run_quarto_render(
    quarto_bin: Path,
    qmd_in_dir: Path,
    timeout: int,
) -> Path:
    """Run ``quarto render`` for a .qmd inside its directory.

    Args:
        quarto_bin: Path to the quarto binary.
        qmd_in_dir: Path to the .qmd, rendered with cwd set to its parent so
            project config and relative assets resolve.
        timeout: Seconds to allow for the render.

    Returns:
        Path to the rendered .html (parsed from Quarto's "Output created:"
        line, falling back to the .qmd path with an .html suffix).

    Raises:
        RuntimeError: If rendering fails or no HTML output is found.
    """
    cwd = qmd_in_dir.parent
    try:
        result = subprocess.run(
            [str(quarto_bin), "render", qmd_in_dir.name, "--to", "revealjs"],
            capture_output=True,
            text=True,
            cwd=str(cwd),
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(
            f"quarto render timed out after {timeout}s (a first render "
            f"downloads resources; retry or pass a larger timeout)."
        ) from exc
    if result.returncode != 0:
        raise RuntimeError(
            f"quarto render failed (exit {result.returncode}):\n{result.stderr}"
        )

    # Quarto prints "Output created: path/to/deck.html" (relative to cwd).
    # In website projects the output lands under the project's output-dir,
    # so parse it rather than assuming a sibling file.
    match = re.search(r"Output created:\s*(.+)", result.stdout + result.stderr)
    if match:
        candidate = (cwd / match.group(1).strip()).resolve()
        if candidate.exists():
            return candidate

    html_path = qmd_in_dir.with_suffix(".html")
    if not html_path.exists():
        raise RuntimeError(f"Expected HTML output not found: {html_path}")
    return html_path


def render_deck(
    qmd_path: Path,
    quarto_bin: Path,
    output_dir: Optional[Path] = None,
    timeout: int = 120,
) -> Path:
    """Render a .qmd file to reveal.js HTML.

    By default renders IN PLACE (next to the source file) so that a
    project-level ``_quarto.yml`` and relative asset paths (``assets/...``)
    resolve exactly as they do for the user's own ``quarto preview``, the
    screenshots verified by the agent then match what the user sees. When
    ``output_dir`` is given, or the source directory is read-only, the WHOLE
    source directory (not just the single .qmd) is copied there first, which
    preserves the project config and assets.

    Args:
        qmd_path: Path to the ``.qmd`` source file.
        quarto_bin: Path to the ``quarto`` binary.
        output_dir: Render in an isolated copy of the source directory placed
            here, instead of in place. Also used as the automatic fallback
            target (default ``/tmp/render-output``) when the source directory
            is not writable (e.g. an upload mount).
        timeout: Seconds to allow for the render.

    Returns:
        Path to the rendered ``.html`` file.

    Raises:
        FileNotFoundError: If the .qmd doesn't exist.
        RuntimeError: If rendering fails.
    """
    qmd_path = Path(qmd_path).resolve()
    if not qmd_path.exists():
        raise FileNotFoundError(f"QMD file not found: {qmd_path}")

    src_dir = qmd_path.parent
    in_place = output_dir is None and os.access(src_dir, os.W_OK)

    if in_place:
        return _run_quarto_render(quarto_bin, qmd_path, timeout)

    # Copy the whole deck directory so _quarto.yml and assets/ come along.
    output_dir = Path(output_dir or "/tmp/render-output")
    work_dir = output_dir / src_dir.name
    if work_dir.exists():
        shutil.rmtree(work_dir)
    shutil.copytree(
        src_dir, work_dir,
        ignore=shutil.ignore_patterns("_site", ".quarto", "*_files"),
    )
    return _run_quarto_render(quarto_bin, work_dir / qmd_path.name, timeout)


def screenshot_slide(
    html_path: Path,
    slide_number: int,
    output_path: Path,
    env: Optional[dict[str, str]] = None,
    wait_ms: int = 1000,
) -> Path:
    """Screenshot a specific slide from a rendered reveal.js deck.

    Uses shot-scraper with ``--javascript "Reveal.slide(N)"`` to navigate
    to the target slide, then ``--wait`` to let the transition complete.

    Args:
        html_path: Path to the rendered ``.html`` file.
        slide_number: 0-indexed slide number.
        output_path: Where to write the PNG screenshot.
        env: Environment variables (from install_shot_scraper / fix_chromium_deps).
        wait_ms: Milliseconds to wait after navigating before capturing.

    Returns:
        The output_path (for chaining).

    Raises:
        RuntimeError: If the screenshot fails.
    """
    html_path = Path(html_path)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    full_env = {**os.environ, **(env or {})}

    cmd = [
        "uvx", "shot-scraper",
        str(html_path),
        "-o", str(output_path),
        "--wait", str(wait_ms),
    ]

    # For slide 0, no navigation needed (it's the default).
    # For other slides, use Reveal.slide(N) to navigate.
    if slide_number > 0:
        cmd.extend(["--javascript", f"Reveal.slide({slide_number})"])

    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        env=full_env,
        timeout=60,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"shot-scraper failed (exit {result.returncode}):\n{result.stderr}"
        )

    if not output_path.exists():
        raise RuntimeError(f"Screenshot not written: {output_path}")

    return output_path


def screenshot_range(
    html_path: Path,
    slide_numbers: Sequence[int],
    output_dir: Path,
    env: Optional[dict[str, str]] = None,
    wait_ms: int = 1000,
) -> list[Path]:
    """Screenshot a set of slides from a rendered reveal.js deck.

    Supports the incremental verify loop: after editing slides 5-7, call
    ``screenshot_range(html, [5, 6, 7], outdir)`` instead of sweeping the
    whole deck. Files are named ``slide-N.png``.

    Args:
        html_path: Path to the rendered ``.html`` file.
        slide_numbers: 0-indexed slide numbers to capture.
        output_dir: Directory for the PNG files (created if needed).
        env: Environment variables (from install_shot_scraper /
            fix_chromium_deps).
        wait_ms: Milliseconds to wait before each capture.

    Returns:
        Paths to the written screenshots, in input order.

    Raises:
        RuntimeError: If any screenshot fails (earlier files are kept).
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for n in slide_numbers:
        written.append(screenshot_slide(
            html_path, n, output_dir / f"slide-{n}.png",
            env=env, wait_ms=wait_ms,
        ))
    return written


# ── Degraded-mode verification: no browser required (issue 015) ─────────────


@dataclass
class HtmlReport:
    """Structural facts about a rendered reveal.js deck.

    Produced by :func:`verify_html` as the degraded-mode replacement for
    screenshots when Chromium is unavailable. It can catch structural
    breakage (missing slides, unbalanced markup, a deck that never boots
    reveal.js) but NOT visual problems (overflow, layout, missing images),
    so the user should still eyeball ``quarto preview`` for those.

    Attributes:
        sections: Number of top-level ``<section>`` elements (slides).
            Nested sections (reveal.js vertical stacks) count as one.
        notes: Number of speaker-note ``<aside class="notes">`` blocks.
        has_reveal_init: Whether ``Reveal.initialize(`` appears in the HTML.
        tag_errors: Mismatched-tag messages (empty when balanced).
        warnings: Advisory findings, e.g. the slide-count guard.
        slide_count_matches: Result of the linter-count guard, True/False
            when ``expected_slides`` was given, None otherwise.
    """

    sections: int = 0
    notes: int = 0
    has_reveal_init: bool = False
    tag_errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    slide_count_matches: Optional[bool] = None

    @property
    def ok(self) -> bool:
        """Whether the deck passes every hard structural check."""
        return (self.sections > 0
                and self.has_reveal_init
                and not self.tag_errors
                and self.slide_count_matches is not False)


class _DeckParser(HTMLParser):
    """Stdlib HTML parser that counts slides and validates tag balance."""

    #: Void elements never receive a closing tag.
    _VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input",
             "link", "meta", "source", "track", "wbr"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[str] = []
        self.sections = 0
        self.notes = 0
        self.tag_errors: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in self._VOID:
            return
        if tag == "section" and "section" not in self.stack:
            # Top-level only: a nested section is a vertical-stack child.
            self.sections += 1
        if tag == "aside" and "notes" in dict(attrs).get("class", ""):
            self.notes += 1
        self.stack.append(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag in self._VOID:
            return
        if not self.stack or self.stack[-1] != tag:
            self.tag_errors.append(
                f"mismatched </{tag}> near line {self.getpos()[0]}")
        else:
            self.stack.pop()


def verify_html(
    html_path: Path,
    expected_slides: Optional[int] = None,
) -> HtmlReport:
    """Structurally verify a rendered deck without a browser.

    Degraded-mode replacement for the screenshot step when Chromium is
    unavailable (see :func:`check_env`). Checks slide count, tag balance,
    and reveal.js bootstrap presence, stdlib only.

    The ``expected_slides`` guard implements the numbering convention from
    the docs: the linter counts body slides 1-based, and Quarto renders the
    frontmatter title as an extra reveal slide 0, so a deck WITH a
    frontmatter title should render ``expected_slides + 1`` sections. A
    deck rendering exactly ``expected_slides`` sections gets a warning
    (likely title-less, every ``Reveal.slide(N)`` index shifts by one);
    any other count fails the guard.

    Args:
        html_path: Path to the rendered ``.html`` file.
        expected_slides: The linter's slide count for the source ``.qmd``,
            enabling the count guard. None skips the guard.

    Returns:
        An :class:`HtmlReport`; inspect ``report.ok`` for the verdict.

    Raises:
        FileNotFoundError: If the HTML file doesn't exist.
    """
    html_path = Path(html_path)
    if not html_path.exists():
        raise FileNotFoundError(f"HTML file not found: {html_path}")
    html = html_path.read_text(encoding="utf-8", errors="replace")

    parser = _DeckParser()
    parser.feed(html)

    report = HtmlReport(
        sections=parser.sections,
        notes=parser.notes,
        has_reveal_init="Reveal.initialize(" in html,
        tag_errors=parser.tag_errors,
    )
    if report.sections == 0:
        report.warnings.append("no <section> elements; not a reveal.js deck?")
    if not report.has_reveal_init:
        report.warnings.append("Reveal.initialize( not found; deck will not "
                               "boot as slides")

    if expected_slides is not None:
        if report.sections == expected_slides + 1:
            report.slide_count_matches = True
        elif report.sections == expected_slides:
            # Off by exactly the title slide: probably a title-less deck.
            report.slide_count_matches = True
            report.warnings.append(
                f"{report.sections} sections for {expected_slides} linter "
                f"slides; no frontmatter title slide? Reveal.slide(N) "
                f"indices are then offset by one vs. linter slide numbers.")
        else:
            report.slide_count_matches = False
            report.warnings.append(
                f"section count {report.sections} does not match linter "
                f"slides {expected_slides} (+1 title); slides may be "
                f"merging (unclosed fence?) or splitting unexpectedly.")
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
        shot_plan = ("UNAVAILABLE; use verify_html() for structural "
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

    p_shot = sub.add_parser("screenshot", help="Screenshot a single slide.")
    p_shot.add_argument("html", type=Path)
    p_shot.add_argument("slide", type=int)
    p_shot.add_argument("output", type=Path)

    sub.add_parser(
        "check-env",
        help="Probe environment capabilities (~seconds) and print a plan.")

    p_verify = sub.add_parser(
        "verify-html",
        help="Structurally verify a rendered deck without a browser.")
    p_verify.add_argument("html", type=Path)
    p_verify.add_argument("--expect-slides", type=int, default=None,
                          metavar="N",
                          help="The linter's slide count for the source "
                               ".qmd; enables the count guard (renders as "
                               "N+1 sections when the deck has a "
                               "frontmatter title).")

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
        screenshot_slide(args.html, args.slide, args.output)
        print(f"Screenshot written to {args.output}")
        return 0

    if args.command == "check-env":
        print(render_env_report(check_env()))
        return 0

    if args.command == "verify-html":
        report = verify_html(args.html, expected_slides=args.expect_slides)
        print(f"sections: {report.sections}  speaker-note blocks: "
              f"{report.notes}")
        print(f"Reveal.initialize present: "
              f"{'yes' if report.has_reveal_init else 'NO'}")
        print(f"tag balance: "
              f"{'OK' if not report.tag_errors else '; '.join(report.tag_errors)}")
        if report.slide_count_matches is not None:
            print(f"slide-count guard (linter={args.expect_slides}): "
                  f"{'OK' if report.slide_count_matches else 'MISMATCH'}")
        for warning in report.warnings:
            print(f"  [warning] {warning}")
        print("verdict:", "OK ✅" if report.ok else "PROBLEMS FOUND ❌")
        print("(structural check only, overflow/layout/missing images "
              "need screenshots or the user's `quarto preview`)")
        return 0 if report.ok else 1

    return 1


if __name__ == "__main__":
    raise SystemExit(_cli(sys.argv[1:]))
