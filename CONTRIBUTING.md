# Contributing to CyberGems

Thanks for taking the time to help. CyberGems builds free, privacy-first Windows apps under the GPL-3.0-only license: no ads, no telemetry, no accounts, no cloud lock-in.

This guide applies to every repository in this account. A repository that ships its own `CONTRIBUTING.md` takes precedence over this one.

## Before you write code

- **Found a bug?** Open an issue with the bug report template. Include the app version, your Windows version and the steps that reproduce it.
- **Planning a large change?** Open an issue first and describe the problem and your proposed approach. It is much cheaper to agree on the direction before you write the patch.
- **Small fixes** (typos, broken links, an obvious one-line bug) can go straight to a pull request.

## Where the code lives

Each app has its own repository. Its `README.md` explains how to build and run it locally, and its wiki holds the longer notes. There is no monorepo: pick the repository of the app you want to change.

## README structure

Each app ships two READMEs, `README.md` and `README.es.md`, with the same sections in the same order (the Spanish file uses the translated names below). A README is the shop window, not the manual: long explanations belong in the wiki.

| # | English | Español |
|---|---|---|
| 1 | `👋 Introduction` | `👋 Introducción` |
| 2 | `🖼️ Screenshots` | `🖼️ Capturas` |
| 3 | `<identity emoji> Why <App>?` | `<identity emoji> ¿Por qué <App>?` |
| 4 | `✨ Key Features` | `✨ Funciones principales` |
| 5 | `⬇️ Installation` | `⬇️ Instalación` |
| 6 | `🧭 Using the App` | `🧭 Cómo usar la app` |
| 7 | `🛠️ Tech Stack & Architecture` | `🛠️ Stack tecnológico y arquitectura` |
| 8 | `⌨️ Keyboard Shortcuts` | `⌨️ Atajos de teclado` |
| 9 | `❤️ Donate` | `❤️ Donar` |
| 10 | `📄 License` | `📄 Licencia` |
| 11 | `❓ FAQ` | `❓ Preguntas frecuentes` |
| 12 | `🔗 See also` | `🔗 Ver también` |

A banner, the badges, a tagline and `📑 Table of Contents` come before section 1. These 12 headings — plus `📑 Table of Contents` — are the **only** level-2 headings a README may have, in exactly this order. A blank line, `---` and another blank line separate one section from the next. The `Why <App>?` emoji is the app's own identity emoji; choose section emoji that do not collide with it or with another heading. The table of contents lists the 12 core sections only, in the same order, using anchors generated from the heading text.

Three sections are easy to blur, so keep them distinct:

- **Installation** — only what puts the app on the machine: downloads, installers, SmartScreen, portable builds and runtime requirements. No usage steps.
- **Using the App** — a short onboarding bridge: what appears on launch, three everyday steps using the app's own UI vocabulary, one short paragraph of caveats, and a link to the wiki's `How-Do-You-Use` page (or its `-es` translation when one exists). Do not copy the full guide here.
- **Tech Stack & Architecture** — internals for contributors: platform, frameworks, build commands and design. Not instructions for end users.

### App-exclusive material

Content that only makes sense for one app is welcome, but it never becomes a new level-2 section. Write it as a `###` subsection inside the closest core section, with the same heading and text in both languages. The current mapping:

| App | Subsection | Parent |
|---|---|---|
| CyberClock | `🎨 Themes & Customization` | `🛠️ Tech Stack & Architecture` |
| CyberFiles | `🧪 Project status`, `🤝 Contributing`, `🙏 Acknowledgments` | `🛠️ Tech Stack & Architecture` |
| CyberGo | `🧪 Alpha notes` (Introduction), `📥 Download`, `🛡️ Windows SmartScreen` (Installation), `🏗️ Architecture` (Tech Stack) | see parentheses |
| CyberPaste, CyberSnap | `🤝 Contributing`, `🙏 Acknowledgments` | `🛠️ Tech Stack & Architecture` |
| CyberViewer | `🔒 Security`, `🔄 Updates` | `🛠️ Tech Stack & Architecture` |
| CyberWall | `🔍 How It Works` | `🛠️ Tech Stack & Architecture` |

If a subsection would make sense in another app's README, it belongs in a core section or in the wiki instead. Do not rename a core section to match it, do not list `###` subsections in the table of contents, and do not insert stray `---` rules between subsections — those belong between level-2 sections only. Existing `###` headings inside `Installation` and `Key Features` are already exempt from the TOC rule.

Every app that ships a language catalog also carries `### 🌍 Help translate` under `🛠️ Tech Stack & Architecture`. It uses the same style as the other subsections and points to the shared translation guide.

### Keeping both READMEs in sync

- Change `README.md` and `README.es.md` together, including their tables of contents and links. A Spanish wiki link points at the `-es` page only when that translation exists; otherwise say so in the link text.
- Copy heading anchors from the rendered README: emoji with a variation selector keep it in the slug (`#️-screenshots`, `#️-installation`), so a guessed anchor will silently break. The `🚀` heading slugged to `#-installation`; `⬇️` changed that anchor to `#️-installation`.
- Keep files in LF line endings; the suite repositories store LF and the shared line-ending guard normalizes CRLF before commits.
- Verify the rendered README (GitHub's HTML API or the preview), not just the Markdown source.

## Local scratch and protected files

Every repository keeps an `artifacts/` folder for private local scratch: screenshots, notes, reference images and one-off scripts. It is not build output and it is not disposable. Each repo excludes it in `.git/info/exclude` so it stays out of `git status`, but being excluded is not permission to remove it.

- Never commit, push, move, empty, delete or "clean" `artifacts/`, and never include it in bulk staging (`git add .`, `git add -A`, `git commit -a`). Stage only the files a change actually needs.
- A request to clean the project, free disk space, delete non-essential files or prepare a release does **not** authorize touching it.
- If `artifacts/` shows up as modified, leave it untouched and do not revert it. If it is missing, do not recreate it or write new files into it unless explicitly requested.
- The same protection applies to local agent files (`AGENTS.md`, `CLAUDE.md`, `.cursorrules`, `.cursor/`, `.github/copilot-instructions.md`).
- Only genuine build caches (`node_modules/`, `dist/`, `src-tauri/target/` and the like, and only where they actually exist) may be removed when cleanup is explicitly requested. Do not treat any other untracked or ignored path as junk.

## Pull requests

- One logical change per pull request. Keep the diff reviewable.
- Follow the shared [Git workflow](GIT-WORKFLOW.md): branch, PR, required checks and merge. Never push directly to the default branch, even as an admin.
- Explain **why** in the description, not only what changed. Link the issue it closes.
- Make the app's own build, lint or test command pass before you open the PR. That command is documented in the app's README; if it is missing or wrong, say so in the PR.
- Update user-facing documentation (README, wiki) when behaviour changes.
- Release history belongs in the app's `CHANGELOG.md` and in GitHub releases. Wiki Home pages link to that history; they do not embed a version-by-version changelog.
- Every user-facing string needs both English and Spanish.
- Do not commit local agent files (`AGENTS.md`, `CLAUDE.md`, `.cursorrules`), build output or anything from a personal scratch folder. See [Local scratch and protected files](#local-scratch-and-protected-files).

## Translations

Every app with a language catalog ships English, Spanish, German, French, Italian and Portuguese (Brazil). English is the reference locale. A correction to an existing language can go straight to a pull request: edit the catalog of one language in the app repository and keep the change small. Propose a new language in an issue first, because it also touches the language registry, the installer and the localization guards.

The catalog path and the check command are listed on each app wiki's **Languages and localization** page. These rules apply to every repository:

- Change only translated values. Never rename, reorder or remove a key.
- Keep placeholders exactly as they appear, for example `{{hotkey}}` or `{0}`.
- Do not translate product names, shortcut chips, file paths or code identifiers.
- Send one pull request per language and explain which string changed and why.
- Run the app's localization check before opening the pull request. CI runs the same guard.
- Some apps name Brazilian Portuguese `pt.json` and others `pt-BR.json`. Follow the file already present in that repository.

If the text you want to fix is not in a catalog, for example installer text, open an issue in the app repository instead of guessing where it lives. The full guide is at [cybergems.org/translations](https://cybergems.org/translations/).

For a side-by-side review, download the generator from inside a cloned app repository and open the result locally:

```bash
curl -O https://raw.githubusercontent.com/CyberGems/.github/main/scripts/phrasebook.py
python phrasebook.py --locale de
```

It reads that repository's catalogs, writes `phrasebook-de.html` in the current folder and needs no dependencies. Use `pt` for Brazilian Portuguese and the script picks the right file name for that stack. The HTML is a local review aid, so do not commit it.

## Commits

- Write commit messages in English.
- Keep the subject line short and imperative, and put the reasoning in the body.
- One commit per completed task rather than one giant commit at the end.
- No AI attribution trailers, marketing lines or tool branding in commit messages.

## Licensing

All projects use the GPL-3.0-only license. By opening a pull request you agree that your contribution is licensed under the same terms as the repository you are contributing to.

## Conduct and security

Be respectful: discussions are about the code, not the person. Never report a vulnerability in a public issue; follow [SECURITY.md](SECURITY.md) instead.
