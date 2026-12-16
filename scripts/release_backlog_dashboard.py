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
    oldest_days = (today - date.fromisoformat(dates[-1])).days if dates else None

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
        "range": f"{dates[-1]} - {dates[0]}" if dates else "-",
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
    return (
        HTML_TEMPLATE.replace("__REPORT_JSON__", payload)
        .replace("__ROBOTS_META__", robots)
    )


def write_snapshot(report: dict, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_html(report), encoding="utf-8")
    visible = [app for app in report["apps"] if app["app"] != "CyberTrade" and app["total"] >= 10]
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
    --user: #f28b82;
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
  .wrap { max-width: 1180px; margin: 0 auto; }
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
  .tag { color: var(--accent-2); }
  .branch { color: var(--muted); font-size: .85rem; }
  .bar-wrap { position: relative; margin-top: 5px; }
  .bar-wrap[data-tip]:hover::after {
    content: attr(data-tip);
    position: absolute;
    left: 0;
    bottom: 9px;
    z-index: 5;
    padding: 4px 8px;
    border: 1px solid var(--line);
    border-radius: 6px;
    background: var(--panel-2);
    color: var(--text);
    font-size: .75rem;
    white-space: nowrap;
    box-shadow: 0 8px 20px rgba(0, 0, 0, .35);
    pointer-events: none;
  }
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
  @media (max-width: 700px) {
    body { padding: 14px; }
    th:nth-child(2), td:nth-child(2), th:nth-child(9), td:nth-child(9) { display: none; }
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
    <div class="sub" id="source"></div>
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
    <label><input type="checkbox" id="f-trade" checked> Ocultar CyberTrade</label>
    <label>Mínimo de commits <input type="number" id="f-min" min="0" max="999" value="10" style="width:72px"></label>
    <label>Buscar <input type="search" id="f-q" placeholder="app, tag, rama…"></label>
    <button id="refresh">Actualizar datos</button>
    <button id="json" class="secondary">Descargar JSON</button>
  </div>

  <table>
    <thead>
      <tr>
        <th data-sort="app">App</th>
        <th data-sort="branch">Rama</th>
        <th data-sort="since">Desde</th>
        <th data-sort="tag_days">Edad</th>
        <th data-sort="total" class="num">Commits</th>
        <th data-sort="user" class="num">Usuario</th>
        <th data-sort="internal" class="num">Interno</th>
        <th data-sort="noise" class="num">Ruido</th>
        <th data-sort="range">Rango</th>
      </tr>
    </thead>
    <tbody id="rows"></tbody>
  </table>

  <footer>
    <div id="warnings"></div>
    <div id="errors"></div>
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

  function filtered() {
    const hideTrade = $('f-trade').checked;
    const min = Number($('f-min').value || 0);
    const q = $('f-q').value.trim().toLowerCase();
    return report.apps.filter((a) => {
      if (hideTrade && a.app === 'CyberTrade') return false;
      if (a.total < min) return false;
      if (q && !`${a.app} ${a.since} ${a.branch}`.toLowerCase().includes(q)) return false;
      return true;
    });
  }

  function render() {
    rows = filtered();
    rows.sort((a, b) => {
      const x = a[sortKey] ?? -1, y = b[sortKey] ?? -1;
      if (typeof x === 'number' && typeof y === 'number') return (x - y) * sortDir;
      return String(x).localeCompare(String(y), 'es') * sortDir;
    });

    $('rows').innerHTML = rows.map((a) => {
      const total = Math.max(a.total, 1);
      const uw = (a.user / total) * 100;
      const iw = (a.internal / total) * 100;
      const nw = (a.noise / total) * 100;
      const url = a.url || `https://github.com/CyberGems/${a.app}`;
      const name = `<a href="${esc(url)}" target="_blank" rel="noopener"><strong>${esc(a.app)}</strong></a>`;
      const tag = a.has_tag ? `<span class="tag">${esc(a.since)}</span>` : '<span class="warn">sin tag</span>';
      const stale = a.stale_tag
        ? `<span class="warn" title="${esc(`El último tag ${a.latest_tag} no está en ${a.branch}; se cuenta desde ${a.since}.`)}"> ⚠</span>`
        : '';
      const tip = `Usuario: ${a.user} · Interno: ${a.internal} · Ruido: ${a.noise}`;
      const tagDays = Number.isInteger(a.tag_days) ? `${a.tag_days} d` : '—';
      const oldestDays = Number.isInteger(a.oldest_days) ? `${a.oldest_days} d` : '—';
      const age = `<span title="Días desde el último tag"><b>${tagDays}</b> tag</span><br><span title="Días desde el commit más antiguo">${oldestDays} antiguo</span>`;
      return `<tr>
        <td>${name}</td>
        <td class="branch">${esc(a.branch)}</td>
        <td>${tag}${stale}</td>
        <td class="age">${age}</td>
        <td class="num"><strong>${a.total}</strong><div class="bar-wrap" role="img" aria-label="${esc(tip)}" data-tip="${esc(tip)}"><div class="bar"><i class="u" style="width:${uw}%"></i><i class="i" style="width:${iw}%"></i><i class="n" style="width:${nw}%"></i></div></div></td>
        <td class="num">${a.user}</td>
        <td class="num">${a.internal}</td>
        <td class="num">${a.noise}</td>
        <td class="branch">${esc(a.range || '—')}</td>
      </tr>`;
    }).join('') || '<tr><td colspan="9">Sin resultados con estos filtros.</td></tr>';

    const sum = (key) => rows.reduce((acc, a) => acc + a[key], 0);
    const su = sum('user'), si = sum('internal'), sn = sum('noise');
    const st = Math.max(su + si + sn, 1);
    const pct = (n) => Math.round((n / st) * 100);
    $('impact-u').style.width = `${(su / st) * 100}%`;
    $('impact-i').style.width = `${(si / st) * 100}%`;
    $('impact-n').style.width = `${(sn / st) * 100}%`;
    $('impact-total').textContent = `${su + si + sn} commits`;
    $('impact-u-label').textContent = `${su} (${pct(su)}%)`;
    $('impact-i-label').textContent = `${si} (${pct(si)}%)`;
    $('impact-n-label').textContent = `${sn} (${pct(sn)}%)`;
    $('k-apps').textContent = rows.length;
    $('k-total').textContent = sum('total');
    $('k-user').textContent = sum('user');
    $('k-top').textContent = rows.length ? rows.reduce((m, a) => a.total > m.total ? a : m).app : '-';
    $('generated').textContent = `Generado: ${report.generated_at} · refs ${report.fetched ? 'actualizadas' : 'sin actualizar'}`;
    $('source').textContent = report.root;
    $('errors').innerHTML = report.errors.length
      ? `<span class="warn">Errores: ${report.errors.map(esc).join(' · ')}</span>`
      : '';
    const stale = report.apps.filter((a) => a.stale_tag);
    $('warnings').innerHTML = stale.length
      ? `<span class="warn">Tag fuera de la rama: ${stale.map((a) => `${esc(a.app)} (${esc(a.latest_tag)} no está en ${esc(a.branch)}; se cuenta desde ${esc(a.since)})`).join(' · ')}</span>`
      : '';
  }

  ['f-trade', 'f-min', 'f-q'].forEach((id) => $(id).addEventListener('input', render));

  document.querySelectorAll('th[data-sort]').forEach((th) => {
    th.addEventListener('click', () => {
      const key = th.dataset.sort;
      sortDir = key === sortKey ? -sortDir : (key === 'app' || key === 'branch' || key === 'since' || key === 'range' || key === 'tag_days' || key === 'oldest_days' ? 1 : -1);
      sortKey = key;
      render();
    });
  });

  if (webMode) {
    $('refresh').textContent = 'Recargar datos';
    $('refresh-note').innerHTML = 'Los datos los genera <a href="https://github.com/CyberGems/.github/actions/workflows/release-dashboard.yml">el workflow de Actions</a>. Recarga para traer la última versión publicada.';
  }

  async function loadWebData() {
    const res = await fetch('data.json?t=' + Date.now(), {cache: 'no-store'});
    if (!res.ok) throw new Error('No se pudo leer data.json');
    report = await res.json();
    rows = report.apps.slice();
    render();
  }

  $('refresh').addEventListener('click', async () => {
    const btn = $('refresh');
    const original = btn.textContent;
    btn.disabled = true;
    btn.textContent = 'Actualizando…';
    try {
      if (webMode) {
        await loadWebData();
      } else if (location.protocol === 'file:') {
        alert('Esta es una instantánea. Para recalcular en vivo, ejecuta el script con --serve.');
      } else {
        const res = await fetch('/api/report?fetch=1', {cache: 'no-store'});
        if (!res.ok) throw new Error(await res.text());
        report = await res.json();
        dataEl.textContent = JSON.stringify(report);
        render();
      }
    } catch (err) {
      alert('No se pudo actualizar: ' + err.message);
    } finally {
      btn.disabled = false;
      btn.textContent = original;
    }
  });

  $('json').addEventListener('click', () => {
    if (!report) return;
    const blob = new Blob([JSON.stringify(report, null, 2)], {type: 'application/json'});
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'cybergems-release-backlog.json';
    a.click();
    URL.revokeObjectURL(url);
  });

  if (webMode) {
    loadWebData().catch((err) => {
      $('errors').textContent = 'No se pudo cargar data.json: ' + err.message;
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
