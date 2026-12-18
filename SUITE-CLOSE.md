# Suite first-close standard

A window that can stay resident in the tray must not silently decide between
minimizing and quitting. The first close asks the user once, remembers the
answer when asked to, and keeps that answer visible in Settings. This document
records the contract, the per-app inventory and the documented exceptions. The
rule itself lives in the root `AGENTS.md`.

Scope: the 14 public CyberGems apps. Private and prototype projects are excluded
from this document and from every other shared suite document.

## Contract

- The first close of a tray-capable window shows a modal dialog with at least
  two choices: minimize or hide to tray, and quit. The tray choice is
  recommended and visually first. An app may add a third choice only when that
  variant is recorded in the inventory below.
- `Enter` confirms the tray choice, `Space` confirms quit, and `Esc`, the header
  X and a backdrop click dismiss the dialog without changing the close
  behaviour. Key badges follow `SUITE-KEYBOARD.md` §`Dialog action badges`.
- Focus starts inside the dialog, `Tab` stays inside it while open, and focus
  returns to the opener when the dialog closes.
- The dialog offers a "remember my choice" checkbox. It starts unchecked each
  time the dialog opens. When checked, the chosen action is persisted and later
  closes follow it without asking.
- Settings exposes a control that shows or changes the stored choice, so a
  remembered decision is never irreversible from the user's point of view.
- The main process owns the actual close decision. The renderer only requests
  it. The remembered value lives in app settings, never in renderer-only state.
- Labels, descriptions and the Settings control are localized in every shipped
  language. Key tokens stay untranslated. Verify all themes and supported
  display scales, plus the real X, `Alt+F4` and tray Quit paths.
- An app with no tray mode is exempt only when that fact is recorded in the
  inventory. An app that acts directly from a Settings value without asking is
  a documented deviation, not an implicit pattern to copy.

## Status

Choices and keys below were read from the current code and changelogs. An empty
cell means the component was not found in this pass, not proof that it cannot
exist.

| App | Dialog and handler | Choices and keys | Remember and Settings |
|---|---|---|---|
| CyberClock | `#first-close-overlay` in `src/main/index.html`, handler in `src/main/app.js` | Mini (`M`), tray (`Enter`), quit (`Space`), `Esc`/X cancel | `first-close-remember-chk`; `s-close-action` accepts `ask`, `mini`, `tray` and `quit` |
| CyberFeeds | `src/renderer/src/components/CloseDialog.tsx`, `src/main/index.ts` | Tray and quit, with a Space hint on quit | Choice sets `minimizeToTray`; General settings tab |
| CyberFiles | `src/components/CloseWindowModal.tsx`, `src/App.tsx` | Hide to tray (`Enter`), exit (`Space`), cancel | `rememberCloseChoice`, persisted as `cyberfiles_close_behavior` |
| CyberGo | `src/App.tsx`, `electron/preload.ts` | Tray (`Enter`), quit (`Space`) | `closeRemember`, sent through `respondFirstClose` |
| CyberManager | `src/CyberManager.UI/Dialogs/CloseWindowDialog.xaml` and `.xaml.cs`, `Services/ConfirmationPreferences.cs` | Tray (`Enter`, `IsDefault`), quit (`Space`), `Esc`/X/backdrop keeps the window open | Remembered action keys `CloseWindowChoice:*`, resettable in Settings |
| CyberNotes | `electron/main.ts`, `src/components/MainApp.tsx` | Tray (`Enter`), quit (`Space`) | `firstCloseRemember`, stored as `minimize_to_tray` / `close_to_tray` |
| CyberPaste | `frontend/src/components/CloseWindowDialog.tsx`, `frontend/src/App.tsx` | Minimize (`Enter`), quit (`Space`) | `remember` checkbox forwarded through `onAction` |
| CyberPDF | `src/CyberPDF.UI/Controls/CloseConfirmDialog.cs`, `MainWindow.cs` | Tray (`Enter`), quit (`Space`) | `RememberChoice` writes `CloseBehavior` through the settings store |
| CyberViewer | `#modal-first-close` in `CyberViewer.html`, `js/app.js` | Tray (`Enter`), quit (`Space`) | `cfg-first-close-remember` sent through `respondFirstClose`; covered by `test/first-close-dialog.test.js` |
| CyberLauncher | No first-close dialog found in this pass | Not applicable | Audit before claiming compliance or adding a new flow |
| CyberWall | No first-close dialog found; X follows `MinimizeToTrayOnClose` | Setting only | `system.minimizeToTray` in `SettingsSearch.cs`; documented deviation |
| CyberSnap, CyberTray, CyberWords | No first-close dialog found in this pass | | Audit before claiming compliance |

## Reference implementations

CyberNotes and CyberPaste show the renderer and preload split: the dialog
collects the choice and the main process persists it and performs the close.
Both use the shared modal action badges, so the keyboard contract stays in one
place.

CyberManager and CyberPDF show the WPF and WinForms variants. Both use native
default and cancel semantics for `Enter` and `Space`, and both restore the
ConfirmationPreferences or `CloseBehavior` setting when the user asks to
remember the choice.

CyberViewer shows the vanilla JS and Electron variant, with the modal in
`CyberViewer.html`, the decision in `js/app.js` and a dedicated first-close
test in `test/first-close-dialog.test.js`.

## Migration checklist

1. Record the app's dialog and handler in the status table before changing close behaviour. If the app has no tray mode, record the exemption instead of adding a dialog.
2. Give tray and quit their badges and handlers in the same change. Keep dismissal as a no-op for close behaviour.
3. Reset the remember checkbox on every opening and persist a remembered answer through the app's settings store.
4. Add or update the Settings control that changes the stored answer, with localized labels in every shipped language.
5. Verify X, `Alt+F4`, tray Quit, remembered and not remembered closes, all themes and supported display scales. Update this table in the same change.
