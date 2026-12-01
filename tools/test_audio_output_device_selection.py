#!/usr/bin/env python3
"""Regression contract for playback-device selection on the checkpoint UI.

This is a static integration test; device enumeration and audible playback still
require testing on Windows with real endpoints.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
C = (ROOT / "bridge.c").read_text(encoding="utf-8-sig")
PY_BRIDGE = (ROOT / "gui/bridge.py").read_text(encoding="utf-8-sig")
PAGE = (ROOT / "gui/settings_pages.py").read_text(encoding="utf-8-sig")
PANEL = (ROOT / "gui/settings_panel.py").read_text(encoding="utf-8-sig")
STORE = (ROOT / "gui/settings_store.py").read_text(encoding="utf-8-sig")
DEFAULT_SETTINGS = (ROOT / "config/settings.json").read_text(encoding="utf-8-sig")
RUNTIME = (ROOT / "gui/main_window_video.py").read_text(encoding="utf-8-sig")
INPUT = (ROOT / "gui/main_window_input.py").read_text(encoding="utf-8-sig")
WIDGETS = (ROOT / "gui/settings_widgets.py").read_text(encoding="utf-8-sig")
STYLES = (ROOT / "gui/style_settings.py").read_text(encoding="utf-8-sig")
MAIN_STYLES = (ROOT / "gui/main_window_styles.py").read_text(encoding="utf-8-sig")
CHECKER = (ROOT / "tools/check_native_bridge_exports.py").read_text(encoding="utf-8-sig")
BUILD = (ROOT / "build_blackbox_exe.bat").read_text(encoding="utf-8-sig")

def check(condition, message):
    if not condition:
        raise AssertionError(message)
    print("PASS:", message)

check('"Устройство воспроизведения"' in PAGE and '"Playback device"' in PANEL,
      "User-facing name describes an output endpoint, not audio latency")
check('audio_output_info_label' not in PAGE and 'audio_output_info_label' not in PANEL
      and 'AudioOutputDeviceInfoLabel' not in STYLES,
      "Informational playback-device notice is removed from layout, refresh handler, and scoped styles")
check('"Системное устройство по умолчанию"' in PANEL and '"System default device"' in PANEL,
      "System-default playback endpoint is always available")
check("self.audio_output_refresh.clicked.connect(self._refresh_audio_output_devices)" in PAGE
      and "def _refresh_audio_output_devices(self, *_args)" in PANEL
      and "class _AudioOutputDeviceRefreshThread(QThread)" in PANEL
      and "worker.devices_ready.connect(self._apply_audio_output_devices)" in PANEL,
      "Refresh button is connected to device enumeration")
check("self.audio_output_device" in PANEL.split("def _connect_dirty_signals", 1)[1].split("def ", 1)[0]
      and '"audio_output_device": str(self.audio_output_device.currentData() or "")' in PANEL,
      "Selection participates in dirty tracking and settings collection")
check('"audio_output_device": ""' in STORE and 'data["audio_output_device"]' in STORE
      and '"audio_output_device": ""' in DEFAULT_SETTINGS,
      "Endpoint selection persists safely in settings.json")
check('"audio_output_device", ""' in RUNTIME and "bridge.set_audio_output_device" in RUNTIME,
      "Saved endpoint is passed into the native runtime audio switch")
check('"SDL_GetNumAudioDevices"' in C and '"SDL_GetAudioDeviceName"' in C
      and "get_audio_output_device_count(void)" in C and "get_audio_output_device_name(unsigned index)" in C,
      "Native bridge enumerates playback devices through SDL2")
check("sdl_open_audio_device(device_name" in C and "retrying system default" in C
      and "audio_try_wasapi_shared_device(NULL)" in C,
      "Selected endpoint is opened and any unsupported/failed selection retries system default")
check("!sdl_get_num_audio_devices" not in C.split("if (!sdl_audio_init", 1)[0] and "!sdl_get_num_audio_devices" not in C,
      "Device enumeration APIs are optional and cannot disable baseline playback")
for theme in ("TEAL", "GRAPHITE", "STEEL_AQUA"):
    check(f'QWidget[bbTheme="{theme}"] #AudioSettingsPage QComboBox#AudioOutputDeviceCombo' in STYLES
          and f'QWidget[bbTheme="{theme}"] #AudioSettingsPage QPushButton#AudioOutputRefreshButton' in STYLES,
          f"Playback selector and refresh button have explicit {theme} styling")
check('"get_audio_output_device_count"' in CHECKER and '"get_audio_output_device_name"' in CHECKER
      and '"set_audio_output_device"' in CHECKER,
      "Native release gate requires all three new exports")
check(r"tools\test_audio_output_device_selection.py" in BUILD
      and "Playback-device selection tests failed" in BUILD,
      "Windows ONEFILE build runs this regression test")
check("Устройство воспроизведения" in PAGE and "Аудиозадержка" in PAGE
      and all(theme in STYLES for theme in ("TEAL", "GRAPHITE", "STEEL_AQUA")),
      "Playback device stays separate from audio latency and all three themes remain covered")
check('form.addRow(self.audio_output_device_label, output_device_row_widget)' in PAGE
      and 'output_device_row_widget.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)' in PAGE
      and 'output_device_row.addWidget(self.audio_output_device, 0)' in PAGE
      and 'output_device_row.addWidget(self.audio_output_refresh, 0)' in PAGE
      and 'output_device_row.addStretch(1)' in PAGE
      and 'output_device_row.addWidget(self.audio_output_device, 1)' not in PAGE
      and 'refresh_button_row' not in PAGE
      and 'output_device_row_widget.setFixedHeight(18)' not in PAGE,
      "BBSelect keeps native width; refresh follows immediately and wrapper height is not capped at 18px")
check('min-height: 18px;' in STYLES and 'max-height: 18px;' in STYLES
      and 'font-family: "Segoe UI";' in STYLES and 'font-size: 12px;' in STYLES
      and 'font-weight: 700;' in STYLES and 'padding: 0 7px;' in STYLES,
      "Refresh button has the compact 18px BIOS-matched typography and spacing")
check('background: rgba(1, 91, 94, 242);' in STYLES
      and 'background: rgba(58, 58, 60, 225);' in STYLES
      and 'background: rgba(24, 34, 48, 235);' in STYLES,
      "Refresh button uses the existing theme palette")
check('QWidget[bbTheme="TEAL"] #AudioSettingsPage' in STYLES
      and 'QWidget[bbTheme="GRAPHITE"] #AudioSettingsPage' in STYLES
      and 'QWidget[bbTheme="STEEL_AQUA"] #AudioSettingsPage' in STYLES
      and 'AudioOutputDeviceInfoLabel' not in STYLES,
      "Theme coverage remains intact and no notice-only audio label style remains")
check('QTabBar::tab' in STYLES and 'QGroupBox::title' in STYLES,
      "Existing menu/tab and heading typography rules remain present")
check('output_device_row.addWidget(self.audio_output_device, 0)' in PAGE
      and 'output_device_row.addWidget(self.audio_output_refresh, 0)' in PAGE
      and 'output_device_row.addStretch(1)' in PAGE
      and 'output_device_row_widget.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)' in PAGE,
      "Playback selector stays in its intended row without resizing the settings card")

gamepad_block = PANEL.split('def _gamepad_content_widgets', 1)[1].split('def _filter_gamepad_widgets', 1)[0]
check('def walk_layout(layout):' in gamepad_block
      and 'isinstance(layout, QFormLayout)' in gamepad_block
      and 'QFormLayout.LabelRole' in gamepad_block and 'QFormLayout.FieldRole' in gamepad_block
      and 'isinstance(layout, QGridLayout)' in gamepad_block
      and 'layout.getItemPosition(item_index)' in gamepad_block
      and 'y_band = int(round(pos.y() / 6.0))' not in gamepad_block
      and 'widgets.sort(key=sort_key)' not in gamepad_block,
      "Gamepad focus chain follows actual Qt layout row/column order instead of approximate coordinate buckets")
check('AudioOutputDeviceRow' in gamepad_block
      and 'post-sort splice' in gamepad_block
      and 'output_device_row.addWidget(self.audio_output_device, 0)' in PAGE
      and 'output_device_row.addWidget(self.audio_output_refresh, 0)' in PAGE,
      "Playback BBSelect and Refresh follow their actual same-row layout order")
check('self._gamepad_widgets_cache.pop(tab_index, None)' in PANEL
      and 'visible_chain.index(previous)' in PANEL,
      "Gamepad focus order is refreshed when Settings is shown without losing the selected widget")
check('self._gamepad_visible_chain_ids' in PANEL
      and 'previous_ids != chain_ids' in PANEL
      and 'if selected_index >= 0:' in PANEL
      and 'self._gamepad_focus_index = selected_index' in PANEL,
      "Dynamic core/advanced-option visibility preserves cursor identity instead of shifting to another subgroup")
check('self.audio_output_device.setFocusPolicy(Qt.StrongFocus)' in PAGE
      and 'self.audio_output_refresh.setFocusPolicy(Qt.StrongFocus)' in PAGE
      and 'self.audio_test.setFocusPolicy(Qt.StrongFocus)' in PAGE
      and 'elif isinstance(widget, QPushButton):' in PANEL
      and 'widget.click()' in PANEL.split('def gamepad_activate', 1)[1].split('def ', 1)[0]
      and 'self.audio_output_refresh.clicked.connect(self._refresh_audio_output_devices)' in PAGE,
      "Device selector, Refresh and Test Sound are focusable and activate through their native paths")
check('SDL_CONTROLLER_BUTTON_DPAD_DOWN' in INPUT and 'self.settings_panel.gamepad_navigate(1)' in INPUT
      and 'SDL_CONTROLLER_AXIS_LEFTY' in INPUT and 'self.settings_panel.gamepad_navigate(1)' in INPUT
      and 'self.settings_panel.gamepad_activate()' in INPUT,
      "Existing no-mouse settings navigation and activation routes remain connected")
check('self.audio_fm_psg_balance = FixedPopupComboBox()' in PAGE
      and 'self.audio_fm_psg_balance' in PANEL.split('def _connect_dirty_signals', 1)[1].split('def ', 1)[0]
      and '#AudioSettingsPage QComboBox[gamepadSelected="true"] { border-width: 2px; border-style: solid; }' in STYLES,
      "FM/PSG balance remains wired and gamepad outline remains 2px")
focus_clear = PANEL.split('def _clear_gamepad_selection', 1)[1].split('def _refresh_gamepad_selection', 1)[0]
focus_set = PANEL.split('def _refresh_gamepad_selection', 1)[1].split('def gamepad_navigate', 1)[0]
focus_helper = PANEL.split('def _is_audio_gamepad_focus_control', 1)[1].split('def _clear_gamepad_selection', 1)[0]
check('widget.clearFocus()' in focus_clear and 'current.setProperty("gamepadSelected", True)' in focus_set
      and 'AudioOutputDeviceCombo' in focus_helper
      and 'AudioOutputRefreshButton' in focus_helper and 'AudioTestButton' in focus_helper
      and 'audio_fm_psg_balance' in focus_helper,
      "Playback BBSelect, Refresh and Test Sound all receive the visible gamepad cursor")
scroll_helper = PANEL.split('def _ensure_gamepad_widget_visible', 1)[1].split('def _theme_accent', 1)[0]
check('scroll_area.ensureWidgetVisible(target, 0, 0)' in scroll_helper
      and 'target.mapTo(viewport, QPoint(0, 0))' in scroll_helper
      and 'top < 0 or bottom > viewport_height' in scroll_helper
      and 'QTimer.singleShot(0, ensure_target_visible)' in scroll_helper,
      "Gamepad navigation keeps visible settings stationary and scrolls only when a selected row is clipped")
cursor_section = STYLES.split("# ===== Audio playback cursor:", 1)[1]
cursor_qss = cursor_section.split('SETTINGS_QSS += r"""', 1)[1].split('"""', 1)[0]
check('#AudioSettingsPage #AudioOutputDeviceCombo:hover' in STYLES
      and 'border: 1px solid rgba(0, 242, 254, 75);' in STYLES
      and 'border: 1px solid rgba(10, 132, 255, 80);' in STYLES
      and 'border: 1px solid rgba(86, 196, 220, 85);' in STYLES
      and 'AudioOutputDeviceCombo:hover' not in cursor_qss
      and '#AudioSettingsPage #AudioOutputDeviceCombo[gamepadSelected="true"]' in STYLES
      and '#AudioSettingsPage #AudioOutputRefreshButton:hover' in cursor_qss
      and '#AudioSettingsPage #AudioOutputRefreshButton[gamepadSelected="true"]' in cursor_qss
      and '#AudioSettingsPage #AudioTestButton:hover' in cursor_qss
      and '#AudioSettingsPage #AudioTestButton[gamepadSelected="true"]' in cursor_qss
      and 'border: 2px solid #00F2FE;' in cursor_qss
      and 'border: 2px solid #0A84FF;' in cursor_qss
      and 'border: 2px solid #56C4DC;' in cursor_qss,
      "Playback BBSelect keeps a neutral mouse-hover border and bright gamepad cursor; Refresh and Test retain both theme cursors")
for theme, border_color in (("TEAL", "rgba(0, 242, 254, 70)"),
                            ("GRAPHITE", "rgba(255, 255, 255, 35)"),
                            ("STEEL_AQUA", "rgba(86, 196, 220, 80)")):
    rule = f'QWidget[bbTheme="{theme}"] #AudioSettingsPage QPushButton#AudioOutputRefreshButton,'
    check(rule in STYLES
          and f'QWidget[bbTheme="{theme}"] #AudioSettingsPage QPushButton#AudioTestButton {{' in STYLES
          and 'border: 1px solid ' + border_color + ';' in STYLES.split(rule, 1)[1].split('}', 1)[0]
          and 'border: 2px solid' not in STYLES.split(rule, 1)[1].split('QWidget[bbTheme=', 1)[0],
          f"{theme} Refresh and Test Sound use normal Settings-button surfaces with a steady 1px border")
check('self.audio_output_refresh.setFixedHeight(18)' in PAGE
      and 'self.audio_test.setFixedWidth(100)' in PAGE
      and 'self.audio_test.setFixedHeight(18)' in PAGE
      and 'self.setFixedHeight(self.CLOSED_FIELD_HEIGHT)' in WIDGETS,
      "Playback BBSelect and both audio buttons keep their original geometry")
check('setFixedSize(21, 21)' in WIDGETS and 'GAMEPAD_SELECTION_QSS' in MAIN_STYLES
      and 'background: rgba(255,255,255,18);' not in STYLES,
      "Shared checkbox cursor geometry stays unchanged; no separate thick audio fill is introduced")
print("Playback-device selection checks complete")
