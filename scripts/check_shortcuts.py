#!/usr/bin/env python3
"""Validate that every announced keyboard shortcut has a handler.

A shortcut can be announced in a tooltip, a menu row, a shortcut sheet or an
accelerator label. If no keyboard code resolves the same chord, the hint is a
dead link: the user presses it and nothing happens.

The check is static on purpose, like check_tray_tooltips.py. It reads the
announcement surfaces and the keyboard handlers of each app, normalizes both
sides to the same chord spelling and reports every announced chord that the
handlers never produce.

Two further readings guard the announcements themselves: one chord bound to
two different actions in the same file, and a menu item and a shortcut-sheet
row that document the same action with different chords. The second applies to
every app that publishes a sheet: the rows come from the suite's
`menu-shortcut` convention and the labels they sit under, so a new sheet needs
no rule of its own.

The handlers get the same treatment: one chord claimed by two handler sites --
two files, two branches of one listener -- is reported, with the chords that
already clashed recorded in the baseline so only a new clash fails.

Usage:
    python3 scripts/check_shortcuts.py path/to/AppRepo [more repos...]

With no arguments the current directory is checked.

    --explain CHORD     print the file, line and rule behind each resolution
    --json              print the report as JSON instead of text
    --baseline PATH     coverage baseline to compare against (default: the
                        shortcut-baseline.json next to this script)
    --update-baseline   record the current coverage in the baseline file
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path
from typing import Callable

# Build output, not sources: `dotnet build` and bundlers copy the same files
# there, so scanning them double-counts announcements and grows with each build.
GENERATED_DIRS = {"obj", "bin"}

# Chords the platform owns. Apps announce them but never resolve them: the
# shell or the window manager does, so they are not dead links.
PLATFORM_CHORDS = {
    "Alt+F4",
    "Win+Up",
    "Win+Down",
    "Win+Left",
    "Win+Right",
    "Shift+Tab",
    "Ctrl+Shift+Tab",
    # Windows and platform conventions kept by the suite on purpose.
    "Ctrl+Shift+N",
    "Ctrl+Shift+T",
}

# Surfaces that announce a chord. Every pattern keeps the chord in group 1.
TOOLTIP_ATTR = r'data-tooltip-kbd="([^"]+)"'
ARIA_KEYS = r'(?:aria-keyshortcuts|data-keyshortcuts)="([^"]+)"'
MENU_SPAN = r'class="menu-shortcut"[^>]*>([^<]+)<'
JS_SHORTCUT = r"\bshortcut\s*[:=]\s*[\"']([^\"']+)[\"']"
# The same property naming a constant: { shortcut: OPEN_ACCELERATOR }.
JS_SHORTCUT_NAME = r"\bshortcut\s*[:=]\s*([A-Za-z_$][\w$]*)\b"
JS_KEYSHORTCUTS = r"\bkeyshortcuts\s*[:=]\s*[\"']([^\"']+)[\"']"
# A tooltip built as withShortcut(label, 'Ctrl+H'): the chord is an argument,
# not a property, so JS_SHORTCUT never sees it.
JS_WITH_SHORTCUT = r"withShortcut\([^,\n]*,\s*[\"']([^\"']+)[\"']"
# A keycap rendered inline: <kbd className="...">Esc</kbd>.
JS_KEYCAP = r"<kbd[^>]*>([^<]{1,20})</kbd>"
# Keycaps joined into one chord: <kbd>Ctrl</kbd>+<kbd>K</kbd>.
JSX_KEYCAP_RUN = re.compile(
    r"(?:<kbd[^>]*>[^<]{1,20}</kbd>\s*\+\s*)+<kbd[^>]*>[^<]{1,20}</kbd>",
    re.IGNORECASE,
)
# A title/aria-label whose whole value is one short chord: title="Ctrl+K".
# Anchored to the closing quote so prose or several chords never qualify.
JS_SHORT_ATTR_CHORD = (
    r'(?:title|aria-label)="\s*'
    r'((?:Ctrl|Alt|Shift|Win)(?:\+(?:Ctrl|Alt|Shift|Win))*\+[A-Za-z0-9?]{1,10})'
    r'\s*"'
)
# A chord written in tooltip text: `${t.search} (Alt+F)` or `(Shift+Enter)`.
JS_PAREN_CHORD = r"\(((?:Ctrl|Alt|Shift|Win)(?:\+(?:Ctrl|Alt|Shift|Win))*\+[A-Za-z0-9]+)\)"
DOTNET_WITH_SHORTCUT = r"WithShortcut(?:Hint)?\([^,]*,\s*\"([^\"]+)\""
DOTNET_CONST_SHORTCUT = r"WithShortcut(?:Hint)?\([^,]*,\s*KeyboardShortcuts\.(\w+)"
DOTNET_GESTURE = r"InputGestureText\s*=\s*\"([^\"]+)\""
DOTNET_CONST_GESTURE = r"InputGestureText\s*=\s*KeyboardShortcuts\.(\w+)"
# A themed tooltip attaches the chord as the third lambda:
#   Attach(control, () => "Zoom in", () => "Ctrl++")
# Both branches of a state ternary count (maximize announces Win+Up and Win+Down).
DOTNET_ATTACH_SHORTCUT = r"Attach\([^;]*?,\s*\(\)\s*=>[^;]*?,\s*\(\)\s*=>[^;]*?\"([^\"]+)\""
DOTNET_ATTACH_ALT = r"Attach\([^;]*?,\s*\(\)\s*=>[^;]*?,\s*\(\)\s*=>[^;]*?\?[^;]*?:\s*\"([^\"]+)\""
XAML_GESTURE = r'InputGestureText="([^"]+)"'
# A chord kept in a named constant: const OPEN = 'Ctrl+K' / const OPEN = "Ctrl+K"
# and the C# form const string Open = "Ctrl+K".
CHORD_CONSTANT = re.compile(
    r"\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*(?::\s*string\s*)?=\s*"
    r"(['\"`])([^'\"`\n]{1,40})\2"
)
DOTNET_CHORD_CONSTANT = re.compile(r'const\s+string\s+(\w+)\s*=\s*"([^"]+)"')
# const acc = NOMBRE: a local alias of a named chord, one hop only.
CHORD_CONSTANT_ALIAS = re.compile(
    r"\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*(?::\s*string\s*)?=\s*"
    r"([A-Za-z_$][\w$]*)\s*[;,]?\s*$",
    re.MULTILINE,
)
# globalShortcut.register(NOMBRE, …) and accelerator: NOMBRE, resolved from
# the constants above instead of a literal. The name may be a member chain:
# shortcuts.showHide.accelerator or DEFAULTS.toggle.accelerator.
NAMED_EXPR = r"[A-Za-z_$][\w$]*(?:\s*\.\s*[A-Za-z_$][\w$]*)*"
GLOBAL_SHORTCUT_NAME = re.compile(rf"globalShortcut\.register\(\s*({NAMED_EXPR})\b")
ACCELERATOR_NAME = re.compile(rf"\baccelerator\s*:\s*({NAMED_EXPR})\b")
# const acc = resolveHotkey(value): the registration names a local that a
# helper returns. The helper body is read separately, so this pattern only has
# to remember which constant the call may produce.
CHORD_CONSTANT_CALL = re.compile(
    r"\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*(?::\s*string\s*)?=\s*"
    r"([A-Za-z_$][\w$]*)\s*\([^)]*\)\s*[;,]?\s*$",
    re.MULTILINE,
)
# function resolveHotkey(...) { ... } with the constant it may return.
FUNCTION_DECLARATION = re.compile(
    # The closing brace may be indented: a module that wraps its body in an
    # IIFE keeps every function one level in, and an anchored `\n}` missed them.
    r"\bfunction\s+([A-Za-z_$][\w$]*)\s*\([^)]*\)\s*\{([\s\S]*?)\n[ \t]*\}"
)
# A chord nested in an object literal: const SHORTCUTS = { showHide: {…} }.
MEMBER_OBJECT = re.compile(
    r"\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*(?::\s*[^=\n;{]+)?=\s*\{"
)

MODIFIERS = {
    "control": "Ctrl",
    "ctrl": "Ctrl",
    "cmdorctrl": "Ctrl",
    "commandorcontrol": "Ctrl",
    "meta": "Win",
    "cmd": "Win",
    "win": "Win",
    "super": "Win",
    "alt": "Alt",
    "shift": "Shift",
    "mayús": "Shift",
    "mayus": "Shift",
    "⇧": "Shift",
}

MODIFIER_ORDER = ("Ctrl", "Alt", "Shift", "Win")

# A modifier must be spelled out: a glyph reads as part of the key that
# follows it, so a label such as Ctrl+⇧T is ambiguous. This applies to the
# shortcut surfaces only, never to arrow keys or to prose.
MODIFIER_GLYPHS = {
    "⇧": "Shift",
    "⌘": "Cmd",
    "⌥": "Alt",
    "⌃": "Ctrl",
    "⇪": "CapsLock",
    "⎇": "Alt",
    "⊞": "Win",
    "❖": "Win",
}

KEYS = {
    "esc": "Esc",
    "escape": "Esc",
    "del": "Delete",
    "delete": "Delete",
    "supr": "Delete",
    "space": "Space",
    "spacebar": "Space",
    "espacio": "Space",
    "enter": "Enter",
    "return": "Enter",
    "intro": "Enter",
    "tab": "Tab",
    "tabulador": "Tab",
    "backspace": "Backspace",
    "retroceso": "Backspace",
    "ins": "Insert",
    "insert": "Insert",
    "home": "Home",
    "inicio": "Home",
    "end": "End",
    "fin": "End",
    "pageup": "PageUp",
    "repag": "PageUp",
    "repág": "PageUp",
    "pagedown": "PageDown",
    "avpag": "PageDown",
    "avpág": "PageDown",
    "arrowleft": "Left",
    "arrowright": "Right",
    "arrowup": "Up",
    "arrowdown": "Down",
    "left": "Left",
    "right": "Right",
    "up": "Up",
    "down": "Down",
    "←": "Left",
    "→": "Right",
    "↑": "Up",
    "↓": "Down",
    "↵": "Enter",
    "⇥": "Tab",
    "⌫": "Backspace",
}

ENTITY_KEYS = {
    "&#8679;": "Shift",
    "&#8593;": "Up",
    "&#8595;": "Down",
    "&#8592;": "Left",
    "&#8594;": "Right",
}

KEY_ALIASES = {
    "oemcomma": ",",
    "oemperiod": ".",
    "oemquestion": "/",
    "oemplus": "+",
    "oemminus": "-",
    "oempipe": "|",
    "oemsemicolon": ";",
    "oemquotes": "'",
    "oemtilde": "`",
    "oemopenbrackets": "[",
    "oemclosebrackets": "]",
}


def glyph_modifier(label: str) -> tuple[str, str] | None:
    """Return the first modifier glyph in a label, with the name to write."""
    text = html.unescape(label)
    for glyph, name in MODIFIER_GLYPHS.items():
        if glyph in text:
            return glyph, name
    return None


def note_glyph(label: str, glyphed: list[str] | None) -> None:
    """Record a shortcut label that writes a modifier as a glyph."""
    if glyphed is not None and glyph_modifier(label):
        glyphed.append(label)


def decode(text: str) -> str:
    for entity, key in ENTITY_KEYS.items():
        text = text.replace(entity, key)
    text = html.unescape(text)
    return text.replace("&#8679;", "Shift").replace("&#8593;", "Up").replace("&#8595;", "Down")


def normalize(chord: str) -> str | None:
    """Return the canonical chord, or None when the label is not a chord."""
    chord = decode(chord).strip()
    if not chord or len(chord) > 40:
        return None
    if re.fullmatch(r"\d+", chord):
        return None
    # A plus key is written either as Ctrl++ or Ctrl+Plus; splitting on "+"
    # would drop it, so name it before parsing.
    if chord.endswith("++"):
        chord = f"{chord[:-2]}+Plus"
    parts = [part.strip() for part in chord.split("+") if part.strip()]
    if not parts:
        return None

    modifiers: list[str] = []
    key = None
    for part in parts:
        lowered = part.lower()
        if lowered in MODIFIERS:
            modifier = MODIFIERS[lowered]
            if modifier not in modifiers:
                modifiers.append(modifier)
            continue
        if key is not None:
            return None
        key = KEYS.get(lowered, part)
        if lowered in KEY_ALIASES:
            key = KEY_ALIASES[lowered]
        # Punctuation is spelled one way everywhere, so the minus and plus keys
        # compare equal whether they come from a tooltip or from Keys.Oemplus.
        key = {"+": "Plus", "-": "Minus"}.get(key, key)
        # Single letters, digits, F-keys, navigation and a few punctuation keys
        # are keyboard keys. Words such as "Rueda" or "Arrastrar" are gestures.
        if not (
            re.fullmatch(r"[A-Za-z0-9]", key)
            or re.fullmatch(r"F([1-9]|1[0-9]|2[0-4])", key, re.IGNORECASE)
            or key in {
                "Esc", "Enter", "Space", "Tab", "Backspace", "Delete", "Insert",
                "Home", "End", "PageUp", "PageDown", "Left", "Right", "Up", "Down",
                "?", ",", ".", "-", "=", "[", "]", ";", "'", "`", "\\", "/",
                "Plus", "Minus",
            }
        ):
            return None

    if key is None:
        return None
    # Punctuation alone is not a shortcut: it collides with prose, JSON escapes
    # and `replace('shortcut:', '')` snippets. The same key with a modifier is
    # unambiguous and stays.
    if not modifiers and key in {",", ".", ";", "/", "-", "=", "[", "]", "'", "`", "\\"}:
        return None
    if re.fullmatch(r"f([1-9]|1[0-9]|2[0-4])", key, re.IGNORECASE):
        key = key.upper()
    elif len(key) == 1:
        key = key.upper()
    modifiers.sort(key=lambda item: MODIFIER_ORDER.index(item))
    return "+".join([*modifiers, key])


def jsx_keycap_chords(text: str, glyphed: list[str] | None = None) -> set[str]:
    """Chords spelled as separate keycaps joined by `+` on one line."""
    found: set[str] = set()
    for run in JSX_KEYCAP_RUN.finditer(text):
        keys = [
            re.sub(r"<[^>]+>", "", keycap).strip()
            for keycap in re.findall(r"<kbd[^>]*>[^<]{1,20}</kbd>", run.group(0), re.IGNORECASE)
        ]
        label = "+".join(keys)
        note_glyph(label, glyphed)
        chord = normalize(label)
        if chord:
            found.add(chord)
    return found


# A menu item owns the chord printed next to its label, so the element that
# surrounds the shortcut is the identity of the announcement. Scanning stops at
# the previous element: an item without its own action must not inherit one.
ACTION_ATTR = re.compile(r'data-action="([^"]+)"')
I18N_ATTR = re.compile(r'data-i18n="([^"]+)"')


def announcement_identity(text: str, start: int) -> str:
    """Name the action that announces a chord, or "" when it has no id.

    Only an explicit action id is trusted. A label cannot identify an action:
    two menus in one file legitimately offer the same command with different
    wording, and a translated label names no stable key.
    """
    window = text[max(0, start - 800):start]
    closing = window.rfind("</button>")
    matches = list(ACTION_ATTR.finditer(window))
    if matches and matches[-1].start() > closing:
        return f"action:{matches[-1].group(1)}"
    return ""


def announcements(
    text: str,
    patterns: list[str],
    constants: dict[str, str],
    glyphed: list[str] | None = None,
    entries: list[tuple[str, str, str]] | None = None,
) -> set[str]:
    found: set[str] = set()
    if JS_SHORTCUT in patterns and JS_SHORTCUT_NAME not in patterns:
        # Every surface that announces a literal shortcut may name a constant
        # instead, so the two readings travel together.
        patterns = [*patterns, JS_SHORTCUT_NAME]
    if JS_KEYCAP in patterns:
        # A run is one chord; leave the individual keycaps out so the final
        # letter does not also count as a shortcut on its own.
        found |= jsx_keycap_chords(text, glyphed)
        text = JSX_KEYCAP_RUN.sub(" ", text)
    for pattern in patterns:
        for match in re.finditer(pattern, text):
            value = match.group(1)
            if value in constants:
                value = constants[value]
            note_glyph(value, glyphed)
            chord = normalize(value)
            if chord:
                found.add(chord)
                identity = ""
                if entries is not None:
                    identity = announcement_identity(text, match.start())
                if identity:
                    entries.append((pattern, identity, chord))
    return found


def kbd_sheet_chords(text: str, glyphed: list[str] | None = None) -> set[str]:
    """Read a shortcut sheet: one <dt> holding one or more <kbd> keycaps."""
    found: set[str] = set()
    for row in re.finditer(r"<dt[^>]*>(.*?)</dt>", text, re.DOTALL):
        keys = re.findall(r"<kbd[^>]*>(.*?)</kbd>", row.group(1), re.DOTALL)
        if not keys:
            continue
        label = "+".join(re.sub(r"<[^>]+>", "", key).strip() for key in keys)
        note_glyph(label, glyphed)
        chord = normalize(label)
        if chord:
            found.add(chord)
    return found


# ── Handler evidence ─────────────────────────────────────────────────────────

KEY_COMPARE = re.compile(
    r"(?:(?:\b(?:e|event|ev|keyEvent)\.)?(?:key|code|Key)(?:\.toLowerCase\(\))?|"
    r"keyCode|KeyCode)\s*(?:={2,3}|!={1,2})\s*"
    r"(?:['\"]([^'\"]{1,14})['\"]|(?:Key|Keys)\.(\w+)|(\d+))"
)
CASE_KEY = re.compile(r"\bcase\s+['\"]([^'\"]{1,14})['\"]\s*:")
SHORT_VAR_COMPARE = re.compile(
    r"\b([a-zA-Z_$][\w$]{0,2})\s*(?:={2,3}|!={1,2})\s*['\"]([^'\"]{1,14})['\"]"
)
SHIFT_TERNARY = re.compile(r"shiftKey\s*\?\s*['\"]([^'\"]{1,8})['\"]\s*:\s*['\"]([^'\"]{1,8})['\"]")
CS_KEY = re.compile(r"\b(?:Key|Keys)\.(\w+)")
CS_MODIFIER = re.compile(
    r"ModifierKeys\.(Control|Alt|Shift|Windows)"
    r"(?:\s*(?:\||,)\s*ModifierKeys\.(Control|Alt|Shift|Windows))*"
)
CS_EVENT_MODIFIER = re.compile(r"\b(?:e|event|ev)\.(Control|Alt|Shift)\b")
CS_MODIFIER_NAMES = {"control", "alt", "shift", "windows", "none"}
GLOBAL_SHORTCUT = re.compile(r"globalShortcut\.register\(\s*['\"]([^'\"]+)['\"]")
CHORD_LITERAL = re.compile(
    r"(?:Ctrl|Control|Alt|Shift|Win|Meta|Cmd|Super)"
    r"(?:\+(?:Ctrl|Control|Alt|Shift|Win|Meta|Cmd|Super))*\+[A-Za-z0-9?.,;'\[\]/`=\\-]+"
)
ANNOUNCEMENT_LINE = re.compile(
    r"shortcut\s*[:=]|keyshortcuts|data-tooltip-kbd|aria-keyshortcuts|"
    r"WithShortcut|menu-shortcut|InputGestureText|const\s+string\s+\w+\s*="
)
NEGATED = re.compile(
    r"!\s*(?:e\.|event\.|ev\.)?"
    r"(ctrlKey|metaKey|altKey|shiftKey|isCtrl|isAlt|isShift|isCtrlOrCmd|isCmdOrCtrl|ctrl|alt|shift)\b"
)


def modifier_flags(fragment: str) -> dict[str, bool]:
    """Read positive and negated modifier mentions out of one expression."""
    flags: dict[str, bool] = {}
    for match in NEGATED.finditer(fragment):
        name = match.group(1).lower()
        if "ctrl" in name or "meta" in name:
            flags["Ctrl"] = False
        elif "alt" in name:
            flags["Alt"] = False
        elif "shift" in name:
            flags["Shift"] = False
    cleaned = NEGATED.sub("", fragment)
    for name, modifier in (
        ("ctrlKey", "Ctrl"), ("metaKey", "Ctrl"), ("isCtrl", "Ctrl"),
        ("altKey", "Alt"), ("isAlt", "Alt"),
        ("shiftKey", "Shift"), ("isShift", "Shift"),
        ("ctrl", "Ctrl"), ("alt", "Alt"), ("shift", "Shift"),
        ("isCtrlOrCmd", "Ctrl"), ("isCmdOrCtrl", "Ctrl"),
    ):
        if re.search(rf"\b{name}\b", cleaned):
            flags[modifier] = True
    return flags


def make_chord(flags: dict[str, bool], key: str) -> str | None:
    if key == " ":
        key = "Space"
    if key.startswith("Key") and len(key) > 3:
        key = key[3:]
    elif key.startswith("Digit") and len(key) > 5:
        key = key[5:]
    elif key.startswith("Numpad") and len(key) > 6:
        key = key[6:]
    key = KEYS.get(key.lower(), key)
    if key.lower() in KEY_ALIASES:
        key = KEY_ALIASES[key.lower()]
    if len(key) == 1:
        key = key.upper()
    if key.lower().startswith("vk_"):
        key = key[3:]
    if re.fullmatch(r"[a-z]", key):
        key = key.upper()
    if re.fullmatch(r"d(\d)", key.lower()):
        key = key[1]
    elif re.fullmatch(r"numpad(\d)", key.lower()):
        key = key[6:]
    modifiers = [modifier for modifier in MODIFIER_ORDER if flags.get(modifier)]
    return normalize("+".join([*modifiers, key]))


def guard_flags(line: str) -> dict[str, bool]:
    """Modifiers required by an early-return guard such as `if (!e.altKey) return;`."""
    if not re.search(r"\)\s*(?:return|continue|break)\b", line):
        return {}
    flags: dict[str, bool] = {}
    for group in re.findall(r"!\(([^)]*)\)", line):
        for name, modifier in (("ctrlKey", "Ctrl"), ("metaKey", "Ctrl"), ("altKey", "Alt"), ("shiftKey", "Shift")):
            if name in group:
                flags[modifier] = True
    for name in NEGATED.findall(line):
        if "ctrl" in name or "meta" in name:
            flags["Ctrl"] = True
        elif "alt" in name:
            flags["Alt"] = True
        elif "shift" in name:
            flags["Shift"] = True
    return flags


def following_modifiers(lines: list[str], index: int) -> dict[str, bool]:
    """Modifiers checked inside the body of a case label."""
    for line in lines[index + 1:index + 4]:
        if not re.search(r"\b(if|else\s+if)\s*\(", line):
            continue
        if KEY_COMPARE.search(line) or CASE_KEY.search(line):
            continue
        flags = modifier_flags(line)
        if flags:
            return flags
    return {}


def block_modifier_flags(
    lines: list[str], index: int, distance: int = 30
) -> list[dict[str, bool]]:
    """Positive modifiers used inside the block opened on lines[index].

    Both forms make the chord modifier-specific: a branch (`if (e.shiftKey)`)
    and an argument (`delete(…, e.shiftKey)`). The walk stops at the brace that
    closes the key check, so a sibling check below it does not count.
    """
    depth = lines[index].count("{") - lines[index].count("}")
    if depth <= 0:
        return []
    branches: list[dict[str, bool]] = []
    for line in lines[index + 1:index + 1 + distance]:
        if depth <= 0:
            break
        # Skip the `} else if` of a sibling branch and nested key comparisons.
        if not line.lstrip().startswith("}") and not KEY_COMPARE.search(line):
            flags = {name: value for name, value in modifier_flags(line).items() if value}
            if flags:
                branches.append(flags)
        depth += line.count("{") - line.count("}")
    return branches


def preceding_modifiers(lines: list[str], index: int) -> dict[str, bool]:
    """Modifiers of the if-condition that gates a key comparison."""
    merged: dict[str, bool] = {}
    for line in reversed(lines[max(0, index - 60):index]):
        if KEY_COMPARE.search(line) or CASE_KEY.search(line):
            continue
        if re.search(r"\)\s*(?:return|continue|break)\b", line):
            # An early-return guard requires only its negated modifiers:
            # `if (!e.altKey) return` gates Alt chords, while
            # `if (e.ctrlKey) return` excludes Ctrl ones.
            guard = guard_flags(line)
            if guard:
                return guard
            continue
        flags = modifier_flags(line)
        if flags:
            for modifier, value in flags.items():
                merged.setdefault(modifier, value)
        if re.search(r"\b(if|else\s+if)\s*\(", line) and merged:
            return merged
    return merged


def guard_before(lines: list[str], index: int, distance: int = 40) -> dict[str, bool]:
    """Nearest early-return guard above a line, ignoring intervening code."""
    for line in reversed(lines[max(0, index - distance):index]):
        flags = guard_flags(line)
        if flags:
            return flags
    return {}


def case_context_flags(lines: list[str], index: int) -> dict[str, bool]:
    """Modifiers of the if that wraps the switch owning a case label."""
    switch = None
    for position in range(index, max(0, index - 80), -1):
        if re.search(r"\bswitch\s*\(", lines[position]):
            switch = position
            break
    if switch is None:
        return {}
    return preceding_modifiers(lines, switch)


def js_handler_chords(
    text: str,
    constants: dict[str, str] | None = None,
    members: dict[str, str] | None = None,
    emit: Callable[[str, int, str], None] | None = None,
) -> set[str]:
    constants = constants or {}
    members = members or {}
    found: set[str] = set()

    def add(chord: str | None, line: int, rule: str) -> None:
        """Keep the chord and, when asked, where and why it was read."""
        if not chord:
            return
        found.add(chord)
        if emit is not None:
            emit(chord, line, rule)
    # `const keyLower = e.key.toLowerCase()` is the same comparison as `e.key`;
    # fold the alias back so the patterns below can read it.
    aliases = set(
        re.findall(
            r"\b(?:const|let|var)\s+(\w+)\s*=\s*(?:[\w.$]+\.)?(?:key|code)(?:\.toLowerCase\(\))?\b",
            text,
        )
    )
    # A local named altKey/ctrlKey is a modifier capture (e.altKey), not a key
    # alias; folding it would erase the modifier from every comparison.
    aliases -= {"key", "code", "tag", "altKey", "ctrlKey", "shiftKey", "metaKey"}
    # A one-letter alias such as `const k = event.key` would also rewrite the
    # 'k' inside a comparison or a keycap string, so leave it alone; longer
    # aliases (`keyLower`) are unambiguous.
    for alias in {name for name in aliases if len(name) > 1}:
        text = re.sub(rf"\b{re.escape(alias)}\b", "key", text)
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if ANNOUNCEMENT_LINE.search(line):
            continue
        if re.search(r"\b(if|case|===|==|matchShortcut|accelerator|keyMatches|shortcutMatches)\b", line):
            for literal in CHORD_LITERAL.finditer(line):
                # The key charset includes the quote key and the punctuation
                # that follows an object field, so trim the JS syntax first:
                #   accelerator: 'Alt+Shift+R',  ->  Alt+Shift+R
                value = literal.group(0).rstrip(",;")
                opening = line[max(0, literal.start() - 1):literal.start()]
                if opening in {"'", '"', "`"} and value.endswith(opening):
                    value = value[:-1]
                add(normalize(value), index + 1, "chord literal")
        # A menu item or a system-wide binding is a handler too, even when the
        # line never compares a key: accelerator: 'Alt+Shift+R' and
        # globalShortcut.register('Alt+G', …).
        for match in GLOBAL_SHORTCUT.finditer(line):
            add(normalize(match.group(1)), index + 1, "globalShortcut.register literal")
        # The registration may name a chord instead of spelling it:
        # globalShortcut.register(SHOW, …) with const SHOW = 'Alt+Shift+R', or
        # point at a nested property: shortcuts.showHide.accelerator.
        for match in GLOBAL_SHORTCUT_NAME.finditer(line):
            add(named_chord(match.group(1), constants, members), index + 1, "globalShortcut.register name")
        for match in ACCELERATOR_NAME.finditer(line):
            add(named_chord(match.group(1), constants, members), index + 1, "accelerator name")
        for match in SHORT_VAR_COMPARE.finditer(line):
            if match.group(1) in {"key", "code", "Key", "tag"}:
                continue
            flags = modifier_flags(line) or preceding_modifiers(lines, index)
            rule = "short variable guard" if "!=" in match.group(0) else "short variable comparison"
            add(make_chord(flags, match.group(2)), index + 1, rule)
        for match in KEY_COMPARE.finditer(line):
            raw = match.group(1) or match.group(2) or match.group(3)
            if raw and raw.isdigit():
                raw = f"F{raw}" if 112 <= int(raw) <= 135 else chr(int(raw)) if 65 <= int(raw) <= 90 else raw
            if not raw:
                continue
            if raw.startswith("Key") and len(raw) > 3:
                raw = raw[3:]
            elif raw.startswith("Digit") and len(raw) > 5:
                raw = raw[5:]
            elif raw.startswith("Numpad") and len(raw) > 6:
                raw = raw[6:]
            # `key !== 'Tab'` names a chord the branch rejects, so it still
            # resolves it but is not a claim on it: two exclusions of the same
            # key are not two handlers fighting over it.
            guards = "!=" in match.group(0)
            rule = "key guard" if guards else "key comparison"
            candidates = [modifier_flags(line)]
            if not any(candidates[0].values()) or len(KEY_COMPARE.findall(line)) > 1:
                candidates.append(preceding_modifiers(lines, index))
            for flags in candidates:
                add(make_chord(flags, raw), index + 1, rule)
            # A block that uses a modifier handles the chord with it too:
            #   if (e.key === 'Enter') { if (e.shiftKey) previous(); }
            for flags in block_modifier_flags(lines, index):
                add(make_chord(flags, raw), index + 1, rule)
        case = CASE_KEY.search(line)
        if case and not KEY_COMPARE.search(line):
            # A switch over e.key inherits the modifiers around it, and a case
            # body may narrow that with its own modifier check. Both forms are
            # real bindings, so each one contributes.
            candidates = [modifier_flags(line)]
            if not candidates[0]:
                candidates.extend([
                    case_context_flags(lines, index),
                    following_modifiers(lines, index),
                ])
            for flags in candidates:
                add(make_chord(flags, case.group(1)), index + 1, "case key")
        keyed_action = re.match(r"\s*((?:Key[A-Z]|Digit\d|Numpad\d|F\d{1,2}))\s*:", line)
        if keyed_action:
            flags = guard_before(lines, index) or preceding_modifiers(lines, index)
            add(make_chord(flags, keyed_action.group(1)), index + 1, "keyed action")
        ternary = SHIFT_TERNARY.search(line)
        if ternary:
            for key in ternary.groups():
                add(make_chord({"Shift": True}, key), index + 1, "shift ternary")
                add(make_chord({}, key), index + 1, "shift ternary")
    # Range handlers: Alt+0..9 and the digit/numpad branches are real bindings
    # even though no single key comparison names them.
    if re.search(r"\baltKey\b", text) and re.search(
        r"startsWith\(['\"]Digit['\"]\)|key\s*>=\s*['\"]0['\"]\s*&&[^\n]*key\s*<=\s*['\"]9['\"]", text
    ):
        start = re.search(r"\baltKey\b", text).start()
        line = text.count("\n", 0, start) + 1
        for digit in range(10):
            add(f"Alt+{digit}", line, "alt digit range")
    return found


def cs_handler_chords(
    text: str,
    constants: dict[str, str] | None = None,
    emit: Callable[[str, int, str], None] | None = None,
) -> set[str]:
    found: set[str] = set()

    def add(chord: str | None, line: int, rule: str) -> None:
        """Keep the chord and, when asked, where and why it was read."""
        if not chord:
            return
        found.add(chord)
        if emit is not None:
            emit(chord, line, rule)

    for index, line in enumerate(text.splitlines()):
        if ANNOUNCEMENT_LINE.search(line):
            # Constants announce, they do not handle. The resolver still names
            # the same key on its own line.
            continue
        for literal in CHORD_LITERAL.finditer(line):
            add(normalize(literal.group(0)), index + 1, "chord literal")

        keys = [token for token in CS_KEY.findall(line) if token.lower() not in CS_MODIFIER_NAMES]
        if not keys:
            continue

        mapping = {"Control": "Ctrl", "Alt": "Alt", "Shift": "Shift", "Windows": "Win"}
        modifier_sets: list[frozenset[str]] = []

        names = re.findall(r"ModifierKeys\.(Control|Alt|Shift|Windows)", line)
        names.extend(name for name in CS_KEY.findall(line) if name.lower() in {"control", "alt", "shift"})
        if names:
            modifier_sets.append(frozenset(mapping[name] for name in names))
            # A line may hold alternatives (Ctrl or Ctrl+Shift) for the same
            # key, so each modifier alone is also a real mapping.
            modifier_sets.extend(frozenset({mapping[name]}) for name in names)
        event_modifiers = CS_EVENT_MODIFIER.findall(line)
        if event_modifiers:
            modifier_sets.append(frozenset(mapping[name] for name in event_modifiers))
        unique_sets = list(dict.fromkeys(modifier_sets)) or [frozenset()]

        for flags in unique_sets:
            for key in keys:
                add(make_chord({flag: True for flag in flags}, key), index + 1, "key with modifiers")
    return found


def strip_rust_tests(text: str) -> str:
    """Blank `#[cfg(test)]` modules, keeping the line count.

    A test module asserts on the same chord the code registers, so reading it
    as a handler site reports one chord claimed twice by the same file. The
    body is blanked rather than removed so line numbers stay comparable.
    """
    lines = text.splitlines(keepends=True)
    out: list[str] = []
    index = 0
    while index < len(lines):
        if "#[cfg(test)]" not in lines[index]:
            out.append(lines[index])
            index += 1
            continue
        # Keep the attribute line, then blank from the opening brace of the
        # module that follows until the brace depth returns to zero.
        out.append(lines[index])
        index += 1
        depth = 0
        started = False
        while index < len(lines):
            line = lines[index]
            opened = line.count("{")
            closed = line.count("}")
            depth += opened - closed
            if opened and not started:
                started = True
            blanked = "" if not line.strip() else " " * (len(line.rstrip("\r\n")))
            ending = line[len(line.rstrip("\r\n")):]
            out.append(blanked + ending)
            index += 1
            if started and depth <= 0:
                break
        continue
    return "".join(out)


def rust_handler_chords(
    text: str,
    constants: dict[str, str] | None = None,
    emit: Callable[[str, int, str], None] | None = None,
) -> set[str]:
    found: set[str] = set()
    for index, line in enumerate(strip_rust_tests(text).splitlines()):
        for literal in CHORD_LITERAL.finditer(line):
            chord = normalize(literal.group(0))
            if chord:
                found.add(chord)
                if emit is not None:
                    emit(chord, index + 1, "chord literal")
    return found


# ── Per-app rules ────────────────────────────────────────────────────────────

APPS: dict[str, dict] = {
    "CyberClock": {
        "kind": "js",
        "handlers": ["src/main/app.js", "src/float/float.js", "src/float/cal.js", "src/tray/tray.js"],
        # The global show/hide chord is registered by the Rust backend: the
        # default value lives in settings.rs and lib.rs normalizes and
        # registers it, so neither is visible to the JS pass.
        "extra_handlers": [
            ("rust", "src-tauri/src/settings.rs"),
            ("rust", "src-tauri/src/lib.rs"),
        ],
        "announce": [
            # aria-keyshortcuts is how the settings search field announces
            # Ctrl+F to assistive technology; without it the chord was handled
            # but reported as undiscoverable.
            ("src/main/index.html", [TOOLTIP_ATTR, JS_PAREN_CHORD, JS_SHORT_ATTR_CHORD, ARIA_KEYS]),
            ("src/main/app.js", [JS_SHORTCUT, JS_PAREN_CHORD]),
        ],
    },
    "CyberFeeds": {
        "kind": "js",
        "handlers": [
            "src/renderer/src/App.tsx",
            "src/renderer/src/components/ArticleList.tsx",
            "src/renderer/src/components/ArticleViewer.tsx",
            "src/renderer/src/components/TopBar.tsx",
            "src/shared/shortcuts.ts",
            "src/main/index.ts",
            "src/main/ipc.ts",
            "src/main/tray.ts",
        ],
        "announce": [
            (
                "src/renderer/src/**/*.tsx",
                [
                    TOOLTIP_ATTR,
                    JS_SHORTCUT,
                    JS_WITH_SHORTCUT,
                    JS_KEYCAP,
                    JS_PAREN_CHORD,
                    ARIA_KEYS,
                    JS_SHORT_ATTR_CHORD,
                ],
            )
        ],
    },
    "CyberFiles": {
        "kind": "js",
        "handlers": ["src/App.tsx", "src/components"],
        "extra_handlers": [("rust", "src-tauri/src/main.rs")],
        "announce": [
            (
                "src/**/*.tsx",
                [JS_SHORTCUT, JS_KEYSHORTCUTS, TOOLTIP_ATTR, JS_PAREN_CHORD, JS_SHORT_ATTR_CHORD],
            )
        ],
    },
    "CyberGo": {
        "kind": "js",
        "handlers": [
            "src/App.tsx",
            "src/components/TitleBar.tsx",
            "src/components/SettingsModal.tsx",
            "electron/main.ts",
        ],
        "announce": [
            (
                "src/**/*.tsx",
                [JS_SHORTCUT, TOOLTIP_ATTR, JS_PAREN_CHORD, JS_SHORT_ATTR_CHORD, ARIA_KEYS],
            )
        ],
    },
    "CyberLauncher": {
        "kind": "js",
        "handlers": ["src/App.tsx", "src/CyberTerminal.tsx", "electron/main.ts"],
        "announce": [
            (
                "src/**/*.tsx",
                [JS_SHORTCUT, JS_KEYSHORTCUTS, TOOLTIP_ATTR, JS_PAREN_CHORD, JS_SHORT_ATTR_CHORD],
            )
        ],
        # Text fields and the embedded terminal implement editing natively; the
        # context-menu rows name those native actions, not app bindings.
        "allow": {
            "Ctrl+A": "native text editing",
            "Ctrl+C": "native text editing",
            "Ctrl+V": "native text editing",
            "Ctrl+X": "native text editing",
            "Ctrl+Y": "native text editing",
            "Ctrl+Z": "native text editing",
        },
    },
    "CyberManager": {
        "kind": "cs",
        "handlers": [
            "src/CyberManager.UI/MainWindow.xaml.cs",
            # The window's key handlers moved out of MainWindow.xaml.cs into the
            # responsibility partials; only this one resolves chords.
            "src/CyberManager.UI/MainWindow.KeyboardShortcuts.cs",
            "src/CyberManager.UI/Controls/KeyboardShortcuts.cs",
            "src/CyberManager.UI/Controls/CompactProcessView.xaml.cs",
            "src/CyberManager.UI/Dialogs/ProcessPropertiesWindow.xaml.cs",
            "src/CyberManager.UI/Services/GlobalHotkeyService.cs",
        ],
        "announce": [
            ("src/CyberManager.UI/**/*.cs", [DOTNET_WITH_SHORTCUT, DOTNET_CONST_SHORTCUT, DOTNET_GESTURE, DOTNET_CONST_GESTURE]),
            ("src/CyberManager.UI/**/*.xaml", [XAML_GESTURE]),
        ],
    },
    "CyberNotes": {
        "kind": "js",
        "handlers": [
            "src/components/MainApp.tsx", "src/components/NoteEditor.tsx",
            "src/components/NoteList.tsx", "src/components/TitleBar.tsx",
            "src/App.tsx", "electron/main.ts",
        ],
        "announce": [
            (
                "src/**/*.tsx",
                [JS_SHORTCUT, JS_KEYSHORTCUTS, TOOLTIP_ATTR, JS_PAREN_CHORD, JS_SHORT_ATTR_CHORD],
            ),
            # The menu labels moved into the catalogs and the chord is part of
            # the visible text there, so the catalogs announce it now. Without
            # this source the check read 14 announcements against 43 before.
            ("src/locales/*.json", [JS_PAREN_CHORD]),
        ],
        # The editor engine owns these: TipTap binds Mod-b/i/u and Mod-z/y, and
        # the clipboard chords are native inside the contenteditable.
        "allow": {
            "Ctrl+B": "TipTap bold binding",
            "Ctrl+I": "TipTap italic binding",
            "Ctrl+U": "TipTap underline binding",
            "Ctrl+Z": "TipTap undo binding",
            "Ctrl+Y": "TipTap redo binding",
            "Ctrl+C": "native clipboard",
            "Ctrl+V": "native clipboard",
        },
    },
    "CyberPaste": {
        "kind": "js",
        "handlers": [
            "frontend/src/App.tsx", "frontend/src/hooks",
            "frontend/src/components", "frontend/src/windows",
        ],
        "announce": [
            (
                "frontend/src/**/*.tsx",
                [JS_SHORTCUT, JS_KEYSHORTCUTS, TOOLTIP_ATTR, JS_PAREN_CHORD, JS_SHORT_ATTR_CHORD],
            )
        ],
        # Context-menu mnemonics are resolved at runtime from `keyHint`, so a
        # single letter has no literal comparison to find.
        "allow": {"T": "context-menu keyHint"},
    },
    "CyberPDF": {
        "kind": "cs",
        "handlers": ["src/CyberPDF.UI/MainWindow.cs", "src/CyberPDF.UI/Controls/PageViewer.cs"],
        "announce": [
            (
                "src/CyberPDF.UI/MainWindow.cs",
                [DOTNET_WITH_SHORTCUT, DOTNET_GESTURE, DOTNET_ATTACH_SHORTCUT, DOTNET_ATTACH_ALT],
            ),
        ],
    },
    "CyberSnap": {
        "kind": "cs",
        "handlers": [
            # Whole editor directory: the editor window, its partials and the
            # toolbar/menu controls live there, so new files are scanned too.
            "src/CyberSnap/UI/Editor",
            # The Trimmer window resolves its own chords in PreviewKeyDown, and the
            # title-bar More menu announces them with InputGestureText.
            "src/CyberSnap/UI/VideoTrimmerWindow.xaml.cs",
            "src/CyberSnap/UI/Controls",
            "src/CyberSnap/Capture",
            "src/CyberSnap/App",
        ],
        "announce": [
            ("src/CyberSnap/UI/**/*.cs", [DOTNET_WITH_SHORTCUT, DOTNET_GESTURE]),
            ("src/CyberSnap/Capture/**/*.cs", [DOTNET_WITH_SHORTCUT, DOTNET_GESTURE]),
        ],
    },
    "CyberTray": {
        "kind": "js",
        # The shelf window's key handlers (Alt+F4 quit gesture, Alt-held flag)
        # moved out of main.ts into the window factory; only this file and
        # main.ts resolve chords on the main-process side. SettingsPanel owns
        # the settings search Ctrl+F chord in the renderer.
        "handlers": [
            "src/App.tsx",
            "electron/main.ts",
            "electron/shelfWindow.ts",
            "src/components/SettingsPanel.tsx",
        ],
        "announce": [
            (
                "src/**/*.tsx",
                [
                    JS_SHORTCUT,
                    TOOLTIP_ATTR,
                    JS_WITH_SHORTCUT,
                    JS_KEYCAP,
                    JS_PAREN_CHORD,
                    ARIA_KEYS,
                    JS_SHORT_ATTR_CHORD,
                ],
            )
        ],
    },
    "CyberViewer": {
        "kind": "js",
        # lib/hotkey.js holds the default chord, and the helper that resolves a
        # setting to the chord it registers. The main process imports it, so the
        # registration is only resolvable while this file is read too.
        "handlers": ["js/app.js", "js/workspace.js", "js/video-player.js", "main.js", "lib/hotkey.js"],
        "announce": [
            ("CyberViewer.html", [TOOLTIP_ATTR, MENU_SPAN, ARIA_KEYS, JS_PAREN_CHORD, JS_SHORT_ATTR_CHORD]),
            # The tray menu prints the toggle chord beside its row, and the row
            # is built by the script rather than written in the HTML.
            ("js/tray-menu.js", [JS_SHORTCUT]),
        ],
        # The sheet is the reference for the actions the menu prints next to
        # their label, so the two are compared; no extra rule is needed.
        "kbd_sheet": ["CyberViewer.html"],
    },
    "CyberWords": {
        "kind": "js",
        "handlers": ["frontend/src/App.tsx", "frontend/src/components"],
        "announce": [
            (
                "frontend/src/**/*.tsx",
                [JS_SHORTCUT, TOOLTIP_ATTR, JS_PAREN_CHORD, JS_SHORT_ATTR_CHORD, ARIA_KEYS],
            )
        ],
        # The context-menu rows name the editing commands the text field
        # implements natively (undo, redo and the clipboard).
        "allow": {
            "Ctrl+A": "native text editing",
            "Ctrl+C": "native clipboard",
            "Ctrl+V": "native clipboard",
            "Ctrl+X": "native text editing",
            "Ctrl+Y": "native text editing",
            "Ctrl+Z": "native text editing",
        },
    },
    "CyberWall": {
        "kind": "cs",
        "handlers": [
            "src/CyberWall.UI/MainWindow.xaml.cs",
            "src/CyberWall.UI/Controls/KeyboardShortcuts.cs",
            "src/CyberWall.UI/Views/SettingsView.xaml.cs",
        ],
        "announce": [
            ("src/CyberWall.UI/**/*.cs", [DOTNET_WITH_SHORTCUT, DOTNET_CONST_SHORTCUT, DOTNET_GESTURE, DOTNET_CONST_GESTURE]),
            ("src/CyberWall.UI/**/*.xaml", [XAML_GESTURE]),
        ],
    },
}


def blank_comments(text: str) -> str:
    """Replace comment text with spaces, keeping every line in place.

    A chord that only exists in a comment is not handled by the code, so the
    comment must not count as evidence. Blanking instead of deleting keeps the
    line numbering and brace depth that the block heuristics read.
    """
    chars = list(text)
    index = 0
    length = len(text)
    quote = ""
    while index < length:
        char = text[index]
        if quote:
            if char == "\\" and index + 1 < length:
                index += 2
                continue
            if char == quote:
                quote = ""
            index += 1
            continue
        if char in "'\"`":
            quote = char
            index += 1
            continue
        # A regex literal is not a string, but it can hold a quote:
        # `.replace(/'/g, "&#39;")` carries a lone apostrophe. Read as a string
        # open, it leaves the scanner inside "a string" for the rest of the
        # file, so every later comment is read as code and a chord written
        # there counts as a handler. Skip the literal with its own rule.
        if char == "/" and not text.startswith(("//", "/*"), index):
            end = skip_regex_literal(text, index)
            if end is not None:
                index = end
                continue
        for opening, closing in (("//", "\n"), ("/*", "*/"), ("<!--", "-->")):
            if not text.startswith(opening, index):
                continue
            end = text.find(closing, index + len(opening))
            end = length if end == -1 else end + len(closing)
            for position in range(index, end):
                if chars[position] != "\n":
                    chars[position] = " "
            index = end
            break
        else:
            index += 1
    return "".join(chars)


def regex_can_start(text: str, index: int) -> bool:
    """True when the `/` at index opens a regex literal instead of dividing.

    JavaScript decides by the token before it: a value (identifier, number,
    closing bracket) makes `/` a division; an operator, a comma, a colon, an
    opening bracket, a keyword or the start of a line makes it a regex.
    """
    position = index - 1
    while position >= 0 and text[position] in " \t\r\n":
        position -= 1
    if position < 0:
        return True
    previous = text[position]
    if previous in ")]}":
        return False
    if previous.isalnum() or previous in "_$":
        word = text[: position + 1].split()
        return (word[-1] if word else "") in {
            "return", "typeof", "case", "do", "else", "in", "of", "new",
            "delete", "void", "throw", "instanceof", "yield", "await",
        }
    return True


def skip_regex_literal(text: str, index: int) -> int | None:
    """Return the index past the regex literal at index, or None for a `/`.

    A literal ends at the first unescaped `/` outside a character class. When
    the scan reaches a line break or the end of the file first, this was a
    division after all, so the caller leaves the slash alone instead of
    swallowing the rest of the file. A `/` that starts a comment never gets
    here: the caller checks those prefixes first.
    """
    if not regex_can_start(text, index):
        return None
    position = index + 1
    length = len(text)
    in_class = False
    while position < length:
        char = text[position]
        if char == "\\":
            position += 2
            continue
        if char == "[":
            in_class = True
        elif char == "]":
            in_class = False
        elif char == "/" and not in_class:
            position += 1
            while position < length and text[position].isalpha():
                position += 1
            return position
        elif char == "\n":
            return None
        position += 1
    return None


def read(path: Path) -> str:
    text = path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
    return blank_comments(text)


def chord_constants(
    text: str,
    helpers: dict[str, str] | None = None,
    known: dict[str, str] | None = None,
) -> dict[str, str]:
    """Named chord constants, including one-hop aliases of another constant.

    `helpers` carries function bodies gathered across the app and `known` the
    chords already resolved in other files, so a local that calls an imported
    helper can reach a constant declared outside this file.
    """
    found: dict[str, str] = dict(known or {})
    for name, value in DOTNET_CHORD_CONSTANT.findall(text):
        found[name] = value
    for match in CHORD_CONSTANT.finditer(text):
        value = match.group(3)
        # A template literal with an interpolation is not a constant chord.
        if "${" in value:
            continue
        found[match.group(1)] = value
    for _ in range(4):
        before = dict(found)
        for alias, target in CHORD_CONSTANT_ALIAS.findall(text):
            if target in found:
                found.setdefault(alias, found[target])
        if found == before:
            break
    # `const acc = resolveHotkey(value)` reaches the chord through a helper.
    # The helper is folded into the constants under the local name so the
    # registration that reads it resolves like any other named chord.
    for _ in range(4):
        before = dict(found)
        for local, helper in CHORD_CONSTANT_CALL.findall(text):
            chord = returned_chord(text, helper, found, helpers)
            if chord is not None:
                found.setdefault(local, chord)
        if found == before:
            break
    return found


def returned_chord(
    text: str,
    helper: str,
    constants: dict[str, str],
    helpers: dict[str, str] | None = None,
) -> str | None:
    """The chord a small helper may return, or None when it is not obvious.

    The registration `globalShortcut.register(acc, …)` is only as resolvable
    as the function behind `acc`. Reading the whole body would mean guessing
    at branches, so this looks for the two shapes that actually ship: a
    `return NAME` of a known constant, and a fallback `s || NAME` where NAME
    is the default the app registers when the setting is empty.

    `helpers` carries the function bodies gathered across the app, because the
    helper may be imported from another file: `const acc = resolveHotkey(x)`
    in the main process can name a function that lives in a shared module.
    """
    bodies = []
    for name, body in FUNCTION_DECLARATION.findall(text):
        if name == helper:
            bodies.append(body)
    if not bodies and helpers:
        shared = helpers.get(helper)
        if shared is not None:
            bodies.append(shared)
    for body in bodies:
        # `return s || DEFAULT_HOTKEY;` -- the default the app falls back to.
        for fallback in re.findall(r"\breturn\b[^;\n]*\|\|\s*([A-Za-z_$][\w$]*)", body):
            if fallback in constants:
                return constants[fallback]
        # `return DEFAULT_HOTKEY;`
        for direct in re.findall(r"\breturn\s+([A-Za-z_$][\w$]*)\s*;", body):
            if direct in constants:
                return constants[direct]
        return None
    return None


def helper_bodies(text: str) -> dict[str, str]:
    """Every top-level function body in one file, keyed by function name."""
    return {name: body for name, body in FUNCTION_DECLARATION.findall(text)}


def _skip_string(text: str, index: int) -> int:
    """Index just past the quoted literal that starts at text[index]."""
    quote = text[index]
    index += 1
    while index < len(text):
        if text[index] == "\\":
            index += 2
            continue
        if text[index] == quote:
            return index + 1
        index += 1
    return index


def _skip_value(text: str, index: int) -> int:
    """Index just past one value that is not an object literal."""
    depth = 0
    while index < len(text):
        char = text[index]
        if char in "'\"`":
            index = _skip_string(text, index)
            continue
        if char in "([{":
            depth += 1
        elif char in ")]}":
            if depth == 0:
                return index
            depth -= 1
        elif char == "," and depth == 0:
            return index
        index += 1
    return index


def _object_members(
    text: str, index: int, prefix: tuple[str, ...], found: dict[str, str]
) -> int:
    """Read one object literal and record its key: "chord" pairs by path."""
    index += 1  # the opening brace
    while index < len(text):
        while index < len(text) and text[index] in " \t\r\n,":
            index += 1
        if index >= len(text):
            return index
        if text[index] == "}":
            return index + 1
        if text.startswith("...", index):
            index = _skip_value(text, index + 3)
            continue
        if text[index] in "'\"":
            end = _skip_string(text, index)
            key = text[index + 1:end - 1]
            index = end
        else:
            match = re.match(r"[\w$]+", text[index:])
            if not match:
                # Computed key or unexpected syntax: leave this object alone
                # rather than guess at paths it does not have.
                return index + 1
            key = match.group(0)
            index += match.end()
        while index < len(text) and text[index] in " \t\r\n":
            index += 1
        if index < len(text) and text[index] == ":":
            index += 1
            while index < len(text) and text[index] in " \t\r\n":
                index += 1
            if index < len(text) and text[index] == "{":
                index = _object_members(text, index, (*prefix, key), found)
                continue
            if index < len(text) and text[index] in "'\"":
                end = _skip_string(text, index)
                chord = normalize(text[index + 1:end - 1])
                if chord:
                    found[".".join((*prefix, key))] = chord
                index = end
                continue
        index = _skip_value(text, index)
    return index


def chord_members(text: str) -> dict[str, str]:
    """Chord literals nested in object literals, keyed by their dotted path.

    A settings table or a menu descriptor keeps hotkeys one level down, and
    the registration only names the property (`SHORTCUTS.showHide.accelerator`).
    Reading the literal is what turns that reference into a chord.
    """
    found: dict[str, str] = {}
    for match in MEMBER_OBJECT.finditer(text):
        paths: dict[str, str] = {}
        _object_members(text, match.end() - 1, (), paths)
        for path, chord in paths.items():
            found[f"{match.group(1)}.{path}"] = chord
    return found


def named_chord(
    expression: str,
    constants: dict[str, str] | None = None,
    members: dict[str, str] | None = None,
) -> str | None:
    """Resolve a dotted reference to a chord, or None when it stays opaque.

    A path that exists as a member (or as a plain chord constant) is exact. A
    longer chain may be reached through another name, so its tail after the
    root is matched against the member paths (`settings.shortcuts` carrying
    `DEFAULTS.shortcuts`). The tail keeps at least two segments: one segment
    alone says nothing about which object the property belongs to. A tail that
    fits several different chords is ambiguous, so it resolves to nothing
    instead of picking one.
    """
    constants = constants or {}
    members = members or {}
    path = re.sub(r"\s+", "", expression)
    if not path:
        return None
    if path in members:
        return members[path]
    if path in constants:
        return normalize(constants[path])
    parts = path.split(".")
    if len(parts) < 3:
        return None
    tail = ".".join(parts[1:])
    hits = {chord for key, chord in members.items() if key.endswith(f".{tail}")}
    return hits.pop() if len(hits) == 1 else None


def is_test_file(path: Path) -> bool:
    name = path.name.lower()
    return ".test." in name or ".spec." in name or "/tests/" in path.as_posix()


def is_generated(repo: Path, path: Path) -> bool:
    """True for a path inside a build-output directory such as obj/ or bin/.

    Those directories hold compiler copies of files that were already read, so
    a chord would be counted twice at best: a generated file can also announce
    a chord the real sources no longer have, and the tree grows with every
    build. Only directories are skipped, never a file that happens to be named
    `obj.cs`.
    """
    parts = path.relative_to(repo).parts if path.is_relative_to(repo) else path.parts
    return any(part.lower() in GENERATED_DIRS for part in parts)


def is_glob(source: str) -> bool:
    return any(character in source for character in "*?[")


def gather(
    repo: Path, patterns: list[tuple[str, list[str]]]
) -> tuple[set[str], dict[str, str], list[Path], list[tuple[Path, str]], list[tuple[Path, str, str, str]]]:
    """Return announced chords, constants, files, glyph labels and claims."""
    chords: set[str] = set()
    constants: dict[str, str] = {}
    examined: set[Path] = set()
    glyphed: list[tuple[Path, str]] = []
    claims: list[tuple[Path, str, str, str]] = []
    for source, _ in patterns:
        for path in sorted(repo.glob(source)):
            if not path.is_file() or is_test_file(path) or is_generated(repo, path):
                continue
            text = read(path)
            examined.add(path)
            constants.update(chord_constants(text))
    for source, regexes in patterns:
        for path in sorted(repo.glob(source)):
            if not path.is_file() or is_test_file(path) or is_generated(repo, path):
                continue
            labels: list[str] = []
            entries: list[tuple[str, str, str]] = []
            chords |= announcements(read(path), regexes, constants, labels, entries)
            glyphed.extend((path, label) for label in labels)
            claims.extend((path, *entry) for entry in entries)
    return chords, constants, sorted(examined), glyphed, claims


def duplicate_problems(repo: Path, claims: list[tuple[Path, str, str, str]]) -> list[str]:
    """Report one chord bound to several actions on the same surface.

    A surface is one file and one announcement pattern: a tooltip and a menu
    row may name the same chord for the same action, but two rows of the same
    menu may not, because only one of them can ever fire. Only announcements
    that carry an explicit action id take part; the rest have no identity to
    compare, so they are left alone instead of being paired by their wording.
    """
    owners: dict[tuple[str, str, str], set[str]] = {}
    for path, family, identity, chord in claims:
        key = (path.relative_to(repo).as_posix(), family, chord)
        owners.setdefault(key, set()).add(identity)
    problems: list[str] = []
    for (path, _, chord), identities in sorted(owners.items()):
        if len(identities) < 2:
            continue
        names = ", ".join(f'"{name}"' for name in sorted(identities))
        problems.append(
            f"{repo.name}: {path} announces {chord} for {names}; one chord, one action"
        )
    return problems


def duplicate_handler_chords(
    sites: dict[str, list[tuple[str, int, str]]],
) -> dict[str, list[str]]:
    """Chords claimed by more than one handler site, with those sites.

    A chord handled in two components or in two branches of the same file is
    not always a bug -- Escape closes whichever dialog is open -- so the
    baseline keeps the ones that were already there and only a chord that
    starts clashing now fails. Rule repeats on one line are one site: a key
    comparison and the modifier branch under it describe the same binding.
    Guards are not claims: a `key !== 'Tab'` mention names the chord it keeps
    out, so it neither adds a site nor counts as one.
    """
    duplicates: dict[str, list[str]] = {}
    for chord, claims in sites.items():
        places = sorted(
            {(where, line) for where, line, rule in claims if not rule.endswith("guard")}
        )
        if len(places) < 2:
            continue
        duplicates[chord] = [f"{where}:{line}" for where, line in places]
    return duplicates


SHEET_ROW = re.compile(r"<dt[^>]*>(.*?)</dt>(.*?)(?=<div\b|</dl>|$)", re.DOTALL)


def sheet_rows(text: str) -> dict[str, set[str]]:
    """Shortcut-sheet rows keyed by the i18n key that labels them."""
    rows: dict[str, set[str]] = {}
    for row in SHEET_ROW.finditer(text):
        keys = re.findall(r"<kbd[^>]*>(.*?)</kbd>", row.group(1), re.DOTALL)
        if not keys:
            continue
        label = "+".join(re.sub(r"<[^>]+>", "", key).strip() for key in keys)
        chord = normalize(label)
        if not chord:
            continue
        identity = I18N_ATTR.search(row.group(2))
        if identity:
            rows.setdefault(identity.group(1), set()).add(chord)
    return rows


def menu_identity(text: str, start: int) -> str:
    """The i18n key of the menu item that prints a chord, else its action."""
    window = text[max(0, start - 800):start]
    closing = window.rfind("</button>")
    for pattern in (I18N_ATTR, ACTION_ATTR):
        matches = list(pattern.finditer(window))
        if matches and matches[-1].start() > closing:
            return matches[-1].group(1)
    return ""


def menu_rows(
    text: str, patterns: list[str], constants: dict[str, str]
) -> dict[str, set[str]]:
    """Menu chords keyed by the label or action that names the item."""
    rows: dict[str, set[str]] = {}
    for pattern in patterns:
        for match in re.finditer(pattern, text):
            value = match.group(1)
            if value in constants:
                value = constants[value]
            chord = normalize(value)
            identity = menu_identity(text, match.start())
            if chord and identity:
                rows.setdefault(identity, set()).add(chord)
    return rows


def parity_problems(
    repo: Path, rules: dict, constants: dict[str, str]
) -> list[str]:
    """Report an action the menu and the shortcut sheet spell differently.

    Any app that publishes a sheet takes part: the menu rows are the ones the
    suite prints as `menu-shortcut` in its announcement sources, and the sheet
    rows are labelled with their i18n keys. A missing sheet is already a
    problem of its own, so this check stays quiet instead of repeating it.
    """
    sheets = rules.get("kbd_sheet", [])
    if not sheets:
        return []
    menu: dict[str, set[str]] = {}
    for source, regexes in rules["announce"]:
        if MENU_SPAN not in regexes:
            continue
        for path in sorted(repo.glob(source)):
            if not path.is_file() or is_test_file(path) or is_generated(repo, path):
                continue
            for identity, chords in menu_rows(read(path), [MENU_SPAN], constants).items():
                menu.setdefault(identity, set()).update(chords)
    sheet: dict[str, set[str]] = {}
    for relative in sheets:
        path = repo / relative
        if not path.is_file():
            continue
        for identity, chords in sheet_rows(read(path)).items():
            sheet.setdefault(identity, set()).update(chords)
    # A key may cover two contexts (an image and a video both say "full
    # screen"), so one key can hold several chords. The menu chord still has to
    # be one of them: a chord documented under another row is not the chord the
    # menu promises for this action.
    problems: list[str] = []
    for identity, chords in sorted(menu.items()):
        documented = sheet.get(identity)
        if not documented or documented & chords:
            continue
        problems.append(
            f"{repo.name}: menu offers {'/'.join(sorted(chords))} for \"{identity}\" "
            f"but the shortcut sheet documents {'/'.join(sorted(documented))}"
        )
    return problems


def handler_chords(
    repo: Path,
    rules: dict,
    origins: dict[str, list[tuple[str, int, str]]] | None = None,
) -> tuple[set[str], list[Path], dict[str, list[tuple[str, int, str]]]]:
    """Every resolved chord, the files examined and the sites behind each one.

    The sites are collected whether or not the caller asked for provenance:
    two sites for one chord is how a conflict is found, and that check must not
    depend on `--explain` being on.
    """
    found: set[str] = set()
    examined: set[Path] = set()
    extractors = {"js": js_handler_chords, "cs": cs_handler_chords, "rust": rust_handler_chords}
    sources: list[tuple[str, Path, str]] = []

    def add(kind: str, path: Path) -> None:
        if path.is_file() and not is_test_file(path) and not is_generated(repo, path):
            sources.append((kind, path, read(path)))
            examined.add(path)

    for relative in rules["handlers"]:
        path = repo / relative
        if path.is_dir():
            for child in sorted(path.rglob("*")):
                if child.suffix in {".cs", ".ts", ".tsx", ".js", ".jsx"}:
                    add(rules["kind"], child)
        else:
            add(rules["kind"], path)
    for kind, relative in rules.get("extra_handlers", []):
        add(kind, repo / relative)
    # A constant chord may be declared in one handler file and registered in
    # another, so collect the names across the app first. A helper a
    # registration calls may live in a shared module, so its body is gathered
    # here too and handed to every file's constant pass.
    helpers: dict[str, str] = {}
    for _, _, text in sources:
        helpers.update(helper_bodies(text))
    # A file may resolve its local through a constant declared in a file read
    # later, as `main.js` does with the shared hotkey module. Repeat the pass
    # until the set stops growing so file order cannot decide the outcome.
    constants: dict[str, str] = {}
    for _ in range(4):
        before = dict(constants)
        for _, _, text in sources:
            constants.update(chord_constants(text, helpers, constants))
        if constants == before:
            break
    # A hotkey table and the registration that reads it may live in different
    # files, so the nested literals are collected across the app too.
    members: dict[str, str] = {}
    for _, _, text in sources:
        members.update(chord_members(text))
    sites = {} if origins is None else origins
    for kind, path, text in sources:
        where = path.relative_to(repo).as_posix()

        def emit(chord: str, line: int, rule: str, where: str = where) -> None:
            sites.setdefault(chord, []).append((where, line, rule))

        if kind == "js":
            found.update(js_handler_chords(text, constants, members, emit))
        else:
            found.update(extractors[kind](text, constants, emit))
    return found, sorted(examined), sites


class Report:
    """What one app's rules found, with the provenance behind each chord.

    A plain class on purpose: the tests load this file through importlib
    without registering it in sys.modules, and a dataclass cannot resolve its
    own module there.
    """

    def __init__(
        self,
        name: str,
        problems: list[str] | None = None,
        warnings: list[str] | None = None,
        summary: str = "",
        announced: int = 0,
        resolved: int = 0,
        origins: dict[str, list[tuple[str, int, str]]] | None = None,
        unannounced: set[str] | None = None,
        duplicates: dict[str, list[str]] | None = None,
    ) -> None:
        self.name = name
        self.problems = [] if problems is None else problems
        self.warnings = [] if warnings is None else warnings
        self.summary = summary
        self.announced = announced
        self.resolved = resolved
        self.origins = {} if origins is None else origins
        self.unannounced = set() if unannounced is None else unannounced
        self.duplicates = {} if duplicates is None else duplicates


def inspect_repo(repo: Path, with_origins: bool = True) -> Report:
    rules = APPS.get(repo.name)
    if rules is None:
        if any(repo.glob("*.sln")) or any(repo.glob("package.json")):
            return Report(repo.name, [f"{repo.name}: no shortcut rules are registered for this app"])
        return Report(repo.name)

    announced, constants, announce_files, glyphed, claims = gather(repo, rules["announce"])
    examined_announcements = set(announce_files)
    problems: list[str] = []
    warnings: list[str] = []
    for relative in rules.get("kbd_sheet", []):
        path = repo / relative
        if path.is_file():
            labels: list[str] = []
            announced |= kbd_sheet_chords(read(path), labels)
            glyphed.extend((path, label) for label in labels)
            examined_announcements.add(path)
        else:
            problems.append(f"{repo.name}: shortcut sheet {relative} is gone")

    origins: dict[str, list[tuple[str, int, str]]] = {}
    handled, handler_files, sites = handler_chords(
        repo, rules, origins if with_origins else None
    )
    handled |= set(rules.get("handled_extra", []))
    duplicates = duplicate_handler_chords(sites)

    # A rule only guards the app while its sources still exist. A renamed
    # directory or file would otherwise leave both sides empty and the check
    # green without examining anything.
    for source, _ in rules["announce"]:
        if not is_glob(source) and not (repo / source).is_file():
            problems.append(f"{repo.name}: announcement source {source} is gone")
    for relative in [*rules["handlers"], *[path for _, path in rules.get("extra_handlers", [])]]:
        if not (repo / relative).exists():
            problems.append(f"{repo.name}: handler source {relative} is gone")
    if not examined_announcements:
        problems.append(f"{repo.name}: no announcement source matched; nothing was examined")
    if not handler_files:
        problems.append(f"{repo.name}: no handler source matched; nothing was examined")
    if not handled:
        problems.append(f"{repo.name}: no handler chord was resolved; the handler files hold no keyboard code")

    problems.extend(duplicate_problems(repo, claims))
    problems.extend(parity_problems(repo, rules, constants))

    allowed = rules.get("allow", {})
    # An exemption is a promise with a reason. Once the reason stops holding --
    # the chord is handled, or nothing announces it -- the entry only hides the
    # next problem, so it is called out even though it does not fail the run.
    for chord, reason in sorted(allowed.items()):
        if chord not in announced:
            warnings.append(
                f"{repo.name}: exemption for {chord} ({reason}) is dead: nothing announces it"
            )
        elif chord in handled:
            warnings.append(
                f"{repo.name}: exemption for {chord} ({reason}) is no longer needed: "
                "a handler resolves it"
            )
    # The platform set is a fixed list of chords the shell owns, not a set of
    # exemptions that can go stale: an app may announce one tomorrow, so being
    # unused today says nothing. Only the per-app `allow` entries are curated.
    for chord in sorted(announced - handled - PLATFORM_CHORDS - set(allowed)):
        problems.append(f"{repo.name}: announces {chord} but no handler resolves it")

    reported: set[tuple[str, str]] = set()
    for path, label in glyphed:
        hit = glyph_modifier(label)
        if not hit:
            continue
        key = (path.as_posix(), label)
        if key in reported:
            continue
        reported.add(key)
        glyph, name = hit
        problems.append(
            f"{repo.name}: {path.relative_to(repo).as_posix()} writes the {name} modifier "
            f"as {glyph} in \"{label}\"; spell it out"
        )
    summary = (
        f"{len(examined_announcements)} announcement file(s), {len(handler_files)} handler file(s), "
        f"{len(announced)} announced, {len(handled)} resolved"
    )
    return Report(
        repo.name,
        problems,
        warnings,
        summary,
        len(announced),
        len(handled),
        origins,
        handled - announced - PLATFORM_CHORDS,
        duplicates,
    )


def check_repo(repo: Path) -> tuple[list[str], str]:
    """The plain report, without provenance, for callers that only need it."""
    report = inspect_repo(repo, with_origins=False)
    return report.problems, report.summary


BASELINE_PATH = Path(__file__).resolve().parent / "shortcut-baseline.json"


def load_baseline(path: Path) -> dict[str, dict[str, int]]:
    """Recorded coverage per app, or nothing when the file is not there yet."""
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def write_baseline(path: Path, reports: list[Report]) -> None:
    """Record the coverage of the checked apps, keeping the other entries."""
    recorded = load_baseline(path)
    for report in reports:
        recorded[report.name] = {
            "announced": report.announced,
            "resolved": report.resolved,
            "unannounced": sorted(report.unannounced),
            "duplicated": sorted(report.duplicates),
        }
    path.write_text(json.dumps(recorded, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def baseline_problems(
    reports: list[Report], baseline: dict[str, dict[str, int]]
) -> tuple[list[str], list[str]]:
    """Compare coverage with the baseline and report a silent loss.

    Losing a resolution is a regression only while the app still announces the
    same shortcuts: when the announcement went away too, the shortcut was
    removed on purpose and the resolved count is allowed to follow.

    The reverse direction starts from what the code already binds: a handler
    chord no surface announces is a shortcut the user cannot discover. The
    baseline keeps the ones that were there before -- most are editor or
    platform bindings -- so only a newly added one fails.
    """
    problems: list[str] = []
    warnings: list[str] = []
    for report in reports:
        recorded = baseline.get(report.name)
        if recorded is None:
            warnings.append(
                f"{report.name}: no baseline entry; record one with --update-baseline"
            )
            continue
        if report.resolved < recorded["resolved"] and report.announced >= recorded["announced"]:
            problems.append(
                f"{report.name}: resolved shortcuts dropped from {recorded['resolved']} to "
                f"{report.resolved} while announcements held at {report.announced}"
            )
        if report.announced < recorded["announced"]:
            warnings.append(
                f"{report.name}: announcements dropped from {recorded['announced']} to "
                f"{report.announced}; refresh the baseline if that was on purpose"
            )
        known = set(recorded.get("unannounced", []))
        for chord in sorted(report.unannounced - known):
            problems.append(
                f"{report.name}: a handler resolves {chord} but no surface announces it"
            )
        stale = sorted(known - report.unannounced)
        if stale:
            warnings.append(
                f"{report.name}: {', '.join(stale)} left the unannounced set; "
                "refresh the baseline"
            )
        known_clashes = set(recorded.get("duplicated", []))
        for chord in sorted(set(report.duplicates) - known_clashes):
            places = report.duplicates[chord]
            problems.append(
                f"{report.name}: {chord} is claimed by {len(places)} handlers "
                f"({', '.join(places)}); one chord, one handler"
            )
        unclashed = sorted(known_clashes - set(report.duplicates))
        if unclashed:
            warnings.append(
                f"{report.name}: {', '.join(unclashed)} left the duplicated set; "
                "refresh the baseline"
            )
    return problems, warnings


def print_explanation(reports: list[Report], chord: str) -> None:
    """Print the file, line and rule behind every resolution of one chord."""
    normalized = normalize(chord) or chord
    for report in reports:
        print(f"EXPLAIN {report.name}: {normalized}")
        origins = report.origins.get(normalized, [])
        for where, line, rule in origins:
            print(f"  {where}:{line}  {rule}")
        if not origins:
            print("  no handler resolves it")


def report_json(
    reports: list[Report], failures: list[str], warnings: list[str], explain: str | None
) -> dict:
    apps: list[dict] = []
    for report in reports:
        entry: dict = {
            "name": report.name,
            "announced": report.announced,
            "resolved": report.resolved,
            "unannounced": len(report.unannounced),
            "duplicated": len(report.duplicates),
            "summary": report.summary,
            "problems": report.problems,
            "warnings": report.warnings,
        }
        if explain:
            normalized = normalize(explain) or explain
            entry["explain"] = [
                {"where": f"{where}:{line}", "rule": rule}
                for where, line, rule in report.origins.get(normalized, [])
            ]
        apps.append(entry)
    return {"apps": apps, "failures": failures, "warnings": warnings}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        description="Validate that every announced keyboard shortcut has a handler."
    )
    parser.add_argument("repos", nargs="*", help="app repositories to check")
    parser.add_argument("--explain", metavar="CHORD", help="show where a chord is handled")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    parser.add_argument("--baseline", type=Path, default=BASELINE_PATH, help="coverage baseline")
    parser.add_argument(
        "--update-baseline", action="store_true", help="record the current coverage"
    )
    arguments = parser.parse_args(argv[1:])

    targets = [Path(argument) for argument in arguments.repos] or [Path.cwd()]
    reports = [
        inspect_repo(target.resolve(), with_origins=bool(arguments.explain))
        for target in targets
    ]

    if arguments.update_baseline:
        write_baseline(arguments.baseline, reports)
        print(f"Recorded {len(reports)} app(s) in {arguments.baseline}")
        return 0

    coverage, warnings = baseline_problems(reports, load_baseline(arguments.baseline))
    failures = [problem for report in reports for problem in report.problems] + coverage

    if arguments.json:
        print(json.dumps(report_json(reports, failures, warnings, arguments.explain), indent=2))
        return 1 if failures else 0

    for report in reports:
        for problem in report.problems:
            print(f"FAIL {problem}")
    for problem in coverage:
        print(f"FAIL {problem}")
    for warning in [*[w for report in reports for w in report.warnings], *warnings]:
        print(f"WARN {warning}")
    if arguments.explain:
        print_explanation(reports, arguments.explain)
    for report in reports:
        if not report.problems:
            print(f"OK   {report.name}: announced shortcuts have handlers ({report.summary})")
    if failures:
        print(f"\n{len(failures)} shortcut problem(s) found.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
