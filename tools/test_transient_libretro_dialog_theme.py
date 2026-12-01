#!/usr/bin/env python3
"""Regression checks for themed Disk Control, Input Devices and Cheats surfaces."""
from __future__ import annotations

import ast
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from gui.style_themes import build_libretro_tools_dialog_stylesheet


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8-sig")


def method(source: str, cls_name: str, method_name: str) -> str:
    tree = ast.parse(source)
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == cls_name)
    fn = next(node for node in cls.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == method_name)
    return ast.get_source_segment(source, fn) or ""


def check(condition: bool, label: str) -> None:
    print(("[PASS] " if condition else "[FAIL] ") + label)
    if not condition:
        raise AssertionError(label)


main = read("gui/main_window.py")
styles = read("gui/main_window_styles.py")
tools = read("gui/main_window_libretro_tools.py")
theme_src = read("gui/style_themes.py")

disk = method(main, "MainWindow", "open_disk_control")
root_theme = method(styles, "MainWindowStylesMixin", "_apply_root_theme_styles")
refresh = method(styles, "MainWindowStylesMixin", "_refresh_dynamic_game_menu_theme")
input_dialog = method(tools, "LibretroInputDevicesDialog", "__init__")
cheat_dialog = method(tools, "CheatManagerDialog", "__init__")
themed_base = method(tools, "_ThemedLibretroToolDialog", "__init__")
titlebar = method(tools, "_LibretroDialogTitleBar", "__init__")
open_input = method(tools, "MainWindowLibretroToolsMixin", "open_libretro_input_devices")
open_cheats = method(tools, "MainWindowLibretroToolsMixin", "open_libretro_cheats")

check('self._refresh_dynamic_game_menu_theme()' in disk
      and 'setObjectName("GameMenuStatus")' in disk,
      "Disk Control registers its overlay and themed status label")
check('widget.setProperty("bbTheme", theme)' in refresh
      and '"GameMenuTitle"' in refresh and '"GameMenuStatus"' in refresh,
      "Disk Control frame, title and status receive the active theme property")
check('from PyQt5.QtWidgets import QWidget' in refresh
      and 'frame.findChildren(QWidget)' in refresh,
      "Disk Control theme refresh imports QWidget before traversing overlay children")
check('self._refresh_dynamic_game_menu_theme()' in root_theme,
      "Live theme changes refresh Disk Control after the panel has been created")
check('super().__init__(parent, "LibretroInputDevicesDialog", title, theme)' in input_dialog
      and 'super().__init__(parent, "CheatManagerDialog", title_text, theme)' in cheat_dialog
      and 'self.setObjectName(object_name)' in themed_base
      and 'self.setStyleSheet(build_libretro_tools_dialog_stylesheet(theme))' in themed_base,
      "Both tool dialogs share the local BlackBoxEmu theme shell")
check('Qt.FramelessWindowHint' in tools and 'Qt.NoDropShadowWindowHint' in tools and 'LibretroToolsTitleBar' in titlebar
      and 'BlackBoxEmu' in titlebar and 'close.clicked.connect(dialog.reject)' in titlebar,
      "Both tool dialogs use a draggable BlackBoxEmu titlebar instead of the native Windows titlebar")
# Guard the constructor order shown by the user's crash: _new_code updates add_button.
cheat_ctor = cheat_dialog
check(cheat_ctor.index('self.add_button = QPushButton') < cheat_ctor.index('self._new_code()'),
      "CheatManagerDialog creates add_button before its initial _new_code call")
check('getattr(self, "current_theme", "TEAL")' in open_input
      and 'getattr(self, "current_theme", "TEAL")' in open_cheats,
      "Both dialogs receive the active application theme")

expected = {
    "TEAL": ("#00F2FE", "#111827", "#02676A"),
    "GRAPHITE": ("#0A84FF", "#1C1C1E", "#3A3A3C"),
    "STEEL_AQUA": ("#56C4DC", "#1A2433", "#182230"),
}
for theme, colors in expected.items():
    qss = build_libretro_tools_dialog_stylesheet(theme)
    check(all(color in qss for color in colors), f"{theme}: Libretro dialogs use the matching theme palette")
    surface_pos = qss.index("QFrame#LibretroToolsSurface")
    surface_rule = qss[surface_pos:qss.index("}", surface_pos)]
    title_pos = qss.index("QFrame#LibretroToolsTitleBar")
    title_rule = qss[title_pos:qss.index("}", title_pos)]
    titlebar_color = {"TEAL": "#111827", "GRAPHITE": "#2C2C2E", "STEEL_AQUA": "#1A2433"}[theme]
    check("border: none" in surface_rule,
          f"{theme}: transient dialog surface has no outer neon outline")
    check(f"background-color: {titlebar_color}" in title_rule and "border: none" in title_rule,
          f"{theme}: custom dialog header exactly matches the main window titlebar color")
    check("QDialog#LibretroInputDevicesDialog QPushButton" in qss
          and "QDialog#CheatManagerDialog QPushButton" in qss,
          f"{theme}: both dialogs style their buttons, not only their window surface")
    check("QFrame#LibretroToolsTitleBar" in qss and "QLabel#LibretroToolsTitle" in qss
          and "QPushButton#LibretroToolsClose" in qss,
          f"{theme}: custom titlebar and close button use the same palette")
    check("font-size: 11px" in qss and "QLabel#LibretroToolsInfo" in qss,
          f"{theme}: dialog help text uses the compact settings typography")
    check("min-height: 21px" in qss and "max-height: 24px" in qss and "padding: 2px 8px" in qss,
          f"{theme}: dialog action buttons use compact dimensions")
    check("QDialog#LibretroInputDevicesDialog QComboBox" in qss
          and "QDialog#CheatManagerDialog QListWidget" in qss,
          f"{theme}: device selectors and cheat lists are themed")
    check(qss.count("{") == qss.count("}"), f"{theme}: generated QSS has balanced rules")

check('def _apply_pointer_cursors(self)' in tools and tools.count('self._apply_pointer_cursors()') == 2,
      "Both dialogs explicitly set a pointing-hand cursor on interactive controls")
check(all(token in theme_src for token in (
    '"TEAL": {', '"GRAPHITE": {', '"STEEL_AQUA": {',
    'def build_libretro_tools_dialog_stylesheet',
)), "All three BlackBoxEmu palettes are registered in the central theme module")

print("RESULT: transient Libretro theme checks passed")
