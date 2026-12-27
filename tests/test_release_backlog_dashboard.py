"""Tests for release_backlog_dashboard.py directory discovery."""

from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

SCRIPTS = pathlib.Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

import release_backlog_dashboard  # noqa: E402


class AppReposTest(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self._temp.name)

    def tearDown(self) -> None:
        self._temp.cleanup()

    def make_repo(self, name: str) -> pathlib.Path:
        repo = self.root / name
        (repo / ".git").mkdir(parents=True)
        return repo

    def test_tray_star_requires_a_move_with_a_live_action(self):
        path = "Services/TrayIconService.cs"
        star = "_helpMenuItem.Items.Add(_starItem);"
        site = "_helpMenuItem.Items.Add(_subWebsiteItem);"
        help_item = "_helpMenuItem.Items.Add(_subHelpItem);"
        action = "_starItem.Click += async (_, _) => await GitHubStarService.StarAsync();"
        old = action + star + help_item + site
        new = action + help_item + star + site
        for tip, expected in [(new, ["tray_star_order"]), (old, []), (new.replace(action, ""), []),
                              (new + star, [])]:
            files = {path: (old, new, tip)}
            self.assertEqual(list(release_backlog_dashboard.retained_menu_and_settings_changes(
                {path: star}, files.get)), expected)

    def test_tray_locale_requires_regional_mapping_and_renderer(self):
        path = "public/tray/tray-menu.js"
        old = "document.documentElement.lang = currentState.lang;"
        new = "const htmlLang = currentState.htmlLang || currentState.lang; document.documentElement.lang = htmlLang;"
        mapping = '{"pt": {"htmlLang": "pt-BR"}}'
        files = {path: (old, new, new), "electron/main.ts": ("htmlLang: htmlLang(lang)",) * 3,
                 "shared/languages.ts": ("return languageInfo(value).htmlLang;",) * 3,
                 "shared/languages.json": (mapping,) * 3}

        def hints():
            return list(release_backlog_dashboard.retained_menu_and_settings_changes({path: new}, files.get))

        self.assertEqual(hints(), ["tray_locale"])
        files["shared/languages.json"] = (mapping, mapping, '{"pt": {}, "other": {"htmlLang": "pt-BR"}}')
        self.assertEqual(hints(), [])
        files["shared/languages.json"] = (mapping,) * 3
        files[path] = (old, new, old)
        self.assertEqual(hints(), [])

    def test_medium_columns_require_live_controls_and_surviving_css(self):
        path = "src/index.css"
        controls = ["themes", "lock-levels", "data-action-grid", "data-transfer-grid"]
        markup = " ".join(f'className="{name}"' for name in controls)
        three = "repeat(3, minmax(0, 1fr))"
        two = "repeat(2, minmax(0, 1fr))"
        before = (".themes, .lock-levels {grid-template-columns:" + three + "}"
                  ".data-action-grid {grid-template-columns:" + two + "}"
                  ".data-transfer-grid {grid-template-columns:1fr 1.35fr}")
        added = ("@media (max-width: 900px) {.themes, .lock-levels {grid-template-columns:"
                 + two + "}.data-action-grid, .data-transfer-grid {grid-template-columns:1fr}}")
        current = before + added
        files = {"src/components/SettingsModal.tsx": ("", markup, markup)}

        def hints(tip):
            files[path] = (before, current, tip)
            return list(release_backlog_dashboard.retained_draft_hints({path: added}, files.get))

        self.assertEqual(hints(current), ["medium_grid"])
        self.assertEqual(hints(current + ".themes {grid-template-columns:1fr}"), [])
        self.assertEqual(hints(before), [])
        files["src/components/SettingsModal.tsx"] = ("", markup, "")
        self.assertEqual(hints(current), [])

    def test_current_step_requires_retained_dynamic_list(self):
        old = '<div className="onboarding-steps" aria-hidden="true">'
        new = ("""<ol className="onboarding-steps">{steps.map((label, index) => ("""
               """<li className={index < step ? 1 : 0} aria-current={index === step ? 'step' : undefined}>""")
        path = "OnboardingModal.tsx"
        for tip, expected in [(new, ["current_step"]), (old, []), (new.replace("=== step", "=== 1"), [])]:
            files = {path: (old, new + "setStep((current)", tip + "setStep((current)")}
            self.assertEqual(list(release_backlog_dashboard.retained_draft_hints({path: new}, files.get)), expected)

    def test_search_line_requires_shared_focus_group_and_active_scale(self):
        detect = release_backlog_dashboard.retained_details
        path = "src/KeyboardShortcutsModal.tsx"
        field = '<input type="search" placeholder={t("shortcuts_sheet_search")} />'
        old = field + ' className="focus:border-blue"'
        effects = "group-focus-within:scale-x-100 group-focus-within:opacity-100"
        line = f'<span className="bg-[linear-gradient(blue,red)] h-[2px] scale-x-0 opacity-0 {effects}" />'
        current = '<div className="group relative">' + field + line + '</div>'
        self.assertEqual(list(detect({path: line}, lambda _: (old, current, current))), ["shortcut_search_line"])
        for final in (old, current.replace("group relative", "relative"), current.replace("scale-x-100", "scale-x-0"),
                      current.replace("opacity-100", "opacity-0"), current.replace(line, "</div><div>" + line)):
            self.assertFalse(list(detect({path: line}, lambda _: (old, current, final))))
        self.assertFalse(list(detect({path: line}, lambda _: (old + current, current, current))))

    def test_diamond_must_replace_the_globe_on_the_website_control(self):
        detect = release_backlog_dashboard.retained_details
        path = "TrayIconService.cs"
        globe = "M 12 2 A 10 10 0 1 0 12 22"
        diamond = "M 6 3 H 18 L 22 9 L 12 21 L 2 9 Z M 2 9 H 22"
        old = (f'other.Icon = CreatePathIcon("{diamond}");\n'
               f'_subWebsiteItem = new MenuItem {{ Icon = CreatePathIcon("{globe}") }};\n'
               '_helpMenuItem.Items.Add(_subWebsiteItem);\n_subWebsiteItem.Header = Strings.T("Website");\n'
               '_subWebsiteItem.Click += (_, _) => OpenUrl("https://example.org");')
        current = old.replace(globe, diamond)
        self.assertEqual(list(detect({path: current}, lambda _: (old, current, current))), ["website_diamond"])
        for final in (old, current.replace("Website", "Donate"), current.replace("Items.Add", "Items.Remove")):
            self.assertFalse(list(detect({path: current}, lambda _: (old, current, final))))
        self.assertFalse(list(detect({path: current}, lambda _: (current, current, current))))

    def test_tray_pin_origin_requires_the_image_in_a_visible_phase(self):
        path = "src/TrayPinAnimation.tsx"
        old = '<div className="tray-pin-anim-source-ghost" /><img src={iconSrc} />'
        new = old + ('<div className="tray-pin-anim-source-icon">'
                     '<img src={iconSrc} className="tray-pin-anim-app-img"/></div>')
        css = (".tray-pin-anim-source-icon {animation: tray-pin-source-icon 5.2s linear infinite;}"
               "@keyframes tray-pin-source-icon {0%, 33% {opacity: 1;} 100% {opacity: 0;}}")
        files = {path: (old, new, new), "src/TrayPinAnimation.css": ("", css, css)}
        detect = release_backlog_dashboard.retained_details
        self.assertEqual(list(detect({path: new}, files.get)), ["pin_origin_icon"])
        for final in ("", css.replace("opacity: 1", "opacity: 0"), css.replace("animation:", "other:")):
            files["src/TrayPinAnimation.css"] = ("", css, final)
            self.assertFalse(list(detect({path: new}, files.get)))

    def test_theme_labels_require_live_component_and_inherited_font_size(self):
        detect = release_backlog_dashboard.retained_styles
        path = "src/index.css"
        old = ".theme-card { font-size: 12px; }"
        new = ".theme-card { font-size: 13px; }"
        ui = '<button className="theme-card settings.theme === id"><ThemePreview /><strong>{label}</strong></button>'
        files = {path: (old, new, new), "src/components/SettingsModal.tsx": (ui, ui, ui)}
        self.assertEqual(list(detect({path: new}, files.get)), ["theme_labels"])
        for final in (old, new + ".theme-card strong { font-size: 12px; }", new.replace(".theme-card", ".other")):
            files[path] = (old, new, final)
            self.assertFalse(list(detect({path: new}, files.get)))
        files[path] = (old, new, new)
        files["src/components/SettingsModal.tsx"] = (ui, ui, ui.replace("{label}", "{other}"))
        self.assertFalse(list(detect({path: new}, files.get)))

    def test_restore_must_use_the_previous_state_and_apply_the_target(self):
        old = "WindowState = FormWindowState.Normal;"
        code = ("_restoreStateBeforeMinimize = _lastWindowState;\n"
                "trackedBeforeMinimize == FormWindowState.Maximized || placementRestoreToMaximized "
                "? FormWindowState.Maximized : FormWindowState.Normal;\n"
                "if (wasMinimized) { var target = ResolveRestoreWindowState(_restoreStateBeforeMinimize, flag); "
                "if (WindowState != target) { WindowState = target; } }")
        changes = {"MainWindow.cs": code}
        detect = release_backlog_dashboard.retained_interactions
        self.assertEqual(list(detect(changes, lambda _: (old, code, code))), ["restore_maximized"])
        for token in ("WindowState = target;", "_restoreStateBeforeMinimize = _lastWindowState;", "if (wasMinimized)"):
            self.assertFalse(list(detect(changes, lambda _: (old, code, code.replace(token, "")))))
        self.assertFalse(list(detect(changes, lambda _: (code, code, code))))

    def test_preloader_requires_both_routes_and_the_rendered_card(self):
        code = ('fn show_window_preloader() { "preloader.html?target="; WebviewWindowBuilder::new().visible(true); '
                'builder.build();\n}\nshow_window_preloader(app, "about", monitor); '
                'show_window_preloader(app, "settings", monitor);')
        files = {"commands.rs": code, "frontend/preloader.html": 'src="/src/preloader.tsx"',
                 "frontend/src/preloader.tsx": "<PreloaderWindow initial={params} />",
                 "frontend/src/windows/PreloaderWindow.tsx": "params.target window-preloader-bar"}
        detect = release_backlog_dashboard.retained_interactions
        for deleted in (None, *files):
            def source(path):
                return ("old", files[path], "" if path == deleted else files[path])
            self.assertEqual(list(detect({"commands.rs": code}, source)), [] if deleted else ["preload_windows"])
        for token in ('"settings"', '"about"', '.visible(true)'):
            self.assertFalse(list(detect({"commands.rs": code}, lambda _: ("old", code, code.replace(token, "")))))

    def test_static_message_must_render_and_exit_before_animation(self):
        old = "text.append(animation);"
        code = ("if (reducedMotion) { const layout = approvedStaticMarqueeLayout(message); "
                "class: 'marquee-text-static'; layout.lines.forEach(line => { span.textContent = line; "
                "text.append(span); }); group.replaceChildren(text); return () => { cancelled = true; }; } " + old)
        detect = release_backlog_dashboard.retained_interactions
        changes = {"ApprovedCyberBotAvatar.tsx": code}
        self.assertEqual(list(detect(changes, lambda _: (old, code, code))), ["static_message"])
        for token in ("if (reducedMotion)", "group.replaceChildren(text);", "return () =>", "span.textContent = line;"):
            self.assertFalse(list(detect(changes, lambda _: (old, code, code.replace(token, "")))))

    def test_tray_shadow_needs_the_same_effect_on_the_padded_border(self):
        detect = release_backlog_dashboard.partial_outcomes
        new = ('<Window Width="420" SizeToContent="Height" AllowsTransparency="True" Background="Transparent">'
               '<Border Margin="20"><Border.Effect><DropShadowEffect BlurRadius="18" ShadowDepth="4"/>'
               '</Border.Effect></Border></Window>')
        old = new.replace('Width="420"', 'Width="380"').replace('Margin="20"', 'Margin="10"')
        patch = "diff --git a/TrayPinTipWindow.xaml b/TrayPinTipWindow.xaml\n+" + new
        self.assertEqual(detect(patch, lambda _: (old, new, new)), ["tip_shadow_space"])
        for tip in (old, new.replace("DropShadowEffect", "Other"), new.replace('Margin="20"', 'Margin="10"')):
            self.assertEqual(detect(patch, lambda _: (old, new, tip)), [])

    def test_donation_color_can_activate_existing_styles(self):
        detect = release_backlog_dashboard.retained_styles
        before = ("makeItem({ action: 'help-donate', icon: 'heart', label: t('donate'), donate: true });\n"
                  "ico.className = 'item-ico';")
        link = "btn.className = 'item' + (def.donate ? ' item-donate' : '');"
        after = before + "\n" + link
        css = ".item-donate .item-ico { color: #f87171; } .item.item-donate:hover .item-ico { color: #ef4444; }"
        files = {"ui/tray-menu.js": (before, after, after), "ui/tray-menu.css": (css, css, css)}
        changes = {"ui/tray-menu.js": link}
        self.assertEqual(list(detect(changes, files.get)), ["donate_color"])
        files["ui/tray-menu.css"] = (css, css, css + ".item.item-donate:hover .item-ico {color: blue;}")
        self.assertFalse(list(detect(changes, files.get)))
        files["ui/tray-menu.css"] = (css, css, css)
        for versions in [(before, after, before), (after, after, after), (before, after, after.replace("heart", "star"))]:
            files["ui/tray-menu.js"] = versions
            self.assertFalse(list(detect(changes, files.get)))

    def test_light_card_shadows_require_theme_binding_and_hover(self):
        detect = release_backlog_dashboard.retained_styles
        card = '[data-surface="light"] [data-app-card="true"]'
        style = (card + " { box-shadow: 0 1px 2px rgb(31 41 51 / 0.06), 0 4px 12px rgb(31 41 51 / 0.08); }\n"
                 + card + ":hover { box-shadow: 0 2px 6px rgb(31 41 51 / 0.08), 0 8px 20px rgb(31 41 51 / 0.10); }")
        ui = 'document.documentElement.dataset.surface = surfaceTheme; <div data-app-card="true" onClick={handleLaunchApp(app)}>'
        files = {"src/App.tsx": (ui, ui, ui), "src/index.css": ("body {}", style, style)}
        changes = {"src/index.css": style}
        self.assertEqual(list(detect(changes, files.get)), ["light_card_shadows"])
        for tip in (style.replace(":hover", ":active"), style.replace("light", "dark"), "/*" + style + "*/"):
            files["src/index.css"] = ("body {}", style, tip)
            self.assertFalse(list(detect(changes, files.get)))
        files["src/index.css"] = ("body {}", style, style)
        files["src/App.tsx"] = (ui, ui, "")
        self.assertFalse(list(detect(changes, files.get)))

    def test_grouped_search_selector_must_still_reveal_the_underline(self):
        detect = release_backlog_dashboard.partial_outcomes
        ui, style = "src/components/ShortcutsModal.tsx", "src/index.css"
        field = '<div className="search-wrap"><input /><span className="search-underline" /></div>'
        base = ".search-underline { height: 2px; opacity: 0; transform: scaleX(0); }"
        selector = ".search-wrap:focus-within .search-underline"
        css = base + "\n" + selector + " { opacity: 1; transform: scaleX(1); }"
        patch = f"diff --git a/{ui} b/{ui}\n+{field}\ndiff --git a/{style} b/{style}\n+{selector}"
        sources = {ui: ("<input />", field, field), style: ("body {}", css, css)}
        for group in (selector, selector + ",\n.login-field:focus-within .search-underline",
                      ".other,\n" + selector + ", .third"):
            sources[style] = ("body {}", css, css.replace(selector, group))
            self.assertEqual(detect(patch, sources.get), ["shortcut_focus"])
        for tip in (css.replace(selector, ".login-field:focus-within .search-underline"),
                    css.replace("scaleX(1)", "scaleX(0)"), css + selector + " { opacity: 0; }",
                    css.replace("height: 2px", "display: none; height: 2px"), "/*" + css + "*/"):
            sources[style] = ("body {}", css, tip)
            self.assertEqual(detect(patch, sources.get), [])
        sources[style] = (css, css, css)
        self.assertEqual(detect(patch, sources.get), [])

    def test_extraction_shortcut_needs_a_working_binding_and_its_sheet(self):
        detect = release_backlog_dashboard.partial_outcomes
        main, sheet = "src/MainWindow.cs", "src/Controls/KeyboardShortcutsSheet.cs"
        action = "case Keys.E when e.Control: ExtractActiveDocumentPages(_viewer.FirstVisiblePage); e.Handled = true;"
        label = 'Entry("extract-pages", Strings.Get("ExtractPages"), "Ctrl+E")'
        previous = "new ExtractPagesDialog(doc);"
        current = previous + action + 'InputGestureText = "Ctrl+E"'
        files = {main: (previous, current, current), sheet: ("old", label, label)}
        patch = f"diff --git a/{main} b/{main}\n+{action}\ndiff --git a/{sheet} b/{sheet}\n+{label}"
        self.assertEqual(detect(patch, files.get), ["extract_shortcut"])
        files[main] = (previous, current, current.replace("ExtractActiveDocumentPages", "OpenSearch"))
        self.assertEqual(detect(patch, files.get), [])
        files[main] = (previous, current, current)
        files[sheet] = ("old", label, "removed")
        self.assertEqual(detect(patch, files.get), [])

    def test_loading_splash_must_wrap_the_about_window(self):
        detect = release_backlog_dashboard.partial_outcomes
        code = ("splash = WindowStartupSplash.Show(title, Helpers.WindowIconKind.About, message);"
                "} catch (Exception ex) { Log(ex); } ShowAboutWindow(); } finally { try { splash?.Dispose(); }")
        patch = "diff --git a/src/App.Lifecycle.cs b/src/App.Lifecycle.cs\n+" + code
        self.assertEqual(detect(patch, lambda _: ("ShowAboutWindow();", code, code)), ["about_loading"])
        for missing in ("ShowAboutWindow();", "splash?.Dispose();", "Helpers.WindowIconKind.About,"):
            self.assertEqual(detect(patch, lambda _: ("ShowAboutWindow();", code, code.replace(missing, ""))), [])

    def test_zoom_banner_needs_both_animation_and_reserved_width(self):
        detect = release_backlog_dashboard.partial_outcomes
        code = ('var maxPercentW = MeasureSingleLine(Strings.Format("ZoomPercent", 888), font); '
                '_fadeInTimer.Tick += _fadeInStep++; _fadeInTimer.Start(); SetAlpha((byte)Math.Clamp(alpha, 0, 255)); '
                'var rowContentW = iconGap + maxPercentW + maxBadgeW; Math.Clamp(padX * 2 + rowContentW, 0, 4);')
        patch = "diff --git a/src/ZoomBanner.cs b/src/ZoomBanner.cs\n+" + code
        self.assertEqual(detect(patch, lambda _: ("old", code, code)), ["zoom_banner"])
        for missing in ("_fadeInTimer.Start();", "iconGap + maxPercentW", "Math.Clamp(padX * 2 + rowContentW"):
            self.assertEqual(detect(patch, lambda _: ("old", code, code.replace(missing, ""))), [])

    def test_success_panel_requires_prior_message_and_current_icon(self):
        detect = release_backlog_dashboard.partial_outcomes
        prior = 'Strings.T("UpToDateHeadline")'
        code = ('SetBannerStyle("SuccessSoftBrush", border, "M 5 13 L 10 18 L 19 7"); '
                'UpdateStatusTitle.Text = Strings.T("UpToDateHeadline"); SetDetail(Strings.T("UpToDate", version));')
        patch = "diff --git a/AboutView.xaml.cs b/AboutView.xaml.cs\n+" + code
        self.assertEqual(detect(patch, lambda _: (prior, code, code)), ["update_success"])
        self.assertEqual(detect(patch, lambda _: (prior, code, code.replace("SuccessSoftBrush", "Default"))), [])
        self.assertEqual(detect(patch, lambda _: (code, code, code)), [])

    def test_login_line_requires_connected_input_and_live_focus_style(self):
        detect = release_backlog_dashboard.partial_outcomes
        field = '<div className="lock-field"><input /><span className="lock-underline" /></div>'
        css = (".lock-underline { height: 2px; opacity: 0; }\n"
               ".lock-field:focus-within .lock-underline { opacity: 1; transform: scaleX(1); }")
        ui, style = "src/components/AppLockScreen.tsx", "src/index.css"
        patch = f"diff --git a/{ui} b/{ui}\n+{field}\ndiff --git a/{style} b/{style}\n+{css.replace(chr(10), chr(10)+'+')}"
        versions = {ui: ("<input />", field, field), style: ("body {}", css, css)}
        self.assertEqual(detect(patch, versions.get), ["login_underline"])
        for old, final in [(css, css), ("", css.replace("opacity: 1", "opacity: 0")),
                           ("", css.replace("focus-within", "hover")), ("", "/*" + css + "*/"), ("", "")]:
            versions[style] = (old, css, final)
            self.assertEqual(detect(patch, versions.get), [])
        versions[style] = ("", css, css)
        versions[ui] = ("", field, field.replace("<input />", "</div><input /><div>"))
        self.assertEqual(detect(patch, versions.get), [])

    def test_tray_logo_requires_both_images_and_a_rendered_element(self):
        ui = "src/renderer/tray/TrayMenu.tsx"
        code = ("import cybergemsLogoSvg from '../../../resources/cybergems-logo.svg'\n"
                "import cybergemsLogoPng from '../../../resources/cybergems-logo.png'\n"
                '<img className="tray-brand-mark" src={cybergemsLogoSvg} onError={() => img.src = cybergemsLogoPng} />')
        patch = f"diff --git a/{ui} b/{ui}\n+{code.splitlines()[-1]}"
        detect = release_backlog_dashboard.partial_outcomes
        versions = ("<Gem />", code, code)
        self.assertEqual(detect(patch, lambda path: versions, lambda path: True), ["tray_logo"])
        self.assertEqual(detect(patch, lambda path: versions, lambda path: path.endswith(".svg")), [])
        self.assertEqual(detect(patch, lambda path: (code, code, code), lambda path: True), [])
        self.assertEqual(detect(patch, lambda path: ("", code, "<Gem />"), lambda path: True), [])

    def test_page_feedback_requires_the_display_call_and_all_three_operations(self):
        lines = ['hudText: Strings.Format("Page' + operation + 'Hud", page),'
                 for operation in ("Rotated", "Deleted", "Reordered")]
        lines.append("ShowHudStatus(hudText, hudIcon);")
        patch = "diff --git a/src/MainWindow.cs b/src/MainWindow.cs\n+" + "\n+".join(lines)
        old = "UpdateStatus(statusMessage);"
        new = old + "\n" + "\n".join(lines)
        detect = release_backlog_dashboard.partial_outcomes
        self.assertEqual(detect(patch, lambda path: (old, new, new)), ["page_feedback"])
        for token in lines:
            self.assertEqual(detect(patch, lambda path: (old, new, new.replace(token, ""))), [])

    def test_direct_wheel_requires_removal_and_no_reintroduction(self):
        detect = release_backlog_dashboard.partial_outcomes
        old = "_bodySmooth.AddImpulse(impulse);"
        new = ("WheelDeltaToPixels(e.Delta, S(60))\n"
               "SetBodyScrollOffset(_bodyScrollOffset + deltaPx);")
        patch = ("diff --git a/ui/SettingsDialog.cs b/ui/SettingsDialog.cs\n-"
                 + old + "\n+" + new.replace("\n", "\n+"))
        self.assertEqual(detect(patch, lambda path: (old, new, new)), ["settings_wheel"])
        for versions in [(old, new, old), (old, old + new, new), (old, new, new + old),
                         (old, new, ""), (new, new, new)]:
            self.assertEqual(detect(patch, lambda path: versions), [])
        self.assertEqual(detect(patch.replace("-" + old, ""), lambda path: (old, new, new)), [])

    def test_menu_guard_must_precede_the_existing_navigation(self):
        detect = release_backlog_dashboard.partial_outcomes
        guard = release_backlog_dashboard.REPLACEMENTS["article_menu"][0][2][0]
        navigation = "const isNext = e.key === 'ArrowDown'"
        patch = "diff --git a/src/ArticleList.tsx b/src/ArticleList.tsx\n+" + guard
        new = guard + "\n" + navigation
        self.assertEqual(detect(patch, lambda path: (navigation, new, new)), ["article_menu"])
        self.assertEqual(detect(patch, lambda path: (navigation, new, navigation + guard)), [])
        self.assertEqual(detect(patch, lambda path: (new, new, new)), [])

    def test_copy_needs_both_languages_same_key_and_live_consumer(self):
        detect = release_backlog_dashboard.partial_outcomes
        label, edits = release_backlog_dashboard.LABEL_EDITS["default_label"]
        files = {}
        patch = ""
        for lang, (old, new) in edits.items():
            path = f"src/Reader.Common/I18n/Locales/{lang}.json"
            files[path] = tuple(json.dumps({label: v}) for v in [old, new, new])
            patch += f"diff --git a/{path} b/{path}\n-{files[path][0]}\n+{files[path][1]}\n"
        consumer = "src/Reader.UI/Controls/OnboardingDialog.cs"
        files[consumer] = (f'Get("{label}")',) * 3
        self.assertEqual(detect(patch, files.get), ["default_label"])
        self.assertEqual(detect(patch.replace("/es.json", "/de.json"), files.get), [])
        files[consumer] = ("", "", "")
        self.assertEqual(detect(patch, files.get), [])
        files[consumer] = (f'Get("{label}")',) * 3
        old, new, tip = files[path]
        for final in (old, "{}", "invalid", json.dumps({"nested": {label: edits["es"][1]}})):
            files[path] = (old, new, final)
            self.assertEqual(detect(patch, files.get), [])

    def test_extracted_tab_must_still_render_the_added_descriptions(self):
        detect = release_backlog_dashboard.partial_outcomes
        name, _, groups = release_backlog_dashboard.SETTINGS_COPY["general_groups"]
        component, keys = next(iter(groups.items()))
        refs = "\n".join("{TRANSLATIONS[language].settings." + key + "}" for key in keys)
        files = {"src/" + name: ("old", refs, "<SettingsGeneralTab />"),
                 "src/" + component: ("", "", refs)}
        patch = f"diff --git a/src/{name} b/src/{name}\n+" + refs.replace("\n", "\n+") + "\n"
        for lang in ("en", "es"):
            catalog = json.dumps({"settings": dict.fromkeys(keys, lang)})
            path = f"src/locales/{lang}.json"
            files[path] = ('{"settings":{}}', catalog, catalog)
            patch += f"diff --git a/{path} b/{path}\n+{catalog}\n"
        self.assertEqual(detect(patch, files.get), ["general_groups"])
        files["src/" + component] = ("", "", "unrelated")
        self.assertEqual(detect(patch, files.get), [])

    def test_preview_border_requires_the_same_selector_and_a_surviving_change(self):
        detect = release_backlog_dashboard.partial_outcomes
        old = ".theme-option.is-active .theme-preview { border-color: var(--accent); }"
        new = old.replace("var(--accent)", "var(--preview-accent, var(--accent))")
        patch = f"diff --git a/src/global.css b/src/global.css\n@@ -1 +1 @@\n-{old}\n+{new}\n"
        self.assertEqual(detect(patch, lambda path: (old, new, new)), ["preview_border"])
        for sources in [(new, new, new), (old, new, old), (old, old, new),
                        (old, new, new.replace("is-active", "is-disabled")), ("", new, new)]:
            self.assertEqual(detect(patch, lambda path: sources), [])
        self.assertEqual(detect(patch.replace("src/", "tests/"), lambda path: (old, new, new)), [])
        self.assertEqual(detect(patch.replace("+" + new, ""), lambda path: (old, new, new)), [])

    def test_partial_hint_requires_both_controls_to_have_changed(self):
        detect = release_backlog_dashboard.partial_outcomes
        patch = ""
        files = {}
        for component, key in [("Appearance", "theme"), ("General", "articleTabs")]:
            path = f"src/{component}SettingsTab.tsx"
            old = "{t.settings.general." + key + ("Title}" if key == "articleTabs" else "}")
            new = "{t.settings.general." + key + "Hint}"
            files[path] = (old, new, new)
            patch += f"diff --git a/{path} b/{path}\n+{new}\n"
            result = detect(patch, files.get)
            self.assertEqual(result, [] if component == "Appearance" else ["settings_hints"])
        files[path] = (old + new, new, new)
        self.assertEqual(detect(patch, files.get), [])

    def test_shared_keyboard_handler_alone_does_not_prove_new_behavior(self):
        detect = release_backlog_dashboard.partial_outcomes
        patch = ("diff --git a/src/menu.js b/src/menu.js\n"
                 "+const nextTab = rovingTargetId(event.key, SETTINGS_TAB_IDS, settingsTab);\n"
                 "+if (!nextTab) return;\n")
        self.assertEqual(detect(patch), [])
        patch += ('+if (activePanel === "help" && e.key === "ArrowLeft") {\n'
                  '+closeHelpFlyout(true);\n+focusMenuItemByPanel(activePanel, currentIndex + 1);\n')
        self.assertEqual(detect(patch), ["help_return"])
        self.assertEqual(detect(patch.replace("src/", "tests/")), [])
        self.assertEqual(detect(patch.replace("+closeHelp", "-closeHelp")), [])

    def test_partial_outcomes_require_product_additions(self):
        detect = release_backlog_dashboard.partial_outcomes
        patch = ("diff --git a/src/main.cs b/src/main.cs\n+_statusFitButton.Click += ToggleFooterFitMode();\n"
                 "+_zoomSlider.IsDragging\n+ShowImmediateRegion(_zoomSlider, bounds);\n+_zoomSlider.DragEnded\n")
        self.assertEqual(detect(patch), ["fit_mode", "zoom_tip"])
        self.assertEqual(detect(patch.replace("src/", "tests/")), [])
        self.assertEqual(detect(patch.replace("\n+", "\n-")), [])
        self.assertEqual(detect(patch.replace("DragEnded", "Move")), ["fit_mode"])

    def test_line_wrap_requires_exact_jsx_and_every_file(self):
        signal = release_backlog_dashboard.draft_signal
        path = "src/Settings.tsx"
        patch = (f"diff --git a/{path} b/{path}\n@@ -1,3 +1 @@\n"
                 '-<span className="label">\n- {t.settings.name}\n-</span>\n'
                 '+<span className="label">{t.settings.name}</span>\n')
        self.assertEqual(signal([path], patch), "formatting")
        self.assertIsNone(signal([path, "other.tsx"], patch))
        self.assertIsNone(signal([path], patch.replace("name", "title", 1)))
        self.assertIsNone(signal([path], patch.replace("label", "heading", 1)))
        self.assertIsNone(signal([path], patch + "@@ -6 +4 @@\n-old()\n+new()"))
        self.assertIsNone(signal([path], patch.replace("{t.settings.name}", "Visible text")))

    def test_capture_host_is_scoped_to_tool_sources(self):
        signal = release_backlog_dashboard.draft_signal
        paths = ["scripts/capture-widget.ps1", "scripts/widget-capture/Program.cs",
                 "scripts/widget-capture/WidgetCapture.csproj"]
        self.assertEqual(signal(paths, ""), "support")
        self.assertIsNone(signal(paths + ["src/Widget.cs"], ""))
        self.assertIsNone(signal(["scripts/widget-capture/Product.cs"], ""))

    def test_settings_and_tray_copy_require_matching_removals(self):
        signal = release_backlog_dashboard.draft_signal
        css = "src/index.css"
        title = "Remove uppercase styling from settings labels"
        patch = f"diff --git a/{css} b/{css}\n- text-transform: uppercase;"
        self.assertEqual(signal([css], patch, title), "casing")
        self.assertIsNone(signal([css], patch, "Edit navigation"))
        self.assertIsNone(signal([css], patch + "\n+ text-transform: uppercase;", title))
        tip = "public/tray/tray-pin-tip.css"
        patch = f"diff --git a/{tip} b/{tip}\n- background: var(--pin-bg);\n- border: 1px solid rgba(var(--pin-accent-rgb), .5);"
        self.assertEqual(signal([tip], patch, "Remove highlight behind dragged icon"), "drag_icon")
        self.assertIsNone(signal([tip], patch + "\n+ background: red;", "Update dragged icon"))
        self.assertIsNone(signal([tip], patch.split("\n- border")[0], "Update dragged icon"))

    def test_wording_requires_complete_product_scope(self):
        signal = release_backlog_dashboard.draft_signal
        self.assertEqual(signal(["tests/x.cs", "scripts/check-ui.mjs"], ""), "support")
        self.assertIsNone(signal(["tests/x.cs", "src/real.rs"], ""))
        patch = 'diff --git a/src/ui.tsx b/src/ui.tsx\n+ aria-keyshortcuts="Control+/"'
        self.assertEqual(signal(["src/ui.tsx", "tests/a.cs"], patch), "accessibility")
        self.assertIsNone(signal(["src/ui.tsx", "src/other.bin"], patch))
        self.assertIsNone(signal(["src/ui.tsx"], patch+"\n+other()"))
        self.assertIsNone(signal([], ""))

    def test_reversal_requires_exact_product_identity_and_preserves_alerts(self):
        dashboard = release_backlog_dashboard
        changes = [dict(sha=sha, impact="user", kind="other", review=True) for sha in ("a", "b")]
        history = {"x": [("b", "1", "1", "new", "old", "M"), ("a", "1", "1", "old", "new", "M")]}
        paths = {"a": ["x", "tests/a.ts"], "b": ["x", "extra"]}
        with mock.patch.object(dashboard, "git_ok", return_value=True):
            dashboard.mark_cancellations(self.root, changes, paths, history)
            self.assertNotIn("draft_signal", changes[0])
            paths["b"] = ["x"]
            dashboard.mark_cancellations(self.root, changes, paths, history)
        for change in changes:
            self.assertEqual(change["draft_signal"], "cancelled")
            self.assertTrue(change["review"])

    def test_app_repos_skips_excluded_wiki_and_non_repos(self) -> None:
        self.make_repo("CyberClock")
        for name in release_backlog_dashboard.EXCLUDED_DIRS:
            self.make_repo(name)
        self.make_repo("CyberClock.wiki")
        self.make_repo("IgnoredOnRequest")
        (self.root / "plain-dir").mkdir()

        repos = release_backlog_dashboard.app_repos(self.root)
        self.assertEqual([repo.name for repo in repos], ["CyberClock", "IgnoredOnRequest"])
        self.assertEqual(
            [repo.name for repo in release_backlog_dashboard.app_repos(self.root, ("IgnoredOnRequest",))],
            ["CyberClock"],
        )

    def test_build_report_omits_excluded_dirs(self) -> None:
        self.make_repo("CyberClock")
        for name in release_backlog_dashboard.EXCLUDED_DIRS:
            self.make_repo(name)
        seen: list[str] = []

        def fake_collect(repo: pathlib.Path, fetch: bool) -> dict:
            seen.append(repo.name)
            return {"app": repo.name, "total": 1}

        with mock.patch.object(release_backlog_dashboard, "collect_app", side_effect=fake_collect):
            report = release_backlog_dashboard.build_report(self.root, fetch=False)

        self.assertEqual(seen, ["CyberClock"])
        self.assertEqual([app["app"] for app in report["apps"]], ["CyberClock"])
        self.assertEqual(report["errors"], [])


class InsightsTest(unittest.TestCase):
    def test_semver_precedence_and_review_cases(self) -> None:
        dashboard = release_backlog_dashboard
        changes = [{"kind": dashboard.change_kind("fix(ui): handle focus")}]
        self.assertEqual(dashboard.suggest_version("v1.2.3", changes, False), "v1.2.4")
        changes.append({"kind": dashboard.change_kind("Add keyboard controls")})
        self.assertEqual(dashboard.suggest_version("v1.2.3", changes, False), "v1.3.0")
        changes.append({"kind": dashboard.change_kind("refactor(api)!: remove old format")})
        self.assertEqual(dashboard.suggest_version("v1.2.3", changes, False), "v2.0.0")
        self.assertEqual(dashboard.suggest_version("0.2.3", changes, False), "0.3.0")
        self.assertIsNone(dashboard.suggest_version("v1.2.3", changes, True))
        self.assertIsNone(dashboard.suggest_version("v1.2.3-rc.1", changes, False))
        self.assertIsNone(dashboard.suggest_version("", changes, False))
        self.assertIsNone(dashboard.suggest_version("v1.2.3", [{"kind": "other"}], False))
        self.assertEqual(dashboard.change_kind("fix: change API", True), "breaking")

    def test_mixed_subjects_respect_explicit_types(self) -> None:
        classify = release_backlog_dashboard.change_kind
        self.assertEqual(classify("Sync modal backdrop, fix maximize flicker"), "fix")
        self.assertEqual(classify("Upgrade toolbar icons and add dynamic plus"), "feature")
        self.assertEqual(classify("docs: describe usage and fix examples"), "other")
        self.assertEqual(classify("fix: repair export and add tests"), "fix")

    def test_classify_release_evidence(self) -> None:
        classify = release_backlog_dashboard.classify_change
        cases = [
            ("Add donation link", [".github/release-template.md"], ("maintenance", "noise")),
            ("Add search and update docs", ["README.md", "src/Search.cs"], ("feature", "user")),
            ("Add coverage", ["tests/KeyboardTests.cs"], ("tests", "noise")),
            ("Clarify privacy", ["PRIVACY.md"], ("docs", "noise")),
            ("Security: require signed updates", ["src/Update.cs"], ("security", "user")),
            ("Reapply language changes to every window", ["src/App.cs"], ("fix", "user")),
            ("Update logic", ["src/App.cs"], ("other", "user")),
        ]
        for subject, paths, expected in cases:
            with self.subTest(subject=subject):
                self.assertEqual(classify(subject, False, paths), expected)
        self.assertEqual(classify("docs: explain contract", True, ["README.md"]), ("breaking", "user"))
        suggest = release_backlog_dashboard.suggest_version
        self.assertEqual(suggest("v1.2.3", [{"kind": "security"}], False), "v1.2.4")
        self.assertIsNone(suggest("v1.2.3", [{"kind": "feature", "impact": "internal"}], False))

    def test_patch_evidence_ignores_tests_and_keeps_review_reasons(self) -> None:
        dashboard = release_backlog_dashboard
        def refined(subject, code, checks="", removed=""):
            change = {"subject": subject, "kind": "other", "impact": "user"}
            dashboard.refine_change(change, f"--- a/src/View.cs\n+++ b/src/View.cs\n-{removed}\n+{code}\n"
                                    f"+++ b/tests/ViewTests.cs\n+{checks}\n")
            return change

        self.assertEqual(refined("Align text scale", "Font = new Font()", removed="Font = oldFont")["kind"],
                         "improvement")
        self.assertEqual(refined("Align text scale", "", "Font = new Font()", "Font = oldFont")["kind"], "other")
        self.assertEqual(refined("Update tray", "if (key == Keys.Down)", "KeyboardNavigation()")["kind"], "feature")
        self.assertEqual(refined("Update tray", "if (key == Keys.Down)")["kind"], "other")
        self.assertEqual(refined("Maintain contrast", "if (luminance >= 4.5)")["kind"], "fix")
        self.assertEqual(refined("Remove redraw workaround", "", removed="SetRedraw(false)")["reason"], "render")
        self.assertEqual(refined("Check downloads", "if (!ValidSignature(x)) return false;")["reason"], "security")
        self.assertEqual(refined("Persist dialog preferences", "_settings.Open = dialog.Open;", "PersistsOnReload()")["kind"], "feature")
        self.assertEqual(dashboard.suggest_version("v1.0.0", [{"kind":"improvement"}], False), "v1.0.1")

    def test_commit_details_exclude_bodies_and_detect_breaking_changes(self) -> None:
        log = ("abc\t2026-12-02\tfix: adjust format\t\tfix: adjust format\n\nBREAKING CHANGE: private body\x00"
               "def\t2026-12-01\tfeat: add export\t\tfeat: add export\x00")
        dashboard = release_backlog_dashboard
        with mock.patch.object(dashboard, "default_branch", return_value="main"), mock.patch.object(
            dashboard, "git", side_effect=["v1.0.0", "", "3", log, "\x00abc\x00\n:100644 100644 a b M\tsrc/ui.cs\n\x00def\x00\n:100644 100644 c d M\tsrc/app.cs", "", "2026-11-30"]
        ):
            app = dashboard.collect_app(pathlib.Path("CyberClock"), False)
        self.assertEqual(app["total"], 2)
        self.assertEqual(app["merges"], 3)
        self.assertEqual(app["github_total"], 5)
        self.assertEqual(app["suggested_version"], "v2.0.0")
        self.assertEqual(app["range"], "2026-12-01 - 2026-12-02")
        self.assertEqual([c["kind"] for c in app["commits"]], ["breaking", "feature"])
        self.assertNotIn("private body", json.dumps(app))

    def test_published_history_deduplicates_and_expires_samples(self) -> None:
        dashboard = release_backlog_dashboard
        with tempfile.TemporaryDirectory() as folder:
            output = pathlib.Path(folder) / "data.json"
            report = {"apps": [{"app": "CyberClock", "total": 3}], "errors": [], "fetched": False}
            for day, total in [("2025-01-01", 5), ("2026-01-01", 3), ("2026-01-02", 1), ("2026-01-03", 1)]:
                fresh = dict(report, generated_at=day+"T00:00:00+00:00", apps=[{"app": "CyberClock", "total": total}])
                dashboard.publish_report(fresh, output)
            saved = json.loads(output.read_text())
            self.assertEqual([p["totals"]["CyberClock"] for p in saved["history"]], [3, 1])
            self.assertEqual(saved["generated_at"], "2026-01-02T00:00:00+00:00")
            with self.assertRaises(RuntimeError):
                dashboard.publish_report(dict(report, errors=["missing"]), output)
            self.assertEqual(json.loads(output.read_text()), saved)


if __name__ == "__main__":
    unittest.main()
