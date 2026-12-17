"""Tests for release_backlog_dashboard.py directory discovery."""

from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest
from unittest import mock

SCRIPTS = pathlib.Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

import release_backlog_dashboard  # noqa: E402


class AppReposTest(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self._temp.name)

    def tearDown(self) -> None:
        self._temp.cleanup()

    def make_repo(self, name: str) -> pathlib.Path:
        repo = self.root / name
        (repo / ".git").mkdir(parents=True)
        return repo

    def test_app_repos_skips_excluded_wiki_and_non_repos(self) -> None:
        self.make_repo("CyberClock")
        for name in release_backlog_dashboard.EXCLUDED_DIRS:
            self.make_repo(name)
        self.make_repo("CyberClock.wiki")
        self.make_repo("IgnoredOnRequest")
        (self.root / "plain-dir").mkdir()

        repos = release_backlog_dashboard.app_repos(self.root)
        self.assertEqual([repo.name for repo in repos], ["CyberClock", "IgnoredOnRequest"])
        self.assertEqual(
            [repo.name for repo in release_backlog_dashboard.app_repos(self.root, ("IgnoredOnRequest",))],
            ["CyberClock"],
        )

    def test_build_report_omits_excluded_dirs(self) -> None:
        self.make_repo("CyberClock")
        for name in release_backlog_dashboard.EXCLUDED_DIRS:
            self.make_repo(name)
        seen: list[str] = []

        def fake_collect(repo: pathlib.Path, fetch: bool) -> dict:
            seen.append(repo.name)
            return {"app": repo.name, "total": 1}

        with mock.patch.object(release_backlog_dashboard, "collect_app", side_effect=fake_collect):
            report = release_backlog_dashboard.build_report(self.root, fetch=False)

        self.assertEqual(seen, ["CyberClock"])
        self.assertEqual([app["app"] for app in report["apps"]], ["CyberClock"])
        self.assertEqual(report["errors"], [])


if __name__ == "__main__":
    unittest.main()
