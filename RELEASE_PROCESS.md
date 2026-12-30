# Release process notes

Suite-wide rules for packaging and shipping installers. They exist because
of real incidents, and each one is cheap to follow and expensive to learn
the hard way.

## Never re-publish a rebuilt version under the same tag

The suite's NSIS installers overwrite files only when the packed file is
newer than the installed one (NSIS defaults to `SetOverwrite ifnewer`, and
electron-builder's template does not change it). The mtimes packed into an
installer come from the build machine. An installer rebuilt after someone
installed the previous build carries older mtimes, so every file is
silently skipped: the installer runs to completion, the release notes are
right, and the machine keeps running the previous build without a single
warning.

Rules:

- A rebuilt package always ships under a **new version tag**. Deleting a
  draft and re-tagging the same version is only safe before anyone has
  installed the first build of it.
- When you must reinstall the same version over itself (testing a release),
  **uninstall first, then install**: a fresh install directory extracts
  every file regardless of mtimes. App data survives, because the suite's
  uninstallers do not delete user data.
- Verify what actually runs, not what was downloaded: when a "nothing
  changed" report arrives, compare the marker or hash of the installed
  build against the release's checksums before debugging anything else.

## Release note coverage check

`scripts/check_release_notes.py` turns the coverage rule into a mechanical
guard. It does not judge prose quality; it proves that the whole commit range
was seen and that the draft is structurally ready.

- Generate an audit before drafting:
  `python scripts/check_release_notes.py inventory --repo ../<Repo> --from <previous-tag> --to HEAD --out <local-scratch>/<repo>-<tag>.json`
- Review the suggested `impact` values (`user`, `internal`, `noise`) and fill
  `coverage` with `H1`, `H2`, ... for every user-facing commit. Keep the audit
  in local scratch, never in a commit.
- Validate the draft:
  `python scripts/check_release_notes.py check --repo ../<Repo> --from <previous-tag> --to HEAD --notes <draft>.md --audit <audit>.json --version <tag>`
- A non-zero exit means the draft is not ready. The check verifies that the
  audit matches the commit range, no template placeholders or maintainer
  HTML comments remain, the rendered body is 9,700 characters or fewer,
  both summaries exist, the English summary is 25-45
  words, highlight counts match
  in English and Spanish, and no notes from the previous release were reused.
  It also requires coverage for every user-facing commit, rejects highlights
  with no supporting commit, and applies the review triggers: 15 or more
  user-facing commits with fewer than 6 highlights, or 40 or more total
  commits with fewer than 8. A patch with no user-facing changes may use a
  maintenance-only note with no highlights.

### Grouped release highlights

When drafting `.github/release-template.md`, audit the tag range and group related commits by their effect on the user. Use the dashboard Markdown as a draft. Review ambiguous changes, security checks and compatibility before writing. Keep a new capability separate from a refinement to an existing one.

Inside the existing English and Spanish highlight sections, use these labels in order, skipping empty groups. Write each label on its own line in bold, with a blank line above and below. Keep every highlight on one top-level `- ` line. Match categories, order and bullets one to one across languages. Count only bullets for the H1, H2, … audit.

- **New features** / **Funciones nuevas**
- **Improvements** / **Mejoras**
- **Fixes** / **Correcciones**
- **Security** / **Seguridad**
- **Maintenance** / **Mantenimiento**
- **Documentation** / **Documentación**

Use maintenance and documentation only when useful to readers. Preserve summary markers, the Spanish details block, installation guidance, links and placeholders. Avoid hash headings, nested lists and category bullets inside highlights. Older update notices can stop at the first heading or count a label as a change. Check both languages in the notice parser against the complete list, including its last item. Run the shared coverage validator on the rendered draft before release.

### Novedades agrupadas por categoría

Al redactar `.github/release-template.md`, revisa los commits desde la etiqueta anterior y agrúpalos por su efecto para el usuario. Usa el Markdown del panel como borrador. Revisa los cambios ambiguos, las comprobaciones de seguridad y la compatibilidad antes de redactar. Distingue las funciones nuevas de las mejoras de funciones existentes.

Dentro de las secciones de destacados en inglés y español, usa estos títulos en orden y omite los grupos vacíos. Escribe cada título en negrita en su propia línea, con una línea en blanco antes y después. Cada novedad ocupa una línea de lista que empieza por `- ` sin sangría. Mantén las mismas categorías, el mismo orden y una viñeta por idioma para cada cambio. Solo las viñetas cuentan para la auditoría H1, H2, …

- **New features** / **Funciones nuevas**
- **Improvements** / **Mejoras**
- **Fixes** / **Correcciones**
- **Security** / **Seguridad**
- **Maintenance** / **Mantenimiento**
- **Documentation** / **Documentación**

Incluye mantenimiento y documentación cuando aporten algo al lector. Conserva los marcadores de resumen, el bloque desplegable en español, las instrucciones de instalación, los enlaces y las variables. Evita encabezados con almohadillas, listas anidadas y viñetas de categoría dentro de los destacados. Algunos avisos de actualización antiguos detienen la lectura al encontrar un encabezado o cuentan el título como un cambio. Comprueba que el lector del aviso extraiga la lista completa en ambos idiomas, incluida la última viñeta. Ejecuta el validador de cobertura compartido sobre el borrador renderizado antes de publicar.

## Social announcement

Every app release also produces one ready-to-publish announcement in English,
in addition to the bilingual release notes. It is an explicit exception to the
suite's bilingual documentation rule and is never translated.

Use exactly this shape, on a single paragraph with no heading, bullets, emoji,
hashtags or Markdown link syntax:

```
<App> <version> is out: <highlights>. Download: https://github.com/CyberGems/<Repo>/releases/tag/v<version>
```

- Build `<highlights>` from the same audited commit range as the release notes.
  Condense the user-facing changes into four to eight short noun phrases
  separated by commas, with `and` before the last one.
- Lead with the most visible changes and keep the whole announcement to roughly
  35-70 words including the URL. Skip internal work, file paths, repeated
  version numbers and filler. A maintenance-only patch says plainly what
  changed instead of padding the list.
- Write the version without `v` in the prose and with `v` in the download URL.
  The URL points to the exact tag being published; verify it after the tag is
  pushed.
- Deliver the text verbatim in the final response of the release task under
  `Anuncio listo para publicar`. Do not post it anywhere and do not add it to
  `release-template.md`, `CHANGELOG.md`, the wiki, the website or any repository
  file. Carlos copies it from the reply into social posts.

## Release backlog dashboard

`scripts/release_backlog_dashboard.py` gives an on-demand view of the pending
commit range across every app. It reads the default branch of each repository,
finds its latest reachable tag, and reuses the impact values from
`check_release_notes.py`, so the counts follow the same coverage rules. Each
app also carries `tag_days` (days since its latest tag) and `oldest_days`
(days since the oldest pending commit). The page shows both as an Age column
and a global `user / internal / noise` bar, all driven by the same JSON.

- Write a self-contained HTML snapshot:
  `python scripts/release_backlog_dashboard.py`
  The default path is `../.workbuddy-ai/release-backlog.html`, outside version
  control. Use `--out` to choose another path and `--no-fetch` to reuse the
  current remote refs.
- Run a localhost-only live dashboard with a Refresh button:
  `python scripts/release_backlog_dashboard.py --serve --port 8765 --open`
  Refresh fetches tags and refs again and recomputes the report.
- The dashboard hides any app with fewer than 10 commits by default; the
  minimum is adjustable in the page.
- A static web version lives in `docs/` and is published with GitHub Pages
  from the `main` branch. `.github/workflows/release-dashboard.yml` clones the
  app repositories, writes `docs/data.json`, and commits it every six hours or
  on `workflow_dispatch`. The page only fetches that JSON, so Pages never runs
  git. To refresh it immediately, use the workflow dispatch in the
  Actions tab.
- For build output only:
  `python scripts/release_backlog_dashboard.py --root <repos-dir> --no-fetch --json-out docs/data.json --web-html-out docs/index.html`

### Bilingual agent draft

Choose the current selection or all apps and download **Agent draft · EN + ES (.md)**. The file always contains both languages. For a complete audit, clear **User-facing changes only** first. Download JSON separately to keep the structured source data.

Each app has an English summary and grouped highlights, a Spanish mirror inside `<details>` and a separate audit. Copy the reviewed summaries and lists into the matching fields of the app template. Preserve its summary markers, version variables, links and installation guidance.

- Validate the rendered Markdown after substituting placeholders and stripping comments as the app workflow does. Keep summary markers in the source template. For user-facing changes, update the repository template before the final check. A preview in a disposable clone validates only that copy. Repeat the check in the release checkout before tagging.
- Keep the rendered release body at **9,700 characters or fewer**. GitHub truncates release notes around 10,000 characters in the releases list preview and can cut a link or table in half, which breaks the VirusTotal and SHA256 footer. Every app's `.github/scripts/validate-release-summary.mjs` enforces the limit, and `check_release_notes.py check` rejects a draft over it.
- When checking a replacement, compare the previous behavior, the commit and the release tip. For copy changes, check the same key in each language and confirm the control still uses it. Describe a corrected label as a wording change.
- **Partial drafts** group related outcomes within each app and retain a diff link and review status for each source. They suggest bilingual bullets linked to the source diff. They count once per commit toward missing wording until the agent covers the remaining effects. Keep review alerts independent of coverage.
- **Awaiting wording** counts missing text independently of review alerts. The audit retains support-only work and exact reversals of a single product file. Check mixed changes and every alert even when a bullet already exists.
- The browser proposes bilingual wording from recognized commit subjects. Check the linked diffs for omissions, mixed changes, reversals and security implications.
- H1, H2 and subsequent IDs follow the final bullet order in both languages. Related commits can share an ID. Complete rows marked **Draft** and verify the impact of internal changes before assigning coverage.
- For an unfamiliar subject the audit retains its original text and link. Check the full inventory, update the audit after editing and validate the rendered release before publishing. Keep the audit outside the release body.

### Borrador bilingüe para el agente

Elige la selección actual o todas las aplicaciones y descarga **Borrador para el agente · EN + ES (.md)**. El archivo incluye siempre ambos idiomas. Para una auditoría completa, desmarca primero **Solo cambios para el usuario**. Descarga el JSON por separado para conservar los datos estructurados.

Cada aplicación tiene un resumen y novedades agrupadas en inglés, la versión en español dentro de `<details>` y una auditoría aparte. Copia los resúmenes y las listas revisados en los campos correspondientes de la plantilla. Conserva los marcadores de resumen, las variables de versión, los enlaces y las instrucciones de instalación.

- Valida el Markdown renderizado tras sustituir las variables y quitar los comentarios como hace el workflow de la app. Conserva los marcadores de resumen en la plantilla fuente. Si hay cambios visibles, actualiza la plantilla del repositorio antes de la comprobación final. Una prueba en un clon temporal valida solo esa copia. Repite la validación en el repositorio de publicación antes de etiquetar.
- Para comprobar una sustitución, compara el comportamiento anterior, el commit y el código al cierre del intervalo. Si cambia un texto, contrasta la misma clave en cada idioma y confirma que el control siga usándola. Describe una etiqueta corregida como un cambio de redacción.
- Los **borradores parciales** agrupan los resultados relacionados de cada app y conservan el enlace al diff y el estado de revisión de cada commit. Proponen viñetas bilingües con enlace al diff. Cada commit cuenta una vez entre los pendientes de redacción hasta que el agente cubra los efectos restantes. Mantén las alertas de revisión independientes de la cobertura.
- **Por redactar** cuenta los textos pendientes por separado de las alertas de revisión. La auditoría conserva los cambios exclusivamente auxiliares y las reversiones exactas de un único archivo de producto. Comprueba los cambios mixtos y cada alerta aunque ya exista una viñeta.
- El navegador propone textos bilingües a partir de los asuntos de commit que reconoce. Revisa los diffs enlazados para detectar omisiones, cambios mixtos, reversiones e implicaciones de seguridad.
- H1, H2 y los siguientes identificadores siguen el orden final de las viñetas en ambos idiomas. Los commits relacionados pueden compartir un identificador. Completa las filas marcadas **Redactar** y comprueba el impacto de los cambios internos antes de asignar la cobertura.
- Si el asunto es desconocido, la auditoría conserva el texto original y su enlace. Revisa el inventario completo, actualiza la auditoría tras editar y valida las notas renderizadas antes de publicar. Deja la auditoría fuera de la publicación.

## First-paint reveal guard

Every Electron app of the suite creates its main window hidden and reveals
it on `ready-to-show`, which only fires when the first paint lands. A
stalled first paint (a stale GPU cache left by another build of the app is
enough) leaves the app running forever without a window, and the user sees
nothing come out of the installer. Each app either forces the reveal a few
seconds after the load settles, or uses an explicit show-on-demand model
where no window is expected at boot. When adding a window or a new app,
keep one of those two behaviors: a window that never painted must never be
the reason an app looks dead.
