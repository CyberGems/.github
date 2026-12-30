#!/usr/bin/env python3
"""Reapply the suite line-ending guard after restoring the backup or adding a repository.

Usage (from anywhere):
    python C:/CyberGems/.github/scripts/apply_line_endings_guard.py

It is safe to run repeatedly. For every git repository directly under the suite
root it:

- sets core.hooksPath to C:/CyberGems/.github/.githooks so the shared pre-commit
  and commit-msg dispatchers run, while still invoking each repository's own hooks;
- gives repositories without an LF .gitattributes or .git/info/attributes the
  shared LF attribute block, normalizes their tracked text files to LF without
  changing their content, and refreshes clean index entries so no line-ending-only
  modifications remain.

It also recreates the suite-root .editorconfig when the backup did not include it.
"""

from __future__ import annotations

import argparse
import pathlib
import subprocess
import sys

import check_line_endings

EDITORCONFIG = b"""# Suite-wide editor settings. The repositories store LF, and this file keeps
# editors that honor EditorConfig from rewriting changed files with CRLF.
root = true

[*]
end_of_line = lf
"""

ATTRIBUTES = b"""# Suite line-ending normalization (local checkout).
* text=auto eol=lf

# Binary assets: never normalized.
*.png binary
*.jpg binary
*.jpeg binary
*.ico binary
*.icns binary
*.bmp binary
*.webp binary
*.gif binary
*.exe binary
*.dll binary
*.pdf binary
*.7z binary
*.zip binary
*.woff binary
*.woff2 binary
*.ttf binary
*.otf binary
"""


def run_git(repo: pathlib.Path, *args: str, stdin: bytes | None = None) -> bytes:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        input=stdin,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            result.stderr.decode("utf-8", "replace").strip()
            or f"git {' '.join(args)} failed in {repo}"
        )
    return result.stdout


def has_lf_attributes(repo: pathlib.Path) -> bool:
    tracked = repo / ".gitattributes"
    if tracked.is_file() and b"eol=lf" in tracked.read_bytes():
        return True
    local = repo / ".git" / "info" / "attributes"
    return local.is_file() and b"eol=lf" in local.read_bytes()


def add_lf_attributes(repo: pathlib.Path) -> None:
    local = repo / ".git" / "info" / "attributes"
    local.parent.mkdir(parents=True, exist_ok=True)
    existing = local.read_bytes() if local.exists() else b""
    separator = b"" if not existing or existing.endswith(b"\n") else b"\n"
    local.write_bytes(existing + separator + ATTRIBUTES)


def changed_names(repo: pathlib.Path, *extra: str) -> set[str]:
    output = run_git(repo, "diff", "--name-only", "-z", "--diff-filter=ACMR", *extra)
    return {
        check_line_endings.decode_path(part)
        for part in output.split(b"\0")
        if part
    }


def refresh_clean_entries(repo: pathlib.Path) -> None:
    """Refresh index stat entries for files whose content still matches the index."""
    unstaged = changed_names(repo)
    staged = changed_names(repo, "--cached")
    tracked = [
        check_line_endings.decode_path(part)
        for part in run_git(repo, "ls-files", "-z").split(b"\0")
        if part
    ]
    safe = [
        path
        for path in tracked
        if path not in unstaged and path not in staged and (repo / path).is_file()
    ]
    if not safe:
        return
    payload = b"\0".join(path.encode("utf-8", "surrogateescape") for path in safe) + b"\0"
    run_git(
        repo,
        "add",
        "--renormalize",
        "--pathspec-from-file=-",
        "--pathspec-file-nul",
        stdin=payload,
    )


def normalize_new_repository(repo: pathlib.Path) -> tuple[int, list[str]]:
    issues, normalized = check_line_endings.check_repo(repo, fix=True, all_files=True)
    refresh_clean_entries(repo)
    return len(normalized), issues


def install(suite_root: pathlib.Path) -> dict[str, int | bool]:
    suite_root = suite_root.resolve()
    hooks_dir = suite_root / ".github" / ".githooks"
    if not (hooks_dir / "pre-commit").is_file() or not (hooks_dir / "commit-msg").is_file():
        raise RuntimeError(f"shared hooks are missing: {hooks_dir}")

    editorconfig = suite_root / ".editorconfig"
    editorconfig_created = False
    if not editorconfig.exists():
        editorconfig.write_bytes(EDITORCONFIG)
        editorconfig_created = True

    repos = [
        entry
        for entry in sorted(suite_root.iterdir())
        if entry.is_dir() and (entry / ".git").exists()
    ]
    attributes_added = 0
    normalized = 0
    warnings: list[str] = []
    for repo in repos:
        if not has_lf_attributes(repo):
            add_lf_attributes(repo)
            attributes_added += 1
            count, issues = normalize_new_repository(repo)
            normalized += count
            warnings.extend(f"{repo.name}/{issue}" for issue in issues)
        run_git(repo, "config", "core.hooksPath", hooks_dir.as_posix())

    return {
        "repositories": len(repos),
        "editorconfig_created": editorconfig_created,
        "attributes_added": attributes_added,
        "normalized": normalized,
        "warnings": warnings,  # type: ignore[dict-item]
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Reapply the suite line-ending guard after a backup restore or adding a repository."
    )
    parser.add_argument(
        "--root",
        type=pathlib.Path,
        default=pathlib.Path(__file__).resolve().parents[2],
        help="Suite root (default: the parent of the .github checkout).",
    )
    args = parser.parse_args(argv)

    try:
        summary = install(args.root)
    except (OSError, RuntimeError) as error:
        print(f"line-ending guard: {error}", file=sys.stderr)
        return 1

    print(f"hooks configured: {summary['repositories']} repositories")
    if summary["editorconfig_created"]:
        print("created: .editorconfig")
    if summary["attributes_added"]:
        print(f"LF attributes added: {summary['attributes_added']} repositories")
    if summary["normalized"]:
        print(f"line endings normalized: {summary['normalized']} files")
    for warning in summary["warnings"]:  # type: ignore[index]
        print(f"warning: {warning}", file=sys.stderr)
    print("OK line-ending guard applied")
    return 0


if __name__ == "__main__":
    sys.exit(main())
