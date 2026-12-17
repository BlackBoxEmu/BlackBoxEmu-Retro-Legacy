#!/usr/bin/env python3
"""V11 regression tests for portable config paths and UI/game input isolation."""
from __future__ import annotations

import ast
import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT))

from gui.settings_store import SettingsStore  # noqa: E402


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)
    print("PASS:", message)


def method_source(path: Path, class_name: str, method_name: str) -> str:
    source = path.read_text(encoding="utf-8-sig")
    tree = ast.parse(source, filename=str(path))
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == class_name)
    fn = next(node for node in cls.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == method_name)
    return ast.get_source_segment(source, fn) or ""


# 1. A config directory selected in one run must be restored by the next run.
with tempfile.TemporaryDirectory(prefix="bb-config-location-v11-") as temp:
    base = Path(temp) / "portable-app"
    base.mkdir()
    first = SettingsStore(str(base))
    data = first.load()
    data["paths"]["config"] = "portable-config"
    data["language"] = "EN"
    first.save(data)

    pointer = json.loads((base / "config" / "settings_location.json").read_text(encoding="utf-8"))
    check(Path(pointer["config_dir"]) == base / "portable-config",
          "saving custom paths.config writes the portable config-location pointer")

    second = SettingsStore(str(base))
    check(Path(second.config_dir) == base / "portable-config",
          "a new SettingsStore restores the selected in-project config directory")
    check(second.load()["language"] == "EN",
          "settings are loaded from the selected config directory on restart")

# 2. Malformed and external paths must fall back to the safe portable default.
with tempfile.TemporaryDirectory(prefix="bb-config-boundary-v11-") as temp:
    root = Path(temp)
    base = root / "portable-app"
    outside = root / "external-config"
    (base / "config").mkdir(parents=True)
    outside.mkdir()
    pointer_path = base / "config" / "settings_location.json"
    pointer_path.write_text(json.dumps({"config_dir": str(outside)}), encoding="utf-8")
    store = SettingsStore(str(base))
    check(Path(store.config_dir) == base / "config",
          "an external config-location pointer is rejected by the portable-path boundary")
    pointer_path.write_text("{ malformed json", encoding="utf-8")
    store = SettingsStore(str(base))
    check(Path(store.config_dir) == base / "config",
          "a malformed config-location pointer safely falls back to the default")

# 3. Exercise the actual key handlers with a tiny harness: non-navigation keys
# on the Saves page must never be sent to the game mapping.
main_path = ROOT / "gui" / "main_window.py"
source = main_path.read_text(encoding="utf-8-sig")
tree = ast.parse(source, filename=str(main_path))
main_cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "MainWindow")
methods = [node for node in main_cls.body if isinstance(node, ast.FunctionDef)
           and node.name in {"keyPressEvent", "keyReleaseEvent"}]
check({node.name for node in methods} == {"keyPressEvent", "keyReleaseEvent"},
      "both Qt key handlers are present for input-context testing")

Qt = SimpleNamespace(
    Key_F11=0x0100003B, Key_Escape=0x01000000,
    Key_Up=0x01000013, Key_Down=0x01000015,
    Key_Return=0x01000004, Key_Enter=0x01000005,
    Key_Space=0x20, Key_Backspace=0x01000003,
)
namespace = {"Qt": Qt}
harness_src = "class HandlerHarness:\n" + "\n".join(
    "    " + (ast.get_source_segment(source, node) or "").replace("\n", "\n    ")
    for node in methods
)
exec(compile(harness_src, str(main_path) + "#input-context-test", "exec"), namespace)
HandlerHarness = namespace["HandlerHarness"]

class FakePages:
    def __init__(self, index): self.index = index
    def currentIndex(self): return self.index

class FakeKeyEvent:
    def __init__(self, key): self._key = key; self.accepted = False
    def key(self): return self._key
    def isAutoRepeat(self): return False
    def accept(self): self.accepted = True

probe = HandlerHarness()
probe.pages = FakePages(2)  # Saves page
probe.game_menu_open = False
probe.settings_from_game = False
probe.is_rom_loaded = True
probe.game_paused = True
probe._state_operation_pending = False
probe._busy_dialog = None
probe.keyboard_bindings = {0: {"S": "B"}, 1: {}}
probe._event_key_token = lambda event: "S"
probe._send_keyboard_action = lambda *args, **kwargs: (_ for _ in ()).throw(
    AssertionError("GUI key leaked to the emulator core")
)
probe.keyPressEvent(FakeKeyEvent(ord("S")))
probe.keyReleaseEvent(FakeKeyEvent(ord("S")))
check(True, "unhandled keyboard input on Saves page is consumed by GUI context, not sent to gameplay")

# 4. Confirm state operations release held sources before the native worker starts.
saves_path = ROOT / "gui" / "main_window_saves.py"
start_state = method_source(saves_path, "MainWindowSavesMixin", "_start_state_operation")
check("self._release_all_input_states()" in start_state
      and start_state.index("self._release_all_input_states()") < start_state.index("self._state_worker.start()"),
      "save/load state releases held keyboard/gamepad inputs before native serialization begins")

# 5. Busy modal must release keyboard and controller, and block gameplay dispatch.
busy = method_source(main_path, "MainWindow", "_begin_busy_indicator")
check("self._release_keyboard_inputs()" in busy
      and busy.index("self._release_keyboard_inputs()") < busy.index("self._release_controller_inputs()"),
      "busy progress dialog releases keyboard state as well as controller state")
event_filter = method_source(main_path, "MainWindow", "eventFilter")
check('not getattr(self, "game_paused", False)' in event_filter
      and 'not getattr(self, "_state_operation_pending", False)' in event_filter
      and 'getattr(self, "_busy_dialog", None) is None' in event_filter,
      "application-wide Qt key routing excludes paused, busy and state-operation contexts")
check('obj.window() is self' in event_filter and 'return True' in event_filter
      and event_filter.index('obj.window() is self') < event_filter.index('event.key() == Qt.Key_Escape'),
      "busy-dialog keyboard input is blocked on the hidden main window without swallowing dialog keys")
key_release = method_source(main_path, "MainWindow", "keyReleaseEvent")
check('self.pages.currentIndex() != 0' in key_release
      and 'getattr(self, "_state_operation_pending", False)' in key_release,
      "key releases on GUI pages or during state work cannot produce gameplay events")

# 6. The saves B button is quarantined from its press through physical release.
input_path = ROOT / "gui" / "main_window_input.py"
poll_input = method_source(input_path, "MainWindowInputMixin", "poll_sdl2_events")
consume_pos = poll_input.index("_consume_controller_ui_token_if_pending(event_slot, token, is_pressed)")
mark_pos = poll_input.index("_mark_controller_ui_token_consumed(event_slot, token)")
saves_branch = poll_input.index("if self.pages.currentIndex() == 2:")
return_b = poll_input.index("self.return_to_game_from_saves()", saves_branch)
check(consume_pos < mark_pos < saves_branch < return_b,
      "gamepad B that closes Saves remains quarantined until physical release, so it cannot trigger gameplay")
check('getattr(self, "_state_operation_pending", False)' in poll_input,
      "SDL gameplay dispatch is blocked during a pending save/load operation")

print("PASS: V11 config persistence and input isolation regression suite")
