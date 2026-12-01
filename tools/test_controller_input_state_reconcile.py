#!/usr/bin/env python3
"""Regression checks for recovering missed SDL gamepad press/release edges."""
from __future__ import annotations
import ast
import os
import sys
from pathlib import Path
from types import SimpleNamespace

from source_helpers import read_main_window_source

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gui.controller_profiles import CONTROLLER_RETRO_ACTION_IDS, CONTROLLER_SUPPORTED_ACTIONS


def check(condition, message):
    if not condition:
        raise AssertionError(message)


class FakeController:
    def __init__(self):
        self.buttons = {}
        self.axes = {}


class FakeBridge:
    def __init__(self): self.events = []
    def send_button_event(self, retro_id, pressed, player):
        self.events.append((int(retro_id), bool(pressed), int(player)))


class FakePanel:
    def has_controller_capture(self): return False


class FakePages:
    def currentIndex(self): return 0


class FakeSDL(SimpleNamespace):
    def SDL_GameControllerUpdate(self): pass
    def SDL_GameControllerGetButton(self, controller, button):
        return controller.buttons.get(button, 0)
    def SDL_GameControllerGetAxis(self, controller, axis):
        return controller.axes.get(axis, 0)


def get_methods():
    source_path = ROOT / "gui" / "main_window.py"
    source = read_main_window_source(ROOT, encoding="utf-8-sig")
    tree = ast.parse(source, filename=str(source_path))
    main = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "MainWindow")
    names = {
        "_controller_profile_retro_id", "_is_active_nestopia_fds", "_send_controller_action",
        "_controller_action_for_token", "_controller_button_token_map",
        "_controller_token_for_button",
        "_controller_active_axis_tokens", "_stick_axis_active", "_stick_trigger_threshold",
        "_mark_controller_ui_token_consumed", "_consume_controller_ui_token_if_pending",
        "_poll_controller_live_input_state",
    }
    methods = [n for n in main.body if isinstance(n, ast.FunctionDef) and n.name in names]
    input_path = ROOT / "gui" / "main_window_input.py"
    input_source = input_path.read_text(encoding="utf-8-sig")
    input_tree = ast.parse(input_source, filename=str(input_path))
    input_class = next(n for n in input_tree.body if isinstance(n, ast.ClassDef) and n.name == "MainWindowInputMixin")
    methods.extend(n for n in input_class.body if isinstance(n, ast.FunctionDef) and n.name in names)
    check({n.name for n in methods} == names, "Required input-state methods missing")
    # The production button lookup now lives in a cached classmethod; mirror
    # its class-level cache in this isolated method harness.
    cache_field = ast.Assign(
        targets=[ast.Name(id="_CONTROLLER_BUTTON_TOKENS", ctx=ast.Store())],
        value=ast.Constant(value=None),
    )
    cls = ast.ClassDef(name="Harness", bases=[], keywords=[], body=[cache_field, *methods], decorator_list=[])
    module = ast.fix_missing_locations(ast.Module(body=[cls], type_ignores=[]))
    return compile(module, str(source_path) + "#input-reconcile-test", "exec")


def main():
    constants = {
        "SDL_CONTROLLER_BUTTON_A": 0, "SDL_CONTROLLER_BUTTON_B": 1,
        "SDL_CONTROLLER_BUTTON_X": 2, "SDL_CONTROLLER_BUTTON_Y": 3,
        "SDL_CONTROLLER_BUTTON_LEFTSHOULDER": 4, "SDL_CONTROLLER_BUTTON_RIGHTSHOULDER": 5,
        "SDL_CONTROLLER_BUTTON_BACK": 6, "SDL_CONTROLLER_BUTTON_START": 7,
        "SDL_CONTROLLER_BUTTON_GUIDE": 8, "SDL_CONTROLLER_BUTTON_LEFTSTICK": 9,
        "SDL_CONTROLLER_BUTTON_RIGHTSTICK": 10, "SDL_CONTROLLER_BUTTON_DPAD_UP": 11,
        "SDL_CONTROLLER_BUTTON_DPAD_DOWN": 12, "SDL_CONTROLLER_BUTTON_DPAD_LEFT": 13,
        "SDL_CONTROLLER_BUTTON_DPAD_RIGHT": 14, "SDL_CONTROLLER_BUTTON_MISC1": 15,
        "SDL_CONTROLLER_BUTTON_PADDLE1": 16, "SDL_CONTROLLER_BUTTON_PADDLE2": 17,
        "SDL_CONTROLLER_BUTTON_PADDLE3": 18, "SDL_CONTROLLER_BUTTON_PADDLE4": 19,
        "SDL_CONTROLLER_BUTTON_TOUCHPAD": 20, "SDL_CONTROLLER_AXIS_LEFTX": 0,
        "SDL_CONTROLLER_AXIS_LEFTY": 1, "SDL_CONTROLLER_AXIS_RIGHTX": 2,
        "SDL_CONTROLLER_AXIS_RIGHTY": 3, "SDL_CONTROLLER_AXIS_TRIGGERLEFT": 4,
        "SDL_CONTROLLER_AXIS_TRIGGERRIGHT": 5,
    }
    namespace = {
        "sdl2": FakeSDL(**constants),
        "CONTROLLER_RETRO_ACTION_IDS": CONTROLLER_RETRO_ACTION_IDS,
        "CONTROLLER_SUPPORTED_ACTIONS": CONTROLLER_SUPPORTED_ACTIONS,
        "normalize_face_button_token": lambda token, metadata, mapping: token,
        "os": os,
    }
    exec(get_methods(), namespace)
    Harness = namespace["Harness"]
    h = Harness()
    controller = FakeController()
    h.controllers = {0: controller}
    h.bridge = FakeBridge()
    h.controller_bindings = {
        0: {"DPAD_RIGHT": "RIGHT", "A": "A", "B": "B", "LSTICK_RIGHT": "RIGHT", "LSTICK_LEFT": "LEFT"},
        1: {"A": "A", "B": "B", "DPAD_RIGHT": "RIGHT"},
    }
    h._controller_runtime_engine = "genesis"
    h._controller_held_inputs = {0: {}, 1: {}}
    h._controller_ui_consumed_tokens = set()
    h.stick_states = {}
    h.controller_axis_states = {}
    h.AXIS_DEADZONE = 12000
    h.STICK_SENSITIVITY = 100
    h.TRIGGER_THRESHOLD = 16000
    h.is_rom_loaded = True
    h.game_paused = False
    h.game_menu_open = False
    h.disk_control_frame = None
    h._busy_dialog = None
    h.pages = FakePages()
    h.settings_panel = FakePanel()
    h._controller_metadata_for_handle = lambda controller: {"mapping": ""}

    # Recover a digital press and release when no SDL edge events are delivered.
    controller.buttons[constants["SDL_CONTROLLER_BUTTON_DPAD_RIGHT"]] = 1
    h._poll_controller_live_input_state()
    check((7, True, 0) in h.bridge.events, "Live button state did not generate the missing press")
    controller.buttons[constants["SDL_CONTROLLER_BUTTON_DPAD_RIGHT"]] = 0
    h._poll_controller_live_input_state()
    check((7, False, 0) in h.bridge.events, "Live button state did not recover the missing release")

    # Recover a neutral-axis release for an analog left-stick movement.
    controller.axes[constants["SDL_CONTROLLER_AXIS_LEFTX"]] = 22000
    h._poll_controller_live_input_state()
    check((7, True, 0) in h.bridge.events, "Live axis state did not generate movement press")
    controller.axes[constants["SDL_CONTROLLER_AXIS_LEFTX"]] = 0
    h._poll_controller_live_input_state()
    check((7, False, 0) in h.bridge.events, "Live axis state did not recover movement release")

    # Confirm fire-button input is also recovered through the same path.
    controller.buttons[constants["SDL_CONTROLLER_BUTTON_A"]] = 1
    h._poll_controller_live_input_state()
    check((1, True, 0) in h.bridge.events, "Live button state did not generate fire-button press")
    controller.buttons[constants["SDL_CONTROLLER_BUTTON_A"]] = 0
    h._poll_controller_live_input_state()
    check((1, False, 0) in h.bridge.events, "Live button state did not recover fire-button release")

    # A button pressed for a GUI action (e.g. B closing Save States) must not
    # become a gameplay press when the page switches to gameplay mid-drain.
    h._mark_controller_ui_token_consumed(0, "B")
    controller.buttons[constants["SDL_CONTROLLER_BUTTON_B"]] = 1
    before = list(h.bridge.events)
    h._poll_controller_live_input_state()
    check(h.bridge.events == before, "UI-consumed B leaked into gameplay while still held")
    check((0, "B") in h._controller_ui_consumed_tokens, "Held UI token was not kept quarantined")

    # A physical release clears the quarantine without synthesizing a game press.
    controller.buttons[constants["SDL_CONTROLLER_BUTTON_B"]] = 0
    before = list(h.bridge.events)
    h._poll_controller_live_input_state()
    check(h.bridge.events == before, "Releasing a consumed UI token emitted a gameplay event")
    check((0, "B") not in h._controller_ui_consumed_tokens, "UI token quarantine did not clear on release")

    # The same B input works normally on a later fresh gameplay press.
    controller.buttons[constants["SDL_CONTROLLER_BUTTON_B"]] = 1
    h._poll_controller_live_input_state()
    check((0, True, 0) in h.bridge.events, "Fresh B press did not resume normal gameplay input")
    controller.buttons[constants["SDL_CONTROLLER_BUTTON_B"]] = 0
    h._poll_controller_live_input_state()

    # Ports 3+ retain their own Libretro indices while sharing the configured
    # Player 2 profile for digital buttons and axis-token routing.
    check(h._controller_action_for_token(2, "A") == "A", "Controller port 3 did not inherit the Player 2 profile")
    h._send_controller_action("A", True, 2, source_token="PORT3:A")
    check((1, True, 2) in h.bridge.events, "Controller port 3 did not send to Libretro port index 2")
    h._send_controller_action("A", False, 2, source_token="PORT3:A")
    check((1, False, 2) in h.bridge.events, "Controller port 3 release did not reach Libretro port index 2")

    print("PASS: missed input-edge recovery, UI-exit quarantine and ports 3-16 mapping")


if __name__ == "__main__":
    main()
