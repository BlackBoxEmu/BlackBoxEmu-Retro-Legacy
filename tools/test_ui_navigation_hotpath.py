#!/usr/bin/env python3
"""Regression tests for low-churn main navigation and Settings cursor styling."""
from __future__ import annotations
import ast
from pathlib import Path

from source_helpers import read_main_window_source, read_styles_source

ROOT = Path(__file__).resolve().parents[1]

def method(path: Path, cls_name: str, method_name: str) -> str:
    source = (read_main_window_source(ROOT, encoding="utf-8-sig")
              if path.name == "main_window.py" else path.read_text(encoding="utf-8-sig"))
    tree = ast.parse(source, filename=str(path))
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == cls_name)
    fn = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == method_name)
    return ast.get_source_segment(source, fn) or ""

main_switch = method(ROOT / "gui/main_window.py", "MainWindow", "switch_settings_tab")
assert "self.settings_panel.tabs.setCurrentIndex(index + 1)" in main_switch, \
    "Left-menu navigation must use the exact V1.1.6 tab mapping (Game tab at index zero)"
assert main_switch.index("self.settings_panel.tabs.setCurrentIndex(index + 1)") < main_switch.index("self.pages.setCurrentIndex(3)"), \
    "Settings tab must be selected before showing its outer stacked page to avoid painting the default tab first"
assert "self._apply_active_settings_styles()" in main_switch, \
    "Settings entry must invoke the V1.1.6 visible-page style guard after exposing Settings"
assert main_switch.index("self.pages.setCurrentIndex(3)") < main_switch.index("self._apply_active_settings_styles()"), \
    "The active-page style guard must run only after Settings becomes visible"
assert "_apply_settings_tab_styles(" not in main_switch and "updateGeometry()" not in main_switch and "active_settings_page.update()" not in main_switch, \
    "Navigation must not duplicate tab styling or force layout/paint work after the currentChanged signal"
assert "self.update()" not in main_switch and "self.repaint()" not in main_switch, \
    "Settings navigation must not force a synchronous MainWindow repaint"
settings_init = method(ROOT / "gui/settings_panel.py", "SettingsPanel", "__init__")
assert "self._shader_emit_timer.setSingleShot(True)" in settings_init and "self._shader_emit_timer.setInterval(100)" in settings_init, \
    "The 100 ms shader timer is a one-shot debounce, not a recurring MainWindow refresh loop"
assert "self._gamepad_has_been_shown = False" in settings_init, \
    "Settings navigation must distinguish the hidden constructor state from the first real display"
settings_show = method(ROOT / "gui/settings_panel.py", "SettingsPanel", "showEvent")
assert 'first_show = not getattr(self, "_gamepad_has_been_shown", False)' in settings_show \
    and "if first_show:" in settings_show \
    and settings_show.index("self._clear_gamepad_selection()") < settings_show.index("self._refresh_gamepad_selection()"), \
    "First display must discard the hidden-window footer placeholder and select the top setting; later displays may preserve the user's selection"

main_selection = method(ROOT / "gui/main_window.py", "MainWindow", "_update_gui_selection")
assert 'button.property("navSelected")' in main_selection, "Main navigation must inspect existing selected state"
guard = 'if bool(button.property("navSelected")) == selected:'
assert guard in main_selection, "Unchanged nav buttons must skip QSS re-polish"
assert main_selection.index(guard) < main_selection.index("button.style().unpolish(button)"), "State guard must run before expensive style recalculation"
assert all(token in main_selection for token in ('button.setProperty("navSelected", selected)', "button.style().polish(button)", "button.update()")), "Changed nav buttons must still receive full visual refresh"

settings_clear = method(ROOT / "gui/settings_panel.py", "SettingsPanel", "_clear_gamepad_selection")
settings_refresh = method(ROOT / "gui/settings_panel.py", "SettingsPanel", "_refresh_gamepad_selection")
assert "_gamepad_selected_widget" in settings_clear and "findChildren(QWidget)" not in settings_clear, "Settings cursor clearing must not scan every page"
assert "current is previous" in settings_refresh and "still_selected" in settings_refresh, "Unchanged settings cursor must use the early return"
assert "self._ensure_gamepad_widget_visible(current)" in settings_refresh, "Ensure-visible behavior must be retained"
assert "self._show_checkbox_cursor(current)" in settings_refresh and "self._hide_checkbox_cursor()" in settings_refresh, "Checkbox cursor overlay behavior must be retained"
settings_scroll = method(ROOT / "gui/settings_panel.py", "SettingsPanel", "_ensure_gamepad_widget_visible")
assert "scroll_area.ensureWidgetVisible(target, 0, 0)" in settings_scroll, "Only a clipped settings row may trigger zero-margin scrolling"
assert "target.mapTo(viewport, QPoint(0, 0))" in settings_scroll and "top < 0 or bottom > viewport_height" in settings_scroll \
    and "QTimer.singleShot(0, ensure_target_visible)" in settings_scroll, \
    "Gamepad navigation must keep visible rows stationary and only recheck clipped rows after Qt layout recalculation"
assert 'getattr(self, "_gamepad_selected_widget", None) is not target' in settings_scroll, \
    "Deferred auto-scroll must not move the page back to a stale gamepad selection"
for page_method in ("_video_page", "_audio_page", "_controls_page", "_systems_page"):
    page_factory = method(ROOT / "gui/settings_pages.py", "SettingsPagesMixin", page_method)
    assert "setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)" in page_factory, \
        f"{page_method} must expose vertical scrolling when all setting rows do not fit"


settings_widgets = method(ROOT / "gui/settings_panel.py", "SettingsPanel", "_gamepad_content_widgets")
settings_tab_change = method(ROOT / "gui/settings_panel.py", "SettingsPanel", "_handle_tab_change")
settings_event_filter = method(ROOT / "gui/settings_panel.py", "SettingsPanel", "eventFilter")
assert "self._filter_gamepad_widgets(cached)" in settings_widgets, \
    "Tab navigation must filter the cached control chain rather than re-scan descendants"
assert "if not widget.isVisible() or not widget.isEnabled()" not in settings_widgets, \
    "The cached per-tab chain must include controls that may become visible/enabled later"
assert "self._gamepad_widgets_cache.clear()" not in settings_tab_change, \
    "Changing tabs must preserve already-built per-tab navigation chains"
assert "event_type == QEvent.ParentChange" in settings_event_filter and "belongs_to_settings" in settings_event_filter, \
    "Only structural changes inside Settings should invalidate its navigation cache"
assert "if in_panel_window and event.type() in (\n            QEvent.Show, QEvent.Hide, QEvent.EnabledChange, QEvent.ParentChange" not in settings_event_filter, \
    "Ordinary show/hide and enabled-state events must not flush every tab's cache"

styles = read_styles_source(ROOT, encoding="utf-8-sig")
slider_marker = styles.split("# ===== GAMEPAD SLIDER SELECTION MARKER =====", 1)[1].split("# ===== SETTINGS TYPOGRAPHY / OVERFLOW NORMALIZATION =====", 1)[0]
for theme, accent in (("TEAL", "#00F2FE"), ("GRAPHITE", "#0A84FF"), ("STEEL_AQUA", "#56C4DC")):
    assert f'QWidget[bbTheme="{theme}"] #StickSettingsGroup QSlider[gamepadSelected="true"]' in slider_marker, f"Stick slider selection marker missing for {theme}"
    assert f'QWidget[bbTheme="{theme}"] #RumbleSettingsGroup QSlider#RumbleStrengthSlider[gamepadSelected="true"]' in slider_marker, f"Rumble strength cursor must use the stick selection marker for {theme}"
    assert f'QWidget[bbTheme="{theme}"] #RumbleSettingsGroup QSlider#RumbleDurationSlider[gamepadSelected="true"]' in slider_marker, f"Rumble duration cursor must use the stick selection marker for {theme}"
    block = slider_marker.split(f'QWidget[bbTheme="{theme}"] #AudioSettingsPage QSlider[gamepadSelected="true"],', 1)[1].split("}", 1)[0]
    assert f"border: 2px solid {accent};" in block and "border-radius: 6px;" in block and "padding: 0px;" in block, f"Rumble cursor geometry/color must match stick sliders for {theme}"
rumble_styles = styles.split("# ===== RUMBLE CONTROL — MATCH THE EXISTING STICK SLIDERS =====", 1)[1]
assert 'border: 1px solid rgba(255,255,255,220); }' not in rumble_styles, "Old thin white rumble cursor must not override the shared theme-colored stick cursor"

print("PASS: navigation QSS and Settings cursor refresh only restyle changed widgets")
