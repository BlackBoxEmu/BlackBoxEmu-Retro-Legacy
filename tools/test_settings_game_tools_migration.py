#!/usr/bin/env python3
"""Regression coverage for moving Cheats and Input Devices into Settings."""
from __future__ import annotations
import ast
import re
import sys
import tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8-sig")
def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)
    print("[PASS] " + message)

ui = read("gui/main_window_ui.py")
pages = read("gui/settings_pages.py")
panel = read("gui/settings_panel.py")
store_src = read("gui/settings_store.py")
main = read("gui/main_window.py")
loader = read("gui/main_window_library_controller.py")
tools = read("gui/main_window_libretro_tools.py")

# Pause menu is cleaned up without repurposing or removing the original Game tab.
check("self.menu_cheats" not in ui and "self.menu_input_devices" not in ui,
      "pause menu no longer contains standalone Cheats or Input Devices actions")
check("self.game_menu_buttons = (self.menu_continue, self.menu_saves, self.menu_disk, self.menu_restart, self.menu_settings, self.menu_controls, self.menu_home)" in ui,
      "pause menu retains its seven original game actions")
check("self.game_return_page = QWidget()" in panel and 'self.tabs.addTab(self.game_return_page, "🎮 Игра")' in panel,
      "Game tab remains the original return-to-emulation navigation tab")
check("self.tabs.setCurrentIndex(1)" in panel and "self.settings_panel.tabs.setCurrentIndex(index + 1)" in main,
      "existing Video/Audio/Controls/Systems tab indices remain unchanged")

# The two tools are available in their requested Settings destinations.
check('self.libretro_input_devices_box.setObjectName("LibretroInputDevicesSettingsGroup")' in pages
      and 'self.libretro_input_devices_button.clicked.connect(self._open_libretro_input_devices)' in pages
      and 'content_lay.addWidget(self.libretro_input_devices_box)' in pages,
      "per-port input devices are placed under Settings / Controls")
check('self.system_cheats_box.setObjectName("SystemCheatsSettingsGroup")' in pages
      and 'self.system_cheats_button.clicked.connect(self._open_system_cheats)' in pages
      and 'content_lay.addWidget(self.system_cheats_box, 0, Qt.AlignTop)' in pages,
      "cheat manager is placed under Settings / Systems")
systems_page = pages[pages.index('    def _systems_page(self):'):pages.index('    def _controls_page(self):')]
check(systems_page.rfind('content_lay.addWidget(self._paths_section(), 0, Qt.AlignTop)')
      > systems_page.rfind('content_lay.addWidget(self.system_cheats_box, 0, Qt.AlignTop)')
      and systems_page.rfind('content_lay.addWidget(self._paths_section(), 0, Qt.AlignTop)')
      < systems_page.rfind('content_lay.addStretch(1)'),
      "Paths and Storage is the last visible subsection on the Systems settings page")
check('if hasattr(self, "system_cheats_button")' in panel
      and 'if hasattr(self, "libretro_input_devices_button")' in panel,
      "availability labels and buttons are refreshed from the active core")
check('self.menu_settings.clicked.connect(lambda: self._open_settings_from_game(0))' in ui,
      "opening Settings from the pause menu preserves the original Video destination")

# Profiles are durable and independent from ordinary UI settings/reset.
check('"cheat_profiles_by_game": {}' in store_src
      and '"libretro_input_devices_by_engine": {}' in store_src
      and 'def save_auxiliary_preferences' in store_src,
      "SettingsStore declares and atomically persists cheat and per-core input profiles")
check('for key in ("cheat_profiles_by_game", "libretro_input_devices_by_engine")' in panel,
      "Reset preserves user cheat profiles and input-device assignments")
check('os.path.normcase(os.path.abspath(path))' in tools and 'profiles[key] = updated' in tools,
      "cheat profiles are keyed by normalized ROM path")
check('self.apply_saved_cheats_for_current_game()' in loader and 'self.apply_saved_cheats_for_current_game()' in main,
      "saved cheats are restored after game load and restart")
check('profiles[engine] = {str(port): int(device) for port, device in updated_devices.items()}' in tools
      and 'self.bridge.set_controller_port_devices(_engine, _profile)' in ui,
      "device profiles are stored and restored separately for each Libretro core")

# Cheat manager supports .cht and uses the native Cheat API.
check('new_button = QPushButton("Новый"' in tools and 'def _import_cht' in tools and 'def _export_cht' in tools,
      "cheat manager has distinct add/update/remove and .cht import/export actions")
check('read_libretro_cht' in tools and 'write_libretro_cht' in tools,
      "Libretro .cht parsing/writing is centralized in the utility module")
check('bridge.core_cheat_reset()' in tools and 'bridge.core_cheat_set(index' in tools,
      "cheats are applied through native Libretro Cheat API")

from gui.cht_cheats import parse_libretro_cht_text, read_libretro_cht, write_libretro_cht
sample = 'cheats = "2"\ncheat0_desc = "Infinite lives"\ncheat0_code = "AAAA-BBBB"\ncheat0_enable = true\ncheat1_desc = "Disabled"\ncheat1_code = "CCCC-DDDD"\ncheat1_enable = false\n'
parsed = parse_libretro_cht_text(sample)
check(len(parsed) == 2 and parsed[0]["enabled"] is True and parsed[1]["enabled"] is False,
      ".cht reader preserves ordering and enabled/disabled states")
with tempfile.TemporaryDirectory(prefix="bbemu-cht-roundtrip-") as temp:
    path = Path(temp) / "cheats.cht"
    write_libretro_cht(str(path), parsed)
    check(read_libretro_cht(str(path)) == parsed, ".cht import/export round-trip preserves supported data")

from gui.settings_store import SettingsStore
with tempfile.TemporaryDirectory(prefix="bbemu-settings-migration-") as temp:
    store = SettingsStore(temp)
    seed = store._deep_copy(store.defaults)
    seed["volume"] = 37
    seed["theme"] = "GRAPHITE"
    store.save(seed)
    cheats = {str(Path(temp) / "roms" / "game.nes"): [
        {"description": "Infinite lives", "code": "AAAA-BBBB", "enabled": True},
        {"description": "Disabled sample", "code": "CCCC-DDDD", "enabled": False},
    ]}
    devices = {"nestopia": {"1": 258, "2": 262, "20": 999}, "genesis": {"0": 513}}
    store.save_auxiliary_preferences(cheat_profiles_by_game=cheats, libretro_input_devices_by_engine=devices)
    loaded = SettingsStore(temp).load()
    check(loaded["volume"] == 37 and loaded["theme"] == "GRAPHITE",
          "auxiliary profile save leaves unrelated settings unchanged")
    check(loaded["cheat_profiles_by_game"] == cheats,
          "per-game cheat lists survive a fresh SettingsStore instance")
    check(loaded["libretro_input_devices_by_engine"]["nestopia"] == {"1": 258, "2": 262}
          and loaded["libretro_input_devices_by_engine"]["genesis"] == {"0": 513},
          "per-core device profiles survive reload and invalid ports are filtered")


# Screenshot-driven UI regressions: help text is compact, cheats are high contrast,
# and the peripheral settings card is below both existing player mapping groups.
check('self.system_cheats_info.setObjectName("SystemCheatsInfoLabel")' in pages
      and 'self.libretro_input_devices_info.setObjectName("LibretroInputDevicesInfoLabel")' in pages,
      "cheats and input-device help labels have dedicated compact theme selectors")
controls_page = pages[pages.index('    def _controls_page(self):'):pages.index('    def _open_libretro_input_devices(self):')]
check(controls_page.rfind('content_lay.addWidget(self.libretro_input_devices_box)') > controls_page.rfind('content_lay.addWidget(box)')
      and controls_page.rfind('content_lay.addWidget(self.libretro_input_devices_box)') < controls_page.rfind('content_lay.addStretch()'),
      "Configure Input Devices card is placed at the very bottom after Player 1 and Player 2")
from gui.style_settings import SETTINGS_PAGE_QSS
systems_qss = SETTINGS_PAGE_QSS["systems"]
controls_qss = SETTINGS_PAGE_QSS["controls"]
check('QPushButton#SystemCheatsSettingsButton' in systems_qss
      and 'SystemCheatsStatusLabel' in systems_qss and 'SystemCheatsInfoLabel' in systems_qss
      and re.search(r'font-size:\s*11px', systems_qss),
      "Systems cheats text is white/compact and its action button has an app theme style")
check('QPushButton#LibretroInputDevicesSettingsButton' in controls_qss
      and 'LibretroInputDevicesInfoLabel' in controls_qss
      and re.search(r'font-size:\s*11px', controls_qss),
      "Controls peripheral card uses app-styled action and compact help text")
check('self.system_cheats_button.setFixedHeight(19)' in pages
      and 'self.libretro_input_devices_button.setFixedHeight(19)' in pages
      and re.search(r'border-radius:\s*5px', systems_qss) and re.search(r'border-radius:\s*5px', controls_qss)
      and re.search(r'min-height:\s*19px;\s*max-height:\s*19px', systems_qss)
      and re.search(r'min-height:\s*19px;\s*max-height:\s*19px', controls_qss),
      "Cheats and Input Devices actions are compact 19px rounded BlackBoxEmu buttons")
check('obj.setCursor(Qt.PointingHandCursor)' in panel
      and 'isinstance(obj, (QAbstractButton, QComboBox))' in panel,
      "Settings mouse event handling restores the hand cursor for interactive child controls")
for page_qss, button_id, page_selector in (
    (systems_qss, 'SystemCheatsSettingsButton', '#SystemsSettingsPage'),
    (controls_qss, 'LibretroInputDevicesSettingsButton', '#SettingsPage'),
):
    selected_rules = [line for line in page_qss.splitlines() if button_id in line]
    check(any('[gamepadSelected="true"]' in line for line in selected_rules)
          and re.search(r'outline:\s*none;', page_qss),
          f"{button_id} keeps the non-mouse focus state separate from hover")
    for theme, accent, hover_bg in (
        ('TEAL', '#00F2FE', 'rgba(1,78,80,245)'),
        ('GRAPHITE', '#0A84FF', 'rgba(0,102,204,230)'),
        ('STEEL_AQUA', '#56C4DC', 'rgba(39,77,96,245)'),
    ):
        selector = f'{page_selector}[bbTheme="{theme}"] QPushButton#{button_id}:hover'
        check(selector in page_qss and re.search(rf'border:\s*2px\s+solid\s+{re.escape(accent)}', page_qss)
              and hover_bg in page_qss,
              f"{button_id} mouse hover uses the {theme} 2px accent outline like the other settings buttons")


print("RESULT: Systems/Controls relocation, original Game tab, profile storage and CHT checks passed")
