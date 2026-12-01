#!/usr/bin/env python3
"""Static regression checks for TEST 10 native libretro content ownership."""
from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[1]
C_SOURCE = (ROOT / "bridge.c").read_text(encoding="utf-8")
BRIDGE_SOURCE = (ROOT / "gui" / "bridge.py").read_text(encoding="utf-8-sig")


def check(condition, label):
    if not condition:
        raise AssertionError(label)
    print("PASS:", label)

check("static bool core_content_loaded = false;" in C_SOURCE,
      "actual core content ownership is tracked separately from frontend frame state")
check("if (core_content_loaded && retro_unload_game_ptr)" in C_SOURCE,
      "normal load/shutdown unload only when the core currently owns game content")
check("bool unload_game_for_special_subsystem(void)" in C_SOURCE and
      "core_content_loaded = false;" in C_SOURCE,
      "bootstrap unload clears actual-content state while preserving the frame gate")
special_unload_start = C_SOURCE.index("bool unload_game_for_special_subsystem(void)")
special_unload_end = C_SOURCE.index("bool mark_special_subsystem_loaded(void)", special_unload_start)
special_unload_src = C_SOURCE[special_unload_start:special_unload_end]
check("retro_unload_game_ptr();" in special_unload_src
      and "if (rom_memory)" in special_unload_src
      and "free(rom_memory);" in special_unload_src
      and "rom_memory = NULL;" in special_unload_src,
      "After unloading the bootstrap game, the frontend releases its ROM buffer")
load_start = C_SOURCE.index("bool load_rom_file(const char* path)")
load_end = C_SOURCE.index("static unsigned audio_mode_to_frames", load_start)
load_src = C_SOURCE[load_start:load_end]
check(load_src.index("rom_loaded = retro_load_game_ptr(&info);") < load_src.index("rom_memory = new_memory;")
      and "else if (new_memory)" in load_src and "free(new_memory);" in load_src,
      "ROM backing memory is committed only for a successful load and freed on failure")
check("bool mark_special_subsystem_loaded(void)" in C_SOURCE and
      "core_content_loaded = true;" in C_SOURCE,
      "successful special load commits actual-content state for one later unload")

module = ast.parse(BRIDGE_SOURCE)
bridge_cls = next(n for n in module.body if isinstance(n, ast.ClassDef) and n.name == "BlackBoxBridge")
methods = {n.name: n for n in bridge_cls.body if isinstance(n, ast.FunctionDef)}
special = methods["_load_special_subsystem"]
special_src = "\n".join(BRIDGE_SOURCE.splitlines()[special.lineno - 1:special.end_lineno])
check('"native_bridge_outdated"' in special_src and
      'unload_game_for_special_subsystem' in special_src and
      'mark_special_subsystem_loaded' in special_src,
      "special subsystem refuses unsafe use of an old native DLL and uses synchronized exports")
check('self._core_api.retro_unload_game()' not in special_src.split("# Remove only the bootstrap game", 1)[-1].split("if kind == \"sgb\"", 1)[0],
      "special bootstrap unload no longer bypasses the native ownership tracker")

# Ensure the two ctypes exports are configured with no arguments and bool returns.
loader = methods["_load_wrapper"]
loader_src = "\n".join(BRIDGE_SOURCE.splitlines()[loader.lineno - 1:loader.end_lineno])
for name in ("unload_game_for_special_subsystem", "mark_special_subsystem_loaded"):
    check(f'self.wrapper.{name}.argtypes = []' in loader_src and
          f'self.wrapper.{name}.restype = ctypes.c_bool' in loader_src,
          f"ctypes signature is configured for {name}")

print("TEST 10 lifecycle source checks passed")
