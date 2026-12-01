#!/usr/bin/env python3
"""Guard the restored V4 synchronous, active-page theme-switch architecture."""
from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "gui" / "main_window.py").read_text(encoding="utf-8-sig")
STYLES = (ROOT / "gui" / "main_window_styles.py").read_text(encoding="utf-8-sig")
UI = (ROOT / "gui" / "main_window_ui.py").read_text(encoding="utf-8-sig")


def method(source: str, cls_name: str, name: str) -> str:
    tree = ast.parse(source)
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == cls_name)
    fn = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == name)
    return ast.get_source_segment(source, fn) or ""


root_theme = method(STYLES, "MainWindowStylesMixin", "_apply_root_theme_styles")
active = method(STYLES, "MainWindowStylesMixin", "_apply_active_settings_styles")
impl = method(STYLES, "MainWindowStylesMixin", "_apply_styles_impl")
refresh_page = method(STYLES, "MainWindowStylesMixin", "_refresh_page_theme_targets")
refresh_all_cards = method(STYLES, "MainWindowStylesMixin", "_refresh_all_core_settings_themes")
lib = method(STYLES, "MainWindowStylesMixin", "_apply_library_theme_styles")
saves = method(STYLES, "MainWindowStylesMixin", "_apply_saves_theme_styles")
about = method(STYLES, "MainWindowStylesMixin", "_apply_status_and_about_theme_styles")
tab_style = method(MAIN, "MainWindow", "_apply_settings_tab_styles")
tab_cache = method(MAIN, "MainWindow", "_settings_stylesheet_for_tab")
switch_page = method(MAIN, "MainWindow", "switch_page")
switch_settings = method(MAIN, "MainWindow", "switch_settings_tab")
toggle = method(MAIN, "MainWindow", "toggle_theme")

checks = {
    "V4 theme-specific stylesheet builder is imported":
        "build_settings_page_stylesheet" in MAIN.split("from gui.main_window_styles import", 1)[1],
    "theme changes do not repolish every cached page tree":
        "_refresh_page_theme_targets()" not in root_theme
        and "_refresh_all_core_settings_themes()" not in root_theme,
    "page-wide compatibility refresh is limited to the visible page":
        "pages.currentIndex()" in refresh_page and "active == 1" in refresh_page
        and "active == 2" in refresh_page and "active == 3" in refresh_page,
    "all-card compatibility refresh is a no-op, not a global sweep":
        "return None" in refresh_all_cards and "findChildren" not in refresh_all_cards,
    "Settings pages are prewarmed before first left-menu navigation":
        'initial and not getattr(self, "_ui_ready", False)' in active
        and "for index in range(1, min(tabs.count(), 5))" in active
        and "self._apply_settings_tab_styles(index)" in active
        and "self._settings_pages_qss_prepared = True" in active,
    "runtime theme changes refresh only the visible Settings tab":
        "pages.currentIndex() != 3" in active and "self._apply_settings_tab_styles()" in active,
    "Settings page QSS is cached by selected theme and tab":
        "desired_qss = self._settings_stylesheet_for_tab(tab_index)" in tab_style
        and "page.setStyleSheet(desired_qss)" in tab_style
        and "cache_key = (theme, index)" in tab_cache
        and "build_settings_page_stylesheet(index, theme)" in tab_cache,
    "Library synchronously applies selected theme QSS only when visible":
        "pages.currentIndex() != 1" in lib
        and "library_qss = theme_css + GAMEPAD_SELECTION_QSS + LIBRARY_QSS" in lib
        and "page.setStyleSheet(library_qss)" in lib,
    "Saves synchronously applies selected theme QSS only when visible":
        "pages.currentIndex() != 2" in saves
        and "saves_qss = theme_css + GAMEPAD_SELECTION_QSS + SETTINGS_SHARED_QSS + BLACKBOX_SAVES_QSS" in saves
        and "page.setStyleSheet(saves_qss)" in saves,
    "About direct styles run only at startup or while About is visible":
        "pages.currentIndex() == 4" in about,
    "theme apply path has no all-pages/card refresh call":
        "_refresh_page_theme_targets" not in impl and "_refresh_all_core_settings_themes" not in impl,
    "sidebar updates only the page being opened":
        "if index == 1:" in switch_page and "elif index == 2:" in switch_page
        and "elif index == 3:" in switch_page and "elif index == 4:" in switch_page,
    "Settings navigation selects the inner tab before exposing Settings":
        switch_settings.index("self.settings_panel.tabs.setCurrentIndex(index + 1)")
        < switch_settings.index("self.pages.setCurrentIndex(3)"),
    "palette toggle uses the normal synchronous staged apply route":
        "self._apply_styles_staged()" in toggle,
    "Settings direct tab changes are connected to the page style updater":
        "self.settings_panel.tabs.currentChanged.connect(self._apply_settings_tab_styles)" in UI,
    "profile output reports visible page and per-stage theme cost":
        "[UITHEME][PROFILE]" in impl and "visible_page={visible_page}" in impl,
}

for label, ok in checks.items():
    print(("[PASS] " if ok else "[FAIL] ") + label)
failed = [label for label, ok in checks.items() if not ok]
print(f"RESULT: {len(checks) - len(failed)}/{len(checks)} passed")
raise SystemExit(1 if failed else 0)
