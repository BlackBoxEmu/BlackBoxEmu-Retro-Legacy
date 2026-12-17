#!/usr/bin/env python3
"""Regression checks for compact System-card height and V1.1.6 navigation behavior."""
from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGES = (ROOT / "gui" / "settings_pages.py").read_text(encoding="utf-8-sig")
MAIN = (ROOT / "gui" / "main_window.py").read_text(encoding="utf-8-sig")
STYLES = (ROOT / "gui" / "main_window_styles.py").read_text(encoding="utf-8-sig")

def method(source: str, class_name: str, method_name: str) -> str:
    tree = ast.parse(source)
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == class_name)
    fn = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == method_name)
    return ast.get_source_segment(source, fn) or ""

stack_size = method(PAGES, "CoreSettingsStack", "sizeHint")
stack_min = method(PAGES, "CoreSettingsStack", "minimumSizeHint")
stack_hint_helper = method(PAGES, "CoreSettingsStack", "_active_hint")
stack_switch = method(PAGES, "CoreSettingsStack", "setCurrentIndex")
factory = method(PAGES, "SettingsPagesMixin", "_make_core_settings_cards")
nav = method(MAIN, "MainWindow", "switch_settings_tab")
theme_toggle = method(MAIN, "MainWindow", "toggle_theme")

checks = {
    "custom core stack is used by every card factory": "stack = CoreSettingsStack(panel)" in factory,
    "stack is not based on QStackedWidget's tallest-child layout": "class CoreSettingsStack(QWidget):" in PAGES and "QStackedWidget," not in PAGES,
    "stack size hint follows only the selected page": "return self._active_hint(\"sizeHint\")" in stack_size and "self.currentWidget()" in stack_hint_helper,
    "minimum size hint follows only the selected page": "return self._active_hint(\"minimumSizeHint\")" in stack_min and "self.currentWidget()" in stack_hint_helper,
    "inactive pages are explicitly hidden in a normal vertical layout": "self._pages_layout.addWidget(page" in method(PAGES, "CoreSettingsStack", "addWidget") and "page.hide()" in method(PAGES, "CoreSettingsStack", "addWidget"),
    "page selection hides previous and shows current page": "previous.hide()" in stack_switch and "current.show()" in stack_switch,
    "stack updates geometry only after a valid page change": "index == self._current_index" in stack_switch and "self._pages_layout.invalidate()" in stack_switch and "self.updateGeometry()" in stack_switch,
    "card stack cannot expand vertically to the tallest hidden core": "QSizePolicy.Expanding, QSizePolicy.Maximum" in factory,
    "card pages do not add a stretch that reserves hidden-page height": "page_layout.addStretch(1)" not in factory,
    "selector stores direct card panel and surfaces": '"panel": panel' in factory and '"surfaces": surfaces' in factory,
    "left menu uses V1.1.6 inner-tab mapping": "self.settings_panel.tabs.setCurrentIndex(index + 1)" in nav,
    "left menu exposes outer Settings only after selecting its tab": nav.index("self.settings_panel.tabs.setCurrentIndex(index + 1)") < nav.index("self.pages.setCurrentIndex(3)"),
    "left menu performs only the V1.1.6 visible-page theme guard": "self._apply_active_settings_styles()" in nav and "setStyleSheet" not in nav,
    "left menu avoids duplicate styles and forced geometry updates": "_apply_settings_tab_styles(" not in nav and "updateGeometry()" not in nav and "active_settings_page.update()" not in nav,
    "theme toggle keeps the V1.1.6 staged theme path": "self._apply_styles_staged()" in theme_toggle and "setStyleSheet(" not in theme_toggle,
    "all settings pages are prewarmed once before the window is shown": "initial and not getattr(self, \"_ui_ready\", False)" in method(STYLES, "MainWindowStylesMixin", "_apply_active_settings_styles") and "_settings_pages_qss_prepared" in method(STYLES, "MainWindowStylesMixin", "_apply_active_settings_styles"),
}
for label, ok in checks.items():
    print(("[PASS] " if ok else "[FAIL] ") + label)
failed = [label for label, ok in checks.items() if not ok]
print(f"RESULT: {len(checks)-len(failed)}/{len(checks)} passed")
raise SystemExit(1 if failed else 0)
