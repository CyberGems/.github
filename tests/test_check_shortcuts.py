"""Tests for check_shortcuts.py.

Each test builds a tiny repository with the real CyberViewer or CyberLauncher
layout, so the per-app rules are exercised instead of a simplified copy.
"""

from __future__ import annotations

import importlib.util
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_shortcuts.py"
SPEC = importlib.util.spec_from_file_location("check_shortcuts", SCRIPT)
assert SPEC and SPEC.loader
check_shortcuts = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(check_shortcuts)


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class ViewerRepo:
    """A CyberViewer-shaped repository: HTML announcements and js handlers."""

    def __init__(self, root: Path, announcements: str, script: str, extra_html: str = "") -> None:
        self.path = root / "CyberViewer"
        self.path.mkdir()
        write(self.path / "package.json", "{}")
        write(
            self.path / "CyberViewer.html",
            f"<!doctype html>\n<button {announcements}></button>\n{extra_html}\n",
        )
        write(self.path / "js" / "app.js", script)
        # The app rules declare these too; the checker now fails when one is
        # missing, so the fixture mirrors the real layout.
        write(self.path / "js" / "workspace.js", "")
        write(self.path / "js" / "video-player.js", "")
        write(self.path / "js" / "tray-menu.js", "")
        write(self.path / "lib" / "hotkey.js", "")
        write(self.path / "main.js", "")

    def check(self) -> tuple[list[str], str]:
        return check_shortcuts.check_repo(self.path)


class CheckShortcutsTest(unittest.TestCase):
    def setUp(self) -> None:
        self._temporary = tempfile.TemporaryDirectory()
        self.root = Path(self._temporary.name)

    def tearDown(self) -> None:
        self._temporary.cleanup()

    def test_announced_chord_with_handler_passes(self) -> None:
        repo = ViewerRepo(
            self.root,
            'data-tooltip-kbd="Alt+O"',
            "document.addEventListener('keydown', (e) => {\n"
            "  if (e.altKey && !e.ctrlKey && e.key === 'o') openFolder();\n"
            "});\n",
        )
        problems, summary = repo.check()
        self.assertEqual(problems, [])
        # The HTML sheet and the tray-menu script both count as announcement
        # sources, even when the script holds no chord.
        self.assertIn("2 announcement file(s)", summary)
        # The tray-menu script and the shared hotkey module are declared too,
        # so five handler files take part.
        self.assertIn("5 handler file(s)", summary)

    def test_announced_chord_without_handler_fails(self) -> None:
        repo = ViewerRepo(
            self.root,
            'data-tooltip-kbd="Ctrl+Shift+F"',
            "document.addEventListener('keydown', (e) => {\n"
            "  if (e.altKey && e.key === 'o') openFolder();\n"
            "});\n",
        )
        problems, _ = repo.check()
        self.assertEqual(len(problems), 1)
        self.assertIn("Ctrl+Shift+F", problems[0])
        self.assertIn("no handler resolves it", problems[0])

    def test_glyph_modifier_in_menu_shortcut_fails(self) -> None:
        repo = ViewerRepo(
            self.root,
            'class="menu-shortcut">Ctrl+&#8679;T</span',
            "if (e.ctrlKey && e.shiftKey && e.key === 't') reopenTab();\n",
        )
        problems, _ = repo.check()
        self.assertEqual(len(problems), 1)
        self.assertIn("writes the Shift modifier as ⇧", problems[0])
        self.assertIn("CyberViewer.html", problems[0])
        self.assertIn("spell it out", problems[0])

    def test_glyph_modifier_in_tooltip_fails(self) -> None:
        repo = ViewerRepo(
            self.root,
            'data-tooltip-kbd="Ctrl+⌘+K"',
            "if ((e.ctrlKey || e.metaKey) && e.key === 'k') openLink();\n",
        )
        problems, _ = repo.check()
        self.assertEqual(len(problems), 1)
        self.assertIn("writes the Cmd modifier as ⌘", problems[0])

    def test_glyph_modifier_in_shortcut_sheet_fails(self) -> None:
        sheet = (
            '<dl><div><dt><kbd>Ctrl</kbd><kbd>⇧</kbd><kbd>T</kbd></dt>'
            '<dd>Reopen</dd></div></dl>'
        )
        repo = ViewerRepo(
            self.root,
            'data-tooltip-kbd="Alt+O"',
            "if (e.altKey && e.key === 'o') openFolder();\n",
            extra_html=sheet,
        )
        problems, _ = repo.check()
        self.assertEqual(len(problems), 1)
        self.assertIn("writes the Shift modifier as ⇧", problems[0])
        self.assertIn("Ctrl+⇧+T", problems[0])

    def test_spelled_out_modifiers_and_arrows_pass(self) -> None:
        sheet = (
            '<dl>'
            '<div><dt><kbd>Ctrl</kbd><kbd>Shift</kbd><kbd>T</kbd></dt><dd>Reopen</dd></div>'
            '<div><dt><kbd>←</kbd><kbd>→</kbd></dt><dd>Move</dd></div>'
            '</dl>'
        )
        repo = ViewerRepo(
            self.root,
            'data-tooltip-kbd="Alt+O"',
            "if (e.altKey && e.key === 'o') openFolder();\n",
            extra_html=sheet,
        )
        problems, _ = repo.check()
        self.assertEqual(problems, [])

    def test_platform_chords_are_exempt(self) -> None:
        repo = ViewerRepo(
            self.root,
            'data-tooltip-kbd="Alt+F4" data-keyshortcuts="Ctrl+Shift+T"',
            "if (e.altKey && e.key === 'o') openFolder();\n",
        )
        problems, _ = repo.check()
        self.assertEqual(problems, [])

    def test_app_allowlist_is_exempt(self) -> None:
        repo = self.root / "CyberLauncher"
        write(repo / "package.json", "{}")
        write(repo / "src" / "App.tsx", "const item = { shortcut: 'Ctrl+A' };\n")
        write(repo / "src" / "CyberTerminal.tsx", "")
        write(
            repo / "electron" / "main.ts",
            "if (e.altKey && e.key === 'p') pinPrompt();\n",
        )
        problems, _ = check_shortcuts.check_repo(repo)
        self.assertEqual(problems, [])

    def test_missing_announcement_source_fails(self) -> None:
        repo = ViewerRepo(
            self.root,
            'data-tooltip-kbd="Alt+O"',
            "if (e.altKey && e.key === 'o') openFolder();\n",
        )
        (repo.path / "CyberViewer.html").unlink()
        problems, _ = repo.check()
        self.assertTrue(any("announcement source CyberViewer.html is gone" in p for p in problems))
        # The tray-menu script still matched, so the run is not empty; only the
        # sheet it lost is reported.
        self.assertFalse(any("no announcement source matched" in p for p in problems))

    def test_missing_handler_source_fails(self) -> None:
        repo = ViewerRepo(
            self.root,
            'data-tooltip-kbd="Alt+O"',
            "if (e.altKey && e.key === 'o') openFolder();\n",
        )
        for name in ("app.js", "workspace.js", "video-player.js"):
            (repo.path / "js" / name).unlink()
        (repo.path / "main.js").unlink()
        (repo.path / "lib" / "hotkey.js").unlink()
        problems, _ = repo.check()
        self.assertTrue(any("handler source js/app.js is gone" in p for p in problems))
        self.assertTrue(any("no handler source matched" in p for p in problems))

    def test_with_shortcut_argument_is_announced(self) -> None:
        text = '<Tooltip label={withShortcut(t.about, "F1")} />'
        chords = check_shortcuts.announcements(text, [check_shortcuts.JS_WITH_SHORTCUT], {})
        self.assertEqual(chords, {"F1"})

    def test_keycap_is_announced(self) -> None:
        text = '<kbd className="welcome-kbd">J</kbd><kbd>Shift+Enter</kbd>'
        chords = check_shortcuts.announcements(text, [check_shortcuts.JS_KEYCAP], {})
        self.assertEqual(chords, {"J", "Shift+Enter"})

    def test_attach_lambda_announces_both_ternary_branches(self) -> None:
        text = (
            '_toolTip.Attach(_open, () => "Open", () => "Ctrl+O");\n'
            '_toolTip.Attach(_max, () => "Restore",\n'
            '    () => WindowState == FormWindowState.Maximized ? "Win+↓" : "Win+↑");\n'
        )
        chords = check_shortcuts.announcements(
            text,
            [check_shortcuts.DOTNET_ATTACH_SHORTCUT, check_shortcuts.DOTNET_ATTACH_ALT],
            {},
        )
        self.assertEqual(chords, {"Ctrl+O", "Win+Down", "Win+Up"})

    def test_parenthesized_tooltip_chord_is_announced(self) -> None:
        text = (
            '<Tooltip label={`${t.articleViewer.searchInArticle} (Alt+F)`} />\n'
            '<Tooltip label={`${t.articleViewer.prevMatch} (Shift+Enter)`} />\n'
        )
        chords = check_shortcuts.announcements(text, [check_shortcuts.JS_PAREN_CHORD], {})
        self.assertEqual(chords, {"Alt+F", "Shift+Enter"})

    def test_nested_modifier_branch_resolves_chord(self) -> None:
        script = (
            "if (e.key === 'Enter') {\n"
            "  e.preventDefault()\n"
            "  if (e.shiftKey) { previous() } else { next() }\n"
            "}\n"
        )
        chords = check_shortcuts.js_handler_chords(script)
        self.assertIn("Enter", chords)
        self.assertIn("Shift+Enter", chords)

    def test_modifier_argument_inside_block_resolves_chord(self) -> None:
        script = (
            "if (e.key === 'Delete') {\n"
            "  removeSelection({ permanently: e.shiftKey })\n"
            "}\n"
        )
        chords = check_shortcuts.js_handler_chords(script)
        self.assertIn("Delete", chords)
        self.assertIn("Shift+Delete", chords)

    def test_short_title_and_aria_label_chords_are_announced(self) -> None:
        text = (
            '<button title="Ctrl+K" />\n'
            '<button aria-label="  Alt+Shift+F12  " />\n'
            '<button title="Ctrl+Shift+N" />\n'
        )
        chords = check_shortcuts.announcements(text, [check_shortcuts.JS_SHORT_ATTR_CHORD], {})
        self.assertEqual(chords, {"Ctrl+K", "Alt+Shift+F12", "Ctrl+Shift+N"})

    def test_title_chord_outside_a_bare_value_is_ignored(self) -> None:
        text = (
            '<button title="Abrir imagen (Ctrl+O)" />\n'
            '<button title="Ctrl+K Alt+F" />\n'
            '<button aria-label="Ctrl+ThisKeyIsFarTooLong" />\n'
        )
        chords = check_shortcuts.announcements(text, [check_shortcuts.JS_SHORT_ATTR_CHORD], {})
        self.assertEqual(chords, set())

    def test_adjacent_keycaps_join_into_chord(self) -> None:
        text = (
            '<kbd>Ctrl</kbd>+<kbd>K</kbd>\n'
            '<kbd className="k">Ctrl</kbd> + <kbd>Shift</kbd> + <kbd>N</kbd>\n'
        )
        chords = check_shortcuts.announcements(text, [check_shortcuts.JS_KEYCAP], {})
        self.assertEqual(chords, {"Ctrl+K", "Ctrl+Shift+N"})

    def test_short_alias_does_not_rewrite_key_literals(self) -> None:
        script = (
            "const k = event.key.toLowerCase()\n"
            "if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {\n"
            "  setLink()\n"
            "}\n"
        )
        chords = check_shortcuts.js_handler_chords(script)
        self.assertIn("Ctrl+K", chords)
        self.assertNotIn("Ctrl+Key", chords)

    def test_space_key_normalizes(self) -> None:
        self.assertEqual(check_shortcuts.make_chord({"Ctrl": True}, " "), "Ctrl+Space")

    def test_spanish_key_names_normalize(self) -> None:
        self.assertEqual(check_shortcuts.normalize("Ctrl+Espacio"), "Ctrl+Space")
        self.assertEqual(check_shortcuts.normalize("Ctrl+Supr"), "Ctrl+Delete")
        self.assertEqual(check_shortcuts.normalize("Ctrl+Mayús+S"), "Ctrl+Shift+S")
        self.assertEqual(check_shortcuts.normalize("Ctrl+RePág"), "Ctrl+PageUp")
        self.assertEqual(check_shortcuts.normalize("Alt+Inicio"), "Alt+Home")

    def test_global_shortcut_registration_is_a_handler(self) -> None:
        script = (
            "if (!globalShortcut.register('Alt+G', () => quickCapture())) return\n"
            "const item = { label: 'Show', accelerator: 'Alt+Shift+R', global: true }\n"
            "globalShortcut.register(shortcuts.showHide.accelerator, () => show())\n"
        )
        chords = check_shortcuts.js_handler_chords(script)
        self.assertIn("Alt+G", chords)
        self.assertIn("Alt+Shift+R", chords)
        self.assertEqual(len(chords), 2)

    def test_sibling_modifier_block_does_not_resolve_chord(self) -> None:
        script = (
            "if (e.key === 'Enter') {\n"
            "  next()\n"
            "}\n"
            "if (e.shiftKey) {\n"
            "  previous()\n"
            "}\n"
        )
        chords = check_shortcuts.js_handler_chords(script)
        self.assertIn("Enter", chords)
        self.assertNotIn("Shift+Enter", chords)

    def test_positive_return_guard_does_not_resolve_chord(self) -> None:
        script = (
            "const onKey = (e) => {\n"
            "  if (e.ctrlKey || e.altKey) return\n"
            "  if (e.key === 'm') { openMenu() }\n"
            "};\n"
        )
        chords = check_shortcuts.js_handler_chords(script)
        self.assertIn("M", chords)
        self.assertNotIn("Ctrl+Alt+M", chords)

    def test_negated_return_guard_still_resolves_chord(self) -> None:
        script = (
            "const onKey = (e) => {\n"
            "  if (!e.altKey) return\n"
            "  if (e.key === 'm') { openMenu() }\n"
            "};\n"
        )
        chords = check_shortcuts.js_handler_chords(script)
        self.assertIn("Alt+M", chords)

    def test_plus_and_minus_keys_normalize(self) -> None:
        self.assertEqual(check_shortcuts.normalize("Ctrl++"), "Ctrl+Plus")
        self.assertEqual(check_shortcuts.normalize("Ctrl+Plus"), "Ctrl+Plus")
        self.assertEqual(check_shortcuts.normalize("Ctrl+-"), "Ctrl+Minus")

    def test_key_alias_is_resolved_without_losing_modifiers(self) -> None:
        script = (
            "const keyLower = e.key.toLowerCase();\n"
            "if (e.altKey && keyLower === 'm') { toggleMenu(); }\n"
            "if (keyLower === 'j') { next(); }\n"
        )
        chords = check_shortcuts.js_handler_chords(script)
        self.assertIn("Alt+M", chords)
        self.assertIn("J", chords)

    def test_named_chord_constant_is_announced(self) -> None:
        text = (
            "const OPEN_ACCELERATOR = 'Ctrl+K'\n"
            "const item = { shortcut: OPEN_ACCELERATOR, label: 'Open' }\n"
        )
        constants = check_shortcuts.chord_constants(text)
        chords = check_shortcuts.announcements(text, [check_shortcuts.JS_SHORTCUT], constants)
        self.assertEqual(chords, {"Ctrl+K"})

    def test_named_chord_constant_resolves_registration(self) -> None:
        script = (
            "const SHOW_HIDE = 'Alt+Shift+R';\n"
            "globalShortcut.register(SHOW_HIDE, () => show())\n"
            "const item = { accelerator: FETCH_ACCELERATOR, global: true }\n"
            "const FETCH_ACCELERATOR = 'Alt+Shift+F';\n"
        )
        chords = check_shortcuts.js_handler_chords(script, check_shortcuts.chord_constants(script))
        self.assertIn("Alt+Shift+R", chords)
        self.assertIn("Alt+Shift+F", chords)

    def test_constant_alias_resolves_registration(self) -> None:
        script = (
            "const DEFAULT_TOGGLE_HOTKEY = 'Alt+Shift+V';\n"
            "const acc = DEFAULT_TOGGLE_HOTKEY;\n"
            "globalShortcut.register(acc, () => toggle())\n"
        )
        chords = check_shortcuts.js_handler_chords(script, check_shortcuts.chord_constants(script))
        self.assertIn("Alt+Shift+V", chords)

    def test_local_from_a_helper_resolves_registration(self) -> None:
        """`const acc = resolveHotkey(x)` reaches the chord through the helper."""
        script = (
            "const DEFAULT_TOGGLE_HOTKEY = 'Alt+Shift+V';\n"
            "function resolveHotkey(value) {\n"
            "  if (isDisabled(value)) return '';\n"
            "  const s = value == null ? '' : String(value).trim();\n"
            "  return s || DEFAULT_TOGGLE_HOTKEY;\n"
            "}\n"
            "const acc = resolveHotkey(settings.hotkey);\n"
            "globalShortcut.register(acc, () => toggle())\n"
        )
        chords = check_shortcuts.js_handler_chords(script, check_shortcuts.chord_constants(script))
        self.assertIn("Alt+Shift+V", chords)

    def test_a_helper_returning_a_plain_constant_resolves(self) -> None:
        script = (
            "const HOTKEY = 'Ctrl+Shift+K';\n"
            "function pick() {\n"
            "  return HOTKEY;\n"
            "}\n"
            "const acc = pick();\n"
            "globalShortcut.register(acc, () => run())\n"
        )
        chords = check_shortcuts.js_handler_chords(script, check_shortcuts.chord_constants(script))
        self.assertIn("Ctrl+Shift+K", chords)

    def test_a_helper_without_a_known_constant_resolves_nothing(self) -> None:
        """A helper that builds the chord at runtime stays opaque, not guessed."""
        script = (
            "const MOD = 'Ctrl';\n"
            "function pick(user) {\n"
            "  return user;\n"
            "}\n"
            "const acc = pick(settings.hotkey);\n"
            "globalShortcut.register(acc, () => run())\n"
        )
        constants = check_shortcuts.chord_constants(script)
        self.assertNotIn("acc", constants)

    def test_a_helper_in_another_file_still_resolves(self) -> None:
        """The default may live in a module the registration imports.

        `main.js` calls resolveToggleHotkey from lib/hotkey.js, so reading that
        file is what makes the registration resolvable; a pass that stops at the
        importing file reports the chord as unhandled.
        """
        repo = ViewerRepo(
            self.root,
            'data-tooltip-kbd="Alt+Shift+V"',
            "function apply() {\n"
            "  const acc = resolveToggleHotkey(setting);\n"
            "  globalShortcut.register(acc, () => toggle())\n"
            "}\n",
        )
        write(
            repo.path / "lib" / "hotkey.js",
            "(function (root, factory) {\n"
            "  module.exports = factory();\n"
            "})(this, function () {\n"
            "  const DEFAULT_HOTKEY = 'Alt+Shift+V';\n"
            "  function resolveToggleHotkey(value) {\n"
            "    if (value === 'disabled') return '';\n"
            "    return value || DEFAULT_HOTKEY;\n"
            "  }\n"
            "  return { DEFAULT_HOTKEY, resolveToggleHotkey };\n"
            "});\n",
        )
        problems, _ = repo.check()
        self.assertEqual(problems, [])

    def test_member_registration_resolves_its_nested_literal(self) -> None:
        # The property is not called accelerator on purpose: nothing else in
        # these lines can supply the chord, so only the lookup can find it.
        script = (
            "const SHORTCUTS = {\n"
            "  showHide: { chord: 'Alt+Shift+R' },\n"
            "  fetch: { chord: 'Alt+Shift+F' }\n"
            "}\n"
            "globalShortcut.register(SHORTCUTS.showHide.chord, () => show())\n"
        )
        chords = check_shortcuts.js_handler_chords(
            script, {}, check_shortcuts.chord_members(script)
        )
        self.assertIn("Alt+Shift+R", chords)
        self.assertNotIn("Alt+Shift+F", chords)

    def test_member_accelerator_property_resolves_its_nested_literal(self) -> None:
        script = (
            "const KEYS = { capture: { chord: 'Alt+Shift+G' } }\n"
            "const item = { label: 'Capture', accelerator: KEYS.capture.chord }\n"
        )
        chords = check_shortcuts.js_handler_chords(
            script, {}, check_shortcuts.chord_members(script)
        )
        self.assertIn("Alt+Shift+G", chords)

    def test_settings_member_resolves_through_the_defaults_tail(self) -> None:
        script = (
            "const DEFAULTS = { shortcuts: { showHide: { chord: 'Alt+Shift+H' } } }\n"
            "const settings = { shortcuts: DEFAULTS.shortcuts }\n"
            "globalShortcut.register(settings.shortcuts.showHide.chord, () => show())\n"
        )
        chords = check_shortcuts.js_handler_chords(
            script, {}, check_shortcuts.chord_members(script)
        )
        self.assertIn("Alt+Shift+H", chords)

    def test_member_chain_does_not_borrow_unrelated_constants_or_objects(self) -> None:
        # The last segment can match a bare constant of the same name, and a
        # one-segment tail can match any object's property. Neither says the
        # chord belongs to this member, so neither resolves.
        bare = (
            "const toggle = 'Alt+Shift+V'\n"
            "globalShortcut.register(SHORTCUTS.toggle, () => toggleWindow())\n"
        )
        self.assertEqual(
            check_shortcuts.js_handler_chords(bare, check_shortcuts.chord_constants(bare)),
            set(),
        )
        single = (
            "const A = { chord: 'Alt+Shift+A' }\n"
            "globalShortcut.register(UNKNOWN.chord, () => show())\n"
        )
        self.assertEqual(
            check_shortcuts.js_handler_chords(single, {}, check_shortcuts.chord_members(single)),
            set(),
        )

    def test_ambiguous_member_tail_resolves_to_nothing(self) -> None:
        script = (
            "const A = { toggle: { chord: 'Alt+Shift+A' } }\n"
            "const B = { toggle: { chord: 'Alt+Shift+B' } }\n"
            "globalShortcut.register(SETTINGS.toggle.chord, () => show())\n"
        )
        chords = check_shortcuts.js_handler_chords(
            script, {}, check_shortcuts.chord_members(script)
        )
        self.assertEqual(chords, set())

    def test_member_without_a_literal_stays_unresolved(self) -> None:
        script = (
            "const shortcuts = settings.shortcuts as KeyboardShortcuts\n"
            "globalShortcut.register(shortcuts.showHide.accelerator, () => show())\n"
            "const item = { label: 'Show', accelerator: item.shortcut }\n"
        )
        chords = check_shortcuts.js_handler_chords(
            script, {}, check_shortcuts.chord_members(script)
        )
        self.assertEqual(chords, set())

    def test_comment_is_not_handler_evidence(self) -> None:
        repo = ViewerRepo(
            self.root,
            'data-tooltip-kbd="Alt+O"',
            "// if (e.altKey && e.key === 'o') openFolder();\n"
            "if (e.key === 'k') next();\n",
        )
        problems, _ = repo.check()
        self.assertTrue(any("announces Alt+O but no handler resolves it" in p for p in problems))

    def test_commented_announcement_is_ignored(self) -> None:
        text = check_shortcuts.blank_comments(
            '<!-- <button data-tooltip-kbd="Alt+O"></button> -->\n'
            '<button data-tooltip-kbd="Alt+F"></button>\n'
        )
        chords = check_shortcuts.announcements(text, [check_shortcuts.TOOLTIP_ATTR], {})
        self.assertEqual(chords, {"Alt+F"})

    def test_blank_comments_keeps_lines_strings_and_block_depth(self) -> None:
        text = (
            "const url = 'https://example.com';\n"
            "if (e.key === 'Delete') {\n"
            "  // } a brace in a comment must not close the block\n"
            "  if (e.shiftKey) { remove() }\n"
            "}\n"
        )
        blanked = check_shortcuts.blank_comments(text)
        self.assertEqual(blanked.count("\n"), text.count("\n"))
        self.assertIn("https://example.com", blanked)
        chords = check_shortcuts.js_handler_chords(blanked)
        self.assertIn("Shift+Delete", chords)

    def test_a_regex_holding_a_quote_does_not_swallow_later_comments(self) -> None:
        """An apostrophe inside a regex must not open a string.

        `.replace(/'/g, "&#39;")` put the scanner inside "a string" for the
        rest of the file, so a chord written in a later comment counted as a
        handler. The literal is skipped with its own rule now.
        """
        text = (
            "const safe = value.replace(/'/g, \"&#39;\");\n"
            "// if (e.ctrlKey && e.key === 'f') search();\n"
            "if (e.key === 'k') next();\n"
        )
        blanked = check_shortcuts.blank_comments(text)
        chords = check_shortcuts.js_handler_chords(blanked)
        self.assertNotIn("Ctrl+F", chords)
        self.assertIn("K", chords)

    def test_a_regex_with_a_quote_class_does_not_swallow_comments(self) -> None:
        text = "const clean = raw.replace(/[/']/g, '');\n// if (e.key === 'q') quit();\n"
        chords = check_shortcuts.js_handler_chords(check_shortcuts.blank_comments(text))
        self.assertEqual(chords, set())

    def test_division_is_not_read_as_a_regex(self) -> None:
        """A slash between values divides; reading it as a regex ate the line."""
        text = (
            "const ratio = (a + b) / c;\n"
            "if (e.key === 'g') go();\n"
        )
        blanked = check_shortcuts.blank_comments(text)
        self.assertIn("/ c", blanked)
        self.assertIn("G", check_shortcuts.js_handler_chords(blanked))

    def test_multiple_quoted_regexes_on_one_line_stay_code(self) -> None:
        text = (
            "const s = a.replace(/'/g, '1').replace(/'/g, '2');\n"
            "if (e.key === 'r') run();\n"
        )
        chords = check_shortcuts.js_handler_chords(check_shortcuts.blank_comments(text))
        self.assertIn("R", chords)

    def test_two_menu_items_sharing_a_chord_fail(self) -> None:
        menu = (
            '<button class="menu-item" data-action="open"><span class="menu-label">Abrir</span>'
            '<span class="menu-shortcut">Alt+O</span></button>\n'
            '<button class="menu-item" data-action="reveal"><span class="menu-label">Mostrar</span>'
            '<span class="menu-shortcut">Alt+O</span></button>\n'
        )
        repo = ViewerRepo(
            self.root,
            'data-tooltip-kbd="Alt+O"',
            "if (e.altKey && e.key === 'o') openFolder();\n",
            extra_html=menu,
        )
        problems, _ = repo.check()
        self.assertEqual(len(problems), 1)
        self.assertIn("announces Alt+O for", problems[0])
        self.assertIn("one chord, one action", problems[0])

    def test_announcements_without_action_ids_are_not_paired(self) -> None:
        menu = (
            '<button class="menu-item"><span class="menu-label">Abrir</span>'
            '<span class="menu-shortcut">Alt+O</span></button>\n'
            '<button class="menu-item"><span class="menu-label">Mostrar</span>'
            '<span class="menu-shortcut">Alt+O</span></button>\n'
        )
        repo = ViewerRepo(
            self.root,
            'data-tooltip-kbd="Alt+O"',
            "if (e.altKey && e.key === 'o') openFolder();\n",
            extra_html=menu,
        )
        problems, _ = repo.check()
        self.assertEqual(problems, [])

    def test_same_chord_on_two_surfaces_is_not_a_duplicate(self) -> None:
        menu = (
            '<button class="menu-item" data-action="open"><span class="menu-label">Abrir</span>'
            '<span class="menu-shortcut">Alt+O</span></button>\n'
        )
        repo = ViewerRepo(
            self.root,
            'data-tooltip-kbd="Alt+O"',
            "if (e.altKey && e.key === 'o') openFolder();\n",
            extra_html=menu,
        )
        problems, _ = repo.check()
        self.assertEqual(problems, [])

    def test_menu_and_sheet_disagreeing_on_one_action_fail(self) -> None:
        menu = (
            '<button class="menu-item" data-action="reopen-tab">'
            '<span class="menu-label" data-i18n="tabs_reopen">Reabrir</span>'
            '<span class="menu-shortcut">Ctrl+Shift+T</span></button>\n'
        )
        sheet = (
            '<dl><div><dt><kbd>Ctrl</kbd><kbd>Y</kbd></dt>'
            '<dd data-i18n="tabs_reopen">Reabrir</dd></div></dl>'
        )
        repo = ViewerRepo(
            self.root,
            'data-tooltip-kbd="Alt+O"',
            "if (e.altKey && e.key === 'o') openFolder();\n"
            "if (e.ctrlKey && e.key === 'y') redo();\n",
            extra_html=menu + sheet,
        )
        problems, _ = repo.check()
        self.assertEqual(len(problems), 1)
        self.assertIn("menu offers Ctrl+Shift+T", problems[0])
        self.assertIn("sheet documents Ctrl+Y", problems[0])

    def test_key_reused_for_two_contexts_passes_when_the_menu_chord_is_listed(self) -> None:
        menu = (
            '<button class="menu-item" data-action="fullscreen">'
            '<span class="menu-label" data-i18n="menu_fullscreen">Pantalla completa</span>'
            '<span class="menu-shortcut">Enter</span></button>\n'
        )
        sheet = (
            '<dl><div><dt><kbd>Enter</kbd></dt>'
            '<dd data-i18n="menu_fullscreen">PANTALLA COMPLETA</dd></div>'
            '<div><dt><kbd>Ctrl</kbd><kbd>F</kbd></dt>'
            '<dd data-i18n="menu_fullscreen">PANTALLA COMPLETA</dd></div></dl>'
        )
        repo = ViewerRepo(
            self.root,
            'data-tooltip-kbd="Alt+O"',
            "if (e.altKey && e.key === 'o') openFolder();\n"
            "if (e.ctrlKey && e.key === 'f') videoFullscreen();\n"
            "if (e.key === 'Enter') toggleFullscreen();\n",
            extra_html=menu + sheet,
        )
        problems, _ = repo.check()
        self.assertEqual(problems, [])

    def test_menu_chord_documented_only_under_another_row_fails(self) -> None:
        # The menu promises Enter for this action. The sheet documents Enter,
        # but under a different key, so the row for the action itself is wrong.
        menu = (
            '<button class="menu-item" data-action="fullscreen">'
            '<span class="menu-label" data-i18n="menu_fullscreen">Pantalla completa</span>'
            '<span class="menu-shortcut">Enter</span></button>\n'
        )
        sheet = (
            '<dl><div><dt><kbd>Enter</kbd></dt>'
            '<dd data-i18n="fullscreen">PANTALLA</dd></div>'
            '<div><dt><kbd>Ctrl</kbd><kbd>F</kbd></dt>'
            '<dd data-i18n="menu_fullscreen">PANTALLA COMPLETA</dd></div></dl>'
        )
        repo = ViewerRepo(
            self.root,
            'data-tooltip-kbd="Alt+O"',
            "if (e.altKey && e.key === 'o') openFolder();\n"
            "if (e.ctrlKey && e.key === 'f') videoFullscreen();\n"
            "if (e.key === 'Enter') toggleFullscreen();\n",
            extra_html=menu + sheet,
        )
        problems, _ = repo.check()
        self.assertEqual(len(problems), 1)
        self.assertIn('menu offers Enter for "menu_fullscreen"', problems[0])
        self.assertIn("sheet documents Ctrl+F", problems[0])

    def test_menu_and_sheet_agreeing_on_one_action_pass(self) -> None:
        menu = (
            '<button class="menu-item" data-action="reopen-tab">'
            '<span class="menu-label" data-i18n="tabs_reopen">Reabrir</span>'
            '<span class="menu-shortcut">Ctrl+Shift+T</span></button>\n'
        )
        sheet = (
            '<dl><div><dt><kbd>Ctrl</kbd><kbd>Shift</kbd><kbd>T</kbd></dt>'
            '<dd data-i18n="tabs_reopen">Reabrir</dd></div></dl>'
        )
        repo = ViewerRepo(
            self.root,
            'data-tooltip-kbd="Alt+O"',
            "if (e.altKey && e.key === 'o') openFolder();\n",
            extra_html=menu + sheet,
        )
        problems, _ = repo.check()
        self.assertEqual(problems, [])

    def test_parity_needs_no_per_app_configuration(self) -> None:
        # The sheet is the only rule: menu rows come from the suite's
        # `menu-shortcut` convention, so no `parity` block is declared.
        write(
            self.root / "app.html",
            '<button class="menu-item"><span class="menu-label" data-i18n="reopen">Reabrir</span>'
            '<span class="menu-shortcut">Ctrl+Shift+T</span></button>\n'
            '<dl><div><dt><kbd>Ctrl</kbd><kbd>Y</kbd></dt>'
            '<dd data-i18n="reopen">Reabrir</dd></div></dl>\n',
        )
        rules = {
            "announce": [("app.html", [check_shortcuts.MENU_SPAN])],
            "kbd_sheet": ["app.html"],
        }
        problems = check_shortcuts.parity_problems(self.root, rules, {})
        self.assertEqual(len(problems), 1)
        self.assertIn("menu offers Ctrl+Shift+T", problems[0])
        self.assertIn("sheet documents Ctrl+Y", problems[0])

    def test_build_output_is_not_scanned(self) -> None:
        # obj/ and bin/ hold copies of files that were already read, so they
        # double-count announcements and grow with every build. A generated
        # copy that announces a chord the sources dropped is not a failure.
        repo = self.root / "CyberWords"
        write(repo / "package.json", "{}")
        write(
            repo / "frontend" / "src" / "App.tsx",
            "if (e.key === 'F1') openAbout();\n"
            "if (e.altKey && e.key === 'm') toggleMenu();\n",
        )
        write(
            repo / "frontend" / "src" / "components" / "TitleBar.tsx",
            '<button data-tooltip-kbd="F1"></button>\n'
            '<button data-tooltip-kbd="Alt+M"></button>\n',
        )
        write(
            repo / "frontend" / "src" / "obj" / "Debug" / "Dead.g.tsx",
            '<button data-tooltip-kbd="Ctrl+Shift+Q"></button>\n'
            "if (e.altKey && e.key === 'q') dead();\n",
        )
        write(
            repo / "frontend" / "src" / "components" / "bin" / "Echo.tsx",
            '<button data-tooltip-kbd="Ctrl+Shift+Z"></button>\n',
        )
        problems, summary = check_shortcuts.check_repo(repo)
        self.assertEqual(problems, [])
        # App.tsx announces nothing but carries a handler, so it is read on
        # both sides; the two generated .tsx files are not read at all.
        self.assertIn("2 announcement file(s)", summary)
        self.assertIn("2 handler file(s)", summary)

    def test_parity_is_skipped_without_a_sheet(self) -> None:
        write(
            self.root / "app.html",
            '<button class="menu-item"><span class="menu-label" data-i18n="reopen">Reabrir</span>'
            '<span class="menu-shortcut">Ctrl+Shift+T</span></button>\n',
        )
        rules = {"announce": [("app.html", [check_shortcuts.MENU_SPAN])], "kbd_sheet": []}
        self.assertEqual(check_shortcuts.parity_problems(self.root, rules, {}), [])

    def test_handler_without_keyboard_code_fails(self) -> None:
        repo = ViewerRepo(
            self.root,
            'data-tooltip-kbd="Alt+O"',
            "// Refactored: the keyboard code was moved somewhere else.\n",
        )
        problems, _ = repo.check()
        self.assertTrue(any("no handler chord was resolved" in p for p in problems))

    def test_handler_origins_name_the_file_line_and_rule(self) -> None:
        repo = ViewerRepo(
            self.root,
            'data-tooltip-kbd="Alt+O"',
            "document.addEventListener('keydown', (e) => {\n"
            "  if (e.altKey && !e.ctrlKey && e.key === 'o') openFolder();\n"
            "});\n",
        )
        origins: dict[str, list[tuple[str, int, str]]] = {}
        check_shortcuts.handler_chords(
            repo.path, check_shortcuts.APPS["CyberViewer"], origins
        )
        where, line, rule = origins["Alt+O"][0]
        self.assertEqual(where, "js/app.js")
        self.assertEqual(line, 2)
        self.assertEqual(rule, "key comparison")

    def test_csharp_and_rust_origins_name_the_line(self) -> None:
        seen: list[tuple[str, int, str]] = []
        check_shortcuts.cs_handler_chords(
            "if (e.KeyCode == Keys.Delete) {\n    Remove();\n}\n",
            {},
            lambda chord, line, rule: seen.append((chord, line, rule)),
        )
        self.assertIn(("Delete", 1, "key with modifiers"), seen)
        seen.clear()
        check_shortcuts.rust_handler_chords(
            "// Ctrl+K\nif ctrl && key == 'k' { }\n",
            {},
            lambda chord, line, rule: seen.append((chord, line, rule)),
        )
        self.assertIn(("Ctrl+K", 1, "chord literal"), seen)

    def test_rust_chords_inside_a_test_module_are_not_handlers(self) -> None:
        """A unit test asserting on a chord does not register it.

        CyberClock's tray tooltip test compares against the default chord, and
        reading that as a handler made one chord look claimed twice by the same
        file.
        """
        text = (
            "fn register() {\n"
            "    // Alt+Shift+C\n"
            "}\n"
            "\n"
            "#[cfg(test)]\n"
            "mod tests {\n"
            "    #[test]\n"
            "    fn tooltip() {\n"
            "        assert_eq!(format(Some(\"Alt+Shift+C\")), \"Alt+Shift+C\");\n"
            "    }\n"
            "}\n"
        )
        seen: list[tuple[str, int, str]] = []
        check_shortcuts.rust_handler_chords(
            text, {}, lambda chord, line, rule: seen.append((chord, line, rule))
        )
        lines = [line for _, line, _ in seen]
        self.assertIn(2, lines, "the comment above the test module still counts as a line")
        self.assertNotIn(9, lines, "the assertion inside #[cfg(test)] must not count")
        stripped = check_shortcuts.strip_rust_tests(text)
        self.assertEqual(
            len(stripped.splitlines()),
            len(text.splitlines()),
            "blanking must keep the line numbering",
        )
        self.assertNotIn("format(Some", stripped)

    def test_explain_prints_the_line_behind_a_resolution(self) -> None:
        repo = ViewerRepo(
            self.root,
            'data-tooltip-kbd="Alt+O"',
            "if (e.altKey && e.key === 'o') openFolder();\n",
        )
        out = io.StringIO()
        with redirect_stdout(out):
            code = check_shortcuts.main(
                ["check_shortcuts.py", "--explain", "Alt+O", str(repo.path)]
            )
        text = out.getvalue()
        self.assertEqual(code, 0)
        self.assertIn("EXPLAIN CyberViewer: Alt+O", text)
        self.assertIn("js/app.js:1", text)

    def test_explain_says_when_nothing_handles_the_chord(self) -> None:
        repo = ViewerRepo(
            self.root,
            'data-tooltip-kbd="Alt+O"',
            "if (e.altKey && e.key === 'o') openFolder();\n",
        )
        out = io.StringIO()
        with redirect_stdout(out):
            check_shortcuts.main(
                ["check_shortcuts.py", "--explain", "Ctrl+Q", str(repo.path)]
            )
        self.assertIn("no handler resolves it", out.getvalue())

    def test_json_report_carries_coverage_and_problems(self) -> None:
        repo = ViewerRepo(
            self.root,
            'data-tooltip-kbd="Ctrl+Shift+F"',
            "if (e.key === 'k') next();\n",
        )
        out = io.StringIO()
        with redirect_stdout(out):
            code = check_shortcuts.main(
                [
                    "check_shortcuts.py",
                    "--json",
                    "--baseline",
                    str(self.root / "missing-baseline.json"),
                    str(repo.path),
                ]
            )
        payload = json.loads(out.getvalue())
        self.assertEqual(code, 1)
        self.assertEqual(len(payload["failures"]), 1)
        app = payload["apps"][0]
        self.assertEqual(app["name"], "CyberViewer")
        self.assertEqual(app["announced"], 1)
        self.assertEqual(app["resolved"], 1)
        self.assertEqual(app["unannounced"], 1)
        self.assertEqual(app["duplicated"], 0)
        self.assertIn("Ctrl+Shift+F", app["problems"][0])

    def test_baseline_fails_when_resolved_drops_and_announcements_hold(self) -> None:
        repo = ViewerRepo(
            self.root,
            'data-tooltip-kbd="Alt+O"',
            "if (e.altKey && e.key === 'o') openFolder();\n",
        )
        report = check_shortcuts.inspect_repo(repo.path, with_origins=False)
        problems, _ = check_shortcuts.baseline_problems(
            [report], {"CyberViewer": {"announced": 1, "resolved": 4}}
        )
        self.assertEqual(len(problems), 1)
        self.assertIn("dropped from 4 to 1", problems[0])

    def test_baseline_allows_a_drop_when_the_announcement_dropped_too(self) -> None:
        repo = ViewerRepo(
            self.root,
            'data-tooltip-kbd="Alt+O"',
            "if (e.altKey && e.key === 'o') openFolder();\n",
        )
        report = check_shortcuts.inspect_repo(repo.path, with_origins=False)
        problems, warnings = check_shortcuts.baseline_problems(
            [report], {"CyberViewer": {"announced": 5, "resolved": 9}}
        )
        self.assertEqual(problems, [])
        self.assertTrue(any("announcements dropped" in warning for warning in warnings))

    def test_missing_baseline_entry_is_only_a_warning(self) -> None:
        repo = ViewerRepo(
            self.root,
            'data-tooltip-kbd="Alt+O"',
            "if (e.altKey && e.key === 'o') openFolder();\n",
        )
        report = check_shortcuts.inspect_repo(repo.path, with_origins=False)
        problems, warnings = check_shortcuts.baseline_problems([report], {})
        self.assertEqual(problems, [])
        self.assertTrue(any("no baseline entry" in warning for warning in warnings))

    def test_dead_allow_entry_is_reported_as_a_warning(self) -> None:
        repo = self.root / "CyberLauncher"
        write(repo / "package.json", "{}")
        write(repo / "src" / "App.tsx", "const item = { shortcut: 'Alt+Shift+K' };\n")
        write(repo / "src" / "CyberTerminal.tsx", "")
        write(repo / "electron" / "main.ts", "if (e.altKey && e.key === 'p') pinPrompt();\n")
        report = check_shortcuts.inspect_repo(repo, with_origins=False)
        self.assertTrue(
            any("Ctrl+A" in warning and "is dead" in warning for warning in report.warnings)
        )

    def test_allow_entry_a_handler_covers_is_reported_as_no_longer_needed(self) -> None:
        repo = self.root / "CyberLauncher"
        write(repo / "package.json", "{}")
        write(repo / "src" / "App.tsx", "const item = { shortcut: 'Ctrl+A' };\n")
        write(repo / "src" / "CyberTerminal.tsx", "")
        write(repo / "electron" / "main.ts", "if (e.ctrlKey && e.key === 'a') selectAll();\n")
        report = check_shortcuts.inspect_repo(repo, with_origins=False)
        self.assertTrue(
            any(
                "Ctrl+A" in warning and "no longer needed" in warning
                for warning in report.warnings
            )
        )

    def test_system_window_chords_are_exempt_without_a_handler(self) -> None:
        # The shell owns these, so an app may announce them before it ever
        # binds them; they must not go red, now or later.
        repo = ViewerRepo(
            self.root,
            'data-tooltip-kbd="Win+Left" data-keyshortcuts="Shift+Tab"',
            "<button class=\"menu-shortcut\">Ctrl+Shift+Tab</button>\n"
            "if (e.altKey && e.key === 'o') openFolder();\n",
        )
        problems, _ = repo.check()
        self.assertEqual(problems, [])

    def test_handler_chord_no_surface_announces_is_a_new_problem(self) -> None:
        repo = ViewerRepo(
            self.root,
            'data-tooltip-kbd="Alt+O"',
            "if (e.altKey && e.key === 'o') openFolder();\n"
            "if (e.altKey && e.key === 'p') printFile();\n",
        )
        report = check_shortcuts.inspect_repo(repo.path, with_origins=False)
        self.assertEqual(report.unannounced, {"Alt+P"})
        problems, _ = check_shortcuts.baseline_problems(
            [report], {"CyberViewer": {"announced": 1, "resolved": 2, "unannounced": []}}
        )
        self.assertEqual(len(problems), 1)
        self.assertIn("a handler resolves Alt+P but no surface announces it", problems[0])

    def test_unannounced_chord_recorded_in_the_baseline_passes(self) -> None:
        repo = ViewerRepo(
            self.root,
            'data-tooltip-kbd="Alt+O"',
            "if (e.altKey && e.key === 'o') openFolder();\n"
            "if (e.altKey && e.key === 'p') printFile();\n",
        )
        report = check_shortcuts.inspect_repo(repo.path, with_origins=False)
        problems, warnings = check_shortcuts.baseline_problems(
            [report],
            {"CyberViewer": {"announced": 1, "resolved": 2, "unannounced": ["Alt+P"]}},
        )
        self.assertEqual(problems, [])
        self.assertEqual(warnings, [])

    def test_baseline_entry_that_left_the_unannounced_set_warns(self) -> None:
        repo = ViewerRepo(
            self.root,
            'data-tooltip-kbd="Alt+O"',
            "if (e.altKey && e.key === 'o') openFolder();\n"
            "if (e.altKey && e.key === 'p') printFile();\n",
        )
        report = check_shortcuts.inspect_repo(repo.path, with_origins=False)
        problems, warnings = check_shortcuts.baseline_problems(
            [report],
            {
                "CyberViewer": {
                    "announced": 1,
                    "resolved": 2,
                    "unannounced": ["Alt+P", "Alt+O"],
                }
            },
        )
        self.assertEqual(problems, [])
        self.assertTrue(any("Alt+O left the unannounced set" in warning for warning in warnings))

    def test_platform_chords_are_not_reported_as_unannounced(self) -> None:
        repo = ViewerRepo(
            self.root,
            'data-tooltip-kbd="Alt+O"',
            "if (e.altKey && e.key === 'o') openFolder();\n"
            "if (e.altKey && e.key === 'F4') quitApp();\n",
        )
        report = check_shortcuts.inspect_repo(repo.path, with_origins=False)
        self.assertNotIn("Alt+F4", report.unannounced)

    def test_update_baseline_records_the_unannounced_chords(self) -> None:
        repo = ViewerRepo(
            self.root,
            'data-tooltip-kbd="Alt+O"',
            "if (e.altKey && e.key === 'o') openFolder();\n"
            "if (e.altKey && e.key === 'p') printFile();\n",
        )
        baseline = self.root / "baseline.json"
        with redirect_stdout(io.StringIO()):
            check_shortcuts.main(
                [
                    "check_shortcuts.py",
                    "--update-baseline",
                    "--baseline",
                    str(baseline),
                    str(repo.path),
                ]
            )
        recorded = json.loads(baseline.read_text(encoding="utf-8"))
        self.assertEqual(recorded["CyberViewer"]["unannounced"], ["Alt+P"])
        with redirect_stdout(io.StringIO()):
            code = check_shortcuts.main(
                ["check_shortcuts.py", "--baseline", str(baseline), str(repo.path)]
            )
        self.assertEqual(code, 0)

    def test_chord_claimed_in_two_files_is_a_new_duplicate(self) -> None:
        repo = ViewerRepo(
            self.root,
            'data-tooltip-kbd="Alt+O"',
            "if (e.altKey && e.key === 'o') openFolder();\n",
        )
        write(repo.path / "js" / "workspace.js", "if (e.altKey && e.key === 'o') openTab();\n")
        report = check_shortcuts.inspect_repo(repo.path, with_origins=False)
        self.assertEqual(set(report.duplicates), {"Alt+O"})
        problems, _ = check_shortcuts.baseline_problems(
            [report],
            {
                "CyberViewer": {
                    "announced": 1,
                    "resolved": 1,
                    "unannounced": [],
                    "duplicated": [],
                }
            },
        )
        self.assertEqual(len(problems), 1)
        self.assertIn("Alt+O is claimed by 2 handlers", problems[0])
        self.assertIn("js/app.js:1", problems[0])
        self.assertIn("js/workspace.js:1", problems[0])
        self.assertIn("one chord, one handler", problems[0])

    def test_chord_claimed_twice_in_one_file_is_a_new_duplicate(self) -> None:
        repo = ViewerRepo(
            self.root,
            'data-tooltip-kbd="Alt+O"',
            "if (e.altKey && e.key === 'o') openFolder();\n"
            "if (e.altKey && e.key === 'o') openTab();\n",
        )
        report = check_shortcuts.inspect_repo(repo.path, with_origins=False)
        self.assertEqual(report.duplicates, {"Alt+O": ["js/app.js:1", "js/app.js:2"]})
        problems, _ = check_shortcuts.baseline_problems(
            [report],
            {"CyberViewer": {"announced": 1, "resolved": 1, "unannounced": []}},
        )
        self.assertEqual(len(problems), 1)
        self.assertIn("js/app.js:1", problems[0])
        self.assertIn("js/app.js:2", problems[0])

    def test_duplicate_chord_recorded_in_the_baseline_passes(self) -> None:
        repo = ViewerRepo(
            self.root,
            'data-tooltip-kbd="Alt+O"',
            "if (e.altKey && e.key === 'o') openFolder();\n",
        )
        write(repo.path / "js" / "workspace.js", "if (e.altKey && e.key === 'o') openTab();\n")
        report = check_shortcuts.inspect_repo(repo.path, with_origins=False)
        problems, warnings = check_shortcuts.baseline_problems(
            [report],
            {
                "CyberViewer": {
                    "announced": 1,
                    "resolved": 1,
                    "unannounced": [],
                    "duplicated": ["Alt+O"],
                }
            },
        )
        self.assertEqual(problems, [])
        self.assertEqual(warnings, [])

    def test_duplicate_entry_that_left_the_set_warns(self) -> None:
        repo = ViewerRepo(
            self.root,
            'data-tooltip-kbd="Alt+O"',
            "if (e.altKey && e.key === 'o') openFolder();\n",
            extra_html='<button class="menu-shortcut">Alt+O</button>\n',
        )
        write(repo.path / "js" / "workspace.js", "if (e.altKey && e.key === 'o') openTab();\n")
        report = check_shortcuts.inspect_repo(repo.path, with_origins=False)
        problems, warnings = check_shortcuts.baseline_problems(
            [report],
            {
                "CyberViewer": {
                    "announced": 1,
                    "resolved": 1,
                    "unannounced": [],
                    "duplicated": ["Alt+O", "Alt+P"],
                }
            },
        )
        self.assertEqual(problems, [])
        self.assertTrue(
            any("Alt+P left the duplicated set" in warning for warning in warnings)
        )

    def test_update_baseline_records_the_duplicated_chords(self) -> None:
        repo = ViewerRepo(
            self.root,
            'data-tooltip-kbd="Alt+O"',
            "if (e.altKey && e.key === 'o') openFolder();\n",
        )
        write(repo.path / "js" / "workspace.js", "if (e.altKey && e.key === 'o') openTab();\n")
        baseline = self.root / "baseline.json"
        with redirect_stdout(io.StringIO()):
            check_shortcuts.main(
                [
                    "check_shortcuts.py",
                    "--update-baseline",
                    "--baseline",
                    str(baseline),
                    str(repo.path),
                ]
            )
        recorded = json.loads(baseline.read_text(encoding="utf-8"))
        self.assertEqual(recorded["CyberViewer"]["duplicated"], ["Alt+O"])
        with redirect_stdout(io.StringIO()):
            code = check_shortcuts.main(
                ["check_shortcuts.py", "--baseline", str(baseline), str(repo.path)]
            )
        self.assertEqual(code, 0)

    def test_unused_platform_exemption_is_not_reported_as_dead(self) -> None:
        repo = ViewerRepo(
            self.root,
            'data-tooltip-kbd="Alt+O"',
            "if (e.altKey && e.key === 'o') openFolder();\n",
        )
        report = check_shortcuts.inspect_repo(repo.path, with_origins=False)
        self.assertFalse(any("platform exemption" in warning for warning in report.warnings))


class NotesRepo:
    """A CyberNotes-shaped repository: chords live in the catalogs.

    The menu labels moved into src/locales/*.json and the chord is part of the
    visible text there, so the .tsx sources no longer spell it.
    """

    HANDLERS = (
        "src/components/MainApp.tsx",
        "src/components/NoteEditor.tsx",
        "src/components/NoteList.tsx",
        "src/components/TitleBar.tsx",
        "src/App.tsx",
        "electron/main.ts",
    )

    def __init__(self, root: Path, handler: str, catalog: str) -> None:
        self.path = root / "CyberNotes"
        self.path.mkdir()
        write(self.path / "package.json", "{}")
        for relative in self.HANDLERS:
            # The rule requires every declared source to exist.
            write(self.path / relative, "export const x = 1;\n")
        write(self.path / "src" / "components" / "TitleBar.tsx", handler)
        write(self.path / "src" / "locales" / "en.json", catalog)

    def check(self) -> tuple[list[str], str]:
        return check_shortcuts.check_repo(self.path)


class CyberNotesCatalogTest(unittest.TestCase):
    """The catalogs are an announcement source for CyberNotes."""

    def setUp(self) -> None:
        self._temporary = tempfile.TemporaryDirectory()
        self.root = Path(self._temporary.name)

    def tearDown(self) -> None:
        self._temporary.cleanup()

    def test_a_chord_in_the_catalog_announces_the_handler(self) -> None:
        repo = NotesRepo(
            self.root,
            "if (event.altKey && event.key === 'c') collapse();\n",
            '{\n  "sidebar": { "collapse": "Collapse all (Alt+C)" }\n}\n',
        )
        problems, _ = repo.check()
        # The .tsx sources never spell the chord: only the catalog announces it,
        # so a green run proves the catalog is an announcement source.
        self.assertEqual(problems, [])
        report = check_shortcuts.inspect_repo(repo.path, with_origins=False)
        self.assertEqual(report.announced, 1)
        self.assertNotIn("Alt+C", report.unannounced)

    def test_a_catalog_chord_without_a_handler_still_fails(self) -> None:
        repo = NotesRepo(
            self.root,
            "if (event.key === 'k') next();\n",
            '{\n  "sidebar": { "collapse": "Collapse all (Alt+C)" }\n}\n',
        )
        problems, _ = repo.check()
        self.assertTrue(
            any("announces Alt+C but no handler resolves it" in p for p in problems),
            problems,
        )


class CyberTraySettingsSearchTest(unittest.TestCase):
    """SettingsPanel resolves the Ctrl+F chord it announces."""

    def setUp(self) -> None:
        self._temporary = tempfile.TemporaryDirectory()
        self.root = Path(self._temporary.name)

    def tearDown(self) -> None:
        self._temporary.cleanup()

    def test_settings_panel_search_shortcut_resolves(self) -> None:
        repo = self.root / "CyberTray"
        write(repo / "package.json", "{}")
        for relative in ("src/App.tsx", "electron/main.ts", "electron/shelfWindow.ts"):
            write(repo / relative, "")
        write(
            repo / "src" / "components" / "SettingsPanel.tsx",
            'const input = <input aria-keyshortcuts="Control+F" />;\n'
            "const onKeyDown = (event: KeyboardEvent) => {\n"
            "  if ((event.ctrlKey || event.metaKey) && !event.altKey && !event.shiftKey && event.key.toLowerCase() === 'f') focus();\n"
            "};\n",
        )
        problems, summary = check_shortcuts.check_repo(repo)
        self.assertEqual(problems, [])
        self.assertIn("4 handler file(s)", summary)


class CyberGoSettingsSearchTest(unittest.TestCase):
    """SettingsModal resolves the Ctrl+F chord it announces."""

    def setUp(self) -> None:
        self._temporary = tempfile.TemporaryDirectory()
        self.root = Path(self._temporary.name)

    def tearDown(self) -> None:
        self._temporary.cleanup()

    def test_settings_modal_search_shortcut_resolves(self) -> None:
        repo = self.root / "CyberGo"
        write(repo / "package.json", "{}")
        for relative in ("src/App.tsx", "src/components/TitleBar.tsx", "electron/main.ts"):
            write(repo / relative, "")
        write(
            repo / "src" / "components" / "SettingsModal.tsx",
            'const input = <input aria-keyshortcuts="Control+F" />;\n'
            "const onKeyDown = (event: KeyboardEvent) => {\n"
            "  if ((event.ctrlKey || event.metaKey) && !event.altKey && !event.shiftKey && event.key.toLowerCase() === 'f') focus();\n"
            "};\n",
        )
        problems, summary = check_shortcuts.check_repo(repo)
        self.assertEqual(problems, [])
        self.assertIn("4 handler file(s)", summary)


class CyberWordsSettingsSearchTest(unittest.TestCase):
    """SettingsView resolves the Ctrl+F chord it announces."""

    def setUp(self) -> None:
        self._temporary = tempfile.TemporaryDirectory()
        self.root = Path(self._temporary.name)

    def tearDown(self) -> None:
        self._temporary.cleanup()

    def test_settings_view_search_shortcut_resolves(self) -> None:
        repo = self.root / "CyberWords"
        write(repo / "package.json", "{}")
        write(repo / "frontend" / "src" / "App.tsx", "")
        write(
            repo / "frontend" / "src" / "components" / "SettingsView.tsx",
            'const input = <TextField aria-keyshortcuts="Control+F" />;\n'
            "const onSearchKeyDown = (event: KeyboardEvent) => {\n"
            "  if (event.ctrlKey && !event.altKey && !event.shiftKey && event.key.toLowerCase() === 'f') focus();\n"
            "};\n",
        )
        problems, summary = check_shortcuts.check_repo(repo)
        self.assertEqual(problems, [])
        self.assertIn("2 handler file(s)", summary)


class CyberSnapEditorDirectoryTest(unittest.TestCase):
    """A new partial inside the editor directory is scanned as a handler source."""

    def setUp(self) -> None:
        self._temporary = tempfile.TemporaryDirectory()
        self.root = Path(self._temporary.name)

    def tearDown(self) -> None:
        self._temporary.cleanup()

    def test_a_new_editor_partial_resolves_its_chord(self) -> None:
        repo = self.root / "CyberSnap"
        write(
            repo / "src" / "CyberSnap" / "UI" / "Editor" / "EditorForm.cs",
            'private void Build() {\n'
            '    var item = new MenuItem { InputGestureText = "Ctrl+K" };\n'
            '}\n',
        )
        write(
            repo / "src" / "CyberSnap" / "UI" / "Editor" / "EditorForm.NewToolbar.cs",
            'private void OnKeyDown(object sender, KeyEventArgs e) {\n'
            '    if (e.Key == Key.K && Keyboard.Modifiers == ModifierKeys.Control) DoThing();\n'
            '}\n',
        )
        for relative in (
            "src/CyberSnap/UI/VideoTrimmerWindow.xaml.cs",
            "src/CyberSnap/UI/Controls/Placeholder.cs",
            "src/CyberSnap/Capture/Placeholder.cs",
            "src/CyberSnap/App/Placeholder.cs",
        ):
            write(repo / relative, "")
        report = check_shortcuts.inspect_repo(repo, with_origins=False)
        self.assertEqual(report.problems, [])
        self.assertEqual(report.announced, 1)
        self.assertEqual(report.resolved, 1)
        self.assertNotIn("Ctrl+K", report.unannounced)


if __name__ == "__main__":
    unittest.main()
