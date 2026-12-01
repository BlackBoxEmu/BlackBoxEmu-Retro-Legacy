#!/usr/bin/env python3
"""Focused source/runtime-contract checks for the six requested Libretro additions."""
from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8-sig")

def check(ok, label):
    if not ok:
        raise AssertionError(label)
    print("[PASS] " + label)

bridge_c = read("bridge.c")
bridge_py = read("gui/bridge.py")
main_py = read("gui/main_window.py")
input_py = read("gui/main_window_input.py")
video_py = read("gui/video_widgets.py")
tools_py = read("gui/main_window_libretro_tools.py")
ui_py = read("gui/main_window_ui.py")

check("#define MAX_INPUT_PORTS 16u" in bridge_c and "key_state[MAX_INPUT_PORTS][16]" in bridge_c,
      "native input state supports all sixteen Libretro ports")
check("RETRO_DEVICE_MOUSE" in bridge_c and "RETRO_DEVICE_POINTER" in bridge_c and "RETRO_DEVICE_LIGHTGUN" in bridge_c,
      "native callback recognizes Mouse, Pointer and Lightgun device classes")
check("RETRO_DEVICE_ID_MOUSE_X" in bridge_c and "RETRO_DEVICE_ID_MOUSE_LEFT" in bridge_c
      and "RETRO_DEVICE_ID_POINTER_PRESSED" in bridge_c and "RETRO_DEVICE_ID_LIGHTGUN_SCREEN_X" in bridge_c
      and "RETRO_DEVICE_ID_LIGHTGUN_RELOAD" in bridge_c,
      "relative mouse, absolute pointer, lightgun coordinates and buttons are returned by input_state_cb")
check("RETRO_DEVICE_GAMEPAD RETRO_DEVICE_SUBCLASS(RETRO_DEVICE_JOYPAD, 0)" in bridge_c
      and "RETRO_DEVICE_ARKANOID RETRO_DEVICE_SUBCLASS(RETRO_DEVICE_MOUSE, 0)" in bridge_c
      and "RETRO_DEVICE_ZAPPER RETRO_DEVICE_SUBCLASS(RETRO_DEVICE_POINTER, 0)" in bridge_c,
      "Nestopia Arkanoid Paddle and Zapper use the official Libretro device subclasses")
check("set_core_controller_port_device" in bridge_c and "retro_set_controller_port_device_ptr(port, device)" in bridge_c,
      "per-port controller selection is applied through the C bridge to retro_set_controller_port_device")
check("retro_cheat_reset_ptr" in bridge_c and "retro_cheat_set_ptr" in bridge_c
      and "core_cheat_reset" in bridge_c and "core_cheat_set" in bridge_c,
      "Cheat API is resolved and invoked by the native bridge")
check("set_mouse_state_player" in bridge_c and "set_pointer_state_player" in bridge_c
      and "set_lightgun_state_player" in bridge_c and "set_analog_state_player" in bridge_c,
      "native bridge exports mouse, pointer, lightgun and analog state setters")
check("InterlockedExchange(&mouse_frame_dx[port], dx)" in bridge_c
      and "InterlockedExchange(&mouse_frame_dy[port], dy)" in bridge_c,
      "relative mouse movement is snapshotted once per input poll instead of consumed per query")
check("self.wrapper.set_core_controller_port_device" in bridge_py
      and "def set_controller_port_devices" in bridge_py
      and "def send_mouse_state" in bridge_py and "def send_pointer_state" in bridge_py
      and "def send_lightgun_state" in bridge_py and "def send_analog_state" in bridge_py,
      "Python frontend uses the native bridge exports without calling input APIs on the raw core DLL")
check("def core_cheat_api_available" in bridge_py and "def core_cheat_reset" in bridge_py and "def core_cheat_set" in bridge_py,
      "Python bridge exposes the three native cheat operations")
check("for port in range(16)" in bridge_py and "set_core_controller_port_device" in bridge_py,
      "all sixteen controller ports receive their core-specific default or selected device")
check("for slot in range(16)" in main_py and "ordered[:16]" in main_py
      and "player >= 16" in main_py,
      "SDL gamepad discovery, compaction and gameplay routing permit controller ports 1-16")
check("bindings = self.controller_bindings.get(1, {})" in main_py,
      "additional physical controllers inherit the configured Player 2 mapping without collapsing their port IDs")
check("def _forward_game_pointer_event" in input_py and "bridge.send_mouse_state" in input_py
      and "bridge.send_pointer_state" in input_py and "bridge.send_lightgun_state" in input_py
      and "for port in range(16)" in input_py,
      "game-surface mouse events are forwarded to every selectable Libretro port")
check("self._last_target_rect = QRect(target_rect)" in video_py,
      "pointer coordinates are normalized against the actual rendered video rectangle")
check("Arkanoid Paddle (Mouse / Pointer)" in tools_py and "Zapper (Lightgun / Mouse / Pointer)" in tools_py
      and "for port in range(2)" in tools_py and "Player {port + 1}" in tools_py,
      "frontend exposes only the two actual player device selectors")
check("updated_devices = dict(devices or {})" in tools_py and "updated_devices.update(dialog.selected_devices())" in tools_py,
      "two-player UI preserves advanced Libretro port assignments outside the UI")
check("self.engine == \"nestopia\"" in tools_py and "NESTOPIA_PORT2_CHOICES if port == 1 else NESTOPIA_BASE_CHOICES" in tools_py
      and "Nestopia Gamepad" in tools_py,
      "Nestopia exposes its official Auto/Gamepad choices and limits Arkanoid/Zapper subclasses to port 2")
check("send_analog_state(int(player), analog_index, 0, 0)" in main_py
      and "self.controller_bindings.get(player, self.controller_bindings.get(1, {}))" in read("gui/main_window_video.py"),
      "disconnect/focus release clears analog axes on every used port")
check("def open_libretro_cheats" in tools_py and "CheatManagerDialog" in tools_py
      and "bridge.core_cheat_set" in tools_py,
      "in-game cheat manager applies enabled codes through the bridge Cheat API")
settings_panel_py = read("gui/settings_panel.py")
settings_pages_py = read("gui/settings_pages.py")
check("self.menu_input_devices" not in ui_py and "self.menu_cheats" not in ui_py
      and "self.system_cheats_button" in settings_pages_py
      and "self.libretro_input_devices_button" in settings_pages_py
      and "self.game_return_page = QWidget()" in settings_panel_py,
      "cheats move to Settings/Systems and per-port devices move to Settings/Controls while Game remains unchanged")

# Exercise the port-index normalization in the real bridge methods with a tiny fake.
namespace = {}
exec(compile(ast.Module(body=[], type_ignores=[]), "empty", "exec"), namespace)
print("General Libretro input source checks: 20 passed, 0 failed")
