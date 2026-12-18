# Suite text-field menu standard

Every editable field in a CyberGems app opens the app's own styled edit menu on
right click. The rule is already in the root `AGENTS.md` and the keyboard
behaviour is part of `SUITE-KEYBOARD.md`. This document records which shared
component implements it in each app and which guard keeps it from drifting.

Scope: the 14 public CyberGems apps. Private and prototype projects are excluded
from this document and from every other shared suite document.

## Contract

- Inputs, textareas, `contenteditable` elements and text-like inputs such as
  password, search, number, date and time open the app's themed menu. The
  browser or Windows default menu never appears.
- The menu offers Undo, Redo, Cut, Copy, Paste, Select all and Delete, with
  icons and localized labels. Each action is disabled when it cannot apply and
  acts on the field that opened the menu.
- `Shift+F10` and the Menu key open the menu as well as right click. Arrows and
  `Home`/`End` move between items, `Enter` or `Space` activates, and `Escape`
  or `Tab` closes it and restores focus to the field.
- Each app has one shared implementation. New fields reuse it, including the
  Settings search field. Do not add a second divergent menu for one surface.
- Roles and names come from real menu semantics: `menu` and `menuitem` on the
  web, native equivalents or UI Automation properties in WPF and WinForms. A
  tooltip is never the only accessible name.
- Labels are localized in every shipped language. Key tokens stay untranslated.
  Verify disabled states, all themes and supported display scales on every new
  surface with text fields.
- Add a static pin or a focused test when adding a field or changing the menu,
  following the evidence already present in the app.

## Status

Implementations and guards below were read from the repositories. "No guard
found in this pass" means the component exists but no focused static pin was
identified, not that behaviour is untested.

| App | Shared implementation | Static or runtime evidence |
|---|---|---|
| CyberClock | `src/shared/text-context-menu.js` and `.css`, wired from `src/main/app.js` | `scripts/smoke.mjs` pins both shared files and the mini tip wiring |
| CyberFeeds | `src/renderer/src/components/TextContextMenu.tsx`, mounted in `src/renderer/src/App.tsx` | Runtime keyboard pilot covers `Shift+F10`, arrows and Escape focus return |
| CyberFiles | `src/components/TextInputContextMenu.tsx` | Component present; no focused guard found in this pass |
| CyberGo | `src/components/TextContextMenu.tsx`, used by `App.tsx` and `RemindersWindow.tsx` | `src/components/TextContextMenu.dom.test.tsx` and `src/App.dom.test.tsx` |
| CyberLauncher | `src/components/TextFieldContextMenu.tsx` | `tests/onboarding-textmenu.test.ts`, `tests/settings-search.test.tsx`, `tests/e2e/launcher.e2e.mjs` |
| CyberManager | `src/CyberManager.UI/Controls/TextFieldContextMenu.cs` | `tests/CyberManager.Tests/SettingsSearchTests.cs`, `scripts/keyboard-inventory.checks.mjs` |
| CyberNotes | `src/hooks/useInputContextMenu.tsx`, editor menu rendered in `NoteEditor.tsx` | `src/hooks/useInputContextMenu.test.tsx`, `src/components/StickyNoteApp.contextMenu.test.tsx` |
| CyberPaste | `frontend/src/components/ContextMenu.tsx` | `scripts/keyboard-inventory.checks.mjs` pins `Shift+F10` and the arrow and Escape handlers |
| CyberPDF | `src/CyberPDF.UI/Controls/ThemedContextMenu.cs`, class `TextFieldContextMenu` | Component present; no focused guard found in this pass |
| CyberSnap | `src/CyberSnap/UI/TextFieldContextMenu.cs` | `tests/CyberSnap.ResultTabs.Smoke/SettingsSearchSidebarChecks.cs` |
| CyberTray | `src/components/TextFieldContextMenu.tsx`, `src/lib/textFieldHistory.ts` | `src/components/TextFieldContextMenu.test.tsx`, `src/keyboardInventory.test.ts` |
| CyberViewer | `js/app.js`, `showEditableContextMenu` | `test/editable-context-menu.test.js`, `test/settings-search-ui.test.js` |
| CyberWall | `src/CyberWall.UI/Controls/TextFieldContextMenu.cs` | `scripts/smoke.mjs` pins `controls:TextFieldContextMenu.Enabled="True"` in Settings XAML |
| CyberWords | `frontend/src/components/ContextMenu.tsx`, hook `useTextFieldContextMenu`, used by `TextField.tsx` | `scripts/smoke.mjs` pins hook use in `TextField.tsx` and Settings |

## Reference implementations

CyberLauncher and CyberTray are the React references for the full item set,
disabled states and Settings search reuse. CyberGo adds DOM-level tests that
assert the menu contents and the `Shift+F10` and Escape behaviour.

CyberManager, CyberSnap and CyberWall are the WPF references. The shared
control is installed once and the app's smoke or unit tests pin that the
Settings search uses it.

CyberPDF is the WinForms reference, with `TextFieldContextMenu` built on the
same `ThemedContextMenu` used by the rest of the app. CyberClock and
CyberViewer are the vanilla JS references, each with a shared renderer and
static tests that name the wiring.

## Migration checklist

1. Name the app's shared component in the status table before adding a text field.
2. Wire the field to that component in the same change, including the common seven items and their disabled states.
3. Check keyboard opening, navigation, activation, focus restore and exclusive menu behaviour.
4. Localize every label in all shipped languages and verify all themes and supported display scales.
5. Add or update the static pin or focused test, then update this table in the same change.
