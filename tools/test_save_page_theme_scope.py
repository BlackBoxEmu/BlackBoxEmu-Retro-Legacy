#!/usr/bin/env python3
"""Regression checks for V1.1.6 visible-page Save/Load theme application."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT))

from gui.main_window_styles import MainWindowStylesMixin, _STATIC_SAVES_PAGE_QSS  # noqa: E402


class FakeSavesPage:
    def __init__(self) -> None:
        self._properties = {}
        self._stylesheet = ""
        self.stylesheet_assignments = 0

    def property(self, name: str):
        return self._properties.get(name)

    def setProperty(self, name: str, value) -> None:
        self._properties[name] = value

    def styleSheet(self) -> str:
        return self._stylesheet

    def setStyleSheet(self, value: str) -> None:
        self._stylesheet = value
        self.stylesheet_assignments += 1


class FakePages:
    def __init__(self, index: int) -> None:
        self._index = index

    def currentIndex(self) -> int:
        return self._index

    def setCurrentIndex(self, index: int) -> None:
        self._index = index


class FakeWindow(MainWindowStylesMixin):
    def __init__(self, theme: str, page_index: int, ui_ready: bool) -> None:
        self.current_theme = theme
        self.saves_page = FakeSavesPage()
        self.pages = FakePages(page_index)
        self._ui_ready = ui_ready


checks: list[tuple[bool, str]] = []
def check(condition: bool, label: str) -> None:
    checks.append((bool(condition), label))

style_source = (ROOT / "gui" / "style_saves.py").read_text(encoding="utf-8")
styles_source = (ROOT / "gui" / "main_window_styles.py").read_text(encoding="utf-8")
nav_source = (ROOT / "gui" / "main_window.py").read_text(encoding="utf-8")
saves_source = (ROOT / "gui" / "main_window_saves.py").read_text(encoding="utf-8")

for theme in ("TEAL", "GRAPHITE", "STEEL_AQUA"):
    check(f'#SavesPage[bbTheme="{theme}"]' in style_source
          and f'QWidget[bbTheme="{theme}"] #SavesPage' not in style_source,
          f"{theme} Save/Load selectors are scoped to SavesPage itself")
    check(f'#SavesPage[bbTheme="{theme}"]' in _STATIC_SAVES_PAGE_QSS,
          f"shared Save/Load rules retain the {theme} palette selector")

apply_start = styles_source.index("    def _apply_saves_theme_styles(")
apply_end = styles_source.index("    def _apply_library_theme_styles(", apply_start)
apply_method = styles_source[apply_start:apply_end]
check("pages.currentIndex() != 2" in apply_method
      and "saves_qss = theme_css + GAMEPAD_SELECTION_QSS + SETTINGS_SHARED_QSS + BLACKBOX_SAVES_QSS" in apply_method
      and "page.setStyleSheet(saves_qss)" in apply_method,
      "Save/Load applies the cached palette-specific V4 QSS only while visible")

switch_start = nav_source.index("    def switch_page(")
switch_end = nav_source.find("\n    def ", switch_start + 5)
switch_method = nav_source[switch_start:switch_end]
check("_apply_saves_theme_styles(theme_css)" in switch_method
      and switch_method.index("self.pages.setCurrentIndex(index)") < switch_method.index("_apply_saves_theme_styles(theme_css)"),
      "left navigation applies Save/Load theme only after that page becomes visible")
open_saves_start = saves_source.index("    def open_saves_from_game(")
open_saves_end = saves_source.find("\n    def ", open_saves_start + 5)
open_saves_method = saves_source[open_saves_start:open_saves_end]
check("theme_apply(theme_getter())" in open_saves_method and "callable(theme_apply)" in open_saves_method,
      "opening Save/Load from the game menu keeps the compatibility theme hook")

# V4 installs a palette-specific stylesheet during startup, then synchronously
# replaces it only when the Save/Load page is visible during a theme change.
window = FakeWindow("TEAL", page_index=1, ui_ready=False)
window._apply_saves_theme_styles()
initial_qss = window.saves_page.styleSheet()
check(window.saves_page.property("bbTheme") == "TEAL", "Save/Load receives the startup palette property")
check("QWidget[bbTheme=\"TEAL\"]" in initial_qss, "startup assigns the TEAL Save/Load stylesheet")
check(window.saves_page.stylesheet_assignments == 1, "startup applies Save/Load QSS once")

window._ui_ready = True
window.current_theme = "GRAPHITE"
window._apply_saves_theme_styles()
check(window.saves_page.styleSheet() == initial_qss and window.saves_page.stylesheet_assignments == 1,
      "hidden Save/Load page is left untouched during a palette change")

window.pages.setCurrentIndex(2)
window._apply_saves_theme_styles()
graphite_qss = window.saves_page.styleSheet()
check(window.saves_page.property("bbTheme") == "GRAPHITE" and graphite_qss != initial_qss,
      "opening Save/Load applies the current GRAPHITE palette synchronously")
check(window.saves_page.stylesheet_assignments == 2,
      "visible Save/Load QSS is replaced once when its palette changes")

window.current_theme = "STEEL_AQUA"
window._apply_saves_theme_styles()
check(window.saves_page.property("bbTheme") == "STEEL_AQUA"
      and window.saves_page.styleSheet() != graphite_qss,
      "visible Save/Load page applies the STEEL_AQUA palette stylesheet")
check(window.saves_page.stylesheet_assignments == 3,
      "visible Save/Load QSS is replaced once per actual theme change")

failed = [label for ok, label in checks if not ok]
for ok, label in checks:
    print(("[PASS] " if ok else "[FAIL] ") + label)
if failed:
    raise SystemExit(f"Save/Load theme regression checks: {len(failed)} failure(s), {len(checks) - len(failed)} passed")
print(f"Save/Load theme regression checks: all {len(checks)} passed")
