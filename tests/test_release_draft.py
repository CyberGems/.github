"""Exercise the shipped download with the same bilingual parser as release audits."""

import json
from pathlib import Path
import subprocess
import sys
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import check_release_notes as check  # noqa: E402
import release_backlog_dashboard as dashboard  # noqa: E402


def commit(index, subject, kind="other", impact="user", **data):
    return dict(sha=f"{index:040x}", subject=subject, kind=kind, impact=impact, **data)


def app(name, changes):
    return dict(app=name, branch="main", since="v1.0.0", has_tag=True, suggested_version="v1.1.0",
                commits=changes, total=len(changes), user=sum(c["impact"] == "user" for c in changes))


def export(apps, public=False):
    # Evaluate the exact JavaScript included in both the snapshot and Pages.
    script = (SCRIPTS / "release_draft.js").read_text(encoding="utf-8")
    runner = """
const {apps,publicOnly,groups} = __PAYLOAD__;
const hints = {ambiguous:['Review diff','Revisar diff'],security:['Check packages','Comprobar paquetes']};
process.stdout.write(buildReleaseDraft(apps,publicOnly,groups,hints));
"""
    payload = {"apps": apps, "publicOnly": public, "groups": check.HIGHLIGHT_GROUPS}
    source = script + runner.replace("__PAYLOAD__", json.dumps(payload))
    return subprocess.run(["node", "-"], input=source, check=True,
                          text=True, encoding="utf-8", capture_output=True).stdout


class DraftTests(unittest.TestCase):
    def test_menu_and_settings_notes_keep_every_pending_link_and_alert(self):
        keys = ["tray_locale", "fuchsia_tint", "help_anchor", "tray_star_order", "save_pulse"]
        changes = [commit(i, "Mixed", review=i % 2 == 1, partial_outcomes=[key])
                   for i, key in enumerate(keys, 1)]
        for public in (True, False):
            notes = export([app("Demo", changes)], public)
            self.assertEqual(notes.count("- EN · "), 5)
            self.assertEqual(notes.count("- ES · "), 5)
            self.assertEqual(notes.count("Draft / Redactar"), 5)
            self.assertEqual(notes.count("Review diff / Revisar diff"), 6)
            for item in changes:
                self.assertEqual(notes.count("/commit/" + item["sha"]), 2)

    def test_loading_followups_preserve_alerts_and_pending_sources(self):
        keys = ["loading_routes", "preloader_reuse", "preloader_ready"]
        changes = [commit(i, "Mixed", review=i > 1, partial_outcomes=[key])
                   for i, key in enumerate(keys, 1)]
        for public in (True, False):
            notes = export([app("Demo", changes)], public)
            self.assertEqual(notes.count("- EN · "), 1)
            self.assertEqual(notes.count("- ES · "), 1)
            self.assertIn("image viewer", notes)
            self.assertIn("interfaz principal", notes)
            self.assertEqual(notes.count("Draft / Redactar"), 3)
            self.assertEqual(notes.count("Review diff / Revisar diff"), 4)
            for item in changes:
                self.assertEqual(notes.count("/commit/" + item["sha"]), 2)
            self.assertNotIn("image viewer", export([app("Demo", changes[1:])], public))

    def test_four_partial_changes_keep_their_review_links(self):
        outcomes = ["pin_origin_icon", "theme_labels", "website_diamond", "shortcut_search_line"]
        changes = [commit(i, "UI details", review=i in (2, 3), partial_outcomes=[key])
                   for i, key in enumerate(outcomes, 1)]
        for public in (True, False):
            notes = export([app("Demo", changes)], public)
            self.assertEqual(notes.count("Draft / Redactar"), 4)
            self.assertEqual(notes.count("- EN · "), 4)
            self.assertEqual(notes.count("- ES · "), 4)
            self.assertEqual(notes.count("Review diff / Revisar diff"), 4)
            for change in changes:
                self.assertEqual(notes.count("/commit/" + change["sha"]), 2)

    def test_six_retained_changes_are_provisional_and_review_is_independent(self):
        outcomes = ["restore_maximized", "donate_color", "preload_windows", "static_message",
                    "light_card_shadows", "tip_shadow_space"]
        changes = [commit(i, "Mixed changes", review=i in (2, 5, 6), partial_outcomes=[key])
                   for i, key in enumerate(outcomes, 1)]
        for public in (True, False):
            notes = export([app("Demo", changes)], public)
            self.assertEqual(notes.count("Draft / Redactar"), 6)
            self.assertEqual(notes.count("- EN · "), 6)
            self.assertEqual(notes.count("- ES · "), 6)
            self.assertEqual(notes.count("Review diff / Revisar diff"), 6)
            for change in changes:
                self.assertEqual(notes.count("/commit/" + change["sha"]), 2)

    def test_repeated_visible_effect_keeps_its_sources_and_alerts_per_app(self):
        changes = [commit(i, "Style fields", review=True, partial_outcomes=["login_underline"])
                   for i in range(1, 4)]
        notes = export([app("One", changes[:2]), app("Two", changes[2:])])
        self.assertEqual(notes.count("An underline shows"), 2)
        self.assertEqual(notes.count("Una línea indica"), 2)
        self.assertEqual(notes.count("Draft / Redactar"), 3)
        self.assertEqual(notes.count("Review diff / Revisar diff"), 6)
        for change in changes:
            self.assertEqual(notes.count("/commit/" + change["sha"]), 2)

    def test_settings_group_retains_both_pending_rows_and_one_warning(self):
        changes = [commit(1, "Group settings", review=True, partial_outcomes=["general_groups"]),
                   commit(2, "Explain settings", review=False, partial_outcomes=["settings_explanations"])]
        notes = export([app("Example", changes)])
        self.assertEqual(notes.count("Draft / Redactar"), 2)
        self.assertEqual(notes.count("- EN · "), 1)
        self.assertEqual(notes.count("- ES · "), 1)
        self.assertIn("notas flotantes", notes)
        self.assertEqual(notes.count("Review diff / Revisar diff"), 2)
        for change in changes:
            self.assertEqual(notes.count("/commit/" + change["sha"]), 2)

    def test_grouped_outcome_retains_every_link_and_alert_in_both_scopes(self):
        changes = [
            commit(i, "Mixed change", review=True, partial_outcomes=[key])
            for i, key in enumerate(["help_flyout", "help_return", "help_flyout"], 1)
        ]
        for public in (True, False):
            notes = export([app("Demo", changes)], public)
            self.assertEqual(notes.count("- EN · "), 1)
            self.assertEqual(notes.count("- ES · "), 1)
            self.assertIn("Left Arrow", notes)
            self.assertIn("flecha derecha", notes)
            self.assertIn("por redactar · 3", notes)
            self.assertEqual(notes.count("Draft / Redactar"), 3)
            self.assertEqual(notes.count("Review diff / Revisar diff"), 6)
            for item in changes:
                self.assertEqual(notes.count("/commit/" + item["sha"]), 2)

    def test_partial_grouping_does_not_cross_apps_or_assume_a_second_action(self):
        opened = commit(1, "Open panel", partial_outcomes=["help_flyout"])
        closed = commit(2, "Close panel", partial_outcomes=["help_return"])
        notes = export([app("First", [opened]), app("Second", [closed])])
        first, second = notes.split("## Second ", 1)
        self.assertNotIn("Left Arrow", first)
        self.assertNotIn("Right Arrow", second)
        self.assertEqual(notes.count("- EN · "), 2)

    def test_partial_outcomes_keep_one_pending_commit_and_review(self):
        change = commit(45, "Add settings search", review=True,
                        partial_outcomes=["reorder_pages", "unsaved_close", "reorder_pages"])
        for public in (True, False):
            notes = export([app("Demo", [change])], public)
            self.assertEqual(notes.count("Draft / Redactar"), 1)
            self.assertIn("Review diff / Revisar diff", notes)
            self.assertIn("Borradores parciales · 1", notes)
            self.assertEqual(notes.count("Drag thumbnails"), 1)
            self.assertIn("descartar los cambios", notes)
            self.assertIn("por redactar · 1", notes)
            self.assertNotIn("H1 |", notes)
            # Both distinct outcomes link to the diff, as does the single audit row.
            self.assertEqual(notes.count("/commit/" + change["sha"]), 3)

    def test_audit_only_preserves_review(self):
        changes = [commit(i, "Review source", draft_signal=signal, review=True)
                   for i, signal in enumerate(("formatting", "empty", "support"), 1)]
        notes = export([app("Demo", changes)])
        self.assertEqual(notes.count("Review diff / Revisar diff"), 3)
        self.assertNotIn("Draft / Redactar", notes)
        self.assertIn("Line wrapping", notes)
        self.assertIn("Empty commit", notes)

    def test_wording_and_alerts_are_independent(self):
        changes = [
            commit(1, "Update labels", draft_signal="casing", review=True),
            commit(2, "Update labels again", draft_signal="casing"),
            commit(3, "Add settings search", draft_signal="support", review=True),
            commit(4, "Move controls", draft_signal="cancelled"),
            commit(5, "Unknown change"),
            commit(6, "Unknown contract", "breaking", draft_signal="support"),
        ]
        notes = export([app("Demo", changes)], public=True)
        self.assertEqual(notes.count("Draft / Redactar"), 2)
        self.assertEqual(notes.count("H1 |"), 2)
        self.assertIn("mayúsculas y minúsculas", notes)
        self.assertIn("Support files / Archivos auxiliares", notes)
        self.assertIn("No net change / Sin cambio neto", notes)
        self.assertEqual(notes.count("Review diff / Revisar diff"), 2)

    def test_page_and_offline_report_embed_the_same_engine(self):
        script = (SCRIPTS / "release_draft.js").read_text(encoding="utf-8").strip()
        for web in (True, False):
            html = dashboard.render_html({"apps": []}, web=web)
            self.assertIn(script, html)
            self.assertNotIn("__DRAFT_", html)
            self.assertIn(json.dumps(check.HIGHLIGHT_GROUPS, ensure_ascii=False), html)
        self.assertEqual(dashboard.render_html(web=True),
                         (SCRIPTS.parent / "docs/index.html").read_text(encoding="utf-8"))

    def test_highlights_are_paired_and_audit_links_follow_rendered_order(self):
        changes = [
            commit(1, "Security: require a valid SHA-256 digest for updates", "security", reason="security"),
            commit(2, "Add settings search", "feature"),
            commit(3, "Add settings search in General", "feature"),
            commit(4, "Persist merge dialog preferences", "improvement"),
            commit(5, "Fix rotate icons", "fix"),
            commit(6, "Document system requirements", "docs", "noise"),
            commit(7, "Refactor a private service", "maintenance", "internal"),
            commit(8, "Investigate | <img> [link](bad)", review=True),
        ]
        md = export([app("CyberPDF", changes)])
        body, audit = md.split("### Agent audit")
        self.assertEqual(check.group_errors(body), [])
        for es in (False, True):
            items = check.parse_highlights(body, es)
            self.assertEqual(len(items), 5)
            self.assertIn("Ajustes" if es else "Settings", items[0])
            self.assertIn("preferencias" if es else "preferences", items[1])
            self.assertNotIn("github.com", " ".join(items))
            self.assertNotIn("H1 |", body)
        self.assertEqual(audit.count("H1 |"), 2)
        self.assertEqual(audit.count("H4 |"), 1)
        self.assertIn("Check packages / Comprobar paquetes", audit)
        self.assertIn("Review diff / Revisar diff", audit)
        self.assertIn("Internal / Interno", audit)
        self.assertNotIn("<img>", md)
        self.assertNotIn("Investigate", body)
        self.assertEqual(audit.count("/commit/"), len(changes))

    def test_public_filter_and_maintenance_only(self):
        internal = app("CyberSnap", [commit(1, "Bump library", "maintenance", "noise")])
        draft = export([internal])
        self.assertIn("maintenance release", draft)
        self.assertIn("versión de mantenimiento", draft)
        self.assertFalse(check.parse_highlights(draft, False))
        self.assertEqual(check.group_errors(draft), [])
        visible = app("CyberFeeds", [commit(2, "feat(reader): export articles to PDF", "feature"),
                                     commit(3, "Internal detail", "tests", "noise")])
        public = export([internal, visible], public=True)
        self.assertNotIn("CyberSnap", public)
        self.assertNotIn("Internal detail", public)
        self.assertIn("Partial audit", public)
        self.assertIn("lector", public)

    def test_unverified_subjects_stay_out_of_public_lists(self):
        changes = [commit(1, "Revert add settings search"), commit(2, "test: add settings search"),
                   commit(3, "Remove settings search", "breaking", reason="contract")]
        notes = export([app("CyberGo", changes)])
        self.assertEqual(check.parse_highlights(notes, False), [])
        self.assertEqual(notes.count("Draft / Redactar"), 3)
        self.assertIn("Cambios de usuario por redactar", notes)

    def test_coverage_restarts_per_app(self):
        notes = export([app(name, [commit(i, "Add settings search")])
                        for i, name in enumerate(("CyberGo", "CyberFiles"))])
        self.assertEqual(notes.count("H1 |"), 2)
        for section in notes.split("\n## ")[1:]:
            self.assertEqual(check.group_errors(section), [])
            self.assertEqual(len(check.parse_highlights(section, True)), 1)
