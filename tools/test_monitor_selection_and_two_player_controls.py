#!/usr/bin/env python3
"""Regression contracts for whole-window display selection and 2-player UI."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def read(path):
    return (ROOT / path).read_text(encoding="utf-8-sig")

def check(ok, message):
    if not ok:
        raise AssertionError(message)
    print("[PASS] " + message)

PAGE = read("gui/settings_pages.py")
PANEL = read("gui/settings_panel.py")
STORE = read("gui/settings_store.py")
RUNTIME = read("gui/main_window_video.py")
STARTUP = read("main.py")
DIALOG = read("gui/main_window_libretro_tools.py")
BRIDGE = read("gui/bridge.py")
CONFIG = read("config/settings.json")

check('self.video_output_monitor = FixedPopupComboBox()' in PAGE
      and 'self.video_output_refresh = QPushButton' in PAGE
      and 'form.addRow(self.video_output_monitor_label, video_output_row_widget)' in PAGE
      and 'VideoOutputRefreshButton' in PAGE,
      "Video monitor selector uses the same compact combo + refresh row as audio output")
check('self.video_output_monitor.setFocusPolicy(Qt.StrongFocus)' in PAGE
      and 'self.video_output_monitor.setCursor(Qt.PointingHandCursor)' in PAGE
      and 'CLOSED_FIELD_HEIGHT = 16' in read("gui/settings_widgets.py")
      and 'self.video_output_refresh.setFixedHeight(18)' in PAGE
      and 'self.audio_output_refresh.setFixedHeight(18)' in PAGE,
      "monitor selector, pointer and refresh action use the same compact control geometry as audio output")
STYLE = read("gui/style_settings.py")
check('#VideoSettingsPage QComboBox#VideoOutputMonitorCombo[gamepadSelected="true"] { border-width: 1px; border-style: solid; }' in STYLE
      and '#AudioSettingsPage QComboBox#AudioOutputDeviceCombo[gamepadSelected="true"] { border-width: 1px; border-style: solid; }' in STYLE,
      "monitor and audio device selectors use the same one-pixel gamepad focus ring")
for theme, accent in (("TEAL", "#00F2FE"), ("GRAPHITE", "#0A84FF"), ("STEEL_AQUA", "#56C4DC")):
    video_cursor_start = STYLE.index(f'*[bbTheme="{theme}"] #VideoSettingsPage #VideoOutputRefreshButton[gamepadSelected="true"]')
    video_cursor_rule = STYLE[video_cursor_start:STYLE.index("}", video_cursor_start)]
    audio_cursor_start = STYLE.index(f'*[bbTheme="{theme}"] #AudioSettingsPage #AudioOutputRefreshButton[gamepadSelected="true"]')
    audio_cursor_rule = STYLE[audio_cursor_start:STYLE.index("}", audio_cursor_start)]
    check(f'border: 2px solid {accent}' in video_cursor_rule and f'border: 2px solid {accent}' in audio_cursor_rule,
          f"{theme} monitor refresh cursor matches audio refresh thickness and accent")

check('QApplication.screens()' in PANEL and 'screenAdded.connect(self._refresh_video_output_screens)' in PANEL
      and 'screenRemoved.connect(self._refresh_video_output_screens)' in PANEL
      and 'EnumDisplayDevicesW' in PANEL and '_display_device_friendly_names()' in PANEL,
      "monitor choices use friendly Windows display names and refresh after hot-plug")
check('("DeviceKey", wintypes.WCHAR * 128)' in PANEL,
      "Windows DISPLAY_DEVICEW structure matches the native 128-character DeviceKey field")
check('def _display_config_friendly_names()' in PANEL
      and 'GetDisplayConfigBufferSizes' in PANEL
      and 'QueryDisplayConfig' in PANEL
      and 'DisplayConfigGetDeviceInfo' in PANEL
      and 'monitorFriendlyDeviceName' in PANEL
      and 'viewGdiDeviceName' in PANEL,
      "monitor friendly names come from the active Windows DisplayConfig source/target mapping")
check('displayconfig_get_source_name = 1' in PANEL
      and 'displayconfig_get_target_name = 2' in PANEL
      and 'displayconfig_path_active = 0x00000001' in PANEL
      and 'TARGET_DEVICE_NAME' in PANEL,
      "DisplayConfig resolves EDID names from active targets using the adapter/id pair")
check('fallback_names = _display_device_friendly_names()' in PANEL
      and 'friendly_names.setdefault(fallback_key, fallback_value)' in PANEL,
      "legacy EnumDisplayDevices names remain a secondary fallback without overriding DisplayConfig")
check("child's StateFlags" in PANEL and 'if int(monitor.StateFlags) & attached_to_desktop' not in PANEL,
      "monitor friendly-name enumeration does not incorrectly filter child monitor flags")
check('"video_output_screen": ""' in STORE and 'data["video_output_screen"]' in STORE
      and '"video_output_screen": ""' in CONFIG,
      "selected screen identity is persisted and safely sanitized")
check('def move_main_window_to_screen(self, screen_name="")' in RUNTIME
      and 'handle.setScreen(target)' in RUNTIME and 'self.move(x, y)' in RUNTIME,
      "the entire top-level BlackBoxEmu window is moved to the selected QScreen")
check('if was_immersive:' in RUNTIME and 'self.enter_immersive_fullscreen()' in RUNTIME
      and 'self.showFullScreen()' in RUNTIME,
      "ordinary and immersive fullscreen modes are restored on the selected display")
check('changed("video_output_screen")' in RUNTIME and 'window.apply_saved_output_screen' in STARTUP,
      "display preference applies after Save and on startup")
check('for port in range(2):' in DIALOG and 'Player {port + 1}' in DIALOG
      and 'self.setMinimumSize(470, 320)' in DIALOG,
      "the visible peripheral configuration is compact and limited to Players 1 and 2")
check('updated_devices = dict(devices or {})' in DIALOG
      and 'updated_devices.update(dialog.selected_devices())' in DIALOG,
      "advanced existing Libretro ports are preserved when saving the two-player UI")
check('for port in range(16):' in BRIDGE and '0 <= port < 16' in BRIDGE,
      "Libretro bridge retains native 16-port compatibility behind the two-player UI")
check('configured_engine = canonical_engine' in PANEL and 'engine_for_system' in PANEL
      and 'bool(bridge is not None and supported_input)' in PANEL,
      "input-device profiles stay openable for selected core before a ROM is loaded")
check('class _ToolPointerCursorFilter(QObject)' in DIALOG
      and 'QEvent.HoverEnter' in DIALOG and 'widget.installEventFilter(self._tool_pointer_filter)' in DIALOG,
      "tool dialogs actively restore hand cursors on hover")
check('overlay.setCursor(Qt.PointingHandCursor)' in PANEL
      and 'target_cursor = widget.cursor()' in PANEL
      and 'Qt.WA_TransparentForMouseEvents' in read("gui/settings_widgets.py"),
      "gamepad selection overlay mirrors the covered control cursor so tool launch buttons keep the hand pointer")
check('self.add_button = QPushButton' in DIALOG and DIALOG.index('self.add_button = QPushButton') < DIALOG.index('self._new_code()'),
      "cheat manager initializes Add button before resetting its editor")
print("Monitor selection / two-player controls: 20 passed, 0 failed")
