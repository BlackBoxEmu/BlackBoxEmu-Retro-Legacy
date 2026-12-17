#!/usr/bin/env python3
"""Regression checks for the frame-loop sampling optimisation and opt-in profiler."""
from __future__ import annotations
import ast
from pathlib import Path

from source_helpers import read_main_window_source

ROOT = Path(__file__).resolve().parents[1]
source_path = ROOT / "gui" / "main_window.py"
source = read_main_window_source(ROOT, encoding="utf-8-sig")
tree = ast.parse(source, filename=str(source_path))
main = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "MainWindow")
methods = {n.name: n for n in main.body if isinstance(n, ast.FunctionDef)}
input_source = (ROOT / "gui/main_window_input.py").read_text(encoding="utf-8-sig")
video_source = (ROOT / "gui/video_widgets.py").read_text(encoding="utf-8-sig")
combined_source = source + "\n" + input_source + "\n" + video_source
input_tree = ast.parse(input_source)
input_class = next(n for n in input_tree.body if isinstance(n, ast.ClassDef) and n.name == "MainWindowInputMixin")
methods.update({n.name: n for n in input_class.body if isinstance(n, ast.FunctionDef)})

def check(value, message):
    if not value:
        raise AssertionError(message)

def calls(method, target):
    return [n for n in ast.walk(method) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == target]

poll = methods["poll_sdl2_events"]
reconcile = methods["_poll_controller_live_input_state"]
paced = methods["_paced_frame"]
init_sdl = methods["init_sdl2"]

check(not calls(poll, "_poll_controller_live_input_state"),
      "Live controller state must not be polled on every adaptive SDL event-pump wake-up")
check(not calls(reconcile, "SDL_GameControllerUpdate"),
      "Do not redundantly update SDL controller state immediately after SDL_PollEvent")
check('getattr(sdl2, "SDL_GameControllerEventState"' in ast.get_source_segment(source, init_sdl),
      "Controller events must be explicitly enabled before using event-pumped state polling")

paced_lines = [n.lineno for n in ast.walk(paced) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "_poll_controller_live_input_state"]
update_lines = [n.lineno for n in ast.walk(paced) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "update_frame"]
deadline_lines = [n.lineno for n in ast.walk(paced) if isinstance(n, ast.Compare) and any(isinstance(op, ast.Lt) for op in n.ops) and "_next_frame_time" in ast.unparse(n)]
check(len(paced_lines) == 1 and len(update_lines) == 1 and paced_lines[0] < update_lines[0],
      "Controller state reconciliation must run once at the due-frame path before the core frame")
check(deadline_lines and min(paced_lines) > min(deadline_lines),
      "Controller state reconciliation must occur after the early-wake deadline check")

paced_source = ast.get_source_segment(source, paced) or ""
check("period = 1.0 / max(1.0, float(self._target_fps))" in paced_source,
      "Emulation period must derive from the active core-reported FPS, not a fixed 50/60 Hz cap")
check("self._av_sync_integrator = max(-0.004, min(0.004," in paced_source,
      "A/V clock correction must remain bounded and must not silently reduce core FPS by ~17%")
check("except Exception as exc:" in paced_source
      and "self._next_frame_time = time.perf_counter() + period" in paced_source
      and "self._arm_render_timer()" in paced_source,
      "A failed frame advances the deadline and rearms pacing instead of spinning at the old overdue deadline")
check('BLACKBOXEMU_FRAME_PROFILE' in combined_source and '[PERF] window=' in combined_source,
      "Optional aggregate frame-loop profile output is missing")
check('target_fps={:.3f}' in combined_source and 'display_hz={:.2f}' in combined_source,
      "Frame profile must show core target FPS alongside the actual display refresh")
check('vsync_requested={}' in combined_source and 'vsync_effective={}' in combined_source
      and 'vsync_apply_ok={}' in combined_source and 'wgl_interval={}' in combined_source,
      "Frame profile separates requested VSync, observed effective state, setter result and WGL interval")
check('self._vsync_effective = self._vsync_wgl_interval > 0' in combined_source
      and 'self._vsync_matches_request = (self._vsync_wgl_interval == requested)' in combined_source,
      "WGL interval 0 is logged as effective VSync OFF even when applying OFF succeeds")
check('audio_queue_target_frames={}' in combined_source and 'audio_queue_capacity_frames={}' in combined_source
      and 'game_loaded={}' in combined_source and 'game_paused={}' in combined_source and 'game_menu_open={}' in combined_source,
      "Frame profile can distinguish idle/paused empty audio queues from active-game queue starvation")
check('BLACKBOXEMU_FRAME_PROFILE' in (ROOT / "main.py").read_text(encoding="utf-8-sig"),
      "Main launcher must keep streams visible only in profiling mode")
spec_source = (ROOT / "build_blackbox_exe.spec").read_text(encoding="utf-8", errors="replace")
check((ROOT / "run_frame_profile.bat").is_file()
      and "run_frame_profile.bat" not in spec_source
      and 'BLACKBOXEMU_FRAME_PROFILE' in (ROOT / "main.py").read_text(encoding="utf-8-sig"),
      "Profiler remains opt-in and its helper BAT is retained in the source archive but excluded from the EXE")
print("PASS: state reconciliation now runs per emulation frame; SDL event pumping remains fast; opt-in profiler present")
