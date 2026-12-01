#!/usr/bin/env python3
"""Regression checks for stable SDL controller discovery and wireless hot-plug recovery."""
from __future__ import annotations
import ast
import hashlib
import ctypes
import sys
import os
from pathlib import Path

from source_helpers import read_main_window_source

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gui.controller_hardware import find_pathless_xbox_duplicate_ids

source = read_main_window_source(ROOT, encoding="utf-8-sig")
tree = ast.parse(source)
main = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "MainWindow")
methods = {n.name: n for n in main.body if isinstance(n, ast.FunctionDef)}
input_source = (ROOT / "gui/main_window_input.py").read_text(encoding="utf-8-sig")
input_tree = ast.parse(input_source)
input_class = next(n for n in input_tree.body if isinstance(n, ast.ClassDef) and n.name == "MainWindowInputMixin")
input_methods = {n.name: n for n in input_class.body if isinstance(n, ast.FunctionDef)}

def body(name: str) -> str:
    if name in input_methods:
        n = input_methods[name]
        return ast.get_source_segment(input_source, n) or ""
    n = methods[name]
    lines = source.splitlines()
    return "\n".join(lines[n.lineno - 1:n.end_lineno])

def check(ok: bool, label: str) -> None:
    print(("[PASS] " if ok else "[FAIL] ") + label)
    if not ok:
        raise SystemExit(1)

init = body("init_sdl2")
reconcile = body("_reconcile_controllers")
open_device = body("_open_controller_device")
poll = body("poll_sdl2_events")
close = body("closeEvent")
check("SDL_INIT_GAMECONTROLLER | sdl2.SDL_INIT_JOYSTICK" in init and "self._reconcile_controllers()" in init,
      "startup initializes both SDL controller/joystick subsystems and scans connected devices")
check("QTimer(self)" in init and "timer.setInterval(1000)" in init and "timer.timeout.connect(self._reconcile_controllers)" in init,
      "delayed wireless enumeration is recovered by a low-frequency rescan")
check("SDL_IsGameController(device_index)" in open_device and "SDL_GameControllerOpen(device_index)" in open_device,
      "only mapped GameController devices are opened through the stable controller API")
check("SDL_PumpEvents" in reconcile and "SDL_JoystickGetDeviceInstanceID" in reconcile and "known_ids" in reconcile,
      "rescan pumps SDL on the main thread and deduplicates by stable instance ID")
check("inventory_complete" in reconcile and "iid not in current_ids" in reconcile,
      "stale Bluetooth/controller handles are discarded when absent from the current SDL inventory")
check("SDL_JoystickPathForIndex" in body("_controller_device_path")
      and "SDL_JoystickGetDeviceVendor" in body("_controller_device_descriptor")
      and "find_pathless_xbox_duplicate_ids" in reconcile,
      "Windows pathless Xbox backend duplicates are detected from path + VID/PID before opening a second player slot")
check("Ignoring duplicate Xbox interface" in reconcile
      and "pathless_duplicate_ids" in reconcile,
      "duplicate Xbox suppression is visible in diagnostics and applies to already-open handles too")
check("SDL_CONTROLLERDEVICEADDED" in poll and "SDL_JOYDEVICEADDED" in poll and "SDL_CONTROLLERDEVICEREMOVED" in poll and "SDL_JOYDEVICEREMOVED" in poll and "self._reconcile_controllers()" in poll,
      "both controller/joystick hot-plug events reconcile current inventory, not stale event indices")
check("_controller_rescan_timer.stop()" in close,
      "controller rescan timer stops cleanly during shutdown")

sdl = ROOT / "SDL2.dll"
if os.environ.get("BLACKBOX_SOURCE_ONLY", "").strip() == "1":
    check(not sdl.exists(), "Source-only repository intentionally does not commit SDL2.dll")
else:
    sha = hashlib.sha256(sdl.read_bytes()).hexdigest() if sdl.is_file() else ""
    check(sha == "b37740a72a7a9706216df9f0134894bb7a850b356fd149398c67d874cbcfacb4",
          "SDL2 runtime matches the pinned SDL 2.32.10 x64 binary")

# Execute the actual reconciliation method against a fake SDL inventory.
from types import SimpleNamespace
reconcile_node = methods["_reconcile_controllers"]
harness_methods = [
    methods["_sdl_uint16"], input_methods["_controller_device_path"],
    input_methods["_controller_device_descriptor"], reconcile_node,
]
harness_class = ast.ClassDef(name="_ReconcileHarness", bases=[], keywords=[],
                             body=harness_methods, decorator_list=[])
module = ast.fix_missing_locations(ast.Module(body=[harness_class], type_ignores=[]))
ids = [111, 222]
metadata = {
    111: {"vendor_id": 0, "product_id": 0, "path": r"HID\PAD0"},
    222: {"vendor_id": 0, "product_id": 0, "path": r"HID\PAD1"},
}
pump_calls = []
def _device_field(index, field):
    return metadata[ids[index]][field]
def _device_path(index):
    return _device_field(index, "path").encode("utf-8") if _device_field(index, "path") else None
fake_sdl = SimpleNamespace(
    SDL_PumpEvents=lambda: pump_calls.append(True),
    SDL_GameControllerGetAttached=lambda ctrl: True,
    SDL_NumJoysticks=lambda: len(ids),
    SDL_JoystickGetDeviceInstanceID=lambda index: ids[index],
    SDL_JoystickGetDeviceVendor=lambda index: _device_field(index, "vendor_id"),
    SDL_JoystickGetDeviceProduct=lambda index: _device_field(index, "product_id"),
    SDL_JoystickPathForIndex=_device_path,
)
namespace = {"sdl2": fake_sdl, "ctypes": ctypes,
             "find_pathless_xbox_duplicate_ids": find_pathless_xbox_duplicate_ids}
exec(compile(module, "controller_reconcile_test", "exec"), namespace)
Harness = namespace["_ReconcileHarness"]

def configure(h, active):
    h.controllers = {slot: {"iid": iid} for slot, iid in active.items()}
    h._controller_instance_to_slot = {iid: slot for slot, iid in active.items()}
    h.opened = []
    h._find_free_controller_slot = lambda: next((slot for slot in (0, 1) if slot not in h.controllers), None)
    h._controller_instance_id = lambda ctrl: ctrl["iid"]
    h._remove_controller_instance = lambda iid: False
    def open_device(index):
        slot = h._find_free_controller_slot()
        if slot is None:
            return None
        iid = ids[index]
        h.controllers[slot] = {"iid": iid}
        h._controller_instance_to_slot[iid] = slot
        h.opened.append(index)
        return slot
    h._open_controller_device = open_device

h = Harness()
configure(h, {0: 111})
h._reconcile_controllers()
check(h.opened == [1] and h.controllers[1]["iid"] == 222,
      "reconciliation discovers a late wireless pad without reopening the existing pad")
h._reconcile_controllers()
check(h.opened == [1], "repeated reconciliation stays idempotent after both player slots are assigned")
check(len(pump_calls) >= 2, "each reconciliation pumps SDL so hot-plug changes are visible even if frame polling pauses")

# Simulate a Bluetooth handle that SDL still calls attached although it has
# vanished from the current device list; reconciliation must retire it and open
# the reconnected device rather than leaving the stale handle occupying player 1.
ids[:] = [222]
h3 = Harness()
configure(h3, {0: 111})
def remove_stale(iid):
    for slot, ctrl in list(h3.controllers.items()):
        if ctrl["iid"] == iid:
            del h3.controllers[slot]
            h3._controller_instance_to_slot.pop(iid, None)
            return True
    return False
h3._remove_controller_instance = remove_stale
h3._reconcile_controllers()
check(h3.controllers.get(0, {}).get("iid") == 222 and h3.opened == [0],
      "stale wireless handle is retired and reappearing controller is reopened automatically")

ids[:] = [111, 222]
h2 = Harness()
configure(h2, {})
h2._reconcile_controllers()
check(h2.opened == [0, 1] and len(h2.controllers) == 2,
      "startup reconciliation automatically picks up both already-connected controllers")


# A single Xbox pad can be surfaced twice by SDL on Windows: once via a
# pathless WGI entry and once through the physical HID path. Suppress only the
# pathless alias; preserve two physical devices with distinct non-empty paths.
ids[:] = [333, 444]
metadata.update({
    333: {"vendor_id": 0x045E, "product_id": 0x028E, "path": r"HID\VID_045E&PID_028E\PAD0"},
    444: {"vendor_id": 0x045E, "product_id": 0x028E, "path": ""},
})
h4 = Harness()
configure(h4, {})
h4._reconcile_controllers()
check(h4.opened == [0] and list(h4.controllers.values())[0]["iid"] == 333,
      "matching pathless Xbox alias is skipped so one physical controller occupies one logical player slot")
check(find_pathless_xbox_duplicate_ids([
    {"instance_id": 1, "vendor_id": 0x045E, "product_id": 0x028E, "path": r"HID\PAD0"},
    {"instance_id": 2, "vendor_id": 0x045E, "product_id": 0x028E, "path": r"HID\PAD1"},
]) == set(),
      "two real same-model Xbox pads with distinct physical paths remain independent")
check(find_pathless_xbox_duplicate_ids([
    {"instance_id": 7, "vendor_id": 0x045E, "product_id": 0x028E, "path": ""},
]) == set(),
      "a pathless controller remains supported if there is no matching physical-path entry")

ids[:] = [333, 444]
h5 = Harness()
configure(h5, {0: 444})
def remove_alias(instance_id):
    for slot, ctrl in list(h5.controllers.items()):
        if ctrl["iid"] == instance_id:
            del h5.controllers[slot]
            h5._controller_instance_to_slot.pop(instance_id, None)
            return True
    return False
h5._remove_controller_instance = remove_alias
h5._reconcile_controllers()
check(list(h5.controllers.values())[0]["iid"] == 333 and h5.opened == [0],
      "an already-open pathless duplicate is retired when its physical-path twin appears")
print("Windows Xbox duplicate-enumeration regressions: 5 additional checks passed")

print("Controller auto-detection regressions: extended checks passed")
