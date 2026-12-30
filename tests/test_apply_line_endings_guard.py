"""Tests for apply_line_endings_guard.py against throwaway suite checkouts."""

from __future__ import annotations

import pathlib
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = pathlib.Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

import apply_line_endings_guard  # noqa: E402


class ApplyLineEndingsGuardTest(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self._temp.name)
        hooks = self.root / ".github" / ".githooks"
        hooks.mkdir(parents=True)
        (hooks / "pre-commit").write_bytes(b"#!/bin/sh\n")
        (hooks / "commit-msg").write_bytes(b"#!/bin/sh\n")
        self.hooks = hooks

    def tearDown(self) -> None:
        self._temp.cleanup()

    def git(self, repo: pathlib.Path, *args: str) -> bytes:
        result = subprocess.run(
            ["git", "-C", str(repo), *args],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        if result.returncode != 0:
            raise AssertionError(result.stderr.decode("utf-8", "replace"))
        return result.stdout

    def make_repo(self, name: str = "App") -> pathlib.Path:
        repo = self.root / name
        repo.mkdir()
        self.git(repo, "init", "-q")
        self.git(repo, "config", "user.name", "CyberGems")
        self.git(repo, "config", "user.email", "test@example.com")
        self.git(repo, "config", "core.autocrlf", "false")
        return repo

    def test_installs_hooks_attributes_and_normalizes_new_repository(self) -> None:
        repo = self.make_repo()
        (repo / "clean.txt").write_bytes(b"one\ntwo\n")
        (repo / "wip.txt").write_bytes(b"one\ntwo\n")
        self.git(repo, "add", "clean.txt", "wip.txt")
        self.git(repo, "commit", "-q", "-m", "seed")

        (repo / "clean.txt").write_bytes(b"one\r\ntwo\r\n")
        (repo / "wip.txt").write_bytes(b"one\r\ntwo\r\nchanged\r\n")

        summary = apply_line_endings_guard.install(self.root)

        self.assertEqual(summary["repositories"], 1)
        self.assertEqual(summary["attributes_added"], 1)
        self.assertEqual(summary["normalized"], 2)
        self.assertEqual(summary["warnings"], [])
        self.assertTrue((self.root / ".editorconfig").is_file())
        self.assertIn(b"eol=lf", (repo / ".git" / "info" / "attributes").read_bytes())
        self.assertEqual(
            self.git(repo, "config", "--get", "core.hooksPath").decode().strip(),
            self.hooks.as_posix(),
        )
        self.assertEqual((repo / "clean.txt").read_bytes(), b"one\ntwo\n")
        self.assertEqual((repo / "wip.txt").read_bytes(), b"one\ntwo\nchanged\n")
        self.assertEqual(self.git(repo, "status", "--porcelain=v1").decode().splitlines(), [" M wip.txt"])
        self.assertEqual(self.git(repo, "diff", "--cached", "--name-only"), b"")

    def test_second_run_is_idempotent(self) -> None:
        repo = self.make_repo()
        (repo / "file.txt").write_bytes(b"content\n")
        self.git(repo, "add", "file.txt")
        self.git(repo, "commit", "-q", "-m", "seed")

        first = apply_line_endings_guard.install(self.root)
        self.assertEqual(first["attributes_added"], 1)
        self.assertEqual(first["normalized"], 0)
        attributes = (repo / ".git" / "info" / "attributes").read_bytes()

        second = apply_line_endings_guard.install(self.root)
        self.assertEqual(second["attributes_added"], 0)
        self.assertEqual(second["normalized"], 0)
        self.assertEqual((repo / ".git" / "info" / "attributes").read_bytes(), attributes)

    def test_existing_local_attributes_are_preserved(self) -> None:
        repo = self.make_repo()
        (repo / "file.txt").write_bytes(b"content\n")
        self.git(repo, "add", "file.txt")
        self.git(repo, "commit", "-q", "-m", "seed")
        local = repo / ".git" / "info" / "attributes"
        local.write_bytes(b"*.png binary\n* text=auto eol=lf\n")

        summary = apply_line_endings_guard.install(self.root)

        self.assertEqual(summary["attributes_added"], 0)
        self.assertEqual(local.read_bytes(), b"*.png binary\n* text=auto eol=lf\n")


if __name__ == "__main__":
    unittest.main()
