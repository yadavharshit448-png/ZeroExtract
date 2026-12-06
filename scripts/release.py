#!/usr/bin/env python3
"""One-command local release helper and metadata verifier for ZeroExtract (Python stdlib only).

Usage:
    python scripts/release.py 0.2.2
    python scripts/release.py 0.2.2 --dry-run
    python scripts/release.py 0.2.2 --no-push
    python scripts/release.py --verify-metadata --tag v0.2.1
"""
from __future__ import annotations

import argparse
from datetime import date
import hashlib
from pathlib import Path
import re
import subprocess
import sys


REPO_ROOT = Path(__file__).resolve().parent.parent
SEMVER_RE = re.compile(r"^v?(\d+\.\d+\.\d+)$")


def normalize_version(raw: str) -> str:
    """Validate and normalize a semantic version string (strip optional leading 'v')."""
    match = SEMVER_RE.match(raw.strip())
    if not match:
        raise ValueError(
            f"Invalid version {raw!r}. Expected X.Y.Z (for example, 0.2.2)."
        )
    return match.group(1)


def _replace_once_or_more(
    text: str, pattern: str, replacement: str, *, label: str
) -> str:
    updated, count = re.subn(pattern, replacement, text, flags=re.MULTILINE)
    if count == 0:
        raise RuntimeError(f"Expected pattern for {label} was not found.")
    return updated


def update_version_files(
    version: str, *, root: Path = REPO_ROOT, dry_run: bool = False
) -> list[Path]:
    """Update version strings across package metadata, docs, and README."""
    vtag = f"v{version}"
    changed: list[Path] = []

    updates: list[tuple[Path, list[tuple[str, str, str]]]] = [
        (
            root / "pyproject.toml",
            [(r'^version = "\d+\.\d+\.\d+"', f'version = "{version}"', "pyproject.toml version")],
        ),
        (
            root / "setup.py",
            [(r'^(\s*)version="\d+\.\d+\.\d+",', rf'\1version="{version}",', "setup.py version")],
        ),
        (
            root / "zeroextract" / "__init__.py",
            [(r'^__version__ = "\d+\.\d+\.\d+"', f'__version__ = "{version}"', "__init__.py __version__")],
        ),
        (
            root / "README.md",
            [(r"git tag v\d+\.\d+\.\d+ && git push origin v\d+\.\d+\.\d+", f"git tag {vtag} && git push origin {vtag}", "README.md release tag")],
        ),
        (
            root / "docs" / "index.html",
            [
                (r'(<span class="badge-new"[^>]*>)v\d+\.\d+\.\d+(</span>)', rf"\g<1>{vtag}\g<2>", "docs badge version"),
                (r"(zeroextract )v\d+\.\d+\.\d+", rf"\g<1>{vtag}", "docs terminal version"),
                (r"(ZeroExtract )v\d+\.\d+\.\d+", rf"\g<1>{vtag}", "docs copy/footer version"),
                (r"(<code>zeroextract\.exe</code> · )v\d+\.\d+\.\d+", rf"\g<1>{vtag}", "docs trust-strip version"),
                (
                    r"(https://github\.com/yadavharshit448-png/ZeroExtract/releases/download/)v\d+\.\d+\.\d+"
                    r"(/(?:zeroextract(?:-explorer)?\.exe|ZeroExtract-macOS-(?:arm64|x86_64)\.dmg))",
                    rf"\g<1>{vtag}\g<2>",
                    "docs fallback download URL",
                ),
            ],
        ),
    ]

    for path, rules in updates:
        original = path.read_text(encoding="utf-8")
        updated = original
        for pattern, replacement, label in rules:
            updated = _replace_once_or_more(updated, pattern, replacement, label=label)
        if updated != original:
            if not dry_run:
                path.write_text(updated, encoding="utf-8")
            changed.append(path)

    return changed


def verify_release_metadata(
    expected_version: str | None = None,
    *,
    root: Path = REPO_ROOT,
    tag: str | None = None,
    exe_path: Path | None = None,
) -> str:
    """Verify that tag, package metadata, changelog, docs, and optional executable agree."""
    pyproj_text = (root / "pyproject.toml").read_text(encoding="utf-8")
    setup_text = (root / "setup.py").read_text(encoding="utf-8")
    init_text = (root / "zeroextract" / "__init__.py").read_text(encoding="utf-8")
    changelog_text = (root / "CHANGELOG.md").read_text(encoding="utf-8")
    readme_text = (root / "README.md").read_text(encoding="utf-8")
    docs_text = (root / "docs" / "index.html").read_text(encoding="utf-8")

    m_pyproj = re.search(r'^version = "(\d+\.\d+\.\d+)"', pyproj_text, flags=re.MULTILINE)
    m_setup = re.search(r'^\s*version="(\d+\.\d+\.\d+)",', setup_text, flags=re.MULTILINE)
    m_init = re.search(r'^__version__ = "(\d+\.\d+\.\d+)"', init_text, flags=re.MULTILINE)
    if not (m_pyproj and m_setup and m_init):
        raise ValueError("Missing semantic version declaration in package metadata.")

    versions = {
        "pyproject.toml": m_pyproj.group(1),
        "setup.py": m_setup.group(1),
        "zeroextract/__init__.py": m_init.group(1),
    }

    target_version = normalize_version(expected_version) if expected_version else None
    if tag:
        if not tag.strip().startswith("v"):
            raise ValueError(f"Release tag must start with 'v' (got {tag!r}).")
        tag_version = normalize_version(tag)
        if target_version and tag_version != target_version:
            raise ValueError(f"Release tag {tag!r} does not match expected version {target_version!r}.")
        target_version = tag_version
        versions["git_tag"] = tag_version

    if target_version is None:
        target_version = versions["pyproject.toml"]

    mismatches = [f"{k}={v}" for k, v in versions.items() if v != target_version]
    if mismatches:
        raise ValueError(
            f"Release metadata mismatch (expected {target_version}): {', '.join(mismatches)}"
        )

    vtag = f"v{target_version}"
    if not re.search(rf"^## \[{re.escape(vtag)}\]", changelog_text, flags=re.MULTILINE):
        raise ValueError(f"CHANGELOG.md does not contain section header '## [{vtag}]'.")

    if f"git tag {vtag} && git push origin {vtag}" not in readme_text:
        raise ValueError(f"README.md release tag example does not reference '{vtag}'.")

    for snippet in (
        f">{vtag}</span>",
        f"zeroextract {vtag}",
        f"ZeroExtract {vtag}",
        f"<code>zeroextract.exe</code> · {vtag}",
        f"releases/download/{vtag}/zeroextract.exe",
    ):
        if snippet not in docs_text:
            raise ValueError(f"docs/index.html is missing expected release reference: {snippet!r}")

    if exe_path is not None:
        res = subprocess.run([str(exe_path), "--version"], capture_output=True, text=True)
        out_text = (res.stdout or "") + (res.stderr or "")
        if res.returncode != 0 or f"zeroextract {target_version}" not in out_text.lower():
            raise ValueError(
                f"Executable version mismatch for {exe_path}: rc={res.returncode}, output={out_text!r}, "
                f"expected 'zeroextract {target_version}'"
            )

    return target_version


def validate_clean_git_state(
    vtag: str,
    *,
    root: Path = REPO_ROOT,
    expected_branch: str | None = "main",
) -> tuple[str, str]:
    """Validate branch, clean tracked/staged git state, and unused tag before mutating files."""
    branch_proc = subprocess.run(
        ["git", "symbolic-ref", "--quiet", "--short", "HEAD"],
        cwd=root,
        capture_output=True,
        text=True,
    )
    if branch_proc.returncode != 0 or not branch_proc.stdout.strip():
        raise SystemExit("Detached HEAD is not permitted for a release commit. Check out a release branch first.")

    current_branch = branch_proc.stdout.strip()
    if expected_branch and current_branch != expected_branch:
        raise SystemExit(
            f"Current branch is {current_branch!r}, expected {expected_branch!r}. "
            f"Pass --branch {current_branch} to release from this branch."
        )

    unstaged = subprocess.run(["git", "diff", "--quiet"], cwd=root)
    if unstaged.returncode != 0:
        raise SystemExit("Working tree has uncommitted changes to tracked files. Commit or stash them first.")

    staged = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=root)
    if staged.returncode != 0:
        raise SystemExit("Index has pre-staged changes. Unstage or commit them before running a release.")

    existing = subprocess.run(
        ["git", "rev-parse", "-q", "--verify", f"refs/tags/{vtag}"],
        cwd=root,
        capture_output=True,
        text=True,
    )
    if existing.returncode == 0:
        raise SystemExit(f"Tag {vtag} already exists. Aborting.")

    head_proc = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    )
    return current_branch, head_proc.stdout.strip()


def get_commits_since_last_tag(*, root: Path = REPO_ROOT) -> tuple[str | None, list[str]]:
    """Return (last_tag, list_of_oneline_commits_since_last_tag)."""
    tag_proc = subprocess.run(
        ["git", "describe", "--tags", "--abbrev=0"],
        cwd=root,
        capture_output=True,
        text=True,
    )
    last_tag = tag_proc.stdout.strip() if tag_proc.returncode == 0 else None
    log_range = f"{last_tag}..HEAD" if last_tag else "HEAD"
    cmd = ["git", "log", log_range, "--oneline"]
    if not last_tag:
        cmd.extend(["-n", "20"])
    log_proc = subprocess.run(cmd, cwd=root, capture_output=True, text=True, check=True)
    commits = [line.strip() for line in log_proc.stdout.splitlines() if line.strip()]
    return last_tag, commits


def build_changelog_section(
    version: str, commits: list[str], *, release_date: str | None = None
) -> str:
    """Format a new CHANGELOG.md section from git oneline commits."""
    day = release_date or date.today().isoformat()
    lines = [f"## [v{version}] - {day}", "", "### Changes"]
    if commits:
        for entry in commits:
            parts = entry.split(" ", 1)
            if len(parts) == 2:
                short_hash, msg = parts
                lines.append(f"- {msg} (`{short_hash}`)")
            else:
                lines.append(f"- {entry}")
    else:
        lines.append(f"- Release v{version}.")
    lines.append("")
    return "\n".join(lines)


def update_changelog(
    version: str,
    commits: list[str],
    *,
    root: Path = REPO_ROOT,
    release_date: str | None = None,
    dry_run: bool = False,
) -> bool:
    """Prepend a new release section to CHANGELOG.md if not already present."""
    changelog_path = root / "CHANGELOG.md"
    content = changelog_path.read_text(encoding="utf-8")
    if re.search(rf"^## \[v{re.escape(version)}\]", content, flags=re.MULTILINE):
        return False

    section = build_changelog_section(version, commits, release_date=release_date)
    marker = "All notable changes to ZeroExtract are documented in this file.\n\n"
    if marker in content:
        updated = content.replace(marker, marker + section + "\n", 1)
    else:
        first_section = re.search(r"^## \[", content, flags=re.MULTILINE)
        if first_section:
            idx = first_section.start()
            updated = content[:idx] + section + "\n" + content[idx:]
        else:
            updated = content.rstrip() + "\n\n" + section

    if not dry_run:
        changelog_path.write_text(updated, encoding="utf-8")
    return True


def compute_exe_metadata(exe_path: Path) -> tuple[int, str, str]:
    """Return (size_bytes, formatted_mb, sha256_hex) for a built executable."""
    data = exe_path.read_bytes()
    size_bytes = len(data)
    size_mb = f"{size_bytes / (1024 * 1024):.1f} MB"
    sha256 = hashlib.sha256(data).hexdigest()
    return size_bytes, size_mb, sha256


def inject_exe_metadata_into_docs(
    exe_path: Path, *, root: Path = REPO_ROOT, dry_run: bool = False
) -> tuple[int, str, str]:
    """Update docs/index.html with exact exe size and SHA-256."""
    size_bytes, size_mb, sha256 = compute_exe_metadata(exe_path)
    index_path = root / "docs" / "index.html"
    content = index_path.read_text(encoding="utf-8")

    updated = _replace_once_or_more(
        content,
        r"(Download zeroextract\.exe)(?: \(\d+(?:\.\d+)? MB\))?",
        rf"\g<1> ({size_mb})",
        label="docs download button size",
    )
    updated = _replace_once_or_more(
        updated,
        r"(<code>zeroextract\.exe</code> · v\d+\.\d+\.\d+)(?: · \d+(?:\.\d+)? MB \([0-9,]+ bytes\))?",
        rf"\g<1> · {size_mb} ({size_bytes:,} bytes)",
        label="docs trust-strip size",
    )
    updated = _replace_once_or_more(
        updated,
        r'(<code id="release-sha256" class="trust-sha-code">)(?:[a-fA-F0-9]{64}|See GitHub Releases)(</code>)',
        rf"\g<1>{sha256}\g<2>",
        label="docs trust-strip sha256",
    )
    updated = updated.replace('aria-label="Copy SHA-256 checksum" hidden disabled', 'aria-label="Copy SHA-256 checksum"')

    if not dry_run and updated != content:
        index_path.write_text(updated, encoding="utf-8")
    return size_bytes, size_mb, sha256


def _run(cmd: list[str], *, cwd: Path = REPO_ROOT, dry_run: bool = False) -> None:
    print(f"+ {' '.join(cmd)}")
    if dry_run:
        return
    subprocess.run(cmd, cwd=cwd, check=True)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Automate ZeroExtract version bump, changelog, build, smoke test, and git release."
    )
    parser.add_argument("version", nargs="?", default=None, help="Target release version (e.g. 0.2.2)")
    parser.add_argument("--dry-run", action="store_true", help="Preview actions without modifying files or git state")
    parser.add_argument("--skip-tests", action="store_true", help="Skip pytest tests/unit")
    parser.add_argument("--skip-build", action="store_true", help="Skip PyInstaller build, smoke test, and exe metadata injection")
    parser.add_argument("--no-commit", action="store_true", help="Skip git commit, tag, and push")
    parser.add_argument("--no-push", action="store_true", help="Create commit and tag locally without pushing")
    parser.add_argument("--branch", default="main", help="Expected release branch name (default: main)")
    parser.add_argument(
        "--verify-metadata",
        action="store_true",
        help="Validate committed release metadata (and optional --tag / --exe) without modifying files",
    )
    parser.add_argument("--tag", default=None, help="Expected git release tag (e.g. v0.2.2) for --verify-metadata")
    parser.add_argument("--exe", default=None, help="Path to built executable to verify with --verify-metadata")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None, *, root: Path = REPO_ROOT) -> int:
    args = parse_args(argv)

    if args.verify_metadata:
        exe_p = Path(args.exe) if args.exe else None
        ver = verify_release_metadata(args.version, root=root, tag=args.tag, exe_path=exe_p)
        print(f"Release metadata verified for v{ver}.")
        return 0

    if not args.version:
        raise SystemExit("Target version argument is required unless --verify-metadata is set.")

    version = normalize_version(args.version)
    vtag = f"v{version}"

    current_branch: str | None = None
    if not args.no_commit:
        current_branch, _ = validate_clean_git_state(
            vtag,
            root=root,
            expected_branch=args.branch,
        )

    changed = update_version_files(version, root=root, dry_run=args.dry_run)
    print(f"Updated version to {version} in {len(changed)} file(s).")

    last_tag, commits = get_commits_since_last_tag(root=root)
    if update_changelog(version, commits, root=root, dry_run=args.dry_run):
        print(f"Added CHANGELOG.md section for {vtag} ({len(commits)} commits since {last_tag or 'start'}).")
    else:
        print(f"CHANGELOG.md already contains {vtag}; skipping.")

    if not args.skip_tests:
        _run([sys.executable, "-m", "pytest", "tests/unit"], cwd=root, dry_run=args.dry_run)

    if not args.skip_build:
        _run([sys.executable, "-m", "PyInstaller", "--clean", "--noconfirm", "zeroextract.spec"], cwd=root, dry_run=args.dry_run)
        exe_path = root / "dist" / "zeroextract.exe"
        _run([sys.executable, "tests/smoke_executable.py", str(exe_path)], cwd=root, dry_run=args.dry_run)
        if not args.dry_run:
            size_bytes, size_mb, sha256 = inject_exe_metadata_into_docs(exe_path, root=root)
            print(f"Injected exe metadata: {size_mb} ({size_bytes:,} bytes), sha256={sha256}")
        else:
            print("Would inject dist/zeroextract.exe size and SHA-256 into docs/index.html.")

    if not args.no_commit:
        files_to_stage = [
            "pyproject.toml",
            "setup.py",
            "zeroextract/__init__.py",
            "docs/index.html",
            "README.md",
            "CHANGELOG.md",
        ]
        _run(["git", "add", "--", *files_to_stage], cwd=root, dry_run=args.dry_run)
        _run(["git", "commit", "--only", "-m", f"chore(release): {vtag}", "--", *files_to_stage], cwd=root, dry_run=args.dry_run)
        if not args.dry_run:
            commit_sha = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=root,
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()
        else:
            commit_sha = "HEAD"
        _run(["git", "tag", "-a", vtag, commit_sha, "-m", f"Release {vtag}"], cwd=root, dry_run=args.dry_run)
        if not args.no_push:
            assert current_branch is not None
            if not args.dry_run:
                tag_target = subprocess.run(
                    ["git", "rev-parse", f"refs/tags/{vtag}^{{commit}}"],
                    cwd=root,
                    capture_output=True,
                    text=True,
                    check=True,
                ).stdout.strip()
                if tag_target != commit_sha:
                    raise SystemExit(
                        f"Tag {vtag} points to {tag_target}, expected {commit_sha}."
                    )
            _run(
                ["git", "push", "origin", f"{commit_sha}:refs/heads/{current_branch}", f"refs/tags/{vtag}"],
                cwd=root,
                dry_run=args.dry_run,
            )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
