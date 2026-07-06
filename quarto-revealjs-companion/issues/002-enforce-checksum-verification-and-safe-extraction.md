# Make tarball checksum verification enforceable; harden tar extraction

**Labels:** `security`, `bug`, `priority: high`
**Affects:** `scripts/sandbox_verification.py`, `references/sandbox-verification.md`, `SKILL.md`

## Problem

Two related weaknesses in the Quarto bootstrap path:

1. **Checksum verification is advisory, not enforced.**
   `verify_checksum()` computes the SHA-256 and the CLI prints:
   ```
   SHA-256: <digest>
   Compare against https://quarto.org/docs/download/
   ```
   But the sandbox typically **cannot reach quarto.org**, and nothing in the code or the SKILL.md workflow forces the comparison to actually happen before `extract_quarto()` runs. In practice the agent can compute the hash, skip the comparison, and proceed — the security step is theater. The `setup` CLI subcommand even extracts immediately after printing the digest, with no gate.

2. **Unsafe tar extraction.**
   `extract_quarto()` calls `tar.extractall(path=install_dir)` with no `filter=` argument. On Python < 3.12 this is vulnerable to path traversal from a malicious archive (CVE-2007-4559 class); on 3.12–3.13 it emits a `DeprecationWarning`; from 3.14 the default changes. Since the whole point of this code path is "the user uploaded an untrusted binary blob," extraction should be defensive.

## Proposed solution

1. **Require the expected checksum as an input.**
   ```python
   def verify_checksum(tarball_path: Path, expected: Optional[str] = None) -> str:
       """Compute the SHA-256 of a file and optionally enforce a match.

       Args:
           tarball_path: Path to the file to hash.
           expected: Expected lowercase hex digest. When provided, a
               mismatch raises instead of returning.

       Returns:
           The lowercase hex SHA-256 digest.

       Raises:
           FileNotFoundError: If the file doesn't exist.
           ChecksumMismatchError: If ``expected`` is given and differs.
       """
   ```
   Update the CLI: `setup /path/to/tarball --sha256 <expected>` — refuse to extract without either `--sha256` or an explicit `--insecure-skip-verify` flag (which prints a loud warning).

2. **Bundle known-good checksums.** Add `references/quarto-checksums.json` mapping recent Quarto release filenames → SHA-256 digests (sourced from the official `quarto-{VERSION}-checksums.txt` release assets). `setup` consults this file first; the user-pasted checksum is the fallback for versions not yet listed. Document a maintenance note for refreshing the file.

3. **Safe extraction.** Use `tar.extractall(path=install_dir, filter="data")`, with a `try/except TypeError` fallback implementing a manual member-path sanity check for Python < 3.12.

4. **Workflow wording.** Change SKILL.md Step 0 and the reference doc from "verify the checksum" to "verification **must pass** before extraction; if the version is not in `quarto-checksums.json`, ask the user to paste the checksum from the download page."

## Acceptance criteria

- [ ] Extraction is impossible via the documented path without a checksum match or an explicit, loudly-warned skip flag.
- [ ] `quarto-checksums.json` ships with digests for at least the current stable and previous Quarto release (both `amd64` and `arm64`).
- [ ] `extractall` uses `filter="data"` (or the manual fallback) — verified by a test that a crafted `../evil` member is rejected.
- [ ] New tests cover: match passes, mismatch raises, missing-expected + no-skip-flag refuses.
