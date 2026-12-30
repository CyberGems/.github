**English** · [Español](README.es.md)

# CyberGems community files

This repository holds the contribution guide, the security policy, the code of conduct and the issue and pull request templates that apply to every CyberGems repository.

The suite standards below describe the 14 public apps. Private and prototype projects are excluded from these documents and from every other shared suite document.

GitHub treats a public repository named `.github` as the default source of community health files for the whole account. A repository that ships its own copy of a file takes precedence; everything else falls back to this one.

## What is here

| File | Used for |
|---|---|
| `CONTRIBUTING.md` | How to report a bug, open a pull request and write commits |
| `GIT-WORKFLOW.md` | Public counterpart of the private `AGENTS.md` Git rules: branches, PRs, checks and merges |
| `RELEASE_PROCESS.md` | How to prepare, tag and publish a release |
| `SUITE-CLOSE.md` | First-close tray or quit dialog standard, per-app inventory and migration checklist |
| `SUITE-TEXT-MENU.md` | Shared themed text-field menu standard, per-app components and guards |
| `SECURITY.md` | How to report a vulnerability privately, and what is in scope |
| `CODE_OF_CONDUCT.md` | Expected behaviour and the enforcement ladder (Contributor Covenant 2.1) |
| `PULL_REQUEST_TEMPLATE.md` | The body preloaded when a pull request is opened |
| `.github/ISSUE_TEMPLATE/bug_report.yml` | Required bug report form |
| `.github/ISSUE_TEMPLATE/feature_request.yml` | Required feature request form |
| `.github/ISSUE_TEMPLATE/config.yml` | Template chooser settings and contact links |
| `scripts/validate_issue_forms.py` | Checks the forms against GitHub's rules |
| `.github/workflows/validate-issue-forms.yml` | Runs that check on every push and pull request |
| `scripts/check_license.py` | Checks that READMEs, badges and metadata keep the GPL-3.0-only wording |
| `.github/workflows/license-check.yml` | Reusable workflow that runs that check in an app repository |
| `scripts/check_line_endings.py` | Finds CRLF in changed tracked files and normalizes them to LF |
| `scripts/apply_line_endings_guard.py` | Reapplies hooks, LF attributes and `.editorconfig` after a backup restore or new repository |
| `.githooks/` | Shared pre-commit and commit-msg dispatchers used by local suite checkouts |
| `AI-DISCLOSURE.md` | English source of the reusable AI-use disclosure |
| `AI-DISCLOSURE.es.md` | Spanish source of the same disclosure |

## Where each file goes

The location matters, and two of them differ from what intuition suggests:

- `CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md` and `PULL_REQUEST_TEMPLATE.md` live at the **root** of this repository.
- Issue forms do **not**. They must be in **`.github/ISSUE_TEMPLATE/`** inside this repository. Templates placed at the root are ignored and simply never appear in the issue chooser, with no error anywhere.

If a repository defines any of its own issue templates, GitHub ignores the whole default `ISSUE_TEMPLATE` folder for that repository, so overrides are all-or-nothing.

## Git workflow

`GIT-WORKFLOW.md` is the public counterpart of the private `AGENTS.md` Git rules. It records the branch, PR, required-check and merge flow used across the suite. Agents and maintainers must not push directly to the default branch, even where no branch protection is configured.

## AI disclosure template

Unlike the community health files above, `AI-DISCLOSURE.md` and `AI-DISCLOSURE.es.md` are **not** applied automatically to other repositories. Copy both files into the root of each app repository and link them from the two READMEs. Replace `{{App}}` in both files with the app's own name, for example `CyberSnap`. Do not leave the placeholder in a published repository.

`{{App}}` appears twice: as the subject of the first paragraph and in the sentence stating that the app itself ships no AI features. That sentence is the default. If an app does ship AI features, replace it with a short statement of what runs, when, and where the data goes; `CyberPaste` is the reference wording.

Add one line under `## 📄 License` in `README.md` and under `## 📄 Licencia` in `README.es.md`. Do not add a new level-2 heading: app READMEs allow exactly 13 of them.

```markdown
This project uses AI coding assistants. See [AI disclosure](AI-DISCLOSURE.md).
```

```markdown
Este proyecto usa asistentes de programación con IA. Consulta la [declaración de uso de IA](AI-DISCLOSURE.es.md).
```

The master text is GPL-3.0-only, like the rest of this repository. It refers to "the repository LICENSE" so that it stays accurate when copied into another repository.

## Changing these files

Edit the file on a scoped branch, open a PR and merge it after the checks pass. The change then applies to every repository that does not override it. Nothing is copied into the individual repositories, so a fix here fixes it everywhere at once.

Issue forms are validated by `.github/workflows/validate-issue-forms.yml`. GitHub silently drops a form whose YAML is invalid or breaks the form schema, so a template can be broken and still look fine in the repository. Run the same check locally with:

```bash
python3 -m pip install pyyaml
python3 scripts/validate_issue_forms.py
```

The licence wording is checked by `scripts/check_license.py`. It fails when a README, a badge or a metadata file says `GPLv3` or drops `GPL-3.0-only`. App repositories run it through `.github/workflows/license-check.yml`; this repository runs it with `--expect=MIT`. Run it locally with: <!-- license-check: allow -->

```bash
python3 scripts/check_license.py .
```

## Licence

The texts and templates in this repository are available under the terms of the GNU General Public License v3.0 only (GPL-3.0-only). See [LICENSE](LICENSE) for the full license text.
