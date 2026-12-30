"""Tests for check_line_endings.py against real throwaway git repositories."""

from __future__ import annotations

import pathlib
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = pathlib.Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

import check_line_endings  # noqa: E402


class LineEndingCheckTest(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self._temp.name)
        self.git("init", "-q")
        self.git("config", "user.name", "CyberGems")
        self.git("config", "user.email", "test@example.com")
        self.git("config", "core.autocrlf", "false")

    def tearDown(self) -> None:
        self._temp.cleanup()

    def git(self, *args: str) -> bytes:
        result = subprocess.run(
            ["git", "-C", str(self.root), *args],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        if result.returncode != 0:
            raise AssertionError(result.stderr.decode("utf-8", "replace"))
        return result.stdout

    def write(self, name: str, data: bytes) -> pathlib.Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def commit_all(self, message: str = "seed") -> None:
        self.git("add", "--all")
        self.git("commit", "-q", "-m", message)

    def test_clean_repository_passes(self) -> None:
        self.write("README.md", b"line one\nline two\n")
        self.commit_all()
        issues, normalized = check_line_endings.check_repo(self.root)
        self.assertEqual(issues, [])
        self.assertEqual(normalized, [])

    def test_crlf_worktree_change_is_reported_and_fixed(self) -> None:
        self.write(".gitattributes", b"* text=auto eol=lf\n")
        path = self.write("README.md", b"line one\nline two\n")
        self.commit_all()
        path.write_bytes(b"line one\r\nchanged\r\n")
        issues, _ = check_line_endings.check_repo(self.root)
        self.assertTrue(any("README.md" in issue for issue in issues))

        issues, normalized = check_line_endings.check_repo(self.root, fix=True)
        self.assertEqual(issues, [])
        self.assertEqual(normalized, ["README.md"])
        self.assertEqual(path.read_bytes(), b"line one\nchanged\n")

    def test_staged_mode_normalizes_worktree_and_keeps_staged_content(self) -> None:
        self.write(
            ".gitattributes",
            b"* text=auto eol=lf\n",
        )
        path = self.write("README.md", b"line one\nline two\n")
        self.commit_all()
        path.write_bytes(b"line one\r\nchanged\r\n")
        self.git("add", "README.md")

        issues, normalized = check_line_endings.check_repo(self.root, staged=True)
        self.assertEqual(issues, [])
        self.assertEqual(normalized, ["README.md"])
        self.assertEqual(path.read_bytes(), b"line one\nchanged\n")
        self.assertEqual(self.git("diff", "--name-only"), b"")

    def test_staged_mode_without_lf_attribute_leaves_worktree_alone(self) -> None:
        self.git("config", "core.autocrlf", "true")
        path = self.write("README.md", b"line one\nline two\n")
        self.commit_all()
        path.write_bytes(b"line one\r\nchanged\r\n")
        self.git("add", "README.md")

        issues, normalized = check_line_endings.check_repo(self.root, staged=True)
        self.assertEqual(issues, [])
        self.assertEqual(normalized, [])
        self.assertEqual(path.read_bytes(), b"line one\r\nchanged\r\n")

    def test_staged_crlf_blob_is_rejected(self) -> None:
        self.write("README.md", b"line one\r\nline two\r\n")
        self.git("add", "README.md")
        issues, _ = check_line_endings.check_repo(self.root, staged=True)
        self.assertTrue(any("staged content contains CRLF" in issue for issue in issues))

    def test_binary_file_is_ignored(self) -> None:
        path = self.write("image.bin", b"\x89PNG\r\n\x1a\n\x00\x00")
        self.commit_all()
        path.write_bytes(b"\x89PNG\r\n\x1a\n\x00\r\n")
        issues, normalized = check_line_endings.check_repo(self.root, fix=True)
        self.assertEqual(issues, [])
        self.assertEqual(normalized, [])

    def test_suite_scan_walks_nested_repositories(self) -> None:
        self.write("README.md", b"line one\n")
        self.commit_all()
        child = self.root / "App"
        child.mkdir()

        def child_git(*args: str) -> None:
            subprocess.run(["git", "-C", str(child), *args], check=True)

        child_git("init", "-q")
        child_git("config", "user.name", "CyberGems")
        child_git("config", "user.email", "test@example.com")
        child_git("config", "core.autocrlf", "false")
        (child / ".gitattributes").write_bytes(b"* text=auto eol=lf\n")
        (child / "file.txt").write_bytes(b"one\ntwo\n")
        child_git("add", ".gitattributes", "file.txt")
        child_git("commit", "-q", "-m", "seed")
        (child / "file.txt").write_bytes(b"one\r\ntwo\r\n")
        self.assertEqual(
            check_line_endings.main(["--suite", str(self.root), "--fix"]),
            0,
        )
        self.assertEqual((child / "file.txt").read_bytes(), b"one\ntwo\n")


if __name__ == "__main__":
    unittest.main()
