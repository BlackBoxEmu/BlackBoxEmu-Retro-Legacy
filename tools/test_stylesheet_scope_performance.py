#!/usr/bin/env python3
"""Regression checks for page-scoped Qt stylesheets and smaller root cascade."""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

from source_helpers import read_main_window_source

ROOT = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT))

from gui.styles import (  # noqa: E402
    THEME_TEAL, THEME_GRAPHITE, THEME_STEEL_AQUA,
    GAME_MENU_WINDOWED_QSS, SETTINGS_SHARED_QSS, GAMEPAD_SELECTION_QSS,
    SETTINGS_QSS, SETTINGS_PAGE_QSS, SETTINGS_QSS_ROUTING_COUNTS,
    SETTINGS_QSS_UNOWNED_SELECTORS, SETTINGS_CHROME_QSS,
    BLACKBOX_SAVES_QSS, LIBRARY_QSS,
)
from gui.main_window_styles import (  # noqa: E402
    build_settings_page_stylesheet, build_settings_page_static_stylesheet,
    _STATIC_ROOT_STYLESHEET, _STATIC_LIBRARY_PAGE_QSS, _STATIC_SAVES_PAGE_QSS,
)

errors = []
passes = 0

def check(ok: bool, message: str) -> None:
    global passes
    if ok:
        passes += 1
        print("[PASS]", message)
    else:
        errors.append(message)
        print("[FAIL]", message)

source_path = ROOT / "gui" / "main_window.py"
source = read_main_window_source(ROOT, encoding="utf-8")
tree = ast.parse(source)
main_class = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "MainWindow")
methods = {node.name: node for node in main_class.body if isinstance(node, ast.FunctionDef)}
style_source = (ROOT / "gui" / "main_window_styles.py").read_text(encoding="utf-8-sig")
style_tree = ast.parse(style_source)
style_class = next(node for node in style_tree.body if isinstance(node, ast.ClassDef) and node.name == "MainWindowStylesMixin")
style_methods = {node.name: node for node in style_class.body if isinstance(node, ast.FunctionDef)}
apply_styles = ast.get_source_segment(style_source, style_methods["_apply_styles_impl"]) or ""
apply_styles_wrapper = ast.get_source_segment(style_source, style_methods["apply_styles"]) or ""
root_styles = ast.get_source_segment(style_source, style_methods["_apply_root_theme_styles"]) or ""
settings_styles = ast.get_source_segment(style_source, style_methods["_apply_active_settings_styles"]) or ""
chrome_styles = ast.get_source_segment(style_source, style_methods["_apply_settings_chrome_styles"]) or ""
saves_styles = ast.get_source_segment(style_source, style_methods["_apply_saves_theme_styles"]) or ""
library_styles = ast.get_source_segment(style_source, style_methods["_apply_library_theme_styles"]) or ""

for theme_name, theme in (("TEAL", THEME_TEAL), ("GRAPHITE", THEME_GRAPHITE), ("STEEL_AQUA", THEME_STEEL_AQUA)):
    root_css = theme + GAME_MENU_WINDOWED_QSS + SETTINGS_SHARED_QSS + GAMEPAD_SELECTION_QSS
    root_css_bytes = len(root_css.encode("utf-8"))
    check(root_css_bytes < 10_000 and root_css.count("{") < 100,
          f"{theme_name} root stylesheet stays below 10 KB / 100 rules ({root_css_bytes} bytes, {root_css.count('{')} rules)")

check("_STATIC_ROOT_STYLESHEET = _make_static_root_stylesheet()" in style_source
      and "self.setStyleSheet(_STATIC_ROOT_STYLESHEET)" in root_styles
      and "_static_root_stylesheet_installed" in root_styles
      and "self.setStyleSheet(root_qss)" not in root_styles
      and 'bbTheme=\"{theme}\"' in style_source,
      "All three shell themes are installed once; runtime changes switch target properties instead of replacing the global QSS")
check("chrome_qss = SETTINGS_CHROME_QSS" in chrome_styles
      and "if panel.styleSheet() != chrome_qss:" in chrome_styles
      and "pages.currentIndex() != 2" in saves_styles
      and "saves_qss = theme_css + GAMEPAD_SELECTION_QSS + SETTINGS_SHARED_QSS + BLACKBOX_SAVES_QSS" in saves_styles
      and "page.setStyleSheet(saves_qss)" in saves_styles
      and "pages.currentIndex() != 1" in library_styles
      and "library_qss = theme_css + GAMEPAD_SELECTION_QSS + LIBRARY_QSS" in library_styles
      and "page.setStyleSheet(library_qss)" in library_styles,
      "Settings chrome remains stable; visible Library and Saves switch synchronously to the selected palette")
helper_pos = source.find("def _apply_settings_tab_styles(")
helper_end = source.find("    def _settings_stylesheet_for_tab(", helper_pos)
settings_helper = source[helper_pos:helper_end]
builder_pos = source.find("def _settings_stylesheet_for_tab(")
builder_end = source.find("    def apply_styles(", builder_pos)
stylesheet_builder = source[builder_pos:builder_end]
check(helper_pos >= 0 and "desired_qss = self._settings_stylesheet_for_tab(tab_index)" in settings_helper
      and "page.styleSheet() == desired_qss" in settings_helper
      and "page.setStyleSheet(desired_qss)" in settings_helper
      and "cache_key = (theme, index)" in stylesheet_builder
      and "build_settings_page_stylesheet(index, theme)" in stylesheet_builder
      and "self.settings_panel.tabs.currentChanged.connect(self._apply_settings_tab_styles)" in source
      and "initial and not getattr(self, \"_ui_ready\", False)" in settings_styles
      and "for index in range(1, min(tabs.count(), 5))" in settings_styles
      and "self._apply_settings_tab_styles(index)" in settings_styles
      and "pages.currentIndex() != 3" in settings_styles,
      "V4 prewarms Settings pages and uses cached theme-specific QSS on synchronous live switches")

check(all(f'bbTheme="{theme}"' in _STATIC_ROOT_STYLESHEET
          for theme in ("TEAL", "GRAPHITE", "STEEL_AQUA"))
      and all(build_settings_page_stylesheet(index, theme) for index in range(1, 5)
              for theme in ("TEAL", "GRAPHITE", "STEEL_AQUA")),
      "Root shell supports all palettes; each Settings page has a cached stylesheet for every V4 theme")
check(all(f'bbTheme="{theme}"' in _STATIC_LIBRARY_PAGE_QSS for theme in ("GRAPHITE", "STEEL_AQUA"))
      and all(f'bbTheme="{theme}"' in _STATIC_SAVES_PAGE_QSS for theme in ("TEAL", "GRAPHITE", "STEEL_AQUA")),
      "Library and Saves sheets retain their complete palette selectors")
staged_apply = ast.get_source_segment(style_source, style_methods["_apply_styles_staged"]) or ""
check("if initial:" in apply_styles_wrapper
      and "self.setUpdatesEnabled(False)" in apply_styles_wrapper
      and "self.setUpdatesEnabled(True)" in apply_styles_wrapper
      and "root_qss_reinstalled={int(initial)}" in apply_styles_wrapper
      and "self.apply_styles()" in staged_apply
      and "self._apply_library_theme_styles(theme_css)" in apply_styles
      and "self._apply_saves_theme_styles(theme_css)" in apply_styles
      and "QTimer.singleShot" not in style_source
      and "_run_theme_style_stage" not in style_source,
      "whole-window update suppression and root QSS installation are startup-only, not runtime theme-switch work")

page_budget = {"video": 16_000, "audio": 18_000, "controls": 32_000, "systems": 12_500, "paths": 5_000}
check(set(SETTINGS_PAGE_QSS) == set(page_budget)
      and all(len(css.encode("utf-8")) < page_budget[name] for name, css in SETTINGS_PAGE_QSS.items()),
      "per-tab Settings QSS stays in bounded budgets: " + ", ".join(f"{name}={len(css.encode('utf-8'))}B" for name, css in SETTINGS_PAGE_QSS.items()))
check(all(len((GAMEPAD_SELECTION_QSS + css).encode("utf-8")) < page_budget[name]
          for name, css in SETTINGS_PAGE_QSS.items()),
      "each Settings page stays within its size budget after adding common gamepad-cursor rules")
check(not SETTINGS_QSS_UNOWNED_SELECTORS and sum(SETTINGS_QSS_ROUTING_COUNTS.values()) == 686
      and all(all(token not in SETTINGS_PAGE_QSS[name] for token in other_tokens)
              for name, other_tokens in {
                  "video": ("#AudioSettingsPage", "#ControlsContent", "#SystemsSettingsPage"),
                  "audio": ("#VideoSettingsPage", "#ControlsContent", "#SystemsSettingsPage"),
                  "controls": ("#VideoSettingsPage", "#AudioSettingsPage", "#SystemsSettingsPage"),
                  "systems": ("#VideoSettingsPage", "#AudioSettingsPage", "#ControlsContent"),
                  "paths": ("#VideoSettingsPage", "#AudioSettingsPage", "#ControlsContent", "#SystemsSettingsPage"),
              }.items()),
      "QSS selector routing has no unknown selectors or sibling-page rules")

check(len(SETTINGS_CHROME_QSS.encode("utf-8")) < 15_000 and SETTINGS_CHROME_QSS.count("{") < 70
      and all(token in SETTINGS_CHROME_QSS for token in ("#SettingsTabs", "#SaveSettingsButton", "#ResetSettingsButton", "#ReturnToGameButton")),
      f"Settings chrome remains compact while retaining tab strip and bottom action buttons ({len(SETTINGS_CHROME_QSS.encode('utf-8'))} bytes / {SETTINGS_CHROME_QSS.count('{')} rules)")
switch_settings = ast.get_source_segment(source, methods["switch_settings_tab"]) or ""
check("setStyleSheet" not in switch_settings,
      "page navigation does not reparse or reinstall stylesheets")
check("self.library_page = library_page" in source and "self.settings_page = settings_page" in source,
      "page roots are retained for explicit stylesheet ownership")
check(all(token in SETTINGS_SHARED_QSS for token in (
    "QFrame#GameMenu QLabel#GameMenuTitle", "QFrame#GameMenu QPushButton",
    "#SavesPage QLabel#SavesGamepadHelp", 'QWidget[bbTheme="TEAL"] #SavesPage',
    'QWidget[bbTheme="GRAPHITE"] #SavesPage', 'QWidget[bbTheme="STEEL_AQUA"] #SavesPage',
    "#AboutPage QLabel#SettingsInfo", "#FullscreenStatusOverlay",
)), "cross-page GameMenu/save-legend/About-info/runtime-overlay rules remain in the root cascade")
check(all(token in GAMEPAD_SELECTION_QSS for token in (
    'QWidget[gamepadSelected="true"]', 'QPushButton[gamepadSelected="true"]',
    'QWidget[bbTheme="TEAL"] QPushButton[gamepadSelected="true"]',
    'QWidget[bbTheme="GRAPHITE"] QPushButton[gamepadSelected="true"]',
    'QWidget[bbTheme="STEEL_AQUA"] QPushButton[gamepadSelected="true"]',
)), "general gamepad focus rules remain available to the root and page-local stylesheets")
check("#LibraryPage" not in SETTINGS_SHARED_QSS and "#LibraryPage" in LIBRARY_QSS
      and "#SavesPage" in BLACKBOX_SAVES_QSS and "#SettingsPage" in SETTINGS_QSS
      and "#PathsSettingsSectionContent QLineEdit" in SETTINGS_PAGE_QSS["paths"]
      and "#SystemsSettingsPage" not in SETTINGS_PAGE_QSS["paths"],
      "path-section selectors use a bounded child stylesheet and no standalone Paths page remains")

# The settings-only stylesheet must not retain selectors for sibling pages.
external_ids = set(re.findall(r"#([A-Za-z][A-Za-z0-9_]*)", SETTINGS_QSS)) & {"GameMenu", "SavesPage", "LibraryPage", "AboutPage"}
check(external_ids <= set(),
      f"settings stylesheet has no sibling-page selectors ({sorted(external_ids)})")

if errors:
    print(f"Stylesheet scope regression checks: {len(errors)} failure(s), {passes} passed")
    raise SystemExit(1)
print(f"Stylesheet scope regression checks: all {passes} checks passed")
