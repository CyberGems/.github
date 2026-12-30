#!/usr/bin/env python3
"""Keep CRLF line endings out of suite working copies and commits.

The suite stores LF in every repository. A Windows editor or script that saves
an edited file with CRLF makes Git report a modified file even when the
normalized content still matches the index. This checker finds CRLF in changed
tracked files, fails when it finds any, and with --fix rewrites those files back
to LF without touching their content.

Two modes are useful:

- Repository check: ``python3 scripts/check_line_endings.py [repo]`` scans the
  changed tracked files of one repository. ``--fix`` normalizes them in place.
  ``--suite ROOT`` walks every git repository under ROOT (the suite root).
- Pre-commit hook: ``--staged`` normalizes only the files staged for the next
  commit in the current repository and rejects staged blobs that already store
  CRLF. This keeps commits and the working tree free of line-ending residue.

The script checks the repository index too, so a CRLF blob committed without
line-ending normalization is reported instead of passing silently.
"""

from __future__ import annotations

import argparse
import pathlib
import subprocess
import sys


def run_git(repo: pathlib.Path, *args: str) -> bytes:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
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


def repo_root(path: pathlib.Path) -> pathlib.Path:
    output = run_git(path, "rev-parse", "--show-toplevel")
    return pathlib.Path(output.decode("utf-8", "surrogateescape").strip())


def decode_path(raw: bytes) -> str:
    return raw.decode("utf-8", "surrogateescape")


def eol_info(repo: pathlib.Path) -> dict[str, tuple[str, str]]:
    """Map tracked paths to (index EOL, worktree EOL) from git ls-files --eol."""
    output = run_git(repo, "ls-files", "--eol", "-z")
    info: dict[str, tuple[str, str]] = {}
    for record in output.split(b"\0"):
        if not record:
            continue
        meta, separator, raw_path = record.partition(b"\t")
        if not separator:
            continue
        tokens = meta.decode("ascii", "replace").split()
        if len(tokens) < 2:
            continue
        info[decode_path(raw_path)] = (tokens[0], tokens[1])
    return info


def changed_paths(repo: pathlib.Path) -> list[str]:
    """Return tracked paths that differ from the index or working tree."""
    output = run_git(
        repo,
        "status",
        "--porcelain=v1",
        "-z",
        "--untracked-files=no",
    )
    entries = output.split(b"\0")
    paths: list[str] = []
    index = 0
    while index < len(entries):
        entry = entries[index]
        index += 1
        if len(entry) < 3:
            continue
        status = entry[:2].decode("ascii", "replace")
        path = decode_path(entry[3:])
        if status[0] in ("R", "C") or status[1] in ("R", "C"):
            index += 1
        if "D" in status:
            continue
        paths.append(path)
    return paths


def staged_paths(repo: pathlib.Path) -> list[str]:
    output = run_git(
        repo,
        "diff",
        "--cached",
        "--name-only",
        "-z",
        "--diff-filter=ACMR",
        "--no-renames",
    )
    return [decode_path(part) for part in output.split(b"\0") if part]


def lf_expected(repo: pathlib.Path, paths: list[str]) -> set[str]:
    """Return the paths whose effective eol attribute is lf."""
    if not paths:
        return set()
    output = run_git(repo, "check-attr", "-z", "eol", "--", *paths)
    parts = output.split(b"\0")
    expected: set[str] = set()
    for index in range(0, len(parts) - 2, 3):
        path, attribute, value = parts[index:index + 3]
        if attribute == b"eol" and value == b"lf":
            expected.add(decode_path(path))
    return expected


def is_binary(path: str, info: dict[str, tuple[str, str]], data: bytes) -> bool:
    if b"\x00" in data:
        return True
    worktree_eol = info.get(path, ("", ""))[1]
    return worktree_eol.startswith("w/-")


def normalize(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n")


def check_repo(
    repo: pathlib.Path,
    *,
    fix: bool = False,
    staged: bool = False,
    all_files: bool = False,
) -> tuple[list[str], list[str]]:
    """Return (issues, normalized paths) for one repository."""
    issues: list[str] = []
    normalized: list[str] = []
    info = eol_info(repo)

    if staged:
        paths = staged_paths(repo)
        lf_paths = lf_expected(repo, paths)
        for path in paths:
            full_path = repo / path
            try:
                data = full_path.read_bytes()
            except OSError:
                continue
            if is_binary(path, info, data):
                continue

            index_blob = run_git(repo, "cat-file", "blob", f":{path}")
            if b"\r\n" in index_blob:
                issues.append(f"{path}: staged content contains CRLF line endings")
            if b"\r\n" in data and path in lf_paths:
                full_path.write_bytes(normalize(data))
                normalized.append(path)
        return issues, normalized

    for path, (index_eol, _worktree_eol) in info.items():
        if index_eol in ("i/crlf", "i/mixed"):
            issues.append(f"{path}: repository index contains CRLF line endings")

    paths = sorted(info) if all_files else changed_paths(repo)
    lf_paths = lf_expected(repo, paths)
    for path in paths:
        if path not in lf_paths:
            continue
        full_path = repo / path
        if not full_path.is_file():
            continue
        try:
            data = full_path.read_bytes()
        except OSError:
            continue
        if is_binary(path, info, data) or b"\r\n" not in data:
            continue
        if fix:
            full_path.write_bytes(normalize(data))
            normalized.append(path)
        else:
            issues.append(f"{path}: working file contains CRLF line endings")

    return issues, normalized


def find_suite_repos(root: pathlib.Path) -> list[pathlib.Path]:
    repos: list[pathlib.Path] = []
    for entry in sorted(root.iterdir()):
        if entry.is_dir() and (entry / ".git").exists():
            repos.append(entry)
    return repos


def repo_label(root: pathlib.Path, repo: pathlib.Path) -> str:
    try:
        relative = repo.resolve().relative_to(root.resolve())
        return relative.as_posix()
    except ValueError:
        return repo.name or str(repo)


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Detect CRLF line endings in changed tracked files and normalize them to LF."
    )
    parser.add_argument(
        "paths",
        nargs="*",
        metavar="PATH",
        help="Repository or file path to check (default: current directory).",
    )
    parser.add_argument(
        "--fix",
        action="store_true",
        help="Rewrite CRLF working files back to LF.",
    )
    parser.add_argument(
        "--staged",
        action="store_true",
        help="Pre-commit mode: normalize staged working files and reject CRLF blobs.",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Check every tracked file, not only changed ones.",
    )
    parser.add_argument(
        "--suite",
        metavar="ROOT",
        help="Walk every git repository directly under ROOT.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    try:
        if args.suite:
            suite_root = pathlib.Path(args.suite).resolve()
            if not suite_root.is_dir():
                print(f"suite root is not a directory: {suite_root}", file=sys.stderr)
                return 2
            repos = find_suite_repos(suite_root)
            if not repos:
                print(f"no git repositories found under {suite_root}", file=sys.stderr)
                return 2
            targets = [(repo_label(suite_root, repo), repo) for repo in repos]
        else:
            targets = []
            for raw in args.paths or ["."]:
                path = pathlib.Path(raw).resolve()
                targets.append(("", repo_root(path)))
    except RuntimeError as error:
        print(f"line endings: {error}", file=sys.stderr)
        return 2

    total_issues: list[str] = []
    total_normalized: list[str] = []
    for label, repo in targets:
        try:
            issues, normalized = check_repo(
                repo,
                fix=args.fix,
                staged=args.staged,
                all_files=args.all,
            )
        except RuntimeError as error:
            total_issues.append(f"{label + '/' if label else ''}{error}")
            continue
        prefix = f"{label}/" if label else ""
        total_issues.extend(f"{prefix}{issue}" for issue in issues)
        total_normalized.extend(f"{prefix}{path}" for path in normalized)

    for path in total_normalized:
        print(f"line endings normalized: {path}")

    if total_issues:
        for issue in total_issues:
            print(f"FAIL line endings: {issue}", file=sys.stderr)
        return 1

    if not args.staged:
        print(f"OK line endings: {len(targets)} repositories checked, no CRLF working files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
