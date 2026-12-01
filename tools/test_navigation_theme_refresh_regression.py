#!/usr/bin/env python3
"""Regression checks for V1.1.7 sidebar latency and live core-card theming."""
from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "gui" / "main_window.py").read_text(encoding="utf-8-sig")
STYLES = (ROOT / "gui" / "main_window_styles.py").read_text(encoding="utf-8-sig")


def method(source: str, class_name: str, method_name: str) -> str:
    tree = ast.parse(source)
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == class_name)
    fn = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == method_name)
    return ast.get_source_segment(source, fn) or ""


nav = method(MAIN, "MainWindow", "switch_settings_tab")
tab_styles = method(MAIN, "MainWindow", "_apply_settings_tab_styles")
settings_panel_source = (ROOT / "gui" / "settings_panel.py").read_text(encoding="utf-8-sig")
tab_handler = method(settings_panel_source, "SettingsPanel", "_handle_tab_change")
card_refresh = method(STYLES, "MainWindowStylesMixin", "_refresh_core_settings_card_theme")
apply_impl = method(STYLES, "MainWindowStylesMixin", "_apply_styles_impl")
chrome_refresh = method(STYLES, "MainWindowStylesMixin", "_repolish_settings_chrome")
active_styles = method(STYLES, "MainWindowStylesMixin", "_apply_active_settings_styles")
apply_styles = method(STYLES, "MainWindowStylesMixin", "apply_styles")
root_apply = method(STYLES, "MainWindowStylesMixin", "_apply_root_theme_styles")
page_theme_refresh = method(STYLES, "MainWindowStylesMixin", "_refresh_page_theme_targets")
prime_theme_targets = method(STYLES, "MainWindowStylesMixin", "_prime_theme_refresh_targets")

checks = {
    "sidebar preserves the proven V1.1.6 tab-index mapping":
        "self.settings_panel.tabs.setCurrentIndex(index + 1)" in nav,
    "sidebar chooses the inner Settings tab before exposing the Settings page":
        nav.index("self.settings_panel.tabs.setCurrentIndex(index + 1)") < nav.index("self.pages.setCurrentIndex(3)"),
    "sidebar tab changes restore the V1.1.6 first-control selection behavior":
        "self._gamepad_focus_index = 0" in tab_handler
        and "self._refresh_gamepad_selection()" in tab_handler,
    "V1.1.7 core-tools availability still refreshes on Controls and Systems":
        "if index in (3, 4):" in tab_handler
        and "self.refresh_libretro_tools_state()" in tab_handler,
    "the Game tab still returns to emulation or safely falls back to Video":
        "if index == 0:" in tab_handler
        and "self.return_to_game_requested.emit()" in tab_handler
        and "self.tabs.setCurrentIndex(1)" in tab_handler,
    "shared Settings chrome is installed before first navigation":
        "self._apply_settings_chrome_styles()" in apply_impl,
    "ordinary tab navigation does not reparse the shared chrome sheet":
        "panel.styleSheet() != chrome_qss" in method(STYLES, "MainWindowStylesMixin", "_apply_settings_chrome_styles"),
    "chrome refresh caches its target widgets":
        "_settings_chrome_refresh_targets" in chrome_refresh,
    "chrome refresh skips unchanged themes":
        "_settings_chrome_last_theme" in chrome_refresh and "== theme" in chrome_refresh,
    "startup records the already-installed chrome theme":
        '_settings_chrome_last_theme = str(self.current_theme)' in root_apply,
    "all four settings pages are prewarmed before the first show":
        "initial and not getattr(self, \"_ui_ready\", False)" in active_styles
        and "for index in range(1, min(tabs.count(), 5))" in active_styles
        and "self._apply_settings_tab_styles(index)" in active_styles
        and "_settings_pages_qss_prepared" in active_styles,
    "startup and runtime apply use the visible-page-only V1.1.6 routing":
        "self._apply_active_settings_styles(initial=initial)" in apply_impl
        and "self._apply_library_theme_styles(theme_css)" in apply_impl
        and "self._apply_saves_theme_styles(theme_css)" in apply_impl
        and "pages.currentIndex() != 1" in method(STYLES, "MainWindowStylesMixin", "_apply_library_theme_styles")
        and "pages.currentIndex() != 2" in method(STYLES, "MainWindowStylesMixin", "_apply_saves_theme_styles"),
    "Settings chrome refresh is cached and skipped when palette is unchanged":
        "self._repolish_settings_chrome()" in active_styles
        and "_settings_chrome_last_theme" in chrome_refresh
        and "== theme" in chrome_refresh
        and "self._apply_active_settings_styles()" in nav,
    "card tab uses a dedicated theme refresh helper":
        "self._refresh_core_settings_card_theme(selector)" in tab_styles,
    "card theme changes are applied through dynamic properties":
        'card_panel.setProperty(\"bbTheme\", self.current_theme)' in card_refresh
        and 'surface.setProperty(\"bbTheme\", self.current_theme)' in card_refresh,
    "card stylesheet is refreshed for property changes, not just first setup":
        "panel_changed" in card_refresh and "qss_changed" in card_refresh,
    "only the panel, four card buttons and surfaces are repolished":
        'targets.extend((card_panel, *selector.get(\"buttons\", {}).values()))' in card_refresh
        and "seen" in card_refresh and "findChildren(QWidget)" not in card_refresh,
}

for label, passed in checks.items():
    print(("[PASS] " if passed else "[FAIL] ") + label)
failed = [label for label, passed in checks.items() if not passed]
print(f"RESULT: {len(checks) - len(failed)}/{len(checks)} passed")
raise SystemExit(1 if failed else 0)
