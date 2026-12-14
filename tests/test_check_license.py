"""Tests for check_license.py.

Each test builds a tiny repository, so the rules are exercised instead of a
simplified copy.
"""

from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest

SCRIPTS = pathlib.Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

import check_license  # noqa: E402


class LicenseCheckTest(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self._temp.name)

    def tearDown(self) -> None:
        self._temp.cleanup()

    def write(self, name: str, text: str) -> None:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def problems(self, expect: str = "GPL-3.0-only") -> list[str]:
        return check_license.check(self.root, expect)

    def test_clean_repository_passes(self) -> None:
        self.write(
            "README.md",
            '![License](https://img.shields.io/badge/License-GPL--3.0--only-334155)\n'
            "Distributed under GPL-3.0-only.\n",
        )
        self.write("README.es.md", "Distribuido bajo GPL-3.0-only.\n")
        self.write("package.json", '{\n  "license": "GPL-3.0-only"\n}\n')
        self.assertEqual(self.problems(), [])

    def test_readme_with_gplv3_fails(self) -> None:
        self.write("README.md", "Free and open source (GPLv3).\nGPL-3.0-only\n")
        problems = self.problems()
        self.assertEqual(len(problems), 1)
        self.assertIn("GPLv3", problems[0])

    def test_readme_that_drops_the_identifier_fails(self) -> None:
        self.write("README.md", "Free and open source (GPL-3.0).\n")
        problems = self.problems()
        self.assertIn("README.md does not mention GPL-3.0-only", problems)

    def test_or_later_wording_fails(self) -> None:
        self.write("README.md", "Licensed under GPL-3.0-or-later.\nGPL-3.0-only\n")
        problems = self.problems()
        self.assertTrue(any("GPL-3.0-or-later" in problem for problem in problems))

    def test_spanish_readme_is_checked(self) -> None:
        self.write("README.md", "GPL-3.0-only\n")
        self.write("README.es.md", "(GPL v3).\nGPL-3.0-only\n")
        problems = self.problems()
        self.assertTrue(any(problem.startswith("README.es.md:") for problem in problems))

    def test_badge_with_another_licence_fails(self) -> None:
        self.write(
            "README.md",
            '[![License: MIT](https://img.shields.io/badge/License-MIT-blue)](LICENSE)\n'
            "GPL-3.0-only\n",
        )
        problems = self.problems()
        self.assertTrue(any("licence badge" in problem for problem in problems))

    def test_gplv3_badge_fails(self) -> None:
        self.write(
            "README.md",
            '<img src="https://img.shields.io/badge/License-GPLv3-blue" alt="License" />\n'
            "GPL-3.0-only\n",
        )
        problems = self.problems()
        self.assertTrue(any("gplv3" in problem.lower() for problem in problems))

    def test_package_json_without_licence_fails(self) -> None:
        self.write("README.md", "GPL-3.0-only\n")
        self.write("package.json", '{\n  "name": "app"\n}\n')
        self.assertIn("package.json has no 'license' field", self.problems())

    def test_package_json_with_other_licence_fails(self) -> None:
        self.write("README.md", "GPL-3.0-only\n")
        self.write("package.json", '{\n  "license": "MIT"\n}\n')
        problems = self.problems()
        self.assertTrue(any("declares license 'MIT'" in problem for problem in problems))

    def test_pyproject_licence_is_checked(self) -> None:
        self.write("README.md", "GPL-3.0-only\n")
        self.write("pyproject.toml", '[project]\nname = "app"\nlicense = "GPL-3.0-or-later"\n')
        problems = self.problems()
        self.assertTrue(any("pyproject.toml declares license" in problem for problem in problems))

    def test_pyproject_licence_table_passes(self) -> None:
        self.write("README.md", "GPL-3.0-only\n")
        self.write("pyproject.toml", '[project]\nlicense = { text = "GPL-3.0-only" }\n')
        self.assertEqual(self.problems(), [])

    def test_build_props_expression_is_checked(self) -> None:
        self.write("README.md", "GPL-3.0-only\n")
        self.write(
            "Directory.Build.props",
            "<Project>\n  <PropertyGroup>\n"
            "    <PackageLicenseExpression>GPL-3.0-or-later</PackageLicenseExpression>\n"
            "  </PropertyGroup>\n</Project>\n",
        )
        problems = self.problems()
        self.assertTrue(any("PackageLicenseExpression" in problem for problem in problems))

    def test_build_props_without_expression_fails(self) -> None:
        self.write("README.md", "GPL-3.0-only\n")
        self.write("Directory.Build.props", "<Project>\n  <PropertyGroup />\n</Project>\n")
        self.assertIn("Directory.Build.props has no PackageLicenseExpression", self.problems())

    def test_gpl_licence_file_is_checked(self) -> None:
        self.write("README.md", "GPL-3.0-only\n")
        self.write("LICENSE", "MIT License\n\nPermission is hereby granted...\n")
        problems = self.problems()
        self.assertIn(
            "LICENSE does not hold the GNU General Public License version 3 text", problems
        )

    def test_mit_repository_passes(self) -> None:
        self.write("README.md", "Available under the MIT licence.\n")
        self.write("LICENSE", "MIT License\n\nPermission is hereby granted...\n")
        self.assertEqual(self.problems(expect="MIT"), [])

    def test_gpl_repository_is_not_mit(self) -> None:
        self.write("README.md", "GPL-3.0-only\n")
        problems = self.problems(expect="MIT")
        self.assertTrue(any("does not mention MIT" in problem for problem in problems))

    def test_waiver_suppresses_one_line(self) -> None:
        self.write(
            "README.md",
            "The old wording was GPLv3. <!-- license-check: allow -->\nGPL-3.0-only\n",
        )
        self.assertEqual(self.problems(), [])


if __name__ == "__main__":
    unittest.main()
