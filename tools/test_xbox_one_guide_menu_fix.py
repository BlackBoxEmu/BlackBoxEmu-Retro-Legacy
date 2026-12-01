#!/usr/bin/env python3
"""Regression coverage for Xbox One S GUIDE-to-game-menu handling."""
from __future__ import annotations

import ast
import time
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
MAIN_SOURCE = (ROOT / "gui" / "main_window.py").read_text(encoding="utf-8-sig")
INPUT_PATH = ROOT / "gui" / "main_window_input.py"
INPUT_SOURCE = INPUT_PATH.read_text(encoding="utf-8-sig")


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)
    print(f"[PASS] {message}")


# SDL2 documents that Xbox HIDAPI is disabled by default on Windows. These hints
# must be set before SDL_Init so Xbox One S/BT Guide data is available to SDL.
init_start = MAIN_SOURCE.index("    def init_sdl2(self):")
init_end = MAIN_SOURCE.index("    def _controller_name(self, controller):", init_start)
init_source = MAIN_SOURCE[init_start:init_end]
sdl_init_pos = init_source.index("sdl2.SDL_Init(")
for hint in (
    "SDL_JOYSTICK_HIDAPI_XBOX",
    "SDL_JOYSTICK_HIDAPI_XBOX_ONE",
    "SDL_JOYSTICK_RAWINPUT_CORRELATE_XINPUT",
):
    check(hint in init_source and init_source.index(hint) < sdl_init_pos,
          f"{hint} is requested before SDL_Init")

poll_start = INPUT_SOURCE.index("    def poll_sdl2_events(self):")
poll_end = INPUT_SOURCE.index("    def _update_controller_guide_button_state(", poll_start)
poll_source = INPUT_SOURCE[poll_start:poll_end]
check("self._update_controller_guide_button_state(" in poll_source,
      "SDL GUIDE down/up edges use shared state handling")
check("self._poll_controller_guide_button_state()" in poll_source,
      "SDL event drain polls GUIDE as a fallback when the SDL edge is missing")
check("now - last_poll < 0.012" in INPUT_SOURCE,
      "GUIDE fallback polling is rate-limited instead of scanning at every 1 ms timer wake")

input_tree = ast.parse(INPUT_SOURCE, filename=str(INPUT_PATH))
mixin = next(n for n in input_tree.body if isinstance(n, ast.ClassDef) and n.name == "MainWindowInputMixin")
wanted = {"_update_controller_guide_button_state", "_poll_controller_guide_button_state"}
methods = [n for n in mixin.body if isinstance(n, ast.FunctionDef) and n.name in wanted]
check({n.name for n in methods} == wanted, "Shared GUIDE handler methods are present")
module = ast.fix_missing_locations(ast.Module(body=[ast.ClassDef(
    name="Harness", bases=[], keywords=[], body=methods, decorator_list=[]
)], type_ignores=[]))


class FakeSDL(SimpleNamespace):
    def SDL_GameControllerGetButton(self, controller, button):
        return controller.buttons.get(button, 0)


namespace = {"time": time, "sdl2": FakeSDL(SDL_CONTROLLER_BUTTON_GUIDE=8)}
exec(compile(module, str(INPUT_PATH) + "#guide-test", "exec"), namespace)
Harness = namespace["Harness"]


class Controller:
    def __init__(self, iid):
        self.iid = iid
        self.buttons = {8: 0}


h = Harness()
h._controller_guide_button_states = {}
h._controller_guide_poll_last_at = 0.0
h.controllers = {0: Controller(111)}
h.is_rom_loaded = True
page_state = {"index": 0}
h.pages = SimpleNamespace(currentIndex=lambda: page_state["index"])
h._busy_dialog = None
h._game_load_busy = False
h.state_busy = False
h._state_operation_busy = lambda: h.state_busy
h.disk_control_frame = None
h.menu_toggles = 0
h.disk_closes = 0
h.toggle_game_menu = lambda: setattr(h, "menu_toggles", h.menu_toggles + 1)
h.close_disk_control = lambda: setattr(h, "disk_closes", h.disk_closes + 1)
h._controller_instance_id = lambda controller: controller.iid

# Event path followed by a matching polled state must toggle only once.
h._update_controller_guide_button_state(111, True, source="event")
h.controllers[0].buttons[8] = 1
h._poll_controller_guide_button_state()
check(h.menu_toggles == 1, "Event and polling paths do not double-toggle the menu")

# Physical release and a later event-less press should open it again.
h._update_controller_guide_button_state(111, False, source="event")
h.controllers[0].buttons[8] = 0
h._controller_guide_poll_last_at = 0.0
h._poll_controller_guide_button_state()
h.controllers[0].buttons[8] = 1
h._controller_guide_poll_last_at = 0.0
h._poll_controller_guide_button_state()
check(h.menu_toggles == 2, "Polled-only GUIDE press opens the menu when SDL omits the button event")
h._controller_guide_poll_last_at = 0.0
h._poll_controller_guide_button_state()
check(h.menu_toggles == 2, "Holding GUIDE does not repeatedly toggle the menu")

# Disk Control retains priority over the pause menu, just as for SDL events.
h._controller_guide_poll_last_at = 0.0
h.controllers[0].buttons[8] = 0
h._poll_controller_guide_button_state()
h.disk_control_frame = object()
h._update_controller_guide_button_state(111, True, source="event")
check(h.disk_closes == 1 and h.menu_toggles == 2,
      "GUIDE closes Disk Control without stacking the pause menu")

# The global button must not toggle game UI while another page or operation is active.
h._update_controller_guide_button_state(111, False, source="event")
h.disk_control_frame = None
page_state["index"] = 1
h._update_controller_guide_button_state(111, True, source="event")
check(h.menu_toggles == 2, "GUIDE is ignored outside the Game page")
h._update_controller_guide_button_state(111, False, source="event")
page_state["index"] = 0
h._busy_dialog = object()
h._update_controller_guide_button_state(111, True, source="event")
check(h.menu_toggles == 2, "GUIDE is ignored while a busy dialog is active")
h._update_controller_guide_button_state(111, False, source="event")
h._busy_dialog = None
h.state_busy = True
h._update_controller_guide_button_state(111, True, source="event")
check(h.menu_toggles == 2, "GUIDE is ignored during a state operation")

print("Xbox One S GUIDE menu regression checks: passed")
