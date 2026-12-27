#!/usr/bin/env python3
"""Build an on-demand release backlog dashboard for the CyberGems apps.

Usage:
  python release_backlog_dashboard.py
  python release_backlog_dashboard.py --out C:/path/report.html --no-fetch
  python release_backlog_dashboard.py --serve --port 8765 --open

The default mode writes a self-contained HTML snapshot under the private
workspace data folder. The --serve mode runs a localhost-only dashboard with a
Refresh button that recomputes the report from git on demand.

Impact estimates combine check_release_notes.py with subject and changed-path rules.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import subprocess
import sys
import webbrowser
from datetime import date, datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.dont_write_bytecode = True

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parents[1]
sys.path.insert(0, str(SCRIPTS))

from check_release_notes import HIGHLIGHT_GROUPS, guess_impact  # noqa: E402

EXCLUDED_DIRS = {
    "_Website",
    "_dotgithub",
    ".github",
    "CyberFactory",
    "CyberGems-profile",
    "CyberTrade",
}
WIKI_SUFFIX = ".wiki"


def git(repo: Path, *args: str, check: bool = True, stdin_text: str | None = None) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        input=stdin_text,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if check and result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip() or "git failed"
        raise RuntimeError(f"{repo.name}: {detail}")
    return result.stdout.strip()


def git_ok(repo: Path, *args: str) -> bool:
    """Run a git command and return whether it exited successfully."""
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return result.returncode == 0


def default_branch(repo: Path) -> str:
    symbolic = git(repo, "symbolic-ref", "--short", "refs/remotes/origin/HEAD", check=False)
    if symbolic.startswith("origin/"):
        return symbolic.split("/", 1)[1]
    for candidate in ("main", "master"):
        if git(repo, "rev-parse", "--verify", f"refs/remotes/origin/{candidate}", check=False):
            return candidate
    return git(repo, "rev-parse", "--abbrev-ref", "HEAD")


def app_repos(root: Path, excluded: tuple[str, ...] = ()) -> list[Path]:
    repos = []
    for entry in sorted(root.iterdir()):
        if not (entry / ".git").is_dir():
            continue
        if entry.name in EXCLUDED_DIRS or entry.name.endswith(WIKI_SUFFIX):
            continue
        if entry.name in excluded:
            continue
        repos.append(entry)
    return repos


def dashboard_impact(subject: str) -> str:
    """Distinguish UI upgrades from dependency upgrades in the dashboard."""
    if re.match(r"^upgrade (?:the )?(?:toolbar|icons?|interface|menus?|dialog|sidebar)\b", subject, re.I):
        return "user"
    return guess_impact(subject)


def change_kind(subject: str, breaking_footer: bool = False) -> str:
    """Use Conventional Commits and explicit breaking trailers as review hints."""
    match = re.match(r"^([a-z]+)(?:\([^)]*\))?(!)?:\s*", subject, re.I)
    if breaking_footer or (match and match[2]) or re.match(r"^BREAKING[ -]CHANGE:", subject, re.I):
        return "breaking"
    if match:
        kind = match[1].lower()
        if kind in ("fix", "bugfix", "hotfix", "revert"):
            return "fix"
        if kind in ("feat", "feature"):
            return "feature"
    if re.match(r"^(fix(?:es|ed)?|repair|resolve|correct)\b", subject, re.I):
        return "fix"
    if re.match(r"^(add|introduce|implement|support|enable)\b", subject, re.I):
        return "feature"
    # Prefer explicit conventional types. For mixed subjects, classify the main
    # user-facing change and avoid treating maintenance work as a new feature.
    if not match and dashboard_impact(subject) == "user":
        if re.search(r"(?:[,;:]\s*|\band )(?:fix|repair|resolve|correct)\b", subject, re.I):
            return "fix"
        if re.match(r"^(upgrade|redesign|enhance|expand|extend|improve|wire localized tooltips|show the real|enable)\b", subject, re.I):
            return "feature"
        if re.search(r"(?:[,;:]\s*|\band )(?:add|introduce|implement|enable)\b", subject, re.I):
            return "feature"
    return "other"


def file_group(path: str) -> str:
    """Use specific support paths. Unknown files can contain product changes."""
    path = path.lower()
    name = path.rsplit("/", 1)[-1]
    if re.search(r"(?:^|/)(?:tests?|__tests__|e2e|specs?|[^/]+\.tests?)(?:/|$)", path):
        return "tests"
    if re.search(r"(?:[._-](?:spec|test)\.|tests?\.cs$|^test_.*\.py$|^check[-_]i18n\.)", name):
        return "tests"
    if path.startswith((".github/", ".circleci/", "scripts/check-release-workflow.", "scripts/smoke.")) or name in {
        ".gitignore", ".gitattributes", ".editorconfig", "dependabot.yml", "license", "license.txt",
    } or name.endswith((".sln", ".slnx")):
        return "maintenance"
    if path.startswith(("docs/", "wiki/")) or name.endswith((".md", ".rst", ".adoc")):
        return "docs"
    return "product"


def classify_change(subject: str, breaking: bool, paths: list[str]) -> tuple[str, str]:
    kind = change_kind(subject, breaking)
    if kind == "breaking":
        return kind, "user"
    groups = {file_group(path) for path in paths}
    if groups and "product" not in groups:
        category = next(key for key in ("maintenance", "tests", "docs") if key in groups)
        return category, "noise"
    if re.search(r"^(?:security|sec)(?:\([^)]*\))?:|\b(?:CVE-\d{4}-\d+|vulnerability|security fix)\b", subject, re.I):
        return "security", "user"
    # A documentation mention in a mixed commit should not hide a product change.
    main = re.split(r"[,;]?\s+and (?:update|refresh|revise) (?:the )?(?:docs?|readme|documentation)\b",
                    subject, maxsplit=1, flags=re.I)[0]
    impact = dashboard_impact(main)
    if re.match(r"^(?:test|ci|docs|chore|build)(?:\([^)]*\))?:", main, re.I):
        return "maintenance", "noise"
    if re.match(r"^(?:refactor|style)(?:\([^)]*\))?:|^use shared .* constant\b", main, re.I):
        return "maintenance", "internal"
    if re.match(r"^(?:(?:drop|clear|invalidate) .*caches? (?:when|on) .*language changes?|reapply (?:language|theme) changes|"
                r".*\brestore (?:F\d+ |missing |lost ).*|anchor .*tip to .*display)\b", main, re.I):
        return "fix", "user"
    if re.match(r"^(?:unify (?:theme|accent) .*picker|tray: .*catalog|place .*shortcut at |"
                r"close .* on (?:backdrop|outside) click|migrate .*onboarding to |"
                r"move (?:language|settings) to |rename .*welcome guide)", main, re.I):
        return "feature", "user"
    return kind, impact


def changed_paths(repo: Path, revision: str):
    """Read paths and mode/blob transitions in one pass, newest first."""
    raw = git(repo, "log", "--no-merges", "--no-renames", "--format=%x00%H%x00",
              "--raw", "--no-abbrev", revision)
    parts = raw.split("\0")
    paths, history = {}, {}
    for sha, records in zip(parts[1::2], parts[2::2]):
        paths[sha] = []
        for record in records.strip().splitlines():
            meta, sep, path = record.partition("\t")
            if not sep or not meta.startswith(":"):
                raise ValueError(f"Invalid raw change for {sha}")
            before, after, old, new, status = meta[1:].split()
            paths[sha].append(path)
            history.setdefault(path, []).append((sha, before, after, old, new, status))
    return paths, history


def mark_cancellations(repo, commits, paths, history):
    """Only pair adjacent edits to one product file with an exact, verified reversal."""
    by_sha = {c["sha"]: c for c in commits}
    for path, edits in history.items():
        for recent, prior in zip(edits, edits[1:]):
            newer, older = recent[0], prior[0]
            if recent[5] != "M" or recent[1:5] != (prior[2], prior[1], prior[4], prior[3]):
                continue
            pair = [by_sha[newer], by_sha[older]]
            if any([f for f in paths[c["sha"]] if not support_path(f)] != [path] or c["impact"] != "user" or
                   c["kind"] in ("breaking", "security") or c.get("draft_signal") in ("support", "cancelled")
                   for c in pair):
                continue
            if (git_ok(repo, "merge-base", "--is-ancestor", older, newer)
                    and git_ok(repo, "diff", "--quiet", older+"^", newer, "--", path)):
                for c in pair:
                    c["draft_signal"] = "cancelled"


def support_path(path: str) -> bool:
    return bool(re.search(
        r"^(?:tests?/|scripts/(?:e2e[-.]|check-|capture-|smoke\.|Test-DesktopE2E\.ps1$)|"
        r"scripts/(?:widget|main|tray)-capture/(?:Program\.cs|(?:Widget|Main|Tray)Capture\.csproj)$|"
        r"docs/screenshots/|readme(?:\.es)?\.md$)|(?:\.test\.|\.spec\.|Tests\.cs$|\.checks\.[mc]js$)",
        path, re.I))


def jsx_wrap_only(block: str) -> bool:
    """Accept complete static opening tags or single translation nodes per hunk."""
    hunks = re.split(r"^@@ .*?@@[^\n]*\n", block, flags=re.M)
    if len(hunks) < 2 or " mode " in hunks[0]:
        return False
    for hunk in hunks[1:]:
        lines = hunk.splitlines()
        if not lines or any(not line.startswith(("+", "-")) for line in lines):
            return False
        before, after = ["\n".join(line[1:].strip() for line in lines if line.startswith(sign))
                         for sign in ("-", "+")]
        if not before or not after or ("\n" in before) == ("\n" in after):
            return False
        wrapped, flat = (before, after) if "\n" in before else (after, before)
        if any(line.count('"') % 2 or line.count("'") % 2 for line in wrapped.splitlines()):
            return False
        normalized = re.sub(r"\n(?=>)|(?<=>)\n(?=\{)|(?<=\})\n(?=</)", "", wrapped).replace("\n", " ")
        if normalized != flat or not re.fullmatch(
                r'<(span|label|div|Tooltip)(?: [a-zA-Z]+=(?:"[^"]*"|\{(?:tint\.id|t\(\x60settings\.tints\.\$\{tint\.id\}\x60\)|'
                r"\{ marginTop: \d+, (?:display: 'block'|wordBreak: 'break-all') \})\}))+>"
                r"(?:\{t\.[\w.]+\}</\1>)?", flat):
            return False
    return True


def draft_signal(paths: list[str], patch: str, subject: str = "") -> str | None:
    """Use full file scope for exclusions and only product hunks for suggested copy."""
    live = {path for path in paths if not support_path(path)}
    if not live:
        return "support" if paths else None
    blocks = re.findall(r"^diff --git a/(.*?) b/.*?\n(.*?)(?=^diff --git |\Z)", patch, re.M | re.S)
    if not live.issubset(path for path, _ in blocks):
        return None
    if (len(blocks) == len(paths) and all(path.endswith(".tsx") for path in paths)
            and all(jsx_wrap_only(block) for _, block in blocks)):
        return "formatting"
    lines = [line for path, block in blocks if path in live for line in block.splitlines()
             if line.startswith(("+", "-")) and not line.startswith(("+++ ", "--- "))]
    added = "\n".join(line[1:] for line in lines if line.startswith("+"))
    removed = "\n".join(line[1:] for line in lines if line.startswith("-"))
    if not removed and re.fullmatch(r'\s*(?:aria-keyshortcuts|AutomationProperties\.Name)="[^"]+"\s*', added):
        return "accessibility"
    casing = r"""text-transform:\s*uppercase;|textTransform: ['"]uppercase['"],|\buppercase\b"""
    if (re.search(r"remove uppercase styling from settings labels", subject, re.I)
            and all(path.endswith((".css", ".tsx")) or ("/locales/" in path and path.endswith(".json"))
                    or path.endswith("/i18n/identical-values.json") for path in live)
            and re.search(r"text-transform:\s*uppercase;|className=.*\buppercase\b", removed)
            and not re.search(casing, added)):
        return "casing"
    if (len(live) == 1 and next(iter(live)).endswith(("/tray-pin-tip.css", "/tray-pin.css"))
            and "dragged icon" in subject.lower()
            and re.search(r"background:\s*(?:var\(--pin-|rgba\(var\(--accent-rgb)", removed)
            and re.search(r"border:\s*1px solid rgba\(var\(--(?:pin-)?accent-rgb", removed)
            and not re.search(r"background|border:|accent-rgb", re.sub(r"/\*.*?\*/", "", added, flags=re.S))):
        return "drag_icon"
    if (all(path.endswith(("MainWindow.cs", "KeyboardShortcutsSheet.cs")) for path in live)
            and re.search(r"case Keys\.Y when e\.Control:\s*RedoPageEdit\(\);", added)
            and 'Entry("redo-page-edit"' in added and '"Ctrl+Y"' in added and '"Ctrl+Shift+Z"' in added):
        return "redo_pages"
    if any("settings" in path.lower() for path in live) and re.search(casing, removed):
        normalized = re.sub(casing, "", removed)
        if normalized.split() == added.split() and not re.search(casing, added):
            return "casing"
    if len(live) == 1:
        path = next(iter(live))
        if (path.endswith(".xaml") and 'x:Name="MoreStarItem"' in added and "GitHubStar" in added
                and added.split() == removed.split()):
            return "star"
        if (path.endswith(".iss") and "{autoprograms}" in added and "{group}" in removed
                and "DefaultGroupName=" in removed):
            return "installer"
        if (path.endswith("TrayPinTipWindow.xaml") and "DropShadowEffect" in added
                and 'Background="Transparent"' in added and "clipped" in added and "Margin=" in added):
            return "shadow"
        if (path.endswith("updates.ts") and ".replace(/^#{2,4}" in added
                and "Before you install|Antes de instalar" in added and "Before you install" in removed):
            return "notices"
        if ("useSyncExternalStore" in added and "matchMedia" in added and "useState" in removed
                and "sidebar" in added.lower() and "narrowWindow" in added):
            return "sidebar"
    if (all(path.endswith(("configEffects.ts", "trayPinTip.ts", "trayPinTipWindow.ts")) for path in live)
            and "onboardingDone === true" in added and "schedulePinTip:" in added and "shortcuts" in removed):
        return "onboarding"
    return None


def product_delta(patch: str) -> tuple[str, str, str]:
    """Separate live code from assertions and translations. Never serialize patch text."""
    added, removed, checks = [], [], []
    group = ""
    for line in patch.splitlines():
        if line.startswith("diff --git "):
            group = ""
        elif line.startswith(("+++ b/", "--- a/")):
            path = line[6:]
            group = file_group(path)
            if path.lower().endswith((".json", ".po", ".resx")):
                group = "resources"
        elif line.startswith(("+", "-")) and not line.startswith(("+++", "---")):
            text = line[1:].strip()
            if not text or text.startswith(("//", "/*", "*", "# ")) or len(text) > 500:
                continue
            if group == "product":
                (added if line[0] == "+" else removed).append(text)
            elif group == "tests" and line[0] == "+":
                checks.append(text)
    return "\n".join(added), "\n".join(removed), "\n".join(checks)


def refine_change(commit: dict, patch: str) -> None:
    """Combine a message with added or removed behavior and supporting checks."""
    subject = commit["subject"].lower()
    added, removed, checks = product_delta(patch)
    kind = commit["kind"]
    if kind == "breaking":
        commit["reason"] = "contract"
        return
    if kind == "security" or (re.search(r"\b(?:updates?|downloads?|installer)\b", subject)
                              and re.search(r"(?:Verify|Valid|Check)(?:Sha256|Signature|Digest)", added, re.I)
                              and re.search(r"throw |return false|asset = null", added)):
        commit.update(kind="security", impact="user", reason="security")
        return
    # Explicit fixes with a matching transition and rendering assertions can
    # be classified. Keep the visual check in the release checklist.
    if (re.search(r"\bfix (?:maximize|restore|resize|window) flicker\b", subject)
            and re.search(r"WindowState\s*=|showMaximized|setWindowState", added)
            and re.search(r"CompositedTransition|DoubleBuffered|SetRedraw", added, re.I)
            and re.search(r"GetPixel|centerPixel|RenderCleanly", checks, re.I)):
        commit.update(kind="fix", impact="user", topic="rendering", verify="render")
        return
    if re.search(r"\b(?:redraw|composited|repaint|flicker|rendering)\b|wm_setredraw|ws_ex_composited", subject):
        if re.search(r"SetRedraw|Composited|InvalidateRect|DwmWindow|WM_PAINT|setUpdatesEnabled", added+removed, re.I):
            commit.update(kind="other", impact="user", reason="render")
            return
    if not added or re.match(r"^(?:feat|feature|fix|bugfix|hotfix|revert)(?:\([^)]*\))?:", subject):
        return
    if (re.search(r"\b(?:persist|remember|save)\b.*\b(?:preferences?|options?|settings?|choices?)\b", subject)
            and re.search(r"(?:settings|preferences|config)\.\w+\s*=(?!=)|localStorage\.setItem", added, re.I)
            and re.search(r"persist|roundtrip|reload|restore|remember", checks, re.I)):
        commit.update(kind="feature", impact="user", topic="preferences")
        return
    if (re.search(r"\b(?:diagnostics?|tray|flyouts?|help|support)\b", subject)
            and re.search(r"copy\w*diagnostic|diagnostic\w*copy", added, re.I)
            and re.search(r"Clipboard|SetText|writeText", added)):
        commit.update(kind="feature", impact="user", topic="diagnostics")
        return
    if (re.search(r"\b(?:keyboard|flyouts?|tray|navigation|hotkeys?)\b", subject)
            and re.search(r"Keys\.(Down|Up|Left|Right)|ArrowDown|ArrowUp|Key_Down", added)
            and re.search(r"KeyboardNavigation|HandleKeyDown|ArrowDown|Keys\.Down", checks)):
        commit.update(kind="feature", impact="user", topic="keyboard")
        return
    if (re.search(r"contrast|readable|luminance|white ink", subject)
            and re.search(r"luminance|ContrastRatio", added, re.I) and "4.5" in added):
        commit.update(kind="fix", impact="user", topic="accessibility")
        return
    if (re.search(r"AccessibleName\s*=|aria-label=|AutomationProperties.Name=", added)
            and re.search(r"AccessibleName|aria-label|AccessibleTitle", checks)
            and re.search(r"identify|accessible|screen reader|wordmark", subject)):
        commit.update(kind="fix", impact="user", topic="accessibility")
        return
    if (re.search(r"shorten|truncat|clipp|overflow|fit .*label", subject)
            and re.search(r"Math\.Min\(\w*[Ww]idth|Math\.min\(\w*[Ww]idth|max-width:|MaxWidth\s*=", added)):
        commit.update(kind="fix", impact="user", topic="layout")
        return
    if kind not in ("other", "feature"):
        return
    # Existing controls moved or restyled do not establish a new capability.
    if re.search(r"search", removed, re.I) and re.search(r"search", added, re.I) and re.search(
            r"align|move|reposition|restyle|redesign", subject):
        commit.update(kind="improvement", impact="user", topic="settings")
    elif (re.search(r"update checks?|check for updates", subject)
          and re.search(r"autoCheckUpdates|checkForUpdatesAsync", added, re.I)
          and re.search(r"UpdateService|CheckForUpdates|MessageBox", removed, re.I)):
        commit.update(kind="improvement", impact="user", topic="updates")
    elif re.search(r"key[- ](?:hint|cap)|shortcut badge", subject) and re.search(
            r"KeyLabel\s*=|KeyHintButton|<kbd>", added) and re.search(r"Keys\.(Space|Enter)|AccessibleName", checks):
        commit.update(kind="improvement", impact="user", topic="accessibility")
    elif re.search(r"text scale|font sizes?|typography", subject) and "Font" in added and "Font" in removed:
        commit.update(kind="improvement", impact="user", topic="settings" if "settings" in subject else "layout")
    elif re.search(r"dim dialogs|modal backdrop|onboarding", subject) and re.search(
            r"Backdrop\.ShowDialog|Opacity = Theme|backdrop-filter", added):
        commit.update(kind="improvement", impact="user", topic="dialogs")
    elif re.match(r"^(?:move|relocate|rename|restyle|redesign|polish|align|compact|modernize)\b", subject) and re.search(
            r"\b(?:settings|dialogs?|onboarding|toolbar|menu|guide|language|shortcuts?)\b", subject
    ) and re.search(r"(?:Bounds|Padding|Margin|Font|Text|Location|Style)\s*=|(?:padding|margin|font-size):", added):
        commit.update(kind="improvement", impact="user", topic="layout")


# Each independent outcome is provisional. Even multiple matches cannot prove
# that every user-visible effect of a mixed patch has been accounted for.
PARTIAL_OUTCOMES = {
    "section_intro": ('AddSectionIntro(0, "SettingsNavGeneral"', 'AddSectionIntro(1, "SettingsNavAppearance"',
                      'AddSectionIntro(2, "SettingsNavPerformance"', 'AddSectionIntro(3, "SettingsNavSystem"'),
    "localized_tips": ("void RefreshLocalization() => Hide();", "_toolTip?.RefreshLocalization();",
                       "_linkHoverPreview = null;"),
    "tray_shortcuts": ("action: 'help-shortcuts'", "case 'help-shortcuts':", "send('open-shortcuts')",
                       "ipcRenderer.on('open-shortcuts'", "onOpenShortcuts?.(", "openShortcuts('app')"),
    "launch_label": ("settings.authMethod === 'pin' ? copy.lockOnLaunchPin : copy.lockOnLaunchPassword",),
    "visible_tabs": ("nextSettingsTab(visibleSettingsTabIds, currentTab, event.key)",
                     "onKeyDown={event => handleSettingsTabKeyDown(event, id)}", "key === 'Home'",
                     "key === 'End'", "return tabs[tabs.length - 1]", "settings-tab-${next}"),
    "theme_arrows": ("aria-label={t('settings.themeTitle')}", "onKeyDown={handleRadioGroupKeyDown}",
                     "const handleRadioGroupKeyDown =", "'ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'",
                     "next.focus();", "next.click();"),
    "settings_shortcuts": ("onClick={onShowShortcuts}", "onShowShortcuts={() => {",
                           "setIsSettingsOpen(false);", "setIsShortcutsOpen(true);"),
    "help_flyout": ("function openHelpFlyout(", "tbarHelpMenu.style.left",
                    'e.key === "ArrowRight" && document.activeElement === tbarHelpBtn',
                    "openHelpFlyout(tbarHelpBtn, true);"),
    "help_return": ('activePanel === "help" && e.key === "ArrowLeft"', "closeHelpFlyout(true);",
                    "focusMenuItemByPanel(activePanel, currentIndex + 1)"),

    "fit_mode": ("ToggleFooterFitMode()", "_statusFitButton.Click"),
    "zoom_tip": ("_zoomSlider.IsDragging", "ShowImmediateRegion(_zoomSlider", "_zoomSlider.DragEnded"),
    "zoom_slider": ("_zoomSlider.ZoomCommitted", "_zoomSlider.Bounds", "class ZoomSlider"),
    "invert_pages": ("PdfPageRangeParser.InvertRange(", "ExtractRangePreset.Invert"),
    "page_presets": ("chip.Click +=", "ApplyPreset(preset)", "CreatePresetChip("),
    "extract_pages": ("PageExtractRequested +=", "ExtractActiveDocumentPages(", "_engine.ExtractPages("),
    "reorder_pages": ("PageReorderRequested +=", "ReorderActiveDocumentPages(", "_engine.ReorderPages(",
                      "session.HasUnsavedChanges = true"),
    "unsaved_close": ("ConfirmAndResolveUnsavedBeforeClose(", "UnsavedDocumentChoice.Discard => true",
                      "UnsavedDocumentChoice.Save =>", "SaveSessionAs("),
    "preview_cleanup": ("loadNativePdfPreviewUrl(", "loadNativeMediaPreviewUrl(", "handle.release()",
                        "invoke('release_preview_file'", "fn release_preview_file("),
    "folder_scan": ("entries_scanned >= MAX_FOLDER_SIZE_SCAN_ENTRIES", "depth >= MAX_FOLDER_SIZE_SCAN_DEPTH",
                    "folderSize.complete === false"),
    "shortcut_status": ("get_shortcut_report", "shortcutStatusKey(status)", "status={shortcutReport.lookup}",
                        "status={shortcutReport.search}"),
    "translated_errors": ("localizeAppError(t, error)", "function localizeAppError(", "failure: unknown"),
}


# Each clause names a product file, evidence in the parent, and new code that
# must survive at the release tip. Paths are relative to any suite repository.
TRANSITIONS = {
    "cumulative_words": (
        ("main.ts", ("stripHtmlToWords(n.content).length",),
         ("incrementUsageCounter('words_written_total'", "wordsWrittenTotal: totalValue('words_written_total')",
          "ensureWordsWrittenBaseline();")),
        ("SettingsCards.tsx", ("stats.avgWords",), ("fmt(stats.wordsWrittenTotal)",)),
    ),
    "save_error": (
        ("SettingsModal.tsx", ('className="settings-saved"',),
         ("showSaveFailed();", "setNotice(copy.settingsSaveError);", "setSaveError(true);")),
    ),
    "automatic_pin_tip": (
        ("main.ts", ("if (dontShowAgain) {", "setSeenTrayPinTip(true);"),
         ("showTrayPinTip(undefined, true);", "if (trayPinTipAutomatic && dontShowAgain) {")),
    ),
    "preview_border": (
        ("global.css", (".theme-option.is-active .theme-preview", "border-color: var(--accent);"),
         ("border-color: var(--preview-accent, var(--accent));",)),
    ),
    "settings_hints": (
        ("AppearanceSettingsTab.tsx", ("t.settings.general.theme}",), ("t.settings.general.themeHint}",)),
        ("GeneralSettingsTab.tsx", ("t.settings.general.articleTabsTitle}",), ("t.settings.general.articleTabsHint}",)),
    ),
    "windows_sessions": (
        ("main.rs", (r"Local\\com.cybergems.cyberfiles.single-instance",
                     r"Local\\com.cybergems.cyberfiles.portable.single-instance"),
         (r"Global\com.cybergems.cyberfiles.single-instance", r"Global\com.cybergems.cyberfiles.portable.single-instance",
          "let mutex_name = single_instance_mutex_name(portable);")),
    ),
    "suite_visibility": (
        ("main.rs", ("struct ",), ("show_suite_recommendations: preferences.show_suite_recommendations,",)),
        ("TrayMenu.tsx", ("ref={suiteTriggerRef}", "ref={suiteFlyoutRef}"), ("{showSuiteRecommendations && (",)),
    ),
    "definition_entities": (
        ("providers.rs", ("pub fn strip_html(input: &str)", "strip_html(&definition.definition)"),
         ('let without_blocks = remove_html_blocks(input);', 'let decoded = decode_html_entities(&without_tags);',
          'const BLOCKS: [&str; 2] = ["style", "script"];')),
    ),
    "narrow_flyout": (
        ("lib.rs", ("reserve_px =",), ("let narrow = reserve_px > 0.0 && side_room < reserve_px;",)),
        ("TrayMenuView.tsx", ("tray-flyout-slot",), ("placement.narrow && 'is-narrow'",)),
    ),
}


# Compare the old control with the new execution path. A removal is required
# when both behaviors would otherwise be able to coexist in the same file.
REPLACEMENTS = {
    "settings_wheel": (
        ("SettingsDialog.cs", ("_bodySmooth.AddImpulse(",),
         ("SetBodyScrollOffset(_bodyScrollOffset + deltaPx);", "WheelDeltaToPixels(e.Delta, S(60))")),
    ),
    "pin_window": (
        ("MainApp.tsx", ("<TrayPinModal",), ()),
        ("main.ts", (), ("trayPinTipWin = win;", "win.loadFile(path.join(app.getAppPath(), 'dist', 'tray-pin-tip.html'))")),
    ),
    "tray_preference": (
        ("SettingsModal.tsx", (), ("checked={settings.showSuiteRecommendations}", "patch({ showSuiteRecommendations:")),
        ("main.ts", (), ("showSuiteRecommendations: settings.showSuiteRecommendations,",)),
        ("db.ts", (), ("show_suite_recommendations: patch.showSuiteRecommendations",)),
    ),
    "article_menu": (
        ("ArticleList.tsx", (), ("""if (e.target instanceof Element && e.target.closest('[role="menu"]')) return""",)),
    ),
}

# Component extraction can move a rendered translation between tabs. Verify
# the specific destination rather than searching the whole tree for a key.
SETTINGS_COPY = {
    "general_groups": ("SettingsModal.tsx", "settings.", {
        "SettingsGeneralTab.tsx": ("groupLanguageName", "groupWindowTrayStartup",
                                   "groupUpdatesShortcuts", "groupSessionEditing"),
    }),
    "settings_explanations": ("SettingsModal.tsx", "settings.", {
        "SettingsAppearanceTab.tsx": ("intensityDescription", "editorDescription"),
        "SettingsFloatingTab.tsx": ("floatingNotesBehaviorDescription",),
    }),
    "launcher_hints": ("App.tsx", "", {
        "App.tsx": ("general_languageSectionDesc", "general_shortcutSectionDesc", "general_monitorSectionDesc"),
    }),
}

# Match the old and replacement values by key and locale, independent of JSON order.
LABEL_EDITS = {
    "annotation_copy": ("OnboardingTipAnnotateDesc", {
        "en": ("inline notes that save into the PDF", "bookmarks saved in CyberPDF's local annotations"),
        "es": ("notas guardadas en el PDF", "marcadores guardados en las anotaciones locales de CyberPDF"),
    }),
    "default_label": ("SetDefaultPdf", {
        "en": ("Set CyberPDF as default PDF reader", "Set as default"),
        "es": ("Establecer CyberPDF como lector predeterminado", "Establecer como predeterminado"),
    }),
}


def localized_outcomes(blocks, read_source):
    """Check each translation independently, including a key's nesting and locale directory."""
    locales = {}
    for path, block in blocks:
        folder, _, filename = path.rpartition("/")
        if folder.lower().endswith("/locales") and filename in ("en.json", "es.json"):
            locales.setdefault(folder, {})[filename[:-5]] = (path, block)

    def verified(files, keys, section="", replacements=None):
        def matches(locale, path, block):
            added = "\n".join(line for line in block.splitlines() if line.startswith("+"))
            if not all(f'"{key}"' in added for key in keys):
                return False
            try:
                versions = [json.loads(raw.lstrip("\ufeff")) for raw in read_source(path)]
                if section:
                    versions = [obj[section] for obj in versions]
                for key in keys:
                    old, new, final = [obj.get(key) for obj in versions]
                    if not isinstance(new, str) or not new.strip() or new != final or old == new:
                        return False
                    if replacements:
                        previous, replacement = replacements[locale]
                        if not isinstance(old, str) or previous not in old or replacement not in new or previous in new:
                            return False
                    elif old is not None:
                        return False
                return True
            except (ValueError, KeyError, AttributeError, TypeError):
                return False

        return len(files) == 2 and all(matches(lang, *files[lang]) for lang in ("en", "es"))

    outcomes = []
    for key, (label, edits) in LABEL_EDITS.items():
        # A catalog entry alone does not mean the dialog still displays it.
        suffix = ".Common/I18n/Locales"
        for folder, files in locales.items():
            if not folder.endswith(suffix) or not verified(files, [label], replacements=edits):
                continue
            control = folder[:-len(suffix)] + ".UI/Controls/OnboardingDialog.cs"
            if all(f'"{label}"' in source for source in read_source(control)):
                outcomes.append(key)
                break
    for key, (name, prefix, targets) in SETTINGS_COPY.items():
        def reference(label):
            if prefix:
                return "TRANSLATIONS[language].settings." + label + "}"
            return f"t('{label}')"

        for path, body in blocks:
            if path.rsplit("/", 1)[-1] != name:
                continue
            labels = [label for group in targets.values() for label in group]
            additions = [line[1:].strip() for line in body.splitlines() if line.startswith("+")
                         and not line[1:].strip().startswith(("//", "/*", "{/*"))]
            if not all(any(reference(label) in line for line in additions) for label in labels):
                continue
            if not any(verified(files, labels, prefix.rstrip(".")) for files in locales.values()):
                continue
            before, current, tip = read_source(path)
            if not before or any(reference(label) in before or reference(label) not in current for label in labels):
                continue
            for component, group in targets.items():
                if all(reference(label) in tip for label in group):
                    continue
                destination = path.rsplit("/", 1)[0] + "/" + component
                extracted = read_source(destination)[2]
                if (component == name or "<" + component[:-4] not in tip
                        or not all(reference(label) in extracted for label in group)):
                    break
            else:
                outcomes.append(key)
                break
    return outcomes


def replacement_outcomes(blocks, read_source):
    def confirmed(name, removed, introduced):
        matches = [(path, body) for path, body in blocks if path.rsplit("/", 1)[-1] == name]
        if len(matches) != 1:
            return False
        path, body = matches[0]
        deleted, added = [
            "\n".join(line[1:] for line in body.splitlines()
                      if line.startswith(sign) and not line[1:].strip().startswith(("//", "/*", "{/*")))
            for sign in ("-", "+")
        ]
        if not all(token in deleted for token in removed) or not all(token in added for token in introduced):
            return False
        before, current, tip = read_source(path)
        if not before or not current or not tip:
            return False
        if any(token not in before or token in current or token in tip for token in removed):
            return False
        if any(token in before or token not in current or token not in tip for token in introduced):
            return False
        if name == "main.ts" and "trayPinTipWin = win;" in introduced:
            return all("const win = new BrowserWindow(" in code and "showTrayPinTip(false);" in code
                       for code in (current, tip))
        if name == "ArticleList.tsx":
            # The menu must consume the key before article navigation handles it.
            arrow = "const isNext = e.key === 'ArrowDown'"
            return arrow in before and all(0 <= code.find(introduced[0]) < code.find(arrow)
                                           for code in (current, tip))
        return True

    results = [key for key, clauses in REPLACEMENTS.items() if all(confirmed(*clause) for clause in clauses)]
    if "tray_preference" in results:
        # The menu already understood the flag. Only the setting and its wiring changed.
        if not all("currentState.showSuiteRecommendations !== false" in code
                   for code in read_source("public/tray/tray-menu.js")):
            results.remove("tray_preference")
    return results


def transition_outcomes(blocks, read_source):
    """Require a real change of behavior in the same files, not merely a new identifier."""
    def confirmed(name, previous, introduced):
        matches = [(path, body) for path, body in blocks if path.rsplit("/", 1)[-1] == name]
        if len(matches) != 1:
            return False
        path, body = matches[0]
        added = "\n".join(line[1:] for line in body.splitlines() if line.startswith("+"))
        if not all(token in added for token in introduced):
            return False
        before, current, tip = read_source(path)
        if not before or not all(token in before for token in previous):
            return False
        if not all(token not in before and token in current and token in tip for token in introduced):
            return False
        if name == "global.css":
            def active_border(css):
                match = re.search(r"\.theme-option\.is-active \.theme-preview\s*\{([^{}]+)\}", css)
                return match[1] if match else ""
            return (previous[1] in active_border(before)
                    and all(introduced[0] in active_border(css) for css in (current, tip)))
        return True

    return [key for key, clauses in TRANSITIONS.items() if all(confirmed(*clause) for clause in clauses)]


def search_focus_visible(css: str) -> bool:
    """A later release may share the focus declarations with other fields."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    properties = {}
    for selectors, declarations in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        for selector in selectors.split(","):
            selector = " ".join(selector.split())
            if selector in (".search-underline", ".search-wrap:focus-within .search-underline"):
                for declaration in declarations.split(";"):
                    key, _, value = declaration.partition(":")
                    properties[selector, key.strip()] = value.strip()
    base = ".search-underline"
    focus = ".search-wrap:focus-within .search-underline"
    if any(properties.get((selector, "display")) == "none" or properties.get((selector, "visibility")) == "hidden"
           for selector in (base, focus)):
        return False
    return (properties.get((base, "opacity")) == "0" and properties.get((base, "height")) == "2px"
            and properties.get((base, "transform")) == "scaleX(0)"
            and properties.get((focus, "opacity")) == "1" and properties.get((focus, "transform")) == "scaleX(1)")


def retained_interactions(additions, read_source):
    """Verify both the event that changed and its user-facing result at the range tip."""
    def introduced(path, marker, effect):
        if marker not in additions[path]:
            return False
        parent, current, tip = read_source(path)
        return bool(parent) and not effect(parent) and effect(current) and effect(tip)

    def restore(code):
        return ("_restoreStateBeforeMinimize = _lastWindowState;" in code
                and "trackedBeforeMinimize == FormWindowState.Maximized || placementRestoreToMaximized" in code
                and "? FormWindowState.Maximized" in code
                and re.search(r"if \(wasMinimized\)\s*\{\s*var target = ResolveRestoreWindowState\(\s*"
                              r"_restoreStateBeforeMinimize,[^;]+;\s*if \(WindowState != target\)\s*"
                              r"\{\s*WindowState = target;", code))

    def preloader(code):
        start = code.find("fn show_window_preloader(")
        if start < 0:
            return False
        builder = code[start:].split("\n}", 1)[0]
        return (all(anchor in builder for anchor in ('"preloader.html?target=', 'WebviewWindowBuilder::new(',
                                                      '.visible(true)', 'builder.build()'))
                and all(f'show_window_preloader(app, "{target}",' in code for target in ("about", "settings")))

    def static_message(code):
        branch = re.search(r"if \(reducedMotion\)\s*\{\s*const layout = approvedStaticMarqueeLayout\(message\);"
                           r"(.*?)return \(\) => \{ cancelled = true; \};", code, re.S)
        return (branch and "marquee-text-static" in branch[1] and "layout.lines.forEach(" in branch[1]
                and "span.textContent = line;" in branch[1] and "text.append(span);" in branch[1]
                and "group.replaceChildren(text);" in branch[1] and "text.append(animation)" not in branch[1]
                and "text.append(animation);" in code[branch.end():])

    def shadow_buffer(code, width, margin):
        window = re.search(r"<Window\b[^>]*>", code)
        if not window or not all(value in window[0] for value in (
                f'Width="{width}"', 'SizeToContent="Height"', 'AllowsTransparency="True"', 'Background="Transparent"')):
            return False
        return re.search(fr'<Border Margin="{margin}"[^>]*>\s*<Border.Effect>\s*'
                         r'<DropShadowEffect BlurRadius="18" ShadowDepth="4"', code) is not None

    for path, added in additions.items():
        folder, _, name = path.rpartition("/")
        if name == "MainWindow.cs" and introduced(path, "var target = ResolveRestoreWindowState(", restore):
            if "WindowState = FormWindowState.Normal;" in read_source(path)[0]:
                yield "restore_maximized"
        elif name == "commands.rs" and introduced(path, 'show_window_preloader(app, "settings",', preloader):
            if ('show_window_preloader(app, "about",' in added
                    and all('src="/src/preloader.tsx"' in code for code in read_source("frontend/preloader.html")[1:])
                    and all("<PreloaderWindow initial={params} />" in code
                            for code in read_source("frontend/src/preloader.tsx")[1:])
                    and all("window-preloader-bar" in code and "params.target" in code
                            for code in read_source("frontend/src/windows/PreloaderWindow.tsx")[1:])):
                yield "preload_windows"
        elif name == "ApprovedCyberBotAvatar.tsx" and introduced(path, "approvedStaticMarqueeLayout(message)", static_message):
            if "text.append(animation);" in read_source(path)[0]:
                yield "static_message"
        elif name == "TrayPinTipWindow.xaml" and '<Border Margin="20"' in added:
            before, current, tip = read_source(path)
            if shadow_buffer(before, 380, 10) and all(shadow_buffer(code, 420, 20) for code in (current, tip)):
                yield "tip_shadow_space"


def shortcut_search_line(source):
    """Require the input and the underline to share the same Tailwind focus group."""
    source = re.sub(r"\{/\*.*?\*/\}", "", source, flags=re.S)
    groups = re.findall(r'<div className="([^"]*)"[^>]*>((?:(?!</?div\b)[\s\S])*?)</div>', source)
    needed = {"opacity-0", "scale-x-0", "group-focus-within:opacity-100", "group-focus-within:scale-x-100"}
    for classes, children in groups:
        if "group" not in classes.split() or "hidden" in classes.split():
            continue
        field = re.search(r'<input\b[^<]*?type="search"[^<]*?shortcuts_sheet_search', children)
        if not field:
            continue
        for span in re.findall(r'<span\b[^<]*?className="([^"]*)"', children[field.end():]):
            tokens = set(span.split())
            if (needed <= tokens and "bg-[linear-gradient(" in span and "h-[2px]" in tokens
                    and tokens.isdisjoint({"hidden", "invisible", "group-focus-within:hidden"})):
                return True
    return False


def tray_website_icon(code):
    """Scope the vector to the website row. Other entries already use diamonds."""
    item = re.search(r"_subWebsiteItem\s*=\s*new MenuItem\s*\{([^{}]*)\};", code)
    if (not item or "_helpMenuItem.Items.Add(_subWebsiteItem);" not in code
            or '_subWebsiteItem.Header = Strings.T("Website")' not in code
            or '_subWebsiteItem.Click += (_, _) => OpenUrl("https://' not in code):
        return ""
    if 'Icon = CreatePathIcon("M 12 2 A 10 10 0 1 0 12 22' in item[1]:
        return "globe"
    if 'Icon = CreatePathIcon("M 6 3 H 18 L 22 9 L 12 21 L 2 9 Z M 2 9 H 22' in item[1]:
        return "diamond"
    return ""


def intermediate_settings_layout(css):
    """Compare the effective columns between the old compact and new medium breakpoints."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    selectors = (".themes", ".lock-levels", ".data-action-grid", ".data-transfer-grid")
    rules = {}
    # Flatten only simple media blocks. Unknown conditions touching this
    # layout cannot establish an effect for the full interval.
    def medium(match):
        condition, body = match.groups()
        if not any(key in body for key in selectors):
            return ""
        width = re.fullmatch(r"\s*\(max-width:\s*(\d+)px\)\s*", condition)
        if width and int(width[1]) <= 700:
            return ""
        if not width or int(width[1]) < 900:
            return "UNSUPPORTED_LAYOUT"
        return body

    css = re.sub(r"@media\b([^{}]*)\{((?:[^{}]|\{[^{}]*\})*)\}", medium, css)
    if "UNSUPPORTED_LAYOUT" in css or "@media" in css:
        return None
    for group, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        for selector in group.split(","):
            key = selector.strip()
            if key not in selectors:
                continue
            for prop in body.split(";"):
                name, _, value = prop.partition(":")
                if name.strip() == "grid-template-columns":
                    rules[key] = " ".join(value.split())
    return tuple(rules.get(key) for key in selectors)


def loading_routes(code):
    """Follow the visible creation path or a mounted preloader updated before each build."""
    return (all(f'show_window_preloader(app, "{target}",' in code for target in ("settings", "about"))
            and 'show_window_preloader(&app, "image_viewer",' in code and '"preloader.html?target=' in code
            and (".visible(true)" in code or reusable_preloader(code)))


def reusable_preloader(code):
    return (all(anchor in code for anchor in (
        "pub async fn warm_window_preloader(", "create_window_preloader_window(", ".visible(visible)",
        'app.get_webview_window("preloader")', 'win.emit("preloader-update", &update)'))
        and code.count("wait_for_window_preloader_show(preloader_generation).await;") >= 3)


def retained_menu_and_settings_changes(additions, read_source):
    """Check the original behavior, the transition and the surviving UI wiring."""
    def survives(path, *tokens):
        return all(all(token in source for token in tokens) for source in read_source(path)[1:])

    def moved(path, before, *after):
        parent, changed, tip = read_source(path)
        return (before in parent and after[0] not in parent
                and all(before not in source and all(token in source for token in after)
                        for source in (changed, tip)))

    def fuchsia_labels():
        for lang, label in (("es", "Fucsia"), ("fr", "Fuchsia"), ("it", "Fucsia"), ("pt", "Fúcsia")):
            try:
                old, current, tip = [json.loads(source)["tints"]["pink"] for source in
                                     read_source(f"src/i18n/locales/{lang}.json")]
            except (ValueError, KeyError, TypeError):
                return False
            if old == label or current != label or tip != label:
                return False
        return True

    for path, added in additions.items():
        if path.endswith("/tray-menu.js") and "document.documentElement.lang = htmlLang;" in added:
            if (moved(path, "document.documentElement.lang = currentState.lang;",
                      "currentState.htmlLang || currentState.lang", "document.documentElement.lang = htmlLang;")
                    and survives("electron/main.ts", "htmlLang: htmlLang(lang)")
                    and survives("shared/languages.ts", "return languageInfo(value).htmlLang;")
                    and all(re.search(r'"pt":\s*\{[^{}]*"htmlLang":\s*"pt-BR"', source)
                            for source in read_source("shared/languages.json")[1:])):
                yield "tray_locale"
        elif path.endswith("/tints.ts") and "#c723ac" in added:
            old, current, tip = read_source(path)
            def pink(source):
                return re.findall(r"base: '(#[0-9a-f]+)'", source.partition("id: 'pink',")[2].split("},\n  {")[0])[:2]

            if (pink(old) == ["#c23a7d", "#bd3577"] and pink(current) == pink(tip) == ["#c723ac", "#bf22a5"]
                    and fuchsia_labels() and survives("src/components/SettingsModal.tsx", "TINTS.map((tint)",
                    "copy.tints[tint.id]", "patch({ tint: tint.id })", "tint.light.base : tint.cybergo.base")):
                yield "fuchsia_tint"
        elif path.endswith("/App.tsx") and "menuRect.left - width - gap" in added:
            if moved(path, "let left = rect.left - width - gap;", "let left = menuRect.left - width - gap;",
                     "menuRect.right + gap", "moreMenuRef.current?.querySelector<HTMLElement>('[role=\"menu\"]')",
                     "setHelpSubmenuPos({ top, left })", "left: helpSubmenuPos.left"):
                yield "help_anchor"
        elif path.endswith("/TrayIconService.cs") and "_helpMenuItem.Items.Add(_starItem);" in added:
            old, current, tip = read_source(path)
            def order(source):
                return re.findall(r"_helpMenuItem\.Items\.Add\((_\w+)\);", source)

            items = order(old)
            if (items.count("_starItem") == items.count("_subWebsiteItem") == 1
                    and items.index("_starItem") + 1 < items.index("_subWebsiteItem")
                    and all(re.search(r"_helpMenuItem\.Items\.Add\(_starItem\);\s*"
                                      r"_helpMenuItem\.Items\.Add\(_subWebsiteItem\);", source)
                            and order(source).count("_starItem") == 1
                            and "_starItem.Click += async (_, _) => await GitHubStarService.StarAsync();" in source
                            for source in (current, tip))):
                yield "tray_star_order"
        elif path.endswith("/app.js") and "pulseConfigSaveSeparator();" in added:
            old, current, tip = read_source(path)
            if ("function setConfigAutosaveState(" in old and "pulseConfigSaveSeparator" not in old
                    and all(re.search(r"function setConfigAutosaveState\([^)]*\) \{(?:(?!\n\}).)*?if \(!saved\) return;\s*pulseConfigSaveSeparator\(\);", source, re.S)
                            and "const pulse = $('config-save-pulse')" in source
                            and "pulse.classList.add('is-active')" in source
                            and "setConfigAutosaveState(true)" in source for source in (current, tip))
                    and survives("CyberViewer.html", 'class="config-save-separator-pulse" id="config-save-pulse"')
                    and all(re.search(r"\.config-save-separator-pulse\.is-active\s*\{\s*animation: configSavePulse", css)
                            and re.search(r"@media \(prefers-reduced-motion: reduce\)\s*\{\s*#modal-config "
                                          r"\.config-save-separator-pulse\.is-active\s*\{\s*animation: none;", css)
                            for css in read_source("css/app.css")[1:])):
                yield "save_pulse"


def retained_draft_hints(additions, read_source):
    """Require a control and its effect to agree in the patch and at the release tip."""
    def kept(path, *tokens):
        return all(all(token in code for token in tokens) for code in read_source(path)[1:])

    for path, added in additions.items():
        folder, _, name = path.rpartition("/")
        if name == "SettingsCards.tsx" and "settings.inUseSinceTooltip" in added:
            key = "TRANSLATIONS[language].settings.inUseSinceTooltip"
            old, current, tip = read_source(path)
            if "settings.inUseSince}" not in old or key in old:
                continue
            if (all(re.search(r"settings\.inUseSince\}\s*<Tooltip\s+label=\{" + re.escape(key)
                              + r"\}[^<]*<button[^<]*aria-label=\{" + re.escape(key) + r"\}", code)
                    for code in (current, tip))
                    and kept(folder.rsplit("/", 1)[0] + "/locales/en.json", "First time you opened CyberNotes on this device")
                    and kept(folder.rsplit("/", 1)[0] + "/locales/es.json", "Primera vez que abriste CyberNotes en este dispositivo")):
                yield "first_use_help"
        elif name == "OnboardingModal.tsx" and "aria-current={index === step" in added:
            previous, current, tip = read_source(path)
            if ('<div className="onboarding-steps" aria-hidden="true">' in previous
                    and "aria-current=" not in previous
                    and all(re.search(r'<ol className="onboarding-steps">\s*\{steps.map\(\(label, index\) => \(\s*'
                                      r"<li\s+(?:[^<>]|<\s+step)*?aria-current=\{index === step \? 'step' : undefined\}", code)
                            and "setStep((current)" in code for code in (current, tip))):
                yield "current_step"
        elif name == "index.css" and "@media (max-width: 900px)" in added:
            before, current, tip = map(intermediate_settings_layout, read_source(path))
            three = "repeat(3, minmax(0, 1fr))"
            two = "repeat(2, minmax(0, 1fr))"
            expected = (two, two, "1fr", "1fr")
            if (before == (three, three, two, "1fr 1.35fr") and current == tip == expected
                    and kept(folder + "/components/SettingsModal.tsx", 'className="themes"', 'className="lock-levels"',
                             'className="data-action-grid"', 'className="data-transfer-grid"')):
                yield "medium_grid"
        elif name == "commands.rs" and 'show_window_preloader(app, "settings",' in added:
            parent, current, tip = read_source(path)
            if (parent and "fn show_window_preloader(" not in parent and loading_routes(current) and loading_routes(tip)
                    and kept("frontend/preloader.html", 'src="/src/preloader.tsx"')
                    and kept("frontend/src/preloader.tsx", "<PreloaderWindow initial={params} />")
                    and kept("frontend/src/windows/PreloaderWindow.tsx", "window-preloader-bar",
                             "params.target === 'about'", "params.target === 'image_viewer'")):
                yield "loading_routes"
        if name == "commands.rs" and "pub async fn warm_window_preloader(" in added:
            parent, current, tip = read_source(path)
            if (loading_routes(parent) and not reusable_preloader(parent)
                    and all(loading_routes(code) and reusable_preloader(code) for code in (current, tip))):
                yield "preloader_reuse"
        elif name == "lib.rs" and "crate::commands::warm_window_preloader(app_warm).await" in added:
            parent, current, tip = read_source(path)
            ready = r"pub\(crate\) fn mark_main_window_ready\([^)]*\)\s*\{(?:(?!\n\}).)*?MAIN_WINDOW_READY\.store\(true,"
            warm = "crate::commands::warm_window_preloader(app_warm).await"
            if ("commands::warm_window_preloader(app_warm).await" in parent and warm not in parent
                    and all(re.search(ready + r"(?:(?!\n\}).)*?" + re.escape(warm), code, re.S)
                            for code in (current, tip))
                    and all(reusable_preloader(code) and loading_routes(code)
                            for code in read_source(folder + "/commands.rs")[1:])):
                yield "preloader_ready"


def retained_details(additions, read_source):
    """Compare the affected element, its binding and the style at the end of the release."""
    for path, added in additions.items():
        folder, _, name = path.rpartition("/")
        if name == "KeyboardShortcutsModal.tsx" and "group-focus-within:scale-x-100" in added:
            old, current, tip = read_source(path)
            if ('type="search"' in old and "focus:border-" in old and not shortcut_search_line(old)
                    and shortcut_search_line(current) and shortcut_search_line(tip)):
                yield "shortcut_search_line"
        elif name == "TrayIconService.cs" and 'CreatePathIcon("M 6 3 H 18' in added:
            if tuple(map(tray_website_icon, read_source(path))) == ("globe", "diamond", "diamond"):
                yield "website_diamond"
        elif name == "TrayPinAnimation.tsx" and 'className="tray-pin-anim-source-icon"' in added:
            old, current, tip = read_source(path)
            if ("tray-pin-anim-source-ghost" not in old or "tray-pin-anim-source-icon" in old
                    or "src={iconSrc}" not in old):
                continue
            image = r'<div className="tray-pin-anim-source-icon">\s*<img src=\{iconSrc\}[^>]*tray-pin-anim-app-img'
            if not all(re.search(image, code) and code.count("src={iconSrc}") >= 2 for code in (current, tip)):
                continue
            css = read_source(folder + "/TrayPinAnimation.css")
            if all(re.search(r"\.tray-pin-anim-source-icon\s*\{[^}]*animation:\s*tray-pin-source-icon\b", code)
                   and re.search(r"@keyframes tray-pin-source-icon\s*\{\s*0%,\s*33%\s*\{\s*opacity: 1;", code)
                   for code in css[1:]):
                yield "pin_origin_icon"


def retained_styles(additions, read_source):
    """Follow the DOM class binding even when the CSS existed before the commit."""
    def declaration(css, selector, property_name):
        value = ""
        for group, block in re.findall(r"([^{}]+)\{([^{}]*)\}", re.sub(r"/\*.*?\*/", "", css, flags=re.S)):
            if selector in [item.strip() for item in group.split(",")]:
                for line in block.split(";"):
                    name, _, content = line.partition(":")
                    if name.strip() == property_name:
                        value = content.strip()
        return value

    for path, added in additions.items():
        folder, _, name = path.rpartition("/")
        if name == "index.css" and "font-size: 13px;" in added:
            sizes = [declaration(css, ".theme-card", "font-size") for css in read_source(path)]
            if sizes != ["12px", "13px", "13px"]:
                continue
            settings = read_source(folder + "/components/SettingsModal.tsx")
            if all(re.search(r'theme-card [^\n]*settings\.theme === id[^<]*<ThemePreview[^<]*<strong>\{label\}</strong>',
                             code) for code in settings) and all(
                    not declaration(css, selector, "font-size")
                    for css in read_source(path) for selector in (".theme-card strong", ".theme-card.on strong")):
                yield "theme_labels"
        elif name == "tray-menu.js" and "def.donate ? ' item-donate'" in added:
            before, current, tip = read_source(path)
            link = "def.donate ? ' item-donate'"
            heart = "action: 'help-donate', icon: 'heart', label: t('donate'), donate: true"
            if link in before or heart not in before or "item-donate" in before:
                continue
            if not all(heart in src and "ico.className = 'item-ico'" in src
                       and any("btn.className =" in line and link in line for line in src.splitlines())
                       for src in (current, tip)):
                continue
            if all(declaration(css, ".item-donate .item-ico", "color") == "#f87171"
                   and declaration(css, ".item.item-donate:hover .item-ico", "color") == "#ef4444"
                   for css in read_source(folder + "/tray-menu.css")):
                yield "donate_color"
        elif name == "index.css" and '[data-surface="light"] [data-app-card="true"]' in added:
            selector = '[data-surface="light"] [data-app-card="true"]'
            before, current, tip = read_source(path)
            if not before or selector in before:
                continue
            if not all('data-app-card="true"' in ui and "document.documentElement.dataset.surface = surfaceTheme;" in ui
                       and "handleLaunchApp(app)" in ui for ui in read_source(folder + "/App.tsx")):
                continue
            if all(declaration(css, selector, "box-shadow") == "0 1px 2px rgb(31 41 51 / 0.06), 0 4px 12px rgb(31 41 51 / 0.08)"
                   and declaration(css, selector + ":hover", "box-shadow") ==
                   "0 2px 6px rgb(31 41 51 / 0.08), 0 8px 20px rgb(31 41 51 / 0.10)"
                   for css in (current, tip)):
                yield "light_card_shadows"


def retained_controls(additions, read_source):
    """Match product controls in their event handlers, not just their labels."""
    def control(path, marker, pattern):
        if marker not in additions.get(path, ""):
            return False
        parent, current, tip = read_source(path)
        return (bool(parent) and not re.search(pattern, parent)
                and all(re.search(pattern, code) for code in (current, tip)))

    for path in additions:
        directory, _, name = path.rpartition("/")
        if name == "MainWindow.cs" and control(
                path, "case Keys.E when e.Control:",
                r"case Keys\.E when e\.Control:\s*ExtractActiveDocumentPages\(_viewer\.FirstVisiblePage\);\s*e\.Handled = true;"):
            label = 'Entry("extract-pages", Strings.Get("ExtractPages"), "Ctrl+E")'
            sheet = directory + "/Controls/KeyboardShortcutsSheet.cs"
            if (label in additions.get(sheet, "") and all(label in src for src in read_source(sheet)[1:])
                    and all("new ExtractPagesDialog(" in src for src in read_source(path))
                    and all('InputGestureText = "Ctrl+E"' in src for src in read_source(path)[1:])):
                yield "extract_shortcut"
        elif name == "ZoomBanner.cs" and control(
                path, "var maxPercentW =", r'var maxPercentW = MeasureSingleLine\(Strings.Format\("ZoomPercent", 888\)'):
            anchors = ("_fadeInTimer.Tick +=", "_fadeInTimer.Start();", "_fadeInStep++;",
                       "SetAlpha((byte)Math.Clamp(alpha, 0, 255));", "iconGap + maxPercentW",
                       " + maxBadgeW;", "Math.Clamp(padX * 2 + rowContentW")
            if all(all(token in src for token in anchors) for src in read_source(path)[1:]):
                yield "zoom_banner"
        elif name == "AboutView.xaml.cs" and control(
                path, 'UpdateStatusTitle.Text = Strings.T("UpToDateHeadline");',
                r'SetBannerStyle\("SuccessSoftBrush",[^;]+"M 5 13 L 10 18 L 19 7"\);\s*'
                r'UpdateStatusTitle.Text = Strings.T\("UpToDateHeadline"\);\s*SetDetail\(Strings.T\("UpToDate",'):
            if 'Strings.T("UpToDateHeadline")' in read_source(path)[0]:
                yield "update_success"
        elif name == "App.Lifecycle.cs" and control(
                path, "Helpers.WindowIconKind.About,",
                r"splash = WindowStartupSplash\.Show\([^;]+Helpers\.WindowIconKind\.About,[^;]+;"
                r"[^{}]*\}\s*catch[^{}]*\{[^{}]*\}\s*ShowAboutWindow\(\);"
                r"[\s\S]{0,600}?finally\s*\{\s*try\s*\{\s*splash\?\.Dispose\(\);"):
            if "ShowAboutWindow();" in read_source(path)[0]:
                yield "about_loading"
        elif name == "ShortcutsModal.tsx" and control(
                path, 'className="search-underline"',
                r'<div className="[^"]*\bsearch-wrap\b[^"]*"[^>]*>(?:(?!</div>)[\s\S])*?<input\b'
                r'(?:(?!</div>)[\s\S])*?<span className="search-underline"'):
            style = directory.rsplit("/", 1)[0] + "/index.css"
            if ".search-wrap:focus-within .search-underline" in additions.get(style, ""):
                old, current, tip = read_source(style)
                if old and not search_focus_visible(old) and all(map(search_focus_visible, (current, tip))):
                    yield "shortcut_focus"


def visible_outcomes(blocks, read_source, asset_present):
    """Follow UI changes from the trigger through the rendered control in both trees."""
    additions = {path: "\n".join(line[1:] for line in body.splitlines() if line.startswith("+"))
                 for path, body in blocks}

    def survives(path, *tokens):
        return all(code and all(token in code for token in tokens) for code in read_source(path)[1:])

    def changed(path, token):
        return (token in additions.get(path, "") and token not in read_source(path)[0]
                and survives(path, token))

    def focus_line(path, wrapper, underline):
        element = f'className="{underline}"'
        if not changed(path, element):
            return False
        style = path
        if path.endswith("/AppLockScreen.tsx") or underline == "search-underline":
            style = path.rsplit("/components/", 1)[0] + "/index.css"
        selector = f".{wrapper}:focus-within .{underline}"
        if not changed(style, selector):
            return False
        field = re.compile(fr'<div className="{wrapper}\b[^"]*"[^>]*>((?:(?!</div>)[\s\S])*?)</div>')
        for source in read_source(path)[1:]:
            if not any("<input" in group and "<span " + element in group for group in field.findall(source)):
                return False
        for css in read_source(style)[1:]:
            css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
            base = re.search(r"\." + underline + r"\s*\{([^{}]*)\}", css)
            focus = re.search(re.escape(selector) + r"\s*\{([^{}]*)\}", css)
            if not (base and focus and "opacity: 0" in base[1] and "height: 2px" in base[1]
                    and "opacity: 1" in focus[1] and "scaleX(1)" in focus[1]):
                return False
        return True

    def ten_colors(path, sheet):
        if not changed(sheet, "grid-template-columns: repeat(10, 36px);"):
            return False

        def seeds(code):
            preset = re.search(r"const PRESETS = \[(.*?)\];", code, re.S)
            return re.findall(r'seed:\s*"(#[\da-fA-F]{6})"', preset[1]) if preset else []

        old, current, tip = read_source(path)
        colors = seeds(current), seeds(tip)
        if len(seeds(old)) != 11 or any(len(items) != 10 or len(set(map(str.lower, items))) != 10 for items in colors):
            return False
        for cols, css in zip((6, 10, 10), read_source(sheet)):
            rule = re.search(r"\.tint-grid\s*\{([^{}]*)\}", css)
            if not rule or f"grid-template-columns: repeat({cols}, 36px);" not in rule[1]:
                return False
        directory = sheet.rsplit("/", 1)[0]
        return (survives(path, "window.CCTint = { PRESETS")
                and survives(directory + "/app.js", 'getElementById("tint-grid")', "window.CCTint.PRESETS.forEach(",
                             "container.appendChild(sw);", "window.CCTint.normalizeSeed(p.seed)")
                and survives(directory + "/index.html", 'class="tint-grid" id="tint-grid"'))

    notes = []
    notes.extend(retained_controls(additions, read_source))
    notes.extend(retained_interactions(additions, read_source))
    notes.extend(retained_styles(additions, read_source))
    notes.extend(retained_details(additions, read_source))
    notes.extend(retained_menu_and_settings_changes(additions, read_source))
    notes.extend(retained_draft_hints(additions, read_source))
    for path, body in additions.items():
        folder, _, name = path.rpartition("/")
        if name == "MainWindow.cs" and changed(path, "ShowHudStatus(hudText, hudIcon);"):
            if not survives(path, "UpdateStatus(statusMessage);"):
                continue
            if all(changed(path, f'hudText: Strings.Format("Page{action}Hud"')
                   for action in ("Rotated", "Deleted", "Reordered")):
                notes.append("page_feedback")
        elif name in ("LockScreen.tsx", "AppLockScreen.tsx"):
            if focus_line(path, "lock-field", "lock-underline") or focus_line(path, "login-field", "search-underline"):
                notes.append("login_underline")
        elif name == "CyberBot.tsx" and changed(path, "avatar.animate(frames, 400)"):
            if (survives(path, "cyberBotTeleportFrames(previous, previousPlacement.current)",
                         "idleAway || reducedMotion) return", "if (!frames) return")
                    and survives(folder + "/cyberBotMotion.ts", "from.settingsVisible === to.settingsVisible",
                                 "from.hidden || to.hidden) return null")):
                notes.append("settings_motion")
        elif name == "ProcessActions.cs" and changed(
                path, "if (IsProtectedProcess(pid)) return ProtectedSystemUnavailable();"):
            status = "ProcessProtectedSystemUnavailable"
            ui = folder.rsplit(".Core/", 1)[0] + ".UI/MainWindow.ProcessCommands.cs"
            if (changed(ui, f'SetStatus(Strings.T("{status}"));')
                    and survives(ui, "ProcessCommandPolicy.IsProtectedSystemProcess(process)")
                    and survives(path, "ProcessProtection.IsProtected(pid", "EngineErrorCodes.ProtectedSystemUnavailable")):
                notes.append("protected_status")
        elif name == "SettingsWindow.Appearance.cs" and changed(
                path, "var singleColumn = width < HotkeysTwoColumnMinWidth;"):
            ui = folder.rsplit("/", 1)[0]
            if (survives(path, "HotkeysColumnsGrid.ActualWidth", "if (singleColumn)", "HotkeysTwoColumnMinWidth = 800;",
                         "Grid.SetRow(GlobalShortcutsSection, 0)", "Grid.SetRow(AnnotationShortcutsSection, 1)",
                         "Grid.SetRow(EditorShortcutsSection, 2)", "Grid.SetColumn(EditorShortcutsSection, 0)",
                         "Grid.SetColumn(AnnotationShortcutsSection, 0)", "Grid.SetColumn(AnnotationShortcutsSection, 2)")
                    and survives(ui + "/SettingsWindow.xaml.cs", "HotkeysColumnsGrid.SizeChanged +=",
                                 "UpdateHotkeysColumnsLayout();")
                    and survives(ui + "/SettingsWindow.xaml", 'x:Name="HotkeysColumnsGrid"')):
                notes.append("shortcut_columns")
        elif name == "tint.js" and "seed:" in body and ten_colors(path, folder.rsplit("/", 1)[0] + "/main/app.css"):
            notes.append("tint_row")
        elif asset_present and name == "TrayMenuForm.cs" and changed(path, "g.DrawImage(_suiteBrandLogo, gemRect)"):
            ui = folder.rsplit("/", 1)[0]
            if (survives(path, '_suiteBrandLogo = TrayMenuChrome.LoadEmbeddedImage("Assets.cybergems-logo.png")',
                         "if (_suiteBrandLogo is not null)", "assembly.GetManifestResourceStream(name)",
                         "IconKind.Gem, gemRect")
                    and survives(ui + "/" + ui.split("/")[-1] + ".csproj",
                                  r'EmbeddedResource Include="Assets\cybergems-logo.png"')
                    and asset_present(ui + "/Assets/cybergems-logo.png")):
                notes.append("tray_logo")
        elif asset_present and name == "TrayMenu.tsx" and changed(path, "src={cybergemsLogoSvg}"):
            if (survives(path, 'className="tray-brand-mark"', "img.src = cybergemsLogoPng",
                         "import cybergemsLogoSvg from '../../../resources/cybergems-logo.svg'",
                         "import cybergemsLogoPng from '../../../resources/cybergems-logo.png'")
                    and all(asset_present(f"resources/cybergems-logo.{ext}") for ext in ("svg", "png"))):
                notes.append("tray_logo")
    return list(dict.fromkeys(notes))


def partial_outcomes(patch: str, read_source=None, asset_present=None) -> list[str]:
    """Keep legacy code anchors isolated from CSS and compare transitions in product files."""
    product = [(path, block) for path, block in re.findall(
        r"^diff --git a/([^\n]+?) b/[^\n]*\n(.*?)(?=^diff --git |\Z)", patch, re.M | re.S)
        if not support_path(path)]
    blocks = [(path, block) for path, block in product
              if path.endswith((".cs", ".ts", ".tsx", ".rs", ".js", ".css"))]
    added = "\n".join(line[1:] for path, block in blocks if not path.endswith(".css")
                      for line in block.splitlines() if line.startswith("+") and not line.startswith("+++ "))
    outcomes = [key for key, anchors in PARTIAL_OUTCOMES.items() if all(anchor in added for anchor in anchors)]
    if read_source:
        outcomes.extend(transition_outcomes(blocks, read_source))
        outcomes.extend(replacement_outcomes(blocks, read_source))
        # Keep markup out of the generic added-code matchers.
        controls = blocks + [(path, body) for path, body in product if path.endswith(".xaml")]
        outcomes.extend(visible_outcomes(controls, read_source, asset_present))
        if any(path.endswith(("/en.json", "/es.json")) for path, _ in product):
            outcomes.extend(localized_outcomes(product, read_source))
    return outcomes


def source_versions(repo, sha, tip, path):
    """Read immutable Git trees only for candidates with all the required added lines."""
    versions = []
    for revision in (sha + "^", sha, tip):
        if not git(repo, "ls-tree", revision, "--", path):
            versions.append("")
        else:
            versions.append(git(repo, "show", f"{revision}:{path}"))
    return tuple(versions)


def enrich_commits(repo: Path, commits: list[dict], paths: dict, tip: str) -> None:
    """Batch product patches, including tests, without publishing code or commit bodies."""
    candidates = {c["sha"]: c for c in commits if c["kind"] not in ("maintenance", "docs", "tests")}
    if not candidates:
        return
    patches = git(repo, "log", "--no-walk=unsorted", "--stdin", "--format=%x00%H%x00",
                  "--no-ext-diff", "--no-textconv", "--no-renames", "-U0", "-p", "--",
                  "*.cs", "*.xaml", "*.csproj", "*.js", "*.jsx", "*.ts", "*.tsx", "*.css", "*.html",
                  "*.rs", "*.cpp", "*.h", "*.py", "*.mjs", "*.vue", "*.svelte", "*.ps1", "*.iss",
                  "*/Locales/en.json", "*/Locales/es.json", "*/locales/*.json", "*/i18n/identical-values.json",
                  stdin_text="\n".join(candidates)+"\n")
    parts = patches.split("\0")
    for sha, patch in zip(parts[1::2], parts[2::2]):
        commit = candidates[sha]
        refine_change(commit, patch)
        if commit["impact"] == "user" and commit["kind"] not in ("security", "breaking"):
            signal = draft_signal(paths[sha], patch, commit["subject"])
            if signal:
                commit["draft_signal"] = signal
            else:
                sources = {}

                def read_source(path):
                    if path not in sources:
                        sources[path] = source_versions(repo, sha, tip, path)
                    return sources[path]

                def asset_present(path):
                    for revision in (sha, tip):
                        entry = git(repo, "ls-tree", "-l", revision, "--", path).split()
                        if len(entry) < 4 or entry[:2] != ["100644", "blob"] or int(entry[3]) <= 0:
                            return False
                    return True

                suggestions = partial_outcomes(patch, read_source, asset_present)
                if suggestions:
                    commit["partial_outcomes"] = suggestions
    for commit in candidates.values():
        files = paths[commit["sha"]]
        if commit["impact"] == "user" and commit["kind"] not in ("security", "breaking"):
            if not files:
                commit["draft_signal"] = "empty"
            elif all(support_path(f) for f in files):
                commit["draft_signal"] = "support"
        commit["review"] = commit["kind"] in ("breaking", "other", "security")
        if commit["review"] and "reason" not in commit:
            commit["reason"] = {"breaking": "contract", "security": "security"}.get(commit["kind"], "ambiguous")


def suggest_version(tag: str, commits: list[dict], stale: bool) -> str | None:
    """Only propose a stable successor for an unambiguous release base."""
    match = re.fullmatch(r"(v?)(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:\+[\w.-]+)?", tag)
    if not match or stale or not commits:
        return None
    major, minor, patch = map(int, match.groups()[1:])
    kinds = {commit["kind"] for commit in commits if commit.get("impact", "user") == "user"}
    if "breaking" in kinds:
        if major:
            major, minor, patch = major + 1, 0, 0
        else:
            minor, patch = minor + 1, 0
    elif "feature" in kinds:
        minor, patch = minor + 1, 0
    elif kinds & {"fix", "security", "improvement"}:
        patch += 1
    else:
        return None
    return f"{match[1]}{major}.{minor}.{patch}"


def history_point(report: dict) -> dict:
    return {
        "at": report["generated_at"],
        "totals": {app["app"]: app["total"] for app in report["apps"]},
    }


def publish_report(fresh: dict, output: Path) -> None:
    """Seed from published Git snapshots once, then retain 180 days of observations."""
    if fresh["errors"]:
        raise RuntimeError(f"Partial dashboard: {fresh['errors']}")
    previous = json.loads(output.read_text(encoding="utf-8")) if output.exists() else {}
    history = previous.pop("history", [])
    if not history and previous:
        repo = output.parents[1]
        revisions = git(repo, "log", "--first-parent", "-180", "--format=%H", "--", "docs/data.json")
        for revision in reversed(revisions.splitlines()):
            snapshot = json.loads(git(repo, "show", f"{revision}:docs/data.json"))
            if snapshot.get("generated_at") and not snapshot.get("errors"):
                history.append(history_point(snapshot))
    if previous and not previous.get("errors"):
        history.append(history_point(previous))
    if previous and all(fresh.get(k) == previous.get(k) for k in ("apps", "errors", "fetched")):
        fresh = previous
    history.append(history_point(fresh))
    cutoff = datetime.fromisoformat(fresh["generated_at"]).timestamp() - 180 * 86400
    points = {item["at"]: item for item in history if datetime.fromisoformat(item["at"]).timestamp() >= cutoff}
    published = {app["app"] for app in fresh["apps"]}
    for point in points.values():
        point["totals"] = {name: n for name, n in point["totals"].items() if name in published}
    fresh["history"] = sorted(points.values(), key=lambda item: datetime.fromisoformat(item["at"]))
    output.write_text(json.dumps(fresh, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def collect_app(repo: Path, fetch: bool) -> dict:
    if fetch:
        git(repo, "fetch", "origin", "--tags", "--prune", "-q", check=False)

    branch = default_branch(repo)
    ref = f"origin/{branch}"
    tag = git(repo, "describe", "--tags", "--abbrev=0", ref, check=False)
    has_tag = bool(tag)
    range_ref = f"{tag}..{ref}" if has_tag else ref

    # `git describe` silently falls back to the previous reachable tag. When the
    # newest release tag is not an ancestor of the branch (for example a tag left
    # on a release-branch commit that was re-created before the merge), the
    # backlog would span an already published release. Flag that explicitly.
    tags = [
        name
        for name in git(repo, "tag", "--sort=-v:refname", check=False).splitlines()
        if name[:1] == "v" and name[1:2].isdigit()
    ]
    latest_tag = tags[0] if tags else ""
    latest_tag_reachable = bool(latest_tag) and git_ok(
        repo, "merge-base", "--is-ancestor", latest_tag, ref
    )
    stale_tag = bool(latest_tag) and not latest_tag_reachable

    merges = int(git(repo, "rev-list", "--count", "--merges", range_ref))
    # Keep only the subject and the presence of a breaking trailer in the public report.
    log = git(
        repo, "log", "--no-merges", "--date=short",
        "--pretty=format:%H%x09%ad%x09%s%x09%(trailers:key=BREAKING-CHANGE,valueonly,separator=%x20)%x09%B%x00",
        range_ref,
    )
    paths, history = changed_paths(repo, range_ref)
    commits = []
    for record in log.split("\0"):
        if not record.strip():
            continue
        sha, day, subject, trailer, message = record.lstrip("\n").split("\t", 4)
        breaking = trailer.strip() or re.search(r"^BREAKING CHANGE:", message, re.M)
        kind, impact = classify_change(subject, bool(breaking), paths[sha])
        commits.append({
            "sha": sha, "date": day, "subject": subject,
            "impact": impact, "kind": kind, "review": kind in ("other", "security", "breaking"),
        })
    enrich_commits(repo, commits, paths, ref)
    mark_cancellations(repo, commits, paths, history)
    dates = [commit["date"] for commit in commits]
    impacts = [commit["impact"] for commit in commits]
    counts = {key: impacts.count(key) for key in ("user", "internal", "noise")}

    today = datetime.now().astimezone().date()
    tag_date = (
        git(repo, "log", "-1", "--format=%ad", "--date=short", tag, check=False)
        if has_tag
        else ""
    )
    tag_days = (today - date.fromisoformat(tag_date)).days if tag_date else None
    oldest_days = (today - date.fromisoformat(min(dates))).days if dates else None

    return {
        "app": repo.name,
        "url": f"https://github.com/CyberGems/{repo.name}",
        "branch": branch,
        "since": tag or "(sin tag)",
        "has_tag": has_tag,
        "latest_tag": latest_tag,
        "latest_tag_reachable": latest_tag_reachable,
        "stale_tag": stale_tag,
        "total": len(commits),
        "merges": merges,
        "github_total": len(commits) + merges,
        "commits": commits,
        "suggested_version": suggest_version(tag, commits, stale_tag),
        "review_count": sum(c["review"] for c in commits),
        "security_count": sum(c["kind"] == "security" for c in commits),
        "user": counts["user"],
        "internal": counts["internal"],
        "noise": counts["noise"],
        "tag_date": tag_date,
        "tag_days": tag_days,
        "oldest_days": oldest_days,
        "range": f"{min(dates)} - {max(dates)}" if dates else "-",
    }


def build_report(root: Path, fetch: bool = True, excluded: tuple[str, ...] = ()) -> dict:
    apps = []
    errors = []
    for repo in app_repos(root, excluded):
        try:
            apps.append(collect_app(repo, fetch))
        except Exception as exc:  # keep the rest of the dashboard usable
            errors.append(str(exc))
    apps.sort(key=lambda item: (-item["total"], item["app"]))
    return {
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "root": str(root),
        "fetched": fetch,
        "apps": apps,
        "errors": errors,
    }


def render_html(report: dict | None = None, web: bool = False) -> str:
    if web or report is None:
        payload = "null"
    else:
        payload = json.dumps(report, ensure_ascii=False, indent=2).replace("</", "<\\/")
    robots = '<meta name="robots" content="noindex, nofollow">' if web else ""
    draft = (SCRIPTS / "release_draft.js").read_text(encoding="utf-8")
    template = HTML_TEMPLATE.replace("__DRAFT_ENGINE__", draft.rstrip()).replace(
        "__DRAFT_LABELS__", json.dumps(HIGHLIGHT_GROUPS, ensure_ascii=False)
    )
    if not web:
        import base64

        icons = Path(__file__).resolve().parents[1] / "docs" / "icons"
        for icon in sorted(icons.glob("*.png")):
            image = "data:image/png;base64," + base64.b64encode(icon.read_bytes()).decode()
            if icon.name == "favicon.png":
                template = template.replace("icons/favicon.png", image)
            else:
                template = template.replace(
                    "/* embedded-icons */", f"'{icon.stem}':'{image}',/* embedded-icons */"
                )
    return (
        template.replace("__REPORT_JSON__", payload)
        .replace("__ROBOTS_META__", robots)
    )


def write_snapshot(report: dict, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_html(report), encoding="utf-8")
    visible = [app for app in report["apps"] if app["total"] >= 10]
    total = sum(app["total"] for app in visible)
    print(f"Apps shown with current filters: {len(visible)}")
    print(f"Pending commits in shown apps: {total}")
    print(f"Dashboard written to {out}")
    if report["errors"]:
        print("Repos with errors:")
        for error in report["errors"]:
            print(f"  - {error}")


class DashboardHandler(BaseHTTPRequestHandler):
    server_version = "CyberGemsReleaseDashboard/1.0"

    def log_message(self, fmt: str, *args: object) -> None:
        return

    def _send(self, status: int, body: str, content_type: str) -> None:
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/api/report":
            fetch = "0" not in parse_qs(parsed.query).get("fetch", ["1"])
            try:
                report = build_report(self.server.root, fetch)
            except Exception as exc:
                self._send(500, json.dumps({"error": str(exc)}), "application/json")
                return
            self.server.cached_report = report
            self._send(200, json.dumps(report, ensure_ascii=False), "application/json")
            return
        if parsed.path in ("/", "/index.html"):
            self._send(200, render_html(self.server.cached_report), "text/html")
            return
        self._send(404, "Not found", "text/plain")


def serve(root: Path, port: int, open_browser: bool) -> None:
    report = build_report(root, True)
    server = ThreadingHTTPServer(("127.0.0.1", port), DashboardHandler)
    server.root = root
    server.cached_report = report
    url = f"http://127.0.0.1:{port}/"
    print(f"Release backlog dashboard: {url}")
    print("Press Ctrl+C to stop.")
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT, help="workspace root")
    parser.add_argument(
        "--out",
        type=Path,
        default=ROOT / ".workbuddy-ai" / "release-backlog.html",
        help="HTML snapshot path (default: private workspace data)",
    )
    parser.add_argument("--no-fetch", action="store_true", help="skip git fetch")
    parser.add_argument(
        "--exclude", action="append", default=[], help="skip a repository by name (repeatable)"
    )
    parser.add_argument("--json-out", type=Path, help="write the report as JSON")
    parser.add_argument("--web-html-out", type=Path, help="write a page that loads data.json")
    parser.add_argument("--serve", action="store_true", help="run a local live dashboard")
    parser.add_argument("--port", type=int, default=8765, help="local port for --serve")
    parser.add_argument("--publish-data", type=Path, help="update the Pages report with historical totals")
    parser.add_argument("--open", action="store_true", help="open the browser with --serve")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    root = args.root.resolve()
    if args.serve:
        serve(root, args.port, args.open)
        return 0

    report = build_report(root, fetch=not args.no_fetch, excluded=tuple(args.exclude))
    if args.publish_data:
        publish_report(report, args.publish_data)
    if args.json_out or args.web_html_out or args.publish_data:
        if args.json_out:
            json_out = args.json_out.resolve()
            json_out.parent.mkdir(parents=True, exist_ok=True)
            json_out.write_text(
                json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            print(f"JSON written to {json_out}")
        if args.web_html_out:
            html_out = args.web_html_out.resolve()
            html_out.parent.mkdir(parents=True, exist_ok=True)
            html_out.write_text(render_html(web=True), encoding="utf-8")
            print(f"Web page written to {html_out}")
        print(f"Apps: {len(report['apps'])} | errors: {len(report['errors'])}")
        return 0

    write_snapshot(report, args.out.resolve())
    return 0


HTML_TEMPLATE = r"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
__ROBOTS_META__
<link rel="icon" href="icons/favicon.png">
<title>CyberGems · Release backlog</title>
<style>
  :root {
    color-scheme: dark;
    --bg: #101216;
    --panel: #171a20;
    --panel-2: #1d212a;
    --line: #2b303b;
    --text: #e6e9ef;
    --muted: #9aa3b2;
    --accent: #80e4f0;
    --accent-2: #ba68c8;
    --user: #68ddec;
    --internal: #fdd663;
    --noise: #7e848f;
    --ok: #81c995;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    padding: 28px;
    background: var(--bg);
    color: var(--text);
    font: 14px/1.5 "Segoe UI", system-ui, sans-serif;
  }
  .wrap { max-width: 1560px; margin: 0 auto; }
  header { display: flex; flex-wrap: wrap; align-items: end; gap: 12px; justify-content: space-between; }
  h1 { margin: 0; font-size: 1.6rem; letter-spacing: .2px; }
  h1 span { color: var(--accent); }
  .sub { color: var(--muted); font-size: .85rem; }
  .cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; margin: 22px 0; }
  .card { background: var(--panel); border: 1px solid var(--line); border-radius: 10px; padding: 14px 16px; }
  .card b { display: block; font-size: 1.5rem; color: var(--accent); }
  .card small { color: var(--muted); }
  .impact { background: var(--panel); border: 1px solid var(--line); border-radius: 10px;
            padding: 12px 14px; margin: -8px 0 16px; }
  .impact-head { display: flex; justify-content: space-between; color: var(--muted); font-size: .8rem; }
  .impact-bar { display: flex; height: 10px; border-radius: 6px; overflow: hidden;
                background: var(--panel-2); margin: 8px 0 6px; }
  .impact-bar i { display: block; height: 100%; }
  .impact-bar .u { background: var(--user); }
  .impact-bar .i { background: var(--internal); }
  .impact-bar .n { background: var(--noise); }
  .impact-legend { display: flex; flex-wrap: wrap; gap: 14px; font-size: .8rem; color: var(--muted); }
  .impact-legend b { color: var(--text); font-variant-numeric: tabular-nums; }
  .age { color: var(--muted); font-size: .85rem; white-space: nowrap; }
  .age b { color: var(--text); font-variant-numeric: tabular-nums; }
  .controls { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; background: var(--panel);
              border: 1px solid var(--line); border-radius: 10px; padding: 12px 14px; margin-bottom: 16px; }
  .controls label { display: inline-flex; align-items: center; gap: 7px; color: var(--muted); }
  input[type="search"], input[type="number"] { background: var(--panel-2); color: var(--text);
    border: 1px solid var(--line); border-radius: 6px; padding: 7px 9px; }
  input[type="search"] { min-width: 210px; }
  button { background: var(--accent); color: #0c1114; border: 0; border-radius: 6px;
           padding: 8px 13px; font-weight: 600; cursor: pointer; }
  button.secondary { background: var(--panel-2); color: var(--text); border: 1px solid var(--line); }
  table { width: 100%; border-collapse: collapse; background: var(--panel);
          border: 1px solid var(--line); border-radius: 10px; overflow: hidden; }
  th, td { padding: 10px 12px; text-align: left; border-bottom: 1px solid var(--line); }
  th { color: var(--muted); font-weight: 600; cursor: pointer; user-select: none; white-space: nowrap; }
  th:hover { color: var(--accent); }
  tr:last-child td { border-bottom: 0; }
  td.num { text-align: right; font-variant-numeric: tabular-nums; }
  td a { color: inherit; text-decoration: none; border-bottom: 1px solid transparent; }
  td a:hover, td a:focus-visible { color: var(--accent); border-bottom-color: var(--accent); }
  .bar { display: flex; height: 4px; border-radius: 4px; overflow: hidden; background: var(--panel-2); }
  .bar i { display: block; height: 100%; }
  .bar .u { background: var(--user); }
  .bar .i { background: var(--internal); }
  .bar .n { background: var(--noise); }
  .pill { display: inline-block; padding: 1px 7px; border-radius: 999px; font-size: .75rem;
          background: var(--panel-2); color: var(--muted); }
  .warn { color: var(--internal); }
  footer { color: var(--muted); font-size: .8rem; margin-top: 18px; }
  footer code { color: var(--accent); }


  .impact-legend span::before { content:""; display:inline-block; width:9px; height:9px; border-radius:50%; margin-right:6px; background:var(--user) }
  .impact-legend span:nth-child(2)::before { background:var(--internal) }
  .impact-legend span:last-child::before { background:var(--noise) }
  table { overflow:visible }
  th { position:sticky; top:0; background:var(--panel); z-index:2 }
  th button { background:transparent; color:inherit; padding:6px 0 }
  th button:hover { background:transparent; color:var(--accent) }
  th[aria-sort] button { color:var(--accent) }
  td img { vertical-align:middle; margin-right:8px }
  select { background:var(--panel); color:inherit; padding:8px; border:1px solid var(--line); border-radius:6px }
  .high { color:#ff968a } .medium { color:#ffc078 } .moderate { color:#f4df87 } .low { color:#82dfb6 }
  #summary { margin:16px 0; color:var(--muted) }
  td:first-child { white-space:nowrap }
  td:nth-child(6) a { color:var(--accent); font-weight:600 }
  @media(max-width:1250px) {
    body { padding:12px }
    table,tbody { display:block }
    thead { display:block; position:sticky; top:0; z-index:3; background:var(--panel) }
    thead tr { display:flex; flex-wrap:wrap }
    thead th { position:static; padding:2px 6px }
    tbody tr { display:grid; grid-template-columns:repeat(auto-fit,minmax(145px,1fr)); margin-bottom:14px; background:var(--panel) }
    tbody td,tbody td.num { text-align:left; white-space:normal; padding:8px; overflow-wrap:anywhere }
    td::before { display:block; content:attr(data-label); color:var(--muted); font-size:.78rem }
    .controls label, header { flex-wrap:wrap }
    input[type=search] { min-width:0; max-width:100% }
    .cards { grid-template-columns:repeat(2,minmax(0,1fr)) }
    .card b { font-size:1.15rem; overflow-wrap:anywhere }
  }
  #trend { margin-bottom:16px }
  #trend select { max-width:100% }
  #chart { display:flex; gap:3px; height:130px; align-items:end; overflow-x:auto }
  #chart button { flex:1; min-width:6px; padding:0; border-radius:3px 3px 0 0; background:var(--accent) }
  #chart button:hover, #chart button:focus-visible { background:var(--internal) }
  #chart button[aria-pressed=true] { background:var(--internal) }
  #trend-note { margin-top:10px; color:var(--muted) }
  #rows .expanded { display:table-row }
  #rows .expanded[hidden] { display:none }
  @media(max-width:1250px) { #rows .expanded { display:block } }
  .commit-list { max-height:340px; overflow:auto; padding:0; list-style:none }
  .commit-list li[hidden] { display:none }
  .commit-list li { border-top:1px solid var(--line); padding:9px 0; overflow-wrap:anywhere }
  .commit-list small { display:block; color:var(--muted) }
  .expanded td { padding:12px 18px; background:var(--panel-2) }
  .expanded td::before { display:none }
  .expanded td:first-child { white-space:normal }
  #axis { display:flex; justify-content:space-between; gap:8px; color:var(--muted); font-size:.82rem }
  #axis span:last-child { text-align:right }
  .metric { background:transparent; color:var(--accent); padding:4px 8px; text-decoration:underline; font-size:1rem }
  .metric:hover { background:var(--panel-2) }
  .comparison, .basis { display:block; color:var(--muted); font-size:.8rem; line-height:1.5 }
  .comparison a { color:var(--accent) }
  .basis { max-width:18em }
  .date-line { display:block; white-space:nowrap }
  .suggestion { display:block; color:var(--accent); font-size:.82rem }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>CyberGems <span>· Release backlog</span></h1>
      <div class="sub" id="generated">Cargando…</div>
    </div>
    <button id="lang" class="secondary">EN</button>
  </header>

  <section class="cards">
    <div class="card"><b id="k-apps">0</b><small>apps visibles</small></div>
    <div class="card"><b id="k-total">0</b><small>commits pendientes</small></div>
    <div class="card"><b id="k-user">0</b><small>visibles para usuario</small></div>
    <div class="card"><b id="k-top">-</b><small>mayor backlog</small></div>
  </section>

  <section class="impact">
    <div class="impact-head"><span>Distribución global del backlog</span><span id="impact-total">0 commits</span></div>
    <div class="impact-bar" role="img" aria-label="Distribución global del backlog">
      <i class="u" id="impact-u"></i><i class="i" id="impact-i"></i><i class="n" id="impact-n"></i>
    </div>
    <div class="impact-legend">
      <span>Usuario <b id="impact-u-label">0</b></span>
      <span>Interno <b id="impact-i-label">0</b></span>
      <span>Ruido <b id="impact-n-label">0</b></span>
    </div>
  </section>

  <div class="controls">
    <label>Mínimo de commits <input type="number" id="f-min" min="0" max="999" value="10" style="width:72px"></label>
    <label>Buscar <input type="search" id="f-q" placeholder="app, tag, rama…"></label>
    <button id="refresh">Actualizar datos</button>
    <label><span id="ageLabel"></span><input type="number" min="0" id="days" style="width:72px"></label>
    <label><span id="userLabel"></span><input type="number" min="0" id="visible" style="width:72px"></label>
    <label><input type="checkbox" id="warn"><span id="warnLabel"></span></label>
    <button class="secondary" id="reset"></button>
    <select id="scope"></select>
    <label><input type="checkbox" id="public-only"><span id="public-label"></span></label>
    <button id="markdown" class="secondary" disabled></button>
    <button id="json" class="secondary"></button>
  </div>
  <div id="summary" role="status"></div>
  <section class="impact" id="trend">
    <div class="controls">
      <strong id="trend-title"></strong>
      <select id="series"></select>
      <select id="period"></select>
    </div>
    <div id="chart"></div>
    <div id="axis"><span></span><span></span></div>
    <div id="trend-note" role="status"></div>
  </section>
  <details><summary id="settings"></summary>
    <div class="controls" id="levels"></div>
  </details>
  <p class="sub" id="policy"></p>
  <table>
    <thead>
      <tr>
        <th data-sort="app">App</th>
        <th data-sort="priority"></th>
        <th data-sort="branch">Rama</th>
        <th data-sort="since">Desde</th>
        <th data-sort="tag_days">Edad</th>
        <th data-sort="total" class="num">Commits</th>
        <th data-sort="user" class="num">Usuario</th>
        <th data-sort="internal" class="num">Interno</th>
        <th data-sort="noise" class="num">Ruido</th>
        <th data-sort="range">Rango</th>
        <th id="links"></th>
      </tr>
    </thead>
    <tbody id="rows"></tbody>
  </table>

  <footer>
    <div id="warnings"></div>
    <div id="storage"></div><div id="invalid" role="alert"></div><div id="errors"></div>
    <div>Clasificación sugerida por <code>check_release_notes.py</code> según el asunto del commit. Revisarla antes de redactar notas.</div>
    <div id="refresh-note">El botón Actualizar solo recalcula en modo servidor (<code>--serve</code>). En un archivo guardado, vuelve a ejecutar el script.</div>
  </footer>
</div>

<script type="application/json" id="report-data">__REPORT_JSON__</script>
<script>
(function () {
  const dataEl = document.getElementById('report-data');
  const embedded = JSON.parse(dataEl.textContent || 'null');
  const webMode = embedded === null;
  let report = embedded;
  let rows = embedded ? embedded.apps.slice() : [];
  let sortKey = 'total';
  let sortDir = -1;

  const $ = (id) => document.getElementById(id);
  const esc = (value) => String(value).replace(/[&<>"']/g, (c) => (
    ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'})[c]
  ));

  const icons = {/* embedded-icons */};
  let prefs = {};
  try { prefs = JSON.parse(localStorage.getItem('releaseDashboard') || '{}') || {}; }
  catch { /* Storage can be unavailable in local snapshots. */ }
  let en = prefs.lang === 'en';
  const t = (es, english) => en ? english : es;
  const fields = ['f-min','f-q','days','visible','warn','low','mid','high'];
  const defaults = ['10','','','',false,'10','25','40'];
  const headers = Array.from(document.querySelectorAll('th[data-sort]'));
  const labels = () => t(
    ['App','Prioridad','Rama','Última versión','Antigüedad','Commits sin fusiones','Usuario','Interno','Otros','Fechas','Enlaces'],
    ['App','Priority','Branch','Last version','Age','Non-merge commits','User','Internal','Other','Dates','Links']);
  const priorities = () => t(['Baja','Moderada','Media','Alta'],['Low','Moderate','Medium','High']);
  $('levels').innerHTML = ['low','mid','high'].map(id =>
    `<label><span id="${id}Label"></span><input id="${id}" type="number" min="1" required style="width:76px"></label>`).join('');
  function restore(values) {
    fields.forEach((id,index) => {
      const value = values[id] ?? defaults[index];
      if (id === 'warn') $(id).checked = value;
      else $(id).value = value;
    });
    sortKey = headers.some(h => h.dataset.sort === values.sortKey) ? values.sortKey : 'total';
    sortDir = values.sortDir === 1 ? 1 : -1;
  }
  restore(prefs);
  function save() {
    const state = {sortKey, sortDir, lang:document.documentElement.lang};
    for (const id of fields) state[id] = id === 'warn' ? $(id).checked : $(id).value;
    try { localStorage.setItem('releaseDashboard', JSON.stringify(state)); }
    catch { $('storage').textContent = t('Preferencias solo para esta sesión','Session preferences only'); }
  }
  function translate() {
    document.documentElement.lang = t('es','en');
    $('lang').textContent = t('EN','ES');
    document.querySelector('h1 span').textContent = t('· Cambios pendientes de publicación','· Release backlog');
    document.title = document.querySelector('h1').textContent;
    document.querySelectorAll('.card small').forEach((el,i) => el.textContent =
      t(['Aplicaciones','Commits sin fusiones','Cambios para el usuario','Más cambios pendientes'],
        ['Applications','Non-merge commits','User-facing changes','Most pending changes'])[i]);
    const legend = document.querySelectorAll('.impact-legend span');
    legend.forEach((el,i) => el.firstChild.textContent = labels()[6+i] + ' ');
    document.querySelector('.impact-head span').textContent = t('Distribución de la selección','Selected changes');
    const controls = document.querySelectorAll('.controls label');
    controls[0].firstChild.textContent = t('Mínimo sin fusiones ','Minimum non-merge commits ');
    controls[1].firstChild.textContent = t('Buscar ','Search ');
    $('f-q').placeholder = t('app, etiqueta, rama…','app, tag, branch…');
    $('ageLabel').textContent = t('Días mínimos del primer cambio','Minimum age of first change (days)');
    $('userLabel').textContent = t('Mínimo para el usuario','Minimum user-facing commits');
    $('warnLabel').textContent = t('Solo advertencias','Warnings only');
    $('settings').textContent = t('Prioridad por cambios para el usuario · mínimos','Priority by user-facing commits · minimums');
    ['low','mid','high'].forEach((id,i) => $(id+'Label').textContent = priorities()[i+1]);
    $('reset').textContent = t('Restablecer','Reset');
    $('refresh').textContent = t('Recargar datos','Reload data');
    $('json').textContent = t('Descargar JSON','Download JSON');
    $('public-label').textContent = t('Markdown · Solo cambios para el usuario','Markdown · User-facing changes only');
    const scope = $('scope').value || 'filtered';
    $('scope').setAttribute('aria-label', t('Exportar','Export'));
    $('scope').innerHTML = `<option value="filtered">${t('Selección','Selection')}</option><option value="all">${t('Todo','All')}</option>`;
    $('scope').value = scope;
    $('links').textContent = labels()[10];
    $('errors').nextElementSibling.textContent = t('Clasificación estimada según el asunto y los archivos modificados. Revisa los cambios antes de publicar.','Classification estimated from subjects and changed files. Review changes before publishing.');
    $('refresh-note').innerHTML = webMode ? `<a href="https://github.com/CyberGems/.github/actions/workflows/release-dashboard.yml">${t('Generación cada 6 horas','Generated every 6 hours')}</a>` : t('Archivo local · usa --serve para recalcular','Local report · use --serve to recompute');
  }
  function timestamp() {
    if (!report) return;
    const date = new Date(report.generated_at);
    if (!Number.isFinite(date.getTime())) return;
    const minutes = Math.floor((Date.now()-date)/60000);
    const relative = new Intl.RelativeTimeFormat(document.documentElement.lang).format(
      minutes >= 60 ? -Math.floor(minutes/60) : -minutes, minutes >= 60 ? 'hour' : 'minute');
    $('generated').textContent = t('Generado ','Generated ') + relative + ' · ' +
      date.toLocaleString(document.documentElement.lang,{dateStyle:'medium',timeStyle:'short',timeZone:'UTC'}) + ' UTC' +
      (webMode && minutes >= 720 ? t(' · Más de 12 h desde el último cambio del informe',' · Over 12 h since the last report change') : '');
    $('generated').classList.toggle('warn',webMode && minutes >= 720);
  }
  const kinds = () => ({
    breaking:t('Incompatibilidades','Breaking changes'),
    feature:t('Funciones nuevas','Features'),
    improvement:t('Mejoras','Improvements'),
    fix:t('Correcciones','Fixes'),
    security:t('Seguridad','Security'),
    tests:t('Pruebas y validación','Tests and validation'),
    docs:t('Documentación','Documentation'),
    maintenance:t('Mantenimiento','Maintenance'),
    other:t('Otros cambios','Other changes')
  });
  const openApps = new Set();
  function drawTrend() {
    const app = $('series').value;
    $('trend-title').textContent = t('Commits pendientes sin fusiones','Pending non-merge commits')+' · '+
      (app || t('Aplicaciones seleccionadas hoy','Apps selected today'));
    const selected = app ? [app] : rows.map(a => a.app);
    const history = report.history || [ {at:report.generated_at, totals:Object.fromEntries(report.apps.map(a=>[a.app,a.total]))} ];
    const start = Date.parse(report.generated_at) - Number($('period').value)*86400000;
    const samples = history.filter(point => Date.parse(point.at) >= start &&
      selected.every(name => Number.isFinite(point.totals[name]))).map(point => ({
        at:point.at, total:selected.reduce((sum,name) => sum+point.totals[name],0)
      }));
    $('chart').replaceChildren();
    for (const label of $('axis').children) label.textContent = '';
    if (!selected.length || !samples.length) {
      $('trend-note').textContent = t('Sin muestras para esta selección','No observations for this selection');
      return;
    }
    const maximum = Math.max(1,...samples.map(point=>point.total));
    const stamp = point => new Date(point.at).toLocaleString(document.documentElement.lang,
      {dateStyle:'medium',timeStyle:'short',timeZone:'UTC'})+' UTC';
    const first = samples[0];
    const day = point => new Date(point.at).toLocaleDateString(document.documentElement.lang,
      {dateStyle:'medium',timeZone:'UTC'});
    $('axis').firstElementChild.textContent = day(first);
    $('axis').lastElementChild.textContent = day(samples.at(-1));

    const caption = point => stamp(point)+' · '+point.total+' commits';
    const show = (button,point) => {
      const delta = point.total-first.total;
      for (const bar of $('chart').children) bar.setAttribute('aria-pressed',String(bar===button));
      $('trend-note').textContent = button.getAttribute('aria-label')+' · '+t('Desde ','Since ')+
        caption(first)+' · Δ '+(delta>0?'+':'')+delta+' · '+samples.length+t(' muestras',' observations');
    };
    for (const point of samples) {
      const button = document.createElement('button');
      button.style.height = Math.max(3,point.total/maximum*100)+'%';
      button.setAttribute('aria-label',caption(point));
      button.onclick = button.onfocus = button.onmouseenter = () => show(button,point);
      $('chart').append(button);
    }
    show($('chart').lastChild,samples.at(-1));
    $('chart').scrollLeft = $('chart').scrollWidth;
  }
  function insights() {
    $('markdown').textContent = t('Borrador para el agente · EN + ES (.md)','Agent draft · EN + ES (.md)');
    $('markdown').title = t('Incluye los dos idiomas y una auditoría de commits para el agente.',
      'Includes both languages and a commit audit for the agent.');
    const scope = $('scope').value === 'all' ? report.apps : rows;
    $('markdown').disabled = !draftApps(scope).length;
    $('policy').textContent = t(
      'La sugerencia usa cambios para el usuario. Seguridad requiere revisión y prioridad alta. Una ruptura sube la versión mayor (la menor en 0.x), una función sube la menor y las mejoras, correcciones y cambios de seguridad suben el parche. Revisa los cambios antes de publicar.',
      'Estimates use user-facing changes. Security requires review and high priority. Breaking changes bump major (minor for 0.x), features bump minor and fixes, improvements and security changes bump patch. Review before publishing.');

    $('series').setAttribute('aria-label',t('Aplicación del gráfico','Chart application'));
    $('period').setAttribute('aria-label',t('Intervalo','Period'));
    const period = $('period').value || '30';
    $('period').replaceChildren(...[7,30,90,180].map(n=>new Option(n+t(' días',' days'),n)));
    $('period').value = period;
    const app = $('series').value;
    $('series').replaceChildren(new Option(t('Selección actual','Current selection'),''),
      ...rows.map(a=>new Option(a.app,a.app)));
    if (rows.some(a=>a.app===app)) $('series').value = app;
    drawTrend();
  }
  $('public-only').onchange = $('scope').onchange = () => { if (report) insights(); };
  $('series').onchange = $('period').onchange = drawTrend;

  const reviewHints = (pick = t) => ({
    render:pick('Comprobar visualmente la restauración y el redibujado.','Visually verify window restoration and repainting.'),
    security:pick('Verificar el flujo de seguridad antes de publicar y probar los paquetes afectados.','Verify the security flow and test affected packages before release.'),
    contract:pick('Confirmar compatibilidad y documentar la migración.','Confirm compatibility and document migration.'),
    ambiguous:pick('Confirmar el efecto para el usuario en el diff.','Check the diff for user impact.')
  });
  const topics = () => ({
    preferences:t('Preferencias guardadas','Saved preferences'),
    rendering:t('Representación de ventanas','Window rendering'),
    diagnostics:t('Copia de diagnósticos','Copying diagnostics'),
    keyboard:t('Navegación por teclado','Keyboard navigation'),
    accessibility:t('Accesibilidad','Accessibility'),
    settings:t('Ajustes','Settings'),
    updates:t('Actualizaciones','Updates'),
    layout:t('Diseño','Layout'),
    dialogs:t('Diálogos','Dialogs')
  });

  const hasPartialDraft = c => Boolean(draftDecision(c).partial?.length);

  function commitList(app,container) {
    const repo = 'https://github.com/CyberGems/'+encodeURIComponent(app.app);
    const impact = {user:labels()[6],internal:labels()[7],noise:labels()[8]};
    const wording = new Set(app.commits.filter(needsWording));
    const partial = new Set(app.commits.filter(hasPartialDraft));
    const pending = new Set(app.commits.filter(c=>c.review ?? c.kind==='other'));
    container.innerHTML = '<ul class="commit-list">'+app.commits.map(c =>
      `<li><small><a href="${repo}/commit/${encodeURIComponent(c.sha)}" target="_blank" rel="noopener">${esc(c.sha.slice(0,8))}</a>
      · ${esc(c.date)} · ${esc(kinds()[c.kind])} · ${esc(impact[c.impact])}${c.topic?' · '+esc(topics()[c.topic]):''}${pending.has(c)?t(' · Por revisar',' · To review'):''}${wording.has(c)?t(' · Por redactar',' · Awaiting wording'):''}${partial.has(c)?t(' · Borrador parcial',' · Partial draft'):''}</small>${esc(c.subject)}${(c.reason||c.verify)?'<small>⚠ '+esc(reviewHints()[c.reason||c.verify])+'</small>':''}</li>`
    ).join('')+'</ul>';
    const filters = [
      [pending,t('Solo por revisar','Review only')],
      [wording,t('Solo por redactar','Awaiting wording only')]
    ];
    const buttons = [];
    for (const [set,label] of filters) {
      if (!set.size) continue;
      const button = document.createElement('button');
      button.className = 'secondary';
      button.setAttribute('aria-pressed','false');
      button.textContent = label+' · '+set.size;
      button.onclick = () => {
        const active = button.getAttribute('aria-pressed') !== 'true';
        for (const other of buttons) other.setAttribute('aria-pressed',String(active && other===button));
        container.querySelectorAll('li').forEach((li,i)=>li.hidden=active && !set.has(app.commits[i]));
      };
      buttons.push(button);
      container.insertBefore(button,container.querySelector('ul'));
    }
  }

  function draftApps(apps) {
    const visibleOnly = $('public-only').checked;
    return apps.filter(app=>app.total && (!visibleOnly || app.commits?.some(c=>c.impact==='user')));
  }

__DRAFT_ENGINE__

  function releaseNotes(apps) {
    const hints = reviewHints((es,english)=>[english,es]);
    return buildReleaseDraft(apps,$('public-only').checked,__DRAFT_LABELS__,hints);
  }

  function render() {
    if (!report) return;
    const limits = ['low','mid','high'].map(id => Number($(id).value));
    const valid = limits.every((n,i) => Number.isInteger(n) && n > (limits[i-1] || 0));
    $('invalid').textContent = valid ? '' : t('Introduce mínimos positivos en orden creciente.','Enter increasing positive minimums.');
    if (valid) save();
    const q = $('f-q').value.trim().toLowerCase();
    rows = report.apps.filter(a => a.total >= Number($('f-min').value) &&
      a.user >= Number($('visible').value) && (!$('days').value || (a.oldest_days ?? -1) >= Number($('days').value)) &&
      (!$('warn').checked || a.stale_tag || !a.has_tag || a.security_count) &&
      [a.app,a.since,a.branch].join(' ').toLowerCase().includes(q));
    const priority = a => a.security_count ? 3 : valid ? limits.filter(n => a.user >= n).length : -1;
    const value = a => sortKey === 'priority' ? priority(a) : a[sortKey] ?? -1;
    rows.sort((a,b) => sortDir * String(value(a)).localeCompare(String(value(b)),document.documentElement.lang,{numeric:true}));
    headers.forEach((h,i) => {
      const active = h.dataset.sort === sortKey;
      if (active) h.setAttribute('aria-sort',sortDir === 1 ? 'ascending':'descending');
      else h.removeAttribute('aria-sort');
      h.firstChild.textContent = labels()[i] + (active ? (sortDir === 1 ? ' ↑':' ↓') : ' ↕');
    });
    const counts = ['user','internal','noise'].map(key => rows.reduce((sum,a) => sum+a[key],0));
    const total = counts.reduce((sum,n) => sum+n,0);
    const exact = counts.map(n => n*100/(total || 1));
    const percentages = exact.map(Math.floor);
    const order = [0,1,2].sort((a,b) => (exact[b]-percentages[b])-(exact[a]-percentages[a]));
    const remainder = total ? 100-percentages.reduce((sum,n) => sum+n,0) : 0;
    for (const index of order.slice(0,remainder)) percentages[index]++;
    ['u','i','n'].forEach((id,i) => {
      $('impact-'+id).style.width = exact[i]+'%';
      $('impact-'+id+'-label').textContent = `${counts[i]} (${percentages[i]}%)`;
    });
    document.querySelector('.impact-bar').setAttribute('aria-label',document.querySelector('.impact-legend').innerText);
    $('impact-total').textContent = total+t(' commits sin fusiones',' non-merge commits');
    $('k-apps').textContent = rows.length+' / '+report.apps.length;
    $('k-total').textContent = total;
    $('k-user').textContent = counts[0];
    $('k-top').textContent = rows.length ? rows.reduce((a,b) => a.total>b.total?a:b).app : '—';
    $('summary').textContent = t('Selección','Selection')+' · '+total+' / '+report.apps.reduce((sum,a)=>sum+a.total,0)+
      t(' commits sin fusiones',' non-merge commits')+
      t(' · Por redactar',' · Awaiting wording')+' · '+rows.reduce((n,a)=>n+(a.commits || []).filter(needsWording).length,0)+
      t(' · Con borrador parcial',' · With a partial draft')+' · '+rows.reduce((n,a)=>n+(a.commits || []).filter(hasPartialDraft).length,0);
    timestamp();
    $('errors').textContent = (report.errors || []).join(' · ');
    $('json').disabled = false;
    $('warnings').textContent = report.apps.filter(a=>a.stale_tag).map(a=>
      `${a.app} · ${a.latest_tag} ${t('fuera de','outside')} ${a.branch} · ${t('desde','since')} ${a.since}`).join(' · ');
    insights();
    $('rows').innerHTML = rows.map((a,index) => {
      const repo = 'https://github.com/CyberGems/'+encodeURIComponent(a.app);
      const link = (path,label) => `<a href="${repo}/${path}" target="_blank" rel="noopener">${esc(label)}</a>`;
      const branch = a.branch.split('/').map(encodeURIComponent).join('/');
      const tag = encodeURIComponent(a.since);
      const level = priority(a);
      const bar = [a.user,a.internal,a.noise].map((n,i) =>
        `<i class="${'uin'[i]}" style="width:${100*n/(a.total || 1)}%"></i>`).join('');
      const suggestion = a.suggested_version
        ? t('Sugerida','Suggested')+' · '+esc(a.suggested_version)
        : a.total ? t('Revisión manual','Manual review') : '';
      const detail = a.commits?.length ? `<button class="metric" aria-controls="detail-${index}"
        aria-label="${esc(a.app)} · ${a.total} ${labels()[5]}" aria-expanded="${openApps.has(a.app)}"
        data-index="${index}">${a.total}</button>` : String(a.total);
      const comparison = a.has_tag ? 'compare/'+tag+'...'+branch : 'commits/'+branch;
      const github = Number.isInteger(a.github_total)
        ? `<small class="comparison">${link(comparison,a.github_total+t(' en GitHub',' on GitHub'))}<br>${a.merges} ${t('fusiones','merges')}</small>`
        : `<small class="comparison">${link(comparison,'GitHub')}</small>`;
      const changes = a.commits || [];
      const driver = a.suggested_version && ['breaking','feature','security','fix','improvement'].find(key =>
        changes.some(c=>c.kind===key && c.impact==='user'));
      const evidence = changes.filter(c=>c.kind===driver && c.impact==='user');
      const wording = changes.filter(needsWording).length;
      const partial = changes.filter(hasPartialDraft).length;
      const review = a.review_count ?? changes.filter(c=>c.kind==='other').length;
      const examples = evidence.slice(0,3).map(c=>
        link('commit/'+encodeURIComponent(c.sha),c.subject)).join('<br>');
      const basis = [driver ? kinds()[driver]+' · '+evidence.length : '',
        wording ? t('Por redactar','Awaiting wording')+' · '+wording : '',
        partial ? t('Con borrador parcial','With a partial draft')+' · '+partial : '',
        review ? t('Por revisar','To review')+' · '+review : '',
        examples ? `<details><summary>${t('Motivos','Reasons')}</summary>${examples}</details>` : '']
        .filter(Boolean).join('<br>');
      const dates = a.range?.split(' - ');
      const interval = dates?.length===2
        ? `<span class="date-line">${t('Del','From')} ${esc(dates[0])}</span><span class="date-line">${t('Al','To')} ${esc(dates[1])}</span>` : '—';
      const cells = [
        `<img width="22" height="22" alt="" src="${icons[a.app.toLowerCase()] || 'icons/'+encodeURIComponent(a.app.toLowerCase())+'.png'}">${link('',a.app)}`,
        `<b class="${['low','moderate','medium','high'][level]}">${priorities()[level] || '—'}</b>${a.security_count ? '<br>⚠ '+kinds().security+' · '+a.security_count : ''}`,
        esc(a.branch),
        (a.has_tag ? link('releases/tag/'+tag,a.since)+(a.stale_tag?' ⚠':'') : t('Sin etiqueta','Untagged'))+
          `<span class="suggestion">${suggestion}</span><small class="basis">${basis}</small>`,
        `${t('Versión','Version')} · ${a.tag_days ?? '—'}&nbsp;d<br>${t('Primer cambio','First change')} · ${a.oldest_days ?? '—'}&nbsp;d`,
        detail+github+`<div class="bar" aria-hidden="true">${bar}</div>`,
        a.user,a.internal,a.noise,interval,
        link('commits/'+branch,t('Historial','History'))+' · '+link('releases',t('Versiones','Releases'))
      ];
      return '<tr>'+cells.map((cell,i)=>`<td data-label="${labels()[i]}" class="${i>=5 && i<=8?'num':''}">${cell}</td>`).join('')+'</tr>'+
        (a.commits?.length ? `<tr class="expanded" hidden id="detail-${index}"><td colspan="11"></td></tr>` : '');
    }).join('') || `<tr><td colspan="11">${t('Sin resultados con estos filtros','No matches for these filters')}</td></tr>`;
    for (const button of $('rows').querySelectorAll('button[data-index]')) {
      const app = rows[button.dataset.index];
      const panel = $(button.getAttribute('aria-controls'));
      const toggle = expanded => {
        button.setAttribute('aria-expanded',String(expanded));
        panel.hidden = !expanded;
        if (expanded) {
          openApps.add(app.app);
          if (!panel.firstChild.children.length) commitList(app,panel.firstChild);
        } else openApps.delete(app.app);
      };
      button.onclick = () => toggle(panel.hidden);
      if (openApps.has(app.app)) toggle(true);
    }
  }
  headers.forEach(h => {
    const button = document.createElement('button');
    h.replaceChildren(button);
    button.onclick = () => {
      const key = h.dataset.sort;
      sortDir = key === sortKey ? -sortDir : ['total','priority','user','internal','noise'].includes(key) ? -1 : 1;
      sortKey = key;
      render();
    };
  });
  fields.forEach(id => $(id).oninput = render);
  $('reset').onclick = () => { restore({}); render(); };
  $('lang').onclick = () => { en = !en; translate(); render(); };
  translate();
  $('json').disabled = true;
  setInterval(timestamp,60000);

  async function loadWebData() {
    const res = await fetch('data.json?t=' + Date.now(), {cache:'no-store'});
    if (!res.ok) throw new Error('data.json · HTTP '+res.status);
    const data = await res.json();
    if (!Array.isArray(data.apps)) throw new Error('data.json');
    report = data;
    render();
  }

  $('refresh').addEventListener('click', async () => {
    const btn = $('refresh');
    const original = btn.textContent;
    btn.disabled = true;
    btn.textContent = t('Actualizando…','Loading…');
    try {
      if (webMode) {
        await loadWebData();
      } else if (location.protocol === 'file:') {
        alert(t('Usa --serve para recalcular','Use --serve to recompute'));
      } else {
        const res = await fetch('/api/report?fetch=1', {cache: 'no-store'});
        if (!res.ok) throw new Error(await res.text());
        report = await res.json();
        dataEl.textContent = JSON.stringify(report);
        render();
      }
    } catch (err) {
      alert(t('Error al actualizar · ','Refresh failed · ') + err.message);
    } finally {
      btn.disabled = false;
      btn.textContent = original;
    }
  });

  function download(markdown) {
    if (!report) return;
    const all = $('scope').value === 'all';
    const apps = all ? report.apps : rows;
    const names = new Set(apps.map(a=>a.app));
    const history = (report.history || []).map(point => ({
      at:point.at, totals:Object.fromEntries(Object.entries(point.totals).filter(([name])=>names.has(name)))
    }));
    const selected = markdown ? draftApps(apps) : [];
    const content = markdown ? releaseNotes(selected) : JSON.stringify({...report,apps,history},null,2);
    const blob = new Blob([content], {type:markdown?'text/markdown;charset=utf-8':'application/json'});
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    const prefix = selected.length===1 ? selected[0].app.toLowerCase().replace(/[^a-z0-9-]/g,'') : 'cybergems';
    a.download = markdown ? prefix+'-release-notes.md' : 'cybergems-release-backlog.json';
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  $('json').onclick = () => download(false);
  $('markdown').onclick = () => download(true);

  if (webMode) {
    loadWebData().catch((err) => {
      $('errors').textContent = t('Error al cargar data.json · ','Failed to load data.json · ') + err.message;
    });
  } else {
    render();
  }
})();
</script>
</body>
</html>
"""


if __name__ == "__main__":
    sys.exit(main())
