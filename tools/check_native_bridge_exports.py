#!/usr/bin/env python3
"""Verify the rebuilt native bridge exposes every runtime-critical new export."""
from pathlib import Path
import ctypes
import os
import sys

if os.name != "nt":
    print("SKIP: native DLL export verification must run on Windows")
    raise SystemExit(0)
root = Path(__file__).resolve().parents[1]
dll_path = root / "cores" / "bridge_wrapper.dll"
if not dll_path.is_file():
    print(f"FAIL: native bridge not found: {dll_path}")
    raise SystemExit(1)
try:
    dll = ctypes.CDLL(str(dll_path))
except OSError as exc:
    print(f"FAIL: unable to load native bridge: {exc}")
    raise SystemExit(1)
for name in (
    "unload_game_for_special_subsystem",
    "mark_special_subsystem_loaded",
    "get_runtime_aspect_ratio",
    "get_runtime_geometry_revision",
    "populate_core_log_interface",
    # New audio-backend sentinel forces a rebuild when a pre-WASAPI bridge DLL
    # is shipped with this source tree.
    "get_audio_backend_name",
    "get_audio_output_device_count",
    "get_audio_output_device_name",
    "set_audio_output_device",
    "set_core_controller_port_device",
    "set_mouse_state_player",
    "set_pointer_state_player",
    "set_lightgun_state_player",
    "set_analog_state_player",
    "init_core_w",
    "sync_disk_control_interface",
    "core_cheat_api_available",
    "core_cheat_reset",
    "core_cheat_set",
):
    if not hasattr(dll, name):
        print(f"FAIL: required native export missing: {name}")
        raise SystemExit(1)
    func = getattr(dll, name)
    if name in ("unload_game_for_special_subsystem", "mark_special_subsystem_loaded"):
        func.argtypes = []
        func.restype = ctypes.c_bool
    print(f"PASS: native export {name}")
print("Native bridge runtime export checks passed")
