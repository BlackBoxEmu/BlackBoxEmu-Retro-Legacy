from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gui.style_settings import stabilize_gamepad_selection_qss
PANEL = (ROOT / "gui/settings_panel.py").read_text(encoding="utf-8-sig")
WIDGETS = (ROOT / "gui/settings_widgets.py").read_text(encoding="utf-8-sig")
STYLE = (ROOT / "gui/style_settings.py").read_text(encoding="utf-8-sig")
MAIN = (ROOT / "gui/main_window.py").read_text(encoding="utf-8-sig")
MAIN_STYLES = (ROOT / "gui/main_window_styles.py").read_text(encoding="utf-8-sig")

scroll = PANEL.split("def _ensure_gamepad_widget_visible", 1)[1].split("def _hide_gamepad_selection_overlay", 1)[0]
assert "top < 0 or bottom > viewport_height" in scroll
assert "scroll_area.ensureWidgetVisible(target, 0, 0)" in scroll
assert "top < 4" not in scroll and "bottom > viewport_height - 4" not in scroll
assert "QTimer.singleShot(0, ensure_target_visible)" in scroll

assert "class GamepadSelectionOverlay(QWidget)" in WIDGETS
assert "Qt.WA_TransparentForMouseEvents" in WIDGETS
assert "p.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 5, 5)" in WIDGETS
assert "self._show_gamepad_selection_overlay(current)" in PANEL
assert "QEvent.Move, QEvent.Resize, QEvent.Show" in PANEL and "overlay.setGeometry(obj.geometry())" in PANEL
assert "stabilize_gamepad_selection_qss(" in MAIN_STYLES
assert "GAMEPAD_SELECTION_QSS" in MAIN_STYLES and "page_qss" in MAIN_STYLES
assert "border metrics at their normal baseline" in MAIN_STYLES

# The normalizer should strip selected-only border geometry, while leaving hover rules untouched.
assert "def stabilize_gamepad_selection_qss(qss):" in STYLE
normalizer = STYLE.split("def stabilize_gamepad_selection_qss(qss):", 1)[1].split("def _make_settings_chrome_qss", 1)[0]
for prop in ("'border'", "'border-width'", "'border-style'", "'padding'", "'min-height'"):
    assert prop in normalizer

sample = 'QPushButton:hover, QPushButton[gamepadSelected="true"] { border: 2px solid #00F2FE; padding: 0px; background: #123456; }'
stable = stabilize_gamepad_selection_qss(sample)
hover_rule = stable.split('QPushButton:hover', 1)[1].split('}', 1)[0]
selected_rule = stable.split('QPushButton[gamepadSelected="true"]', 1)[1].split('}', 1)[0]
assert 'border: 2px solid #00F2FE' in hover_rule and 'padding: 0px' in hover_rule
assert 'border: 2px solid' not in selected_rule and 'padding: 0px' not in selected_rule
assert 'background: #123456' in selected_rule

print("PASS: gamepad cursor stays bright without changing setting-row geometry")
print("PASS: visible settings rows stay stationary; only clipped rows are scrolled")

# An open BBSelect is a nested navigation list. D-pad movement must change its
# highlighted row rather than incrementing the page-level widget index.
WIDGETS_SOURCE = (ROOT / "gui/settings_widgets.py").read_text(encoding="utf-8-sig")
INPUT_SOURCE = (ROOT / "gui/main_window_input.py").read_text(encoding="utf-8-sig")
assert "def move_selection(self, delta):" in WIDGETS_SOURCE
assert "def gamepad_move_popup_selection(self, delta):" in WIDGETS_SOURCE
assert "def gamepad_activate_popup_selection(self):" in WIDGETS_SOURCE
assert "def gamepad_cancel_popup_selection(self):" in WIDGETS_SOURCE
assert "widget.view().isVisible()" in PANEL
assert "def _gamepad_move_combo_popup(combo, delta):" in PANEL
nav = PANEL.split("def gamepad_navigate", 1)[1].split("def gamepad_adjust", 1)[0]
assert nav.index("popup_combo = self._gamepad_open_combo_popup()") < nav.index("self._gamepad_focus_index = max(")
adjust = PANEL.split("def gamepad_adjust", 1)[1].split("def gamepad_tab_move", 1)[0]
assert adjust.index("popup_combo = self._gamepad_open_combo_popup()") < adjust.index("if isinstance(widget, QComboBox)")
activate = PANEL.split("def gamepad_activate", 1)[1].split("def _browse_path", 1)[0]
assert "gamepad_activate_popup_selection" in activate
assert "def gamepad_cancel_popup(self):" in PANEL
assert "if not self.settings_panel.gamepad_cancel_popup():" in INPUT_SOURCE
assert "native_popup_open = bool(widget.view().isVisible())" in PANEL
assert "overlay.setCursor(Qt.PointingHandCursor)" in PANEL
assert 'self.video_output_monitor.setFocusPolicy(Qt.StrongFocus)' in (ROOT / "gui/settings_pages.py").read_text(encoding="utf-8-sig")
print("PASS: D-pad Up/Down/Left/Right stay inside an open BBSelect without skipping page controls")
print("PASS: A commits the highlighted BBSelect item; B closes the popup before leaving Settings")
print("PASS: gamepad overlay preserves hand cursor on selected action buttons")
