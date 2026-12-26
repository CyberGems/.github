#!/usr/bin/env python3
"""Build an on-demand release backlog dashboard for the CyberGems apps.

Usage:
  python release_backlog_dashboard.py
  python release_backlog_dashboard.py --out C:/path/report.html --no-fetch
  python release_backlog_dashboard.py --serve --port 8765 --open

The default mode writes a self-contained HTML snapshot under the private
workspace data folder. The --serve mode runs a localhost-only dashboard with a
Refresh button that recomputes the report from git on demand.

Impact values come from check_release_notes.py, so the dashboard follows the
same release coverage rules as the release note validator.
"""

from __future__ import annotations

import argparse
import html
import json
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

from check_release_notes import guess_impact  # noqa: E402

EXCLUDED_DIRS = {
    "_Website",
    "_dotgithub",
    ".github",
    "CyberFactory",
    "CyberGems-profile",
    "CyberTrade",
}
WIKI_SUFFIX = ".wiki"


def git(repo: Path, *args: str, check: bool = True) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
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

    entries = [
        line.split("\t", 1)
        for line in git(
            repo,
            "log",
            "--no-merges",
            "--date=short",
            "--pretty=format:%ad%x09%s",
            range_ref,
        ).splitlines()
        if "\t" in line
    ]
    dates = [entry[0] for entry in entries]
    subjects = [entry[1] for entry in entries]
    impacts = [guess_impact(subject) for subject in subjects]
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
        "total": len(subjects),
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
    template = HTML_TEMPLATE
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
    parser.add_argument("--open", action="store_true", help="open the browser with --serve")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    root = args.root.resolve()
    if args.serve:
        serve(root, args.port, args.open)
        return 0

    report = build_report(root, fetch=not args.no_fetch, excluded=tuple(args.exclude))
    if args.json_out or args.web_html_out:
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
    <button id="json" class="secondary"></button>
  </div>
  <div id="summary" role="status"></div>
  <details><summary id="settings"></summary>
    <div class="controls" id="levels"></div>
  </details>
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
    ['App','Prioridad','Rama','Última versión','Antigüedad','Commits','Usuario','Interno','Otros','Fechas','Enlaces'],
    ['App','Priority','Branch','Last version','Age','Commits','User','Internal','Other','Dates','Links']);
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
      t(['Aplicaciones','Commits pendientes','Cambios para el usuario','Más cambios pendientes'],
        ['Applications','Pending commits','User-facing changes','Most pending changes'])[i]);
    const legend = document.querySelectorAll('.impact-legend span');
    legend.forEach((el,i) => el.firstChild.textContent = labels()[6+i] + ' ');
    document.querySelector('.impact-head span').textContent = t('Distribución de la selección','Selected changes');
    const controls = document.querySelectorAll('.controls label');
    controls[0].firstChild.textContent = t('Mínimo de commits ','Minimum commits ');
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
    const scope = $('scope').value || 'filtered';
    $('scope').setAttribute('aria-label', t('Exportar','Export'));
    $('scope').innerHTML = `<option value="filtered">${t('Selección','Selection')}</option><option value="all">${t('Todo','All')}</option>`;
    $('scope').value = scope;
    $('links').textContent = labels()[10];
    $('errors').nextElementSibling.textContent = t('Clasificación estimada según el asunto del commit. Revisa los cambios antes de publicar.','Classification estimated from commit subjects. Review changes before publishing.');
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
  function render() {
    if (!report) return;
    const limits = ['low','mid','high'].map(id => Number($(id).value));
    const valid = limits.every((n,i) => Number.isInteger(n) && n > (limits[i-1] || 0));
    $('invalid').textContent = valid ? '' : t('Introduce mínimos positivos en orden creciente.','Enter increasing positive minimums.');
    if (valid) save();
    const q = $('f-q').value.trim().toLowerCase();
    rows = report.apps.filter(a => a.total >= Number($('f-min').value) &&
      a.user >= Number($('visible').value) && (!$('days').value || (a.oldest_days ?? -1) >= Number($('days').value)) &&
      (!$('warn').checked || a.stale_tag || !a.has_tag) &&
      [a.app,a.since,a.branch].join(' ').toLowerCase().includes(q));
    const priority = a => valid ? limits.filter(n => a.user >= n).length : -1;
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
    $('impact-total').textContent = total+' commits';
    $('k-apps').textContent = rows.length+' / '+report.apps.length;
    $('k-total').textContent = total;
    $('k-user').textContent = counts[0];
    $('k-top').textContent = rows.length ? rows.reduce((a,b) => a.total>b.total?a:b).app : '—';
    $('summary').textContent = t('Selección','Selection')+' · '+total+' / '+report.apps.reduce((sum,a)=>sum+a.total,0)+' commits';
    timestamp();
    $('errors').textContent = (report.errors || []).join(' · ');
    $('json').disabled = false;
    $('warnings').textContent = report.apps.filter(a=>a.stale_tag).map(a=>
      `${a.app} · ${a.latest_tag} ${t('fuera de','outside')} ${a.branch} · ${t('desde','since')} ${a.since}`).join(' · ');
    $('rows').innerHTML = rows.map(a => {
      const repo = 'https://github.com/CyberGems/'+encodeURIComponent(a.app);
      const link = (path,label) => `<a href="${repo}/${path}" target="_blank" rel="noopener">${esc(label)}</a>`;
      const branch = a.branch.split('/').map(encodeURIComponent).join('/');
      const tag = encodeURIComponent(a.since);
      const level = priority(a);
      const bar = [a.user,a.internal,a.noise].map((n,i) =>
        `<i class="${'uin'[i]}" style="width:${100*n/(a.total || 1)}%"></i>`).join('');
      const cells = [
        `<img width="22" height="22" alt="" src="${icons[a.app.toLowerCase()] || 'icons/'+encodeURIComponent(a.app.toLowerCase())+'.png'}">${link('',a.app)}`,
        `<b class="${['low','moderate','medium','high'][level]}">${priorities()[level] || '—'}</b>`,
        esc(a.branch),
        a.has_tag ? link('releases/tag/'+tag,a.since)+(a.stale_tag?' ⚠':'') : t('Sin etiqueta','Untagged'),
        `${t('Versión','Version')} · ${a.tag_days ?? '—'} d<br>${t('Primer cambio','First change')} · ${a.oldest_days ?? '—'} d`,
        link(a.has_tag ? 'compare/'+tag+'...'+branch : 'commits/'+branch,a.total)+`<div class="bar" aria-hidden="true">${bar}</div>`,
        a.user,a.internal,a.noise,esc(a.range),
        link('commits/'+branch,t('Historial','History'))+' · '+link('releases',t('Versiones','Releases'))
      ];
      return '<tr>'+cells.map((cell,i)=>`<td data-label="${labels()[i]}" class="${i>=5 && i<=8?'num':''}">${cell}</td>`).join('')+'</tr>';
    }).join('') || `<tr><td colspan="11">${t('Sin resultados con estos filtros','No matches for these filters')}</td></tr>`;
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

  $('json').addEventListener('click', () => {
    if (!report) return;
    const blob = new Blob([JSON.stringify($('scope').value === 'all' ? report : {...report,apps:rows}, null, 2)], {type: 'application/json'});
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'cybergems-release-backlog.json';
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  });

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
