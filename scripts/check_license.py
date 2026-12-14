#!/usr/bin/env python3
"""Check the licence wording and metadata of a CyberGems repository.

Every repository in the ecosystem uses the SPDX identifier GPL-3.0-only. Prose
drifts back to "GPLv3" by hand, and a metadata field can be dropped in a
refactor without anyone noticing, because nothing reads it at build time. This
script fails the build instead.

What it checks:

- README.md, and README.es.md when present, must mention the identifier.
- Licence badges must show the identifier and no other licence.
- package.json, pyproject.toml and Directory.Build.props must declare it.
- LICENSE must hold the matching licence text.
- No file may say GPLv3, GPL3, GPL-3.0-or-later or GPL-3.0+.

Text that has to name the old wording, such as this repository's own README,
ends that line with <!-- license-check: allow -->, which suppresses the check
for that line only.

Usage: python3 check_license.py [repository-root] [--expect=GPL-3.0-only|MIT]
Without an argument the repository root is two levels above this script, which
is what the .github repository needs. App repositories pass their own root when
this script is checked out from CyberGems/.github. This repository itself is
MIT and passes --expect=MIT.
"""

from __future__ import annotations

import json
import pathlib
import re
import sys
import tomllib
import urllib.parse

DEFAULT_SPDX = "GPL-3.0-only"
SPDX_VALUES = ("GPL-3.0-only", "MIT")

# The wording this check exists to stop. Each entry is (pattern, label).
FORBIDDEN = (
    (re.compile(r"\bGPL[\s_-]?v\.?\s?3\b", re.IGNORECASE), "GPLv3"),
    (re.compile(r"\bGPL3\b", re.IGNORECASE), "GPL3"),
    (re.compile(r"GPL-3\.0-(?:or-later|plus)", re.IGNORECASE), "GPL-3.0-or-later"),
    (re.compile(r"GPL-3\.0\+"), "GPL-3.0+"),
)

BADGE_WORD = re.compile(r"licen[cs]e", re.IGNORECASE)
IMAGE_MARKDOWN = re.compile(r"!\[[^\]]*\]\(\s*([^)\s]+)")
IMAGE_HTML = re.compile(r"<img\b[^>]*?\bsrc\s*=\s*[\"']([^\"']+)[\"']", re.IGNORECASE)
BUILD_PROPS_EXPRESSION = re.compile(
    r"<PackageLicenseExpression>\s*([^<]*?)\s*</PackageLicenseExpression>", re.IGNORECASE
)
PYPROJECT_LICENSE = re.compile(r"^\s*license\s*=\s*[\"']([^\"']*)[\"']", re.MULTILINE)

README_FILES = ("README.md", "README.es.md")

# A line that explains the rule has to name the old wording. That line ends
# with this HTML comment, which is invisible once GitHub renders the file.
WAIVER = "<!-- license-check: allow -->"


def read(path: pathlib.Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def plain_badge(url: str) -> str:
    """Turn a shields.io URL into readable text: badges separate words with --."""
    return urllib.parse.unquote(url).replace("--", "-").replace("_", " ").lower()


def badge_urls(text: str) -> list[str]:
    return IMAGE_MARKDOWN.findall(text) + IMAGE_HTML.findall(text)


def check_readme(path: pathlib.Path, expect: str) -> list[str]:
    name = path.name
    text = read(path)
    problems: list[str] = []

    if expect.lower() not in text.lower():
        problems.append(f"{name} does not mention {expect}")

    for line_number, line in enumerate(text.splitlines(), start=1):
        if WAIVER in line:
            continue
        for pattern, label in FORBIDDEN:
            if pattern.search(line):
                problems.append(f"{name}:{line_number} says {label.lower()}: {line.strip()}")

    for url in badge_urls(text):
        badge = plain_badge(url)
        if "badge" not in badge or not BADGE_WORD.search(badge):
            continue
        if expect == "GPL-3.0-only" and "gpl-3.0" not in badge:
            problems.append(f"{name} has a licence badge that does not show {expect}: {url}")
        elif expect == "MIT" and "gpl" in badge:
            problems.append(f"{name} has a GPL licence badge in a {expect} repository: {url}")

    return problems


def check_package_json(path: pathlib.Path, expect: str) -> list[str]:
    name = path.name
    try:
        document = json.loads(read(path))
    except json.JSONDecodeError as error:
        return [f"{name} is not valid JSON: {error}"]

    value = document.get("license")
    if value is None:
        return [f"{name} has no 'license' field"]
    if not isinstance(value, str):
        return [f"{name} has a 'license' field that is not a string: {value!r}"]
    if value != expect:
        return [f"{name} declares license {value!r}, expected {expect!r}"]
    return []


def check_pyproject(path: pathlib.Path, expect: str) -> list[str]:
    name = path.name
    text = read(path)
    values: list[str] = []
    try:
        document = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        document = {}

    project = document.get("project", {})
    if isinstance(project, dict):
        licence = project.get("license")
        if isinstance(licence, str):
            values.append(licence)
        elif isinstance(licence, dict) and isinstance(licence.get("text"), str):
            values.append(licence["text"])

    tool = document.get("tool", {})
    poetry = tool.get("poetry", {}) if isinstance(tool, dict) else {}
    if isinstance(poetry, dict) and isinstance(poetry.get("license"), str):
        values.append(poetry["license"])

    if not values:
        values.extend(PYPROJECT_LICENSE.findall(text))
    if not values:
        return [f"{name} has no license field"]

    return [
        f"{name} declares license {value!r}, expected {expect!r}"
        for value in values
        if value != expect
    ]


def check_build_props(path: pathlib.Path, expect: str) -> list[str]:
    name = path.name
    values = BUILD_PROPS_EXPRESSION.findall(read(path))
    if not values:
        return [f"{name} has no PackageLicenseExpression"]
    return [
        f"{name} declares PackageLicenseExpression {value!r}, expected {expect!r}"
        for value in values
        if value != expect
    ]


def check_licence_file(path: pathlib.Path, expect: str) -> list[str]:
    text = read(path).lower()
    if expect == "GPL-3.0-only":
        if "gnu general public license" not in text or "version 3" not in text:
            return ["LICENSE does not hold the GNU General Public License version 3 text"]
        return []
    if "mit license" not in text:
        return ["LICENSE does not hold the MIT licence text"]
    return []


def check(root: pathlib.Path, expect: str) -> list[str]:
    problems: list[str] = []

    english = root / "README.md"
    if not english.is_file():
        problems.append("README.md is missing")
    for name in README_FILES:
        path = root / name
        if path.is_file():
            problems.extend(check_readme(path, expect))

    for name, checker in (
        ("package.json", check_package_json),
        ("pyproject.toml", check_pyproject),
        ("Directory.Build.props", check_build_props),
    ):
        path = root / name
        if path.is_file():
            problems.extend(checker(path, expect))

    licence = root / "LICENSE"
    if licence.is_file() and expect == "GPL-3.0-only":
        problems.extend(check_licence_file(licence, expect))

    return problems


def main() -> int:
    expect = DEFAULT_SPDX
    roots: list[str] = []
    for argument in sys.argv[1:]:
        if argument.startswith("--expect="):
            expect = argument.split("=", 1)[1]
            if expect not in SPDX_VALUES:
                print(f"unknown --expect value: {expect}", file=sys.stderr)
                return 2
        elif not argument.startswith("-"):
            roots.append(argument)

    root = pathlib.Path(roots[0]).resolve() if roots else pathlib.Path(__file__).resolve().parent.parent
    problems = check(root, expect)
    if problems:
        print(f"Licence check failed for {root.name}:", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        return 1

    print(f"Licence check passed for {root.name}: {expect} in READMEs, badges and metadata")
    return 0


if __name__ == "__main__":
    sys.exit(main())
