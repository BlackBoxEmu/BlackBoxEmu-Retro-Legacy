#!/usr/bin/env python3
"""Static regression tests for cheap application-wide event-filter hot paths."""
from __future__ import annotations
import ast
from pathlib import Path

from source_helpers import read_main_window_source

ROOT = Path(__file__).resolve().parents[1]

def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)

def read_method(path: Path, class_name: str, method_name: str) -> str:
    source = (read_main_window_source(ROOT, encoding="utf-8-sig")
              if path.name == "main_window.py" else path.read_text(encoding="utf-8-sig"))
    tree = ast.parse(source, filename=str(path))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == class_name)
    method = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == method_name)
    return ast.get_source_segment(source, method) or ""

main_filter = read_method(ROOT / "gui" / "main_window.py", "MainWindow", "eventFilter")
settings_filter = read_method(ROOT / "gui" / "settings_panel.py", "SettingsPanel", "eventFilter")
combo_filter = read_method(ROOT / "gui" / "settings_widgets.py", "FixedPopupComboBox", "eventFilter")

# MainWindow is an QApplication-wide filter; high-volume non-key events should
# return before currentPage checks or widget ancestry inspection.
main_guard = main_filter.find("if event_type not in (")
main_fast_return = main_filter.find("return super().eventFilter(obj, event)", main_guard)
main_page_check = main_filter.find("self.pages.currentIndex()")
require(main_guard >= 0 and main_fast_return > main_guard and main_page_check > main_fast_return,
        "MainWindow global event filter must early-return before page/input work for irrelevant events")
require("QEvent.KeyPress" in main_filter and "QEvent.KeyRelease" in main_filter
        and "QEvent.ApplicationDeactivate" in main_filter and "QEvent.WindowDeactivate" in main_filter,
        "MainWindow must retain keyboard routing and focus-loss release events")
require("profile_enabled and event_type == QEvent.MouseMove" in main_filter
        and "_frame_profile_mouse_moves += 1" in main_filter,
        "Profile mode must retain mouse-move counting")

# SettingsPanel should not call QWidget.window() for every MouseMove/Paint/Timer.
settings_guard = settings_filter.find("if event_type not in (")
settings_fast_return = settings_filter.find("return super().eventFilter(obj, event)", settings_guard)
settings_window_check = settings_filter.find("panel_window = self.window()")
require(settings_guard >= 0 and settings_fast_return > settings_guard and settings_window_check > settings_fast_return,
        "SettingsPanel filter must reject irrelevant event types before checking widget windows")
for event_name in ("QEvent.Show", "QEvent.Hide", "QEvent.EnabledChange", "QEvent.ParentChange", "QEvent.KeyPress", "QEvent.MouseButtonPress"):
    require(event_name in settings_filter, f"SettingsPanel must preserve required event type: {event_name}")

# Closed BBSelect instances install application-wide filters; they must be inert.
require("if not self._custom_popup_open:" in combo_filter and "return False" in combo_filter,
        "Closed BBSelect event filters must immediately ignore application events")
require("event_type not in (QEvent.MouseButtonPress, QEvent.KeyPress, QEvent.Resize, QEvent.Move)" in combo_filter,
        "Open BBSelect must only handle event types required by its popup")
print("PASS: application-wide MainWindow, SettingsPanel and BBSelect event filters short-circuit irrelevant events")
