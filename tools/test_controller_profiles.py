#!/usr/bin/env python3
"""Regression checks for core-specific Xbox controller layouts."""
from __future__ import annotations

import ast
import copy
import json
import hashlib
import os
import sys
from pathlib import Path

from source_helpers import read_main_window_source, read_settings_source, read_styles_source

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core_catalog import canonical_engine, canonical_system, engine_for_system
from gui.controller_profiles import (
    CONTROLLER_RETRO_ACTION_IDS,
    CONTROLLER_SUPPORTED_ACTIONS,
    DEFAULT_CONTROLLER_PROFILES,
    UNUSED,
    make_default_controller_profiles,
    normalize_controller_profiles,
)
from gui.keyboard_profiles import (
    KEYBOARD_SUPPORTED_ACTIONS, KEYBOARD_UNUSED,
    make_default_keyboard_profiles, normalize_keyboard_profiles,
)


# User-confirmed immutable baseline. Updating this hash or the lock file is a deliberate
# governance change and requires explicit user approval before touching controller code.
_LOCKED_LAYOUT_SHA256 = "1191831c1f664351ef5062959eb7655099d2920cdc13724dc0658a075c22021e"

_EXPECTED = {
    "genesis": {
        "A": "X", "B": "A", "C": "B", "X": "LB", "Y": "Y", "Z": "RB",
        "L": "LT", "R": "RT", "SELECT": "BACK", "START": "START", "MODE": "BACK",
    },
    "nestopia": {
        "A": "B", "B": "A", "C": UNUSED, "X": "X", "Y": "Y", "Z": UNUSED,
        "L": UNUSED, "R": UNUSED, "SELECT": "BACK", "START": "START", "MODE": UNUSED,
    },
    "bsnes": {
        "A": "B", "B": "A", "C": UNUSED, "X": "Y", "Y": "X", "Z": UNUSED,
        "L": "LB", "R": "RB", "SELECT": "BACK", "START": "START", "MODE": UNUSED,
    },
    "mgba": {
        "A": "B", "B": "A", "C": UNUSED, "X": UNUSED, "Y": UNUSED, "Z": UNUSED,
        "L": "LB", "R": "RB", "SELECT": "BACK", "START": "START", "MODE": UNUSED,
    },
}


def _assert(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


class _FakeQt:
    Key_AltGr = 0x01001103
    Key_Shift = 0x01000020
    Key_Control = 0x01000021
    Key_Alt = 0x01000023
    Key_Meta = 0x01000022
    Key_Up = 0x01000013
    Key_Down = 0x01000015
    Key_Left = 0x01000012
    Key_Right = 0x01000014
    Key_Return = 0x01000004
    Key_Enter = 0x01000005
    Key_Space = 0x20


class _FakeKeyEvent:
    def __init__(self, qkey, vk, scan, text=""):
        self._qkey, self._vk, self._scan, self._text = qkey, vk, scan, text

    def key(self): return self._qkey
    def nativeVirtualKey(self): return self._vk
    def nativeScanCode(self): return self._scan
    def text(self): return self._text


class _FakeBridge:
    def __init__(self):
        self.events = []
        self.rom_loaded = False
        self._active_engine = None
        self.current_rom_path = ""

    def send_button_event(self, retro_id, pressed, player):
        self.events.append((int(retro_id), bool(pressed), int(player)))


def _build_runtime_harness():
    """Compile only the relevant MainWindow methods, avoiding the GUI/SDL runtime."""
    source = read_main_window_source(ROOT, encoding="utf-8-sig")
    tree = ast.parse(source, filename="gui/main_window.py")
    main_class = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "MainWindow")
    wanted = {
        "_controller_engine_for_runtime", "_apply_input_settings",
        "_send_keyboard_action", "_release_keyboard_inputs",
        "_normalize_key_token", "_legacy_scan_alias", "_event_key_token", "_controller_profile_retro_id",
        "_is_active_nestopia_fds",
        "_send_controller_action", "_release_controller_inputs", "_controller_action_for_token",
        "_refresh_retro_action_profile", "_send_action",
    }
    methods = [copy.deepcopy(n) for n in main_class.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in wanted]
    _assert({method.name for method in methods} == wanted, "Input-routing methods missing from MainWindow")
    harness_node = ast.ClassDef(
        name="_InputHarness", bases=[], keywords=[], body=methods, decorator_list=[]
    )
    harness_module = ast.fix_missing_locations(ast.Module(body=[harness_node], type_ignores=[]))
    namespace = {
        "CONTROLLER_RETRO_ACTION_IDS": CONTROLLER_RETRO_ACTION_IDS,
        "CONTROLLER_SUPPORTED_ACTIONS": CONTROLLER_SUPPORTED_ACTIONS,
        "DEFAULT_CONTROLLER_PROFILES": DEFAULT_CONTROLLER_PROFILES,
        "normalize_controller_profiles": normalize_controller_profiles,
        "CONTROLLER_UNUSED": UNUSED,
        "KEYBOARD_SUPPORTED_ACTIONS": KEYBOARD_SUPPORTED_ACTIONS,
        "KEYBOARD_UNUSED": KEYBOARD_UNUSED,
        "make_default_keyboard_profiles": make_default_keyboard_profiles,
        "normalize_keyboard_profiles": normalize_keyboard_profiles,
        "_ALL_ACTIONS": (
            "UP", "DOWN", "LEFT", "RIGHT", "A", "B", "C", "X", "Y", "Z",
            "L", "R", "SELECT", "START", "MODE",
        ),
        "canonical_engine": canonical_engine,
        "canonical_system": canonical_system,
        "engine_for_system": engine_for_system,
        "Qt": _FakeQt,
        "os": os,
    }
    exec(compile(harness_module, "gui/main_window.py#input-test", "exec"), namespace)
    harness = namespace["_InputHarness"]()
    harness.bridge = _FakeBridge()
    harness.is_rom_loaded = False
    harness._controller_runtime_engine = "genesis"
    harness._standard_retro_action_ids = {
        "B": 0, "A": 1, "SELECT": 2, "START": 3,
        "UP": 4, "DOWN": 5, "LEFT": 6, "RIGHT": 7,
        "Y": 8, "X": 9, "L": 10, "R": 11, "C": 8, "Z": 11, "MODE": 2,
    }
    harness.retro_action_ids = dict(harness._standard_retro_action_ids)
    harness._controller_held_inputs = {0: {}, 1: {}}
    harness._keyboard_held_inputs = {0: {}, 1: {}}
    harness.controller_axis_states = {}
    harness.stick_states = {}
    harness.keyboard_bindings = {0: {}, 1: {}}
    harness.controller_bindings = {0: {}, 1: {}}
    harness.settings_panel = None
    return harness


def test_default_layouts_and_runtime_routing():
    profiles = make_default_controller_profiles()
    _assert(set(profiles) == {"genesis", "nestopia", "bsnes", "mgba"}, "Expected all four core profiles")
    for engine, expected in _EXPECTED.items():
        for player in ("player1", "player2"):
            profile = profiles[engine][player]
            for action, token in expected.items():
                _assert(profile[action] == token, f"{engine}/{player}/{action}: expected {token}, got {profile[action]}")
            for action in ("UP", "DOWN", "LEFT", "RIGHT"):
                _assert(profile[action] == f"DPAD_{action}", f"{engine}/{player}: direction changed")
    _assert(profiles["bsnes"]["player1"]["L"] == "LB" and profiles["bsnes"]["player1"]["R"] == "RB", "SNES shoulders must map to LB/RB")
    _assert("MODE" not in CONTROLLER_SUPPORTED_ACTIONS["bsnes"] and "MODE" not in CONTROLLER_SUPPORTED_ACTIONS["nestopia"], "NES/SNES MODE should not be exposed as a gamepad button")
    _assert(all(action not in CONTROLLER_SUPPORTED_ACTIONS["genesis"] for action in ("L", "R", "SELECT")), "Genesis unused L/R/SELECT rows must be locked in the gamepad UI/runtime")
    _assert("MODE" in CONTROLLER_SUPPORTED_ACTIONS["genesis"], "Genesis MODE must be enabled on the Xbox View/BACK button")

    # Verify exact core-native button IDs independently of the common keyboard route.
    ids = CONTROLLER_RETRO_ACTION_IDS
    _assert((ids["genesis"]["A"], ids["genesis"]["B"], ids["genesis"]["C"]) == (1, 0, 8), "Genesis ABC routing changed")
    _assert((ids["genesis"]["X"], ids["genesis"]["L"], ids["genesis"]["Y"], ids["genesis"]["Z"], ids["genesis"]["R"]) == (9, 9, 10, 11, 11), "Genesis shoulder/trigger duplicate routing changed")
    _assert((ids["nestopia"]["A"], ids["nestopia"]["B"], ids["nestopia"]["X"], ids["nestopia"]["Y"]) == (8, 0, 1, 9), "NES regular/Turbo routing changed")
    _assert((ids["bsnes"]["B"], ids["bsnes"]["A"], ids["bsnes"]["Y"], ids["bsnes"]["X"], ids["bsnes"]["L"], ids["bsnes"]["R"]) == (0, 8, 1, 9, 10, 11), "SNES face/shoulder routing changed")
    _assert((ids["mgba"]["B"], ids["mgba"]["A"], ids["mgba"]["SELECT"], ids["mgba"]["START"], ids["mgba"]["L"], ids["mgba"]["R"]) == (0, 8, 2, 3, 10, 11), "mGBA Game Boy button IDs differ from libretro RetroPad contract")

    harness = _build_runtime_harness()
    keyboard_defaults = {
        "UP": "VK_UP", "DOWN": "VK_DOWN", "LEFT": "VK_LEFT", "RIGHT": "VK_RIGHT",
        "A": "A", "B": "S", "C": "D", "X": "Q", "Y": "W", "Z": "E",
        "L": "R", "R": "F", "SELECT": "Tab", "START": "Enter", "MODE": "Space",
    }
    keyboard_profiles = make_default_keyboard_profiles({
        "player1": keyboard_defaults,
        "player2": {
            "UP": "NUM 5", "DOWN": "NUM 2", "LEFT": "NUM 1", "RIGHT": "NUM 3",
            "A": "L", "B": ";", "C": "'", "X": "P", "Y": "[", "Z": "]",
            "L": "U", "R": "I", "SELECT": "Backspace", "START": "Right Shift", "MODE": "Right Ctrl",
        },
    })
    for engine in ("genesis", "nestopia", "bsnes", "mgba"):
        data = {
            "engine": engine, "system": "auto", "controller_profiles": profiles,
            "keyboard_profiles": keyboard_profiles,
            "player1": keyboard_defaults, "player2": {},
        }
        harness.bridge._active_engine = engine
        harness._apply_input_settings(data)
        _assert(harness._controller_runtime_engine == engine, f"Runtime did not select {engine}")
        # Verify the actual runtime tokens for important keyboard defaults, not
        # only the labels shown in the editor.
        if engine == "genesis":
            _assert(harness.keyboard_bindings[0].get("SPACE") == "MODE", "Genesis Space must send MODE")
            _assert(harness.keyboard_bindings[1].get("RCTRL") == "MODE", "Genesis Player 2 Right Ctrl must send MODE")
        else:
            _assert(harness.keyboard_bindings[0].get("SC:F") == "SELECT", f"{engine}: Player 1 Tab/SELECT must route through scan code SC:F")
            _assert(harness.keyboard_bindings[1].get("SC:E") == "SELECT", f"{engine}: Player 2 Backspace/SELECT must route through scan code SC:E")
        for action, token in (("UP", "VK_UP"), ("DOWN", "VK_DOWN"), ("LEFT", "VK_LEFT"), ("RIGHT", "VK_RIGHT")):
            _assert(harness.keyboard_bindings[0].get(harness._normalize_key_token(token)) == action, f"{engine}: keyboard D-pad {action} changed")
        if engine == "genesis":
            _assert(harness.keyboard_bindings[0]["A"] == "A" and harness.keyboard_bindings[0]["S"] == "B", "Genesis keyboard ABC-ASD layout changed")
            _assert(harness.keyboard_bindings[0]["Q"] == "X" and harness.keyboard_bindings[0]["W"] == "Y" and harness.keyboard_bindings[0]["E"] == "Z", "Genesis keyboard XYZ-QWE layout changed")
        else:
            _assert(harness.keyboard_bindings[0]["S"] == "A" and harness.keyboard_bindings[0]["A"] == "B", f"{engine}: keyboard B/A must map to A/S")
            if engine in ("nestopia", "bsnes"):
                _assert(harness.keyboard_bindings[0]["Q"] == "X" and harness.keyboard_bindings[0]["W"] == "Y", f"{engine}: keyboard Turbo/face X/Y must map to Q/W")
            else:
                _assert("Q" not in harness.keyboard_bindings[0] and "W" not in harness.keyboard_bindings[0], "mGBA must not receive unsupported X/Y keyboard actions")
            unsupported = ("C", "Z", "MODE", "X", "Y") if engine == "mgba" else ("C", "Z", "MODE")
            _assert(all(action not in harness.keyboard_bindings[0].values() for action in unsupported), f"{engine}: unsupported keyboard controls must be ignored")
            harness.bridge.events.clear()
            selected_action = harness.keyboard_bindings[0].get("SC:F")
            _assert(selected_action == "SELECT", f"{engine}: Tab event token does not resolve to SELECT")
            harness._send_action(selected_action, True, 0)
            _assert(harness.bridge.events == [(2, True, 0)], f"{engine}: keyboard SELECT must reach libretro ID 2")
            if engine == "nestopia":
                _assert("R" not in harness.keyboard_bindings[0] and "F" not in harness.keyboard_bindings[0], "Nestopia must disable unused L/R keyboard inputs")
            else:
                _assert(harness.keyboard_bindings[0]["R"] == "L" and harness.keyboard_bindings[0]["F"] == "R", "bsnes L/R must remain R/F")
        # Player 2 gets the same core limitations while retaining its own keys.
        if engine == "genesis":
            _assert(harness.keyboard_bindings[1].get("L") == "A" and harness.keyboard_bindings[1].get(";") == "B", "Genesis Player 2 keyboard layout changed")
        else:
            _assert(harness.keyboard_bindings[1].get(";") == "A" and harness.keyboard_bindings[1].get("L") == "B", f"{engine}: Player 2 B/A keys must be swapped by logical action")
            unsupported = ("C", "Z", "MODE", "X", "Y") if engine == "mgba" else ("C", "Z", "MODE")
            _assert(all(action not in harness.keyboard_bindings[1].values() for action in unsupported), f"{engine}: Player 2 unsupported keys must be ignored")
        # Keyboard actions must use each core's native IDs while Sega keeps its legacy map.
        harness.bridge.events.clear()
        harness._send_action("A", True, 0)
        expected_a = {"genesis": 1, "nestopia": 8, "bsnes": 8, "mgba": 8}[engine]
        _assert(harness.bridge.events == [(expected_a, True, 0)], f"{engine}: keyboard A action uses incorrect native ID")
        if engine == "nestopia":
            harness.bridge.events.clear()
            for action, retro_id in (("B", 0), ("X", 1), ("Y", 9)):
                harness._send_action(action, True, 1)
            _assert(harness.bridge.events == [(0, True, 1), (1, True, 1), (9, True, 1)], "Nestopia keyboard B/Turbo routing differs from gamepad IDs")
        elif engine == "bsnes":
            harness.bridge.events.clear()
            for action, retro_id in (("B", 0), ("X", 9), ("Y", 1), ("L", 10), ("R", 11)):
                harness._send_action(action, True, 1)
            _assert(harness.bridge.events == [(0, True, 1), (9, True, 1), (1, True, 1), (10, True, 1), (11, True, 1)], "bsnes keyboard actions differ from gamepad core IDs")
        pad = harness.controller_bindings[0]
        for action in ("UP", "DOWN", "LEFT", "RIGHT"):
            _assert(pad[f"DPAD_{action}"] == action, f"{engine}: D-pad {action} changed")
        if engine == "genesis":
            # The immutable source profile still retains its historical aliases,
            # but unused editor rows must not be loaded into either player runtime.
            _assert((pad["X"], pad["A"], pad["B"], pad["LB"], pad["Y"], pad["RB"]) == ("A", "B", "C", "X", "Y", "Z"), "Genesis Xbox face-button layout changed")
            _assert(pad.get("LT") == "X" and pad.get("RT") == "Z", "Genesis LT/RT must duplicate the existing LB/RB actions without changing the face/shoulder layout")
            _assert(harness.controller_bindings[1].get("LT") == "X" and harness.controller_bindings[1].get("RT") == "Z", "Genesis Player 2 LT/RT must duplicate LB/RB actions")
            _assert(pad.get("BACK") == "MODE", "Genesis Xbox View/BACK must continue routing to MODE")
            _assert(harness.controller_bindings[1].get("BACK") == "MODE", "Genesis Player 2 Xbox View/BACK must route to MODE")
            harness.bridge.events.clear()
            for action in ("L", "R", "SELECT"):
                harness._send_controller_action(action, True, 0, source_token="unused")
                harness._send_controller_action(action, True, 1, source_token="unused")
            _assert(harness.bridge.events == [], "Genesis unsupported controller actions must be blocked at runtime")
            # Shoulder and trigger can hold the same Genesis button together;
            # releasing either source must not release the core button too early.
            lb_action = harness._controller_action_for_token(0, "LB")
            lt_action = harness._controller_action_for_token(0, "LT")
            _assert(lb_action == lt_action == "X", "Genesis LB/LT physical tokens must resolve to the same X action")
            harness._send_controller_action(lb_action, True, 0, source_token="LB")
            harness._send_controller_action(lt_action, True, 0, source_token="LT")
            harness._send_controller_action(lb_action, False, 0, source_token="LB")
            _assert(harness.bridge.events == [(9, True, 0)], "Genesis LB/LT duplicate must not emit a premature release")
            harness._send_controller_action(lt_action, False, 0, source_token="LT")
            _assert(harness.bridge.events == [(9, True, 0), (9, False, 0)], "Genesis LB/LT duplicate did not release cleanly")
            harness.bridge.events.clear()
            rb_action = harness._controller_action_for_token(1, "RB")
            rt_action = harness._controller_action_for_token(1, "RT")
            _assert(rb_action == rt_action == "Z", "Genesis Player 2 RB/RT physical tokens must resolve to the same Z action")
            harness._send_controller_action(rb_action, True, 1, source_token="RB")
            harness._send_controller_action(rt_action, True, 1, source_token="RT")
            harness._send_controller_action(rt_action, False, 1, source_token="RT")
            _assert(harness.bridge.events == [(11, True, 1)], "Player 2 Genesis RB/RT duplicate must not emit a premature release")
            harness._send_controller_action(rb_action, False, 1, source_token="RB")
            _assert(harness.bridge.events == [(11, True, 1), (11, False, 1)], "Player 2 Genesis RB/RT duplicate did not release cleanly")
            harness.bridge.events.clear()
            harness._send_controller_action("MODE", True, 0, source_token="BACK")
            harness._send_controller_action("MODE", False, 0, source_token="BACK")
            _assert(harness.bridge.events == [(2, True, 0), (2, False, 0)], "Genesis Xbox View/BACK MODE routing failed")
            harness.bridge.events.clear()
            harness._send_action("MODE", True, 0)
            _assert(harness.bridge.events == [(2, True, 0)], "Genesis Space MODE must reach libretro ID 2")
        elif engine == "nestopia":
            _assert((pad["A"], pad["B"], pad["X"], pad["Y"]) == ("B", "A", "X", "Y"), "Nestopia Xbox A/B/Turbo mapping is incorrect")
            _assert(all(key not in pad for key in ("L", "R")), "Nestopia should not get fake shoulder actions")
            harness.bridge.events.clear()
            harness._send_controller_action("X", True, 0, source_token="X")
            harness._send_controller_action("Y", True, 0, source_token="Y")
            _assert(harness.bridge.events == [(1, True, 0), (9, True, 0)], "Nestopia Turbo buttons do not use Turbo IDs")
        elif engine == "bsnes":
            _assert((pad["A"], pad["B"], pad["X"], pad["Y"], pad["LB"], pad["LT"], pad["RB"], pad["RT"]) == ("B", "A", "Y", "X", "L", "L", "R", "R"), "SNES Xbox token mapping or LT/RT aliases are incorrect")
            harness.bridge.events.clear()
            harness._send_controller_action("L", True, 0, source_token="LB")
            harness._send_controller_action("L", True, 0, source_token="LT")
            harness._send_controller_action("L", False, 0, source_token="LB")
            _assert(harness.bridge.events == [(10, True, 0)], "SNES duplicate LB/LT generated a premature release")
            harness._send_controller_action("L", False, 0, source_token="LT")
            _assert(harness.bridge.events == [(10, True, 0), (10, False, 0)], "SNES duplicate LB/LT did not release cleanly")
        else:
            _assert((pad["A"], pad["B"], pad["LB"], pad["RB"]) == ("B", "A", "L", "R"), "mGBA A/B/L/R RetroPad mapping is incorrect")
            _assert(all(key not in pad for key in ("X", "Y", "LT", "RT")), "mGBA should not receive unsupported face/trigger actions")
            harness.bridge.events.clear()
            harness._send_controller_action("L", True, 0, source_token="LB")
            harness._send_controller_action("R", True, 0, source_token="RB")
            _assert(harness.bridge.events == [(10, True, 0), (11, True, 0)], "mGBA shoulder buttons do not route to libretro L/R IDs")


def test_nestopia_fds_transport_inputs_are_contextual():
    harness = _build_runtime_harness()
    harness.bridge._active_engine = "nestopia"
    harness.bridge.current_rom_path = r"C:\Games\Example.fds"
    harness.is_rom_loaded = True
    harness._controller_runtime_engine = "nestopia"

    _assert(harness._is_active_nestopia_fds(), "Active Nestopia .fds image was not detected")
    _assert(harness._controller_action_for_token(0, "LB") == "FDS_SIDE_CHANGE", "FDS LB must map to side A/B change")
    _assert(harness._controller_action_for_token(0, "RB") == "FDS_DISK_SWITCH", "FDS RB must map to disk switch/eject")

    harness.bridge.events.clear()
    for token, action, retro_id in (
        ("LB", "FDS_SIDE_CHANGE", 10),
        ("RB", "FDS_DISK_SWITCH", 11),
    ):
        resolved = harness._controller_action_for_token(0, token)
        _assert(resolved == action, f"Unexpected FDS controller action for {token}")
        harness._send_controller_action(resolved, True, 0, source_token=token)
        harness._send_controller_action(resolved, False, 0, source_token=token)
        _assert(harness.bridge.events[-2:] == [(retro_id, True, 0), (retro_id, False, 0)], f"FDS {token} did not emit a clean press/release")

    harness.bridge.events.clear()
    harness._send_keyboard_action("FDS_SIDE_CHANGE", True, 0, source_token="FDS_HOTKEY:F6")
    harness._send_keyboard_action("FDS_SIDE_CHANGE", False, 0, source_token="FDS_HOTKEY:F6")
    harness._send_keyboard_action("FDS_DISK_SWITCH", True, 0, source_token="FDS_HOTKEY:F7")
    harness._send_keyboard_action("FDS_DISK_SWITCH", False, 0, source_token="FDS_HOTKEY:F7")
    _assert(harness.bridge.events == [(10, True, 0), (10, False, 0), (11, True, 0), (11, False, 0)], "F6/F7 did not route to Nestopia FDS RetroPad L/R")

    # Ordinary NES content must retain the original layout and reject FDS-only inputs.
    harness.bridge.current_rom_path = r"C:\Games\Example.nes"
    _assert(not harness._is_active_nestopia_fds(), "Ordinary NES ROM was incorrectly detected as FDS")
    _assert(harness._controller_action_for_token(0, "LB") is None, "Ordinary NES LB must remain unmapped")
    harness.bridge.events.clear()
    harness._send_controller_action("FDS_SIDE_CHANGE", True, 0, source_token="LB")
    harness._send_keyboard_action("FDS_SIDE_CHANGE", True, 0, source_token="FDS_HOTKEY:F6")
    _assert(harness.bridge.events == [], "FDS-only controls leaked into ordinary NES content")


def test_keyboard_capture_matches_runtime_tokens():
    # Extract only the pure key-capture method from SettingsPanel so the test is
    # independent of Qt initialization while still exercising the actual code.
    panel_source = read_settings_source(ROOT, encoding="utf-8-sig")
    panel_tree = ast.parse(panel_source, filename="gui/settings_panel.py")
    panel_class = next(n for n in panel_tree.body if isinstance(n, ast.ClassDef) and n.name == "SettingsPanel")
    capture = next(copy.deepcopy(n) for n in panel_class.body if isinstance(n, ast.FunctionDef) and n.name == "_captured_key_token")
    capture_class = ast.ClassDef(name="_CaptureHarness", bases=[], keywords=[], body=[capture], decorator_list=[])
    namespace = {"Qt": _FakeQt}
    exec(compile(ast.fix_missing_locations(ast.Module(body=[capture_class], type_ignores=[])), "settings_panel.py#capture-test", "exec"), namespace)
    capture_key = namespace["_CaptureHarness"]._captured_key_token
    runtime = _build_runtime_harness()

    cases = [
        (_FakeQt.Key_Up, 0x26, 0x48, "", "VK_UP"),
        (_FakeQt.Key_Down, 0x28, 0x50, "", "VK_DOWN"),
        (_FakeQt.Key_Left, 0x25, 0x4B, "", "VK_LEFT"),
        (_FakeQt.Key_Right, 0x27, 0x4D, "", "VK_RIGHT"),
        (_FakeQt.Key_Return, 0x0D, 0x1C, "\r", "ENTER"),
        (_FakeQt.Key_Space, 0x20, 0x39, " ", "SPACE"),
        # Some keyboard layouts report right Alt as generic Qt.Key_Alt with
        # an E0-prefixed physical scan code and without VK_RMENU.
        (_FakeQt.Key_Alt, 0x12, 0x138, "", "RALT"),
        (0x01000001, 0x09, 0x0F, "\t", "SC:F"),
        (0x01000003, 0x08, 0x0E, "\b", "SC:E"),
        (0x41, 0x41, 0x1E, "a", "SC:1E"),
    ]
    for qkey, vk, scan, text, expected_runtime in cases:
        event = _FakeKeyEvent(qkey, vk, scan, text)
        captured = capture_key(event, player=None)
        runtime_token = runtime._event_key_token(event)
        normalized = runtime._normalize_key_token(captured)
        alias = runtime._legacy_scan_alias(normalized)
        _assert(runtime_token == expected_runtime, f"Runtime key token unexpected for scan {scan:X}: {runtime_token}")
        _assert(normalized == runtime_token or alias == runtime_token, f"Captured key {captured!r} does not match runtime token {runtime_token!r}")

    # Backwards compatibility: older default names and scan codes still resolve.
    _assert(runtime._legacy_scan_alias(runtime._normalize_key_token("Tab")) == "SC:F", "Legacy Tab token has no runtime alias")
    _assert(runtime._legacy_scan_alias(runtime._normalize_key_token("Backspace")) == "SC:E", "Legacy Backspace token has no runtime alias")
    _assert(runtime._legacy_scan_alias(runtime._normalize_key_token("SC:1C")) == "ENTER", "Old Enter scan-code remap has no runtime alias")
    _assert(runtime._legacy_scan_alias(runtime._normalize_key_token("SC:39")) == "SPACE", "Old Space scan-code remap has no runtime alias")
    _assert("Qt.Key_Tab, Qt.Key_Backtab" in panel_source, "Tab key capture must bypass Qt focus traversal while remapping")


def test_settings_file_and_keyboard_immutability():
    settings = json.loads((ROOT / "config" / "settings.json").read_text(encoding="utf-8"))
    lock = json.loads((ROOT / "config" / "controller_layout_lock.json").read_text(encoding="utf-8"))
    locked_profiles = lock.get("profiles")
    canonical_lock = json.dumps(locked_profiles, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    _assert(lock.get("status") == "LOCKED_BY_USER", "Controller lock must remain explicitly locked")
    _assert(hashlib.sha256(canonical_lock).hexdigest() == _LOCKED_LAYOUT_SHA256, "Immutable Xbox layout lock changed; explicit user approval is required")
    legacy_profiles = {key: DEFAULT_CONTROLLER_PROFILES[key] for key in ("genesis", "nestopia", "bsnes")}
    _assert(locked_profiles == legacy_profiles, "Existing Genesis/Nestopia/bsnes profiles differ from the immutable controller lock")
    _assert("mgba" in DEFAULT_CONTROLLER_PROFILES, "New mGBA controller profile is missing")
    _assert(settings.get("controller_profiles") == locked_profiles, "settings.json must persist the locked legacy three-core profiles without rewriting the lock")
    _assert(settings.get("controller1") == DEFAULT_CONTROLLER_PROFILES["genesis"]["player1"], "controller1 compatibility mirror is not Genesis profile")
    _assert(settings.get("controller2") == DEFAULT_CONTROLLER_PROFILES["genesis"]["player2"], "controller2 compatibility mirror is not Genesis profile")
    _assert(settings["player1"]["A"] == "A" and settings["player1"]["B"] == "S" and settings["player1"]["X"] == "Q", "Player 1 keyboard defaults changed")
    _assert(settings["player2"]["A"] == "L" and settings["player2"]["B"] == ";" and settings["player2"]["X"] == "P", "Player 2 keyboard defaults changed")
    _assert(settings["player1"].get("MODE") == "Space" and settings["player2"].get("MODE") == "Right Ctrl", "Genesis MODE keyboard defaults must be persisted")
    keyboard_profiles = settings.get("keyboard_profiles", {})
    _assert(keyboard_profiles.get("genesis", {}).get("player1", {}).get("A") == "A", "Genesis keyboard map must stay unchanged")
    _assert(keyboard_profiles.get("genesis", {}).get("player1", {}).get("MODE") == "Space", "Genesis MODE must be persisted as Space")
    _assert(keyboard_profiles.get("genesis", {}).get("player2", {}).get("MODE") == "Right Ctrl", "Genesis Player 2 MODE must be persisted as Right Ctrl")
    _assert(keyboard_profiles.get("nestopia", {}).get("player1", {}).get("A") == "S" and keyboard_profiles.get("nestopia", {}).get("player1", {}).get("B") == "A", "Nestopia keyboard B/A -> A/S mapping missing")
    _assert(keyboard_profiles.get("nestopia", {}).get("player1", {}).get("C") == KEYBOARD_UNUSED and keyboard_profiles.get("nestopia", {}).get("player1", {}).get("L") == KEYBOARD_UNUSED, "Nestopia unsupported keyboard keys must be locked")
    _assert(keyboard_profiles.get("bsnes", {}).get("player1", {}).get("L") == "R" and keyboard_profiles.get("bsnes", {}).get("player1", {}).get("R") == "F", "bsnes L/R -> R/F defaults changed")

    panel_source = read_settings_source(ROOT, encoding="utf-8-sig")
    main_source = read_main_window_source(ROOT, encoding="utf-8-sig")
    input_source = (ROOT / "gui" / "main_window_input.py").read_text(encoding="utf-8-sig")
    _assert('legacy.get(action, token) == token' in panel_source, "Legacy settings migration must recognize omitted default keys")
    _assert('d["controller_profiles"] = normalize_controller_profiles' in panel_source, "Settings collection must save controller_profiles")
    _assert('self._refresh_controller_profile_display(force=True)' in panel_source, "Active-core changes must refresh controller profile display")
    _assert('self._refresh_keyboard_profile_display(force=True)' in panel_source, "Active-core changes must refresh keyboard profile display")
    _assert('button.setEnabled(False)' in panel_source and 'edit.setText("●")' in panel_source, "Unsupported keyboard actions must display a red marker and cannot be remapped")
    _assert('self._send_controller_action(action, is_pressed, player_index, source_token=token)' in input_source, "SDL controller button events must use per-core routing")
    _assert('def _send_action(self, action, pressed, player):' in main_source
            and 'def _send_keyboard_action(self, action, pressed, player, source_token=None):' in main_source
            and 'self._send_keyboard_action(action, True, player, token)' in main_source,
            "Keyboard gameplay uses source-tracked presses while retaining the generic release helper")


def main():
    test_default_layouts_and_runtime_routing()
    test_nestopia_fds_transport_inputs_are_contextual()
    test_keyboard_capture_matches_runtime_tokens()
    test_settings_file_and_keyboard_immutability()
    panel_source = read_settings_source(ROOT, encoding="utf-8-sig")
    style_source = read_styles_source(ROOT, encoding="utf-8-sig")
    _assert('edit.setText("●")' in panel_source and 'edit.setProperty("unsupported", not enabled)' in panel_source, "Unsupported gamepad rows must display the red-dot marker")
    _assert('QLineEdit#ControllerCap[unsupported="true"]' in style_source, "Gamepad unsupported marker must use the red unsupported style")
    _assert('button.setEnabled(enabled)' in panel_source, "Gamepad remap must be disabled for unsupported actions")
    print("[PASS] Xbox profile lock preserved; Nestopia FDS side/disk controls are contextual; regular NES mappings unchanged")


if __name__ == "__main__":
    main()
