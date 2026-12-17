#!/usr/bin/env python3
"""Regression checks for V1.1.7 visible-page Settings styling and in-process GL stability."""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

from source_helpers import read_main_window_source, read_styles_source

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
source = read_main_window_source(ROOT, encoding="utf-8-sig")
styles_source = read_styles_source(ROOT, encoding="utf-8-sig")
library_source = (ROOT / "gui" / "main_window_library.py").read_text(encoding="utf-8-sig")
version_info = (ROOT / "version_info.txt").read_text(encoding="utf-8-sig")
config = (ROOT / "config" / "libretro_contracts.json").read_text(encoding="utf-8-sig")
build_bat = (ROOT / "build_blackbox_exe.bat").read_text(encoding="ascii", errors="strict")
preflight = (ROOT / "tools" / "release_preflight.py").read_text(encoding="utf-8-sig")
style_source = (ROOT / "gui" / "main_window_styles.py").read_text(encoding="utf-8-sig")
style_tree = ast.parse(style_source, filename="gui/main_window_styles.py")
style_class = next(node for node in style_tree.body if isinstance(node, ast.ClassDef) and node.name == "MainWindowStylesMixin")
style_methods = {node.name: node for node in style_class.body if isinstance(node, ast.FunctionDef)}

checks = []
def check(condition: bool, message: str) -> None:
    checks.append((bool(condition), message))

def method(source_text: str, class_name: str, method_name: str) -> str:
    tree = ast.parse(source_text)
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == class_name)
    fn = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == method_name)
    return ast.get_source_segment(source_text, fn) or ""

main_tree = ast.parse(source, filename="gui/main_window.py")
main_class = next(node for node in main_tree.body if isinstance(node, ast.ClassDef) and node.name == "MainWindow")
methods = {node.name: node for node in main_class.body if isinstance(node, ast.FunctionDef)}
helper = ast.get_source_segment(source, methods["_apply_settings_tab_styles"]) or ""
stylesheet_builder = ast.get_source_segment(source, methods["_settings_stylesheet_for_tab"]) or ""
apply_styles = ast.get_source_segment(style_source, style_methods["_apply_styles_impl"]) or ""
staged_apply = ast.get_source_segment(style_source, style_methods["_apply_styles_staged"]) or ""
apply_styles_wrapper = ast.get_source_segment(style_source, style_methods["apply_styles"]) or ""
chrome_styles = ast.get_source_segment(style_source, style_methods["_apply_settings_chrome_styles"]) or ""
active_styles = ast.get_source_segment(style_source, style_methods["_apply_active_settings_styles"]) or ""
switch_settings = ast.get_source_segment(source, methods["switch_settings_tab"]) or ""
toggle_theme = ast.get_source_segment(source, methods["toggle_theme"]) or ""

check("self.settings_panel.tabs.currentChanged.connect(self._apply_settings_tab_styles)" in source,
      "Tab-change signals route through the cached active-page theme updater")
check("desired_qss = self._settings_stylesheet_for_tab(tab_index)" in helper
      and "page.styleSheet() == desired_qss" in helper
      and "page.setStyleSheet(desired_qss)" in helper
      and "build_settings_page_stylesheet(index, theme)" in stylesheet_builder
      and "cache_key = (theme, index)" in stylesheet_builder,
      "Each Settings page uses the cached stylesheet for the selected V4 palette")
check("self.settings_page.setStyleSheet" not in source and "theme_css + SETTINGS_QSS" not in apply_styles,
      "MainWindow no longer installs the full settings stylesheet on the whole hidden settings subtree")
check("chrome_qss = SETTINGS_CHROME_QSS" in chrome_styles
      and "panel.setStyleSheet(chrome_qss)" in chrome_styles
      and "panel.styleSheet() != chrome_qss" in chrome_styles,
      "Tab strip and bottom actions keep their compact stylesheet without repeated reassignment")
check("self._apply_settings_tab_styles" in active_styles and "setStyleSheet" not in switch_settings
      and "self._apply_styles_staged()" in toggle_theme,
      "Settings navigation contains no stylesheet assignment; theme changes use the cached static sheets")
check('initial and not getattr(self, "_ui_ready", False)' in active_styles
      and "for index in range(1, min(tabs.count(), 5))" in active_styles
      and "self._apply_settings_tab_styles(index)" in active_styles
      and "self._settings_pages_qss_prepared = True" in active_styles,
      "All Settings tabs are prewarmed for immediate left-menu navigation; live theme changes refresh only the active tab")
check("self._apply_active_settings_styles(initial=initial)" in apply_styles
      and "self._apply_library_theme_styles(theme_css)" in apply_styles
      and "self._apply_saves_theme_styles(theme_css)" in apply_styles
      and "_apply_status_and_about_theme_styles()" in apply_styles
      and "pages.currentIndex() != 1" in method(style_source, "MainWindowStylesMixin", "_apply_library_theme_styles")
      and "pages.currentIndex() != 2" in method(style_source, "MainWindowStylesMixin", "_apply_saves_theme_styles"),
      "Theme changes update only the visible Settings, Library, Saves or About page")
check("if initial:" in apply_styles_wrapper
      and "self.setUpdatesEnabled(False)" in apply_styles_wrapper
      and "self.setUpdatesEnabled(True)" in apply_styles_wrapper
      and "root_qss_reinstalled={int(initial)}" in apply_styles_wrapper
      and "apply_styles_batch elapsed_ms=" in apply_styles_wrapper,
      "Only startup batches whole-window updates; runtime theme changes report the targeted update cost")
check("setStyleSheet" not in switch_settings
      and "self.settings_panel.tabs.currentChanged.connect(self._apply_settings_tab_styles)" in source
      and "page.setStyleSheet(desired_qss)" in helper
      and "page.styleSheet() == desired_qss" in helper,
      "The Settings tab handler performs the synchronous V4 QSS switch only when the active palette changes")
check("STYLE_APPLY_BUDGET_MS = 16.7" in style_source
      and "self.apply_styles()" in staged_apply
      and "QTimer.singleShot" not in style_source
      and "self.setUpdatesEnabled(False)" in apply_styles_wrapper
      and "self.setUpdatesEnabled(True)" in apply_styles_wrapper
      and "budget_ms={STYLE_APPLY_BUDGET_MS:.1f}" in apply_styles_wrapper
      and "OVER_BUDGET" in apply_styles_wrapper
      and "_STATIC_ROOT_STYLESHEET" in style_source
      and "_last_root_theme_applied" in style_source,
      "Runtime theme-switch profiling is opt-in and whole-window update suppression remains startup-only")
check(not any(token in helper for token in (
      "self.screen_label", "self.bridge", "load_rom", "initializeGL", "makeCurrent",
      "deleteLater", "QApplication.quit", "subprocess", "sys.exit", "close()")),
      "Settings style updates never recreate/reload the OpenGL widget or restart the app")
about_style = method(source, "MainWindow", "_apply_about_widget_styles")
check(all(f'"{theme}"' in about_style for theme in ("TEAL", "GRAPHITE", "STEEL_AQUA"))
      and 'self.about_author.setStyleSheet(' in about_style
      and "c['accent_dark']" in about_style and "c['accent']" in about_style,
      "AboutAuthor already receives the active theme palette directly for all three themes")
check("SETTINGS_CHROME_QSS = _make_settings_chrome_qss()" in styles_source
      and "#SettingsTabs" in styles_source and "#SaveSettingsButton" in styles_source
      and "#ResetSettingsButton" in styles_source and "#ReturnToGameButton" in styles_source,
      "Generated chrome sheet preserves the settings tab strip and all three bottom action buttons")
check("self.setToolTip(" not in library_source and "Перетащите сюда игру" not in library_source
      and "Drop a game, archive, or folder here" not in library_source
      and library_source.count("if event.type() == QEvent.ToolTip:") >= 4
      and library_source.count("return super().viewportEvent(event)") >= 2,
      "Native tooltip events are swallowed on both Library lists/viewports while drag-and-drop remains enabled")
check("RELEASE_VERSION=2.0.1" in build_bat
      and "RELEASE_DATE=2026-12-18" in build_bat
      and "2026-12-18" in version_info,
      "Windows builder and VERSIONINFO agree on app version 2.0.1 and the 18 December 2026 release date")
check("FileVersion', u'2.0.1.0'" in version_info and "ProductVersion', u'2.0.1.0'" in version_info
      and "filevers=(2, 0, 1, 0)" in version_info and '"release": "2.0"' in config,
      "Windows VERSIONINFO is 2.0.1.0 while the independent Libretro contract remains 2.0")
check('EXPECTED_VERSION = "2.0"' in preflight and 'EXPECTED_APP_VERSION = "2.0.1"' in preflight
      and 'EXPECTED_RELEASE_DATE = "2026-12-18"' in preflight
      and 'RELEASE_VERSION=2.0.1' in build_bat and 'RELEASE_DATE=2026-12-18' in build_bat,
      "Release preflight and Windows builder enforce app 2.0.1 and the configured release date")

# Pull the generated compact-sheet constant without importing PyQt widgets.
sys.path.insert(0, str(ROOT))
from gui.styles import (SETTINGS_CHROME_QSS, SETTINGS_QSS, SETTINGS_PAGE_QSS,
                        SETTINGS_QSS_UNOWNED_SELECTORS)  # noqa: E402
check(len(SETTINGS_CHROME_QSS.encode("utf-8")) < 15_000
      and SETTINGS_CHROME_QSS.count("{") < 70
      and len(SETTINGS_CHROME_QSS.encode("utf-8")) < len(SETTINGS_QSS.encode("utf-8")) * 0.20,
      f"Chrome cascade is under 15 KB and under 20% of the full 78 KB sheet ({len(SETTINGS_CHROME_QSS.encode('utf-8'))} bytes)")
check(not SETTINGS_QSS_UNOWNED_SELECTORS and max(len(value.encode("utf-8")) for value in SETTINGS_PAGE_QSS.values()) < 32_000,
      "All Settings selectors are assigned, with no page carrying the complete multi-tab stylesheet")

failed = [message for ok, message in checks if not ok]
for ok, message in checks:
    print(("[PASS] " if ok else "[FAIL] ") + message)
if failed:
    raise SystemExit(f"{len(failed)} settings stylesheet/hot-apply regression(s) failed")
print(f"V1.1.6 settings stylesheet/hot-apply checks: {len(checks)} passed")
