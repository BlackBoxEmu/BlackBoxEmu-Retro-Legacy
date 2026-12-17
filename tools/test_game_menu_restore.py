#!/usr/bin/env python3
"""Regression checks for the V1.1.0 in-game menu behavior and appearance."""
from __future__ import annotations

from pathlib import Path

from source_helpers import read_main_window_source, read_styles_source

ROOT = Path(__file__).resolve().parent.parent
MAIN = read_main_window_source(ROOT, encoding="utf-8-sig")
STYLES = read_styles_source(ROOT, encoding="utf-8-sig")


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)
    print(f"[PASS] {message}")


def main() -> int:
    # Pause-menu card treatment from the stable V1.1.0 reference.
    require(STYLES.count("background-color: rgba(3, 131, 135, 237)") == 1,
            "Teal pause menu restores V1.1.0 translucent panel")
    require(STYLES.count("background-color: rgba(44, 44, 46, 239)") == 1,
            "Graphite pause menu restores V1.1.0 translucent panel")
    require(STYLES.count("background-color: rgba(42, 58, 78, 239)") == 1,
            "Steel Aqua pause menu restores V1.1.0 translucent panel")
    require(STYLES.count("border-radius: 7px;") >= 3,
            "Pause-menu actions restore rounded button cards")
    require(STYLES.count('border: 2px solid #00F2FE;') >= 1
            and STYLES.count('border: 2px solid #0A84FF;') >= 1
            and STYLES.count('border: 2px solid #56C4DC;') >= 1,
            "Selected menu action restores visible theme-accent outline")
    require("menu_layout.setContentsMargins(14, 14, 14, 14); menu_layout.setSpacing(6)" in MAIN,
            "Pause-menu items restore the V1.1.0 spacing")

    # Keyboard Escape needs to work even if the OpenGL child widget has focus.
    event_filter_start = MAIN.index("    def eventFilter(self, obj, event):")
    event_filter_end = MAIN.index("    def focusOutEvent(self, event):", event_filter_start)
    event_filter = MAIN[event_filter_start:event_filter_end]
    require("event.key() == Qt.Key_Escape" in event_filter
            and "obj.window() is self" in event_filter
            and "self.toggle_game_menu()" in event_filter,
            "Escape in the main window subtree opens/closes the game menu even from the video widget")
    require("if event.key() == Qt.Key_Escape:" in MAIN,
            "MainWindow keyboard handler retains the V1.1.0 Escape fallback")

    # The central Guide button is a shell command, not a gameplay binding.
    input_source = (ROOT / "gui" / "main_window_input.py").read_text(encoding="utf-8-sig")
    poll_start = input_source.index("    def poll_sdl2_events(self):")
    poll_end = input_source.index("    def _poll_controller_live_input_state(self):", poll_start)
    poll = input_source[poll_start:poll_end]
    guide_pos = poll.index("if btn == getattr(sdl2, 'SDL_CONTROLLER_BUTTON_GUIDE', -1):")
    slot_pos = poll.index("player_index = self._controller_player_index_for_event(instance_id)")
    require(guide_pos < slot_pos
            and "self._update_controller_guide_button_state(" in poll[guide_pos:slot_pos],
            "Central Xbox GUIDE is routed through shared edge handling before player-slot resolution")
    guide_handler_start = input_source.index("    def _update_controller_guide_button_state(")
    guide_handler_end = input_source.index("    def _poll_controller_guide_button_state(", guide_handler_start)
    guide_handler = input_source[guide_handler_start:guide_handler_end]
    require('if getattr(self, "disk_control_frame", None):' in guide_handler
            and "self.close_disk_control()" in guide_handler,
            "Central GUIDE closes Disk Control without stacking the pause menu")

    # Ensure the pause menu stays compact; cheats and peripherals now live in Settings.
    position_start = MAIN.index("    def position_game_menu(self):")
    position_end = MAIN.index("    def _menu_move(self, delta):", position_start)
    position = MAIN[position_start:position_end]
    require("w = 238 if compact_windowed else 264" in position
            and "min_h = 270 if compact_windowed else 300" in position
            and "(area.width() - w) // 2" in position
            and "(area.height() - h) // 2" in position,
            "Pause menu is 90% of original size in windowed mode and keeps fullscreen size")
    require("self.resize(900, 550)" in MAIN and "self.setMinimumSize(900, 550)" in MAIN,
            "Original main-window dimensions restored to 900x550")
    require("QFrame#GameMenu[compactWindowed=\"true\"] QPushButton" in STYLES
            and "min-height: 31px;" in STYLES and "font-size: 11px;" in STYLES,
            "90%-scale styling applies only to windowed pause-menu actions")
    require("self.menu_continue, self.menu_saves, self.menu_disk, self.menu_restart, self.menu_settings, self.menu_controls, self.menu_home" in MAIN
            and "self.menu_input_devices" not in MAIN and "self.menu_cheats" not in MAIN,
            "Pause menu keeps its seven core actions; cheats and peripheral tools are moved into Settings")

    # Disk Control must use the same compact/fullscreen metrics and mouse
    # affordances as the pause menu, without changing its disk operations.
    disk_open_start = MAIN.index("    def open_disk_control(self):")
    disk_open_end = MAIN.index("    def _update_disk_control_selection(self):", disk_open_start)
    disk_open = MAIN[disk_open_start:disk_open_end]
    require("layout.setSpacing(6)" in disk_open
            and "b.setFocusPolicy(Qt.NoFocus)" in disk_open
            and "b.setCursor(Qt.PointingHandCursor)" in disk_open,
            "Disk Control buttons use the main menu's spacing and visible hand cursor")
    disk_pos_start = MAIN.index("    def _position_disk_control(self):")
    disk_pos_end = MAIN.index("    def _refresh_disk_control(self):", disk_pos_start)
    disk_pos = MAIN[disk_pos_start:disk_pos_end]
    require("margin, spacing = (13, 5) if compact else (14, 6)" in disk_pos
            and "layout.setContentsMargins(margin, margin, margin, margin); layout.setSpacing(spacing)" in disk_pos
            and "button.setMinimumHeight(31 if compact else 29)" in disk_pos
            and "button.setMaximumHeight(32 if compact else 33)" in disk_pos,
            "Disk Control uses the main menu's windowed/fullscreen button metrics")
    require("width, min_height = (238, 270) if compact else (264, 300)" in disk_pos,
            "Disk Control panel matches the main menu's windowed/fullscreen dimensions")
    disk_actions = MAIN[disk_open_start:MAIN.index("    def close_disk_control(self):", disk_open_start)]
    require("bridge.disk_set_eject_state(True)" in disk_actions
            and "bridge.disk_set_eject_state(False)" in disk_actions
            and "self._disk_select_relative(-1)" in disk_actions
            and "self._disk_select_relative(1)" in disk_actions,
            "Disk Control eject/insert/previous/next actions remain unchanged")
    print("Game-menu reference checks: 18 passed, 0 failed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
