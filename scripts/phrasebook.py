#!/usr/bin/env python3
"""Build a local phrasebook from a CyberGems language catalog.

Run it inside a cloned app repository:

    curl -O https://raw.githubusercontent.com/CyberGems/.github/main/scripts/phrasebook.py
    python phrasebook.py --locale de

The generated HTML is a review aid only. It is not part of the app and must not
be committed. Keys and placeholders are shown verbatim so they can be copied
safely into a pull request.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

# app: (English catalog, localized catalog, localization check command)
APPS: dict[str, tuple[str, str, str]] = {
    "CyberPaste": ("frontend/src/i18n/locales/en.json", "frontend/src/i18n/locales/{locale}.json", "npm run i18n:check"),
    "CyberViewer": ("i18n/locales/en.json", "i18n/locales/{locale}.json", "npm run i18n:check"),
    "CyberSnap": ("src/CyberSnap/Localization/en.json", "src/CyberSnap/Localization/{locale}.json", "powershell -File scripts/Test-Localization.ps1 -Strict"),
    "CyberFeeds": ("src/shared/locales/en.json", "src/shared/locales/{locale}.json", "npm run i18n:check"),
    "CyberNotes": ("src/locales/en.json", "src/locales/{locale}.json", "npm run i18n:check"),
    "CyberClock": ("src/shared/locales/en.json", "src/shared/locales/{locale}.json", "npm run i18n:check"),
    "CyberFiles": ("src/locales/en.json", "src/locales/{locale}.json", "npm run i18n:check"),
    "CyberLauncher": ("shared/i18n/locales/en.json", "shared/i18n/locales/{locale}.json", "npm run i18n:check"),
    "CyberTray": ("src/shared/locales/en.json", "src/shared/locales/{locale}.json", "npm run i18n:check"),
    "CyberGo": ("src/i18n/locales/en.json", "src/i18n/locales/{locale}.json", "npm run i18n:check"),
    "CyberWords": ("frontend/src/i18n/locales/en.json", "frontend/src/i18n/locales/{locale}.json", "npm run i18n:check"),
    "CyberManager": ("src/CyberManager.Common/I18n/Locales/en.json", "src/CyberManager.Common/I18n/Locales/{locale}.json", "powershell -File scripts/check-i18n.ps1"),
    "CyberWall": ("src/CyberWall.Common/I18n/Locales/en.json", "src/CyberWall.Common/I18n/Locales/{locale}.json", "powershell -File scripts/check-i18n.ps1"),
    "CyberPDF": ("src/CyberPDF.Common/I18n/Locales/en.json", "src/CyberPDF.Common/I18n/Locales/{locale}.json", "powershell -File scripts/check-i18n.ps1"),
}

# WPF apps use pt-BR.json; the other stacks use pt.json.
PT_BR_APPS = {"CyberSnap", "CyberManager", "CyberWall", "CyberPDF"}


def flatten(value: Any, prefix: str = "") -> dict[str, str]:
    result: dict[str, str] = {}
    if isinstance(value, dict):
        for key, child in value.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            result.update(flatten(child, path))
    elif isinstance(value, list):
        result[prefix] = json.dumps(value, ensure_ascii=False)
    else:
        result[prefix] = "" if value is None else str(value)
    return result


def detect_app(root: Path) -> str:
    name = root.name
    if name in APPS:
        return name
    try:
        remote = subprocess.check_output(
            ["git", "remote", "get-url", "origin"], cwd=root, stderr=subprocess.DEVNULL, text=True
        ).strip()
        match = re.search(r"CyberGems/([^/]+?)(?:\.git)?/?$", remote)
        if match and match.group(1) in APPS:
            return match.group(1)
    except (subprocess.CalledProcessError, OSError):
        pass
    raise SystemExit(f"Cannot detect the app from {root}. Rename the folder to its repository name or use --app.")


def resolve_locale(app: str, locale: str) -> str:
    normalized = locale.strip()
    if normalized.lower() in {"pt", "pt-br", "pt_br"}:
        return "pt-BR" if app in PT_BR_APPS else "pt"
    return normalized


def esc(text: str) -> str:
    return html.escape(text, quote=True)


def render(app: str, locale: str, check: str, rows: list[tuple[str, str, str]]) -> str:
    missing = sum(1 for _, en, tr in rows if not tr.strip())
    same = sum(1 for _, en, tr in rows if tr == en and tr.strip())
    body = "\n".join(
        "<tr>"
        f"<td class='key'>{esc(key)}</td>"
        f"<td>{esc(en)}</td>"
        f"<td>{esc(tr)}</td>"
        f"<td>{'missing' if not tr.strip() else ('same as English' if tr == en else 'ok')}</td>"
        "</tr>"
        for key, en, tr in rows
    )
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(app)} phrasebook: {esc(locale)}</title>
<style>
:root {{ color-scheme: light dark; --bg: #f7f7f9; --fg: #1c1c22; --muted: #5c5c68; --line: #d8d8e0; --accent: #0b7285; }}
@media (prefers-color-scheme: dark) {{ :root {{ --bg: #12131a; --fg: #ececf2; --muted: #a0a0ad; --line: #333542; --accent: #72dff5; }} }}
body {{ margin: 0; padding: 2rem 1rem; background: var(--bg); color: var(--fg); font: 14px/1.5 system-ui, sans-serif; }}
main {{ max-width: 1100px; margin: auto; }}
h1 {{ font-size: 1.5rem; margin: 0 0 .25rem; }}
p {{ color: var(--muted); margin: .35rem 0; }}
input {{ width: 100%; box-sizing: border-box; margin: 1rem 0; padding: .65rem .8rem; border: 1px solid var(--line); border-radius: 8px; background: var(--bg); color: var(--fg); }}
table {{ width: 100%; border-collapse: collapse; }}
th, td {{ text-align: left; vertical-align: top; padding: .5rem .6rem; border-bottom: 1px solid var(--line); white-space: pre-wrap; overflow-wrap: anywhere; }}
th {{ position: sticky; top: 0; background: var(--bg); }}
.key, code {{ font-family: ui-monospace, monospace; font-size: .9em; }}
code {{ color: var(--accent); }}
</style>
</head>
<body>
<main>
<h1>{esc(app)} phrasebook: {esc(locale)}</h1>
<p>{len(rows)} keys, {missing} empty, {same} identical to English. Local review aid only, do not commit this file.</p>
<p>Keep keys and placeholders such as <code>{{{{hotkey}}}}</code> or <code>{{0}}</code> unchanged. Edit only the translated value.</p>
<p>Check before opening the pull request: <code>{esc(check)}</code></p>
<input id="filter" type="search" placeholder="Filter by key, English or translation" aria-label="Filter strings">
<table>
<thead><tr><th>Key</th><th>English</th><th>{esc(locale)}</th><th>Status</th></tr></thead>
<tbody id="rows">{body}</tbody>
</table>
<script>
const filter = document.getElementById('filter');
filter.addEventListener('input', () => {{
  const needle = filter.value.toLowerCase();
  document.querySelectorAll('#rows tr').forEach(row => {{
    row.hidden = !row.textContent.toLowerCase().includes(needle);
  }});
}});
</script>
</main>
</body>
</html>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", help="Repository name, for example CyberPaste")
    parser.add_argument("--repo", type=Path, default=Path.cwd(), help="Cloned app repository root")
    parser.add_argument("--locale", required=True, help="Language code, for example de, pt or pt-BR")
    parser.add_argument("--out", type=Path, help="Output HTML path")
    args = parser.parse_args()

    root = args.repo.resolve()
    app = args.app or detect_app(root)
    if app not in APPS:
        raise SystemExit(f"Unknown app {app}. Known apps: {', '.join(APPS)}")

    locale = resolve_locale(app, args.locale)
    en_template, locale_template, check = APPS[app]
    en_path = root / en_template
    locale_path = root / locale_template.format(locale=locale)
    for path in (en_path, locale_path):
        if not path.is_file():
            raise SystemExit(f"Missing catalog: {path}")

    en = flatten(json.loads(en_path.read_text(encoding="utf-8-sig")))
    tr = flatten(json.loads(locale_path.read_text(encoding="utf-8-sig")))
    rows = [(key, value, tr.get(key, "")) for key, value in en.items()]
    out = args.out or Path(f"phrasebook-{locale}.html")
    out.write_text(render(app, locale, check, rows), encoding="utf-8")
    print(f"Wrote {out}: {len(rows)} keys, {sum(1 for _, _, v in rows if not v.strip())} empty")
    return 0


if __name__ == "__main__":
    sys.exit(main())
