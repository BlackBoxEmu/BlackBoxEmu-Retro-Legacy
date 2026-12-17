#!/usr/bin/env python3
"""Regression checks for prewarming the first shader-rendered game frame."""
from pathlib import Path
import ast

from source_helpers import read_main_window_source

ROOT = Path(__file__).resolve().parent.parent
MAIN_PATH = ROOT / "gui" / "main_window.py"
BRIDGE_PATH = ROOT / "gui" / "bridge.py"
VIDEO_PATH = ROOT / "gui" / "video_widgets.py"
main_text = read_main_window_source(ROOT, encoding="utf-8-sig")
bridge_text = BRIDGE_PATH.read_text(encoding="utf-8-sig")
video_text = VIDEO_PATH.read_text(encoding="utf-8-sig")
video_tree = ast.parse(video_text, filename=str(VIDEO_PATH))
main_tree = ast.parse(main_text, filename=str(MAIN_PATH))
bridge_tree = ast.parse(bridge_text, filename=str(BRIDGE_PATH))


def methods(tree, cls_name):
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == cls_name)
    return {n.name: n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}


def check(value, message):
    if not value:
        raise AssertionError(message)
    print(f"PASS: {message}")


widget = methods(video_tree, "EmulatorOpenGLWidget")
window = methods(main_tree, "MainWindow")
bridge = methods(bridge_tree, "BlackBoxBridge")

init_gl = ast.get_source_segment(video_text, widget["initializeGL"]) or ""
set_shader = ast.get_source_segment(video_text, widget["set_shader"]) or ""
prepare = ast.get_source_segment(video_text, widget["prepare_first_frame_resources"]) or ""
texture_storage = ast.get_source_segment(video_text, widget["_ensure_shader_texture_storage"]) or ""
update_texture = ast.get_source_segment(video_text, widget["_update_shader_texture"]) or ""
prewarm_helper = ast.get_source_segment(main_text, window["_prewarm_first_frame_video_resources"]) or ""

check("_ensure_shader_gl_api()" in init_gl,
      "A persisted shader warms the GL entry-point table during initializeGL")
check("_pending_first_frame_size" in init_gl and "prepare_first_frame_resources(*pending_size)" in init_gl,
      "A hidden/uninitialized QOpenGLWidget consumes queued first-frame geometry before its first paint")
check("_ensure_shader_gl_api()" in set_shader and "GL_API_PREWARM_DEFERRED" in set_shader,
      "Interactive shader selection prewarms GL functions but preserves shader rollback if unavailable")
check("self.isValid()" in prepare and "QOpenGLContext.currentContext() == context" in prepare and "self.makeCurrent()" in prepare and "self.doneCurrent()" in prepare,
      "First-frame resource preparation respects the QOpenGLWidget context lifetime, including initializeGL's current context")
check("_pending_first_frame_size = (width, height)" in prepare and "FIRST_FRAME_PREWARM_QUEUED" in prepare,
      "Content loaded before context creation queues AV geometry instead of silently losing prewarm")
check("_ensure_shader_texture_storage(width, height, prewarm=True)" in prepare,
      "Reported AV dimensions allocate texture storage before starting the normal frame timer")
check("tex.allocateStorage()" in texture_storage and "TEXTURE_STORAGE_PREWARM_OK" in texture_storage,
      "Texture allocation is reusable and tagged separately from lazy fallback allocation")
check("_ensure_shader_texture_storage(width, height, prewarm=False)" in update_texture,
      "Actual video callback dimensions remain authoritative and resize storage on mismatch")
check("get_runtime_base_size" in prewarm_helper and "begin_new_content_frame" in prewarm_helper,
      "New title dimensions are primed and stale old-title frames cannot undo the prewarm")
clear_frame = ast.get_source_segment(video_text, widget.get("begin_new_content_frame")) or ""
check("begin_new_content_frame" in widget and "self.frame_image = None" in clear_frame and
      "self._frame_bytes_keepalive = None" in clear_frame and "self._native_frame_size = (0, 0)" in clear_frame,
      "OpenGL video widget implements the frame-clear hook called after library launches")
launch_method = ast.get_source_segment(main_text, window["launch_library_item"]) or ""
check('_start_library_game_load(path, source_kind="library")' in launch_method
      and "_extract_archive(" not in launch_method and "bridge.load_rom(" not in launch_method,
      "Library double-click only queues a worker; it does no archive extraction/core loading on the GUI thread")
for method_name in ("_on_library_game_load_finished", "restart_current_rom"):
    method_source = ast.get_source_segment(main_text, window[method_name]) or ""
    prewarm_at = method_source.find("_prewarm_first_frame_video_resources()")
    timer_candidates = [pos for marker in ("_arm_render_timer()", "render_timer.start(")
                        if (pos := method_source.find(marker)) >= 0]
    timer_at = min(timer_candidates) if timer_candidates else -1
    check(prewarm_at >= 0,
          f"{method_name} prepares first-frame resources after a successful content load")
    check(timer_at < 0 or prewarm_at < timer_at,
          f"{method_name} requests first-frame resource preparation before starting the frame timer")

load_state = ast.get_source_segment(main_text, window["_load_state_slot"]) or ""
load_finished = ast.get_source_segment(main_text, window["_on_library_game_load_finished"]) or ""
check('state_slot=int(slot)' in load_state and '_start_library_game_load(' in load_state
      and '_extract_archive(' not in load_state and 'bridge.load_rom(' not in load_state,
      "Library Load State queues source validation and any ROM load in the background worker")
check('pending_state_slot is not None and worker.success' in load_finished
      and '_start_state_operation("load", pending_state_slot)' in load_finished,
      "Save-state deserialization starts only after the Library source worker completes successfully")
check('pending_state_slot is None' in load_finished,
      "The render timer is not armed between ROM handoff and the pending Load State operation")
drop_method = ast.get_source_segment(main_text, window["_handle_dropped_paths"]) or ""
check('_start_library_game_load(path, source_kind="drag_drop")' in drop_method
      and "bridge.load_rom(" not in drop_method,
      "ROM drag/drop delegates core initialization to the background loader")

check("def get_runtime_base_size(self):" in bridge_text and "self._runtime_base_size = (base_width, base_height)" in bridge_text,
      "Bridge exposes cached AV base dimensions from SET_GEOMETRY and retro_get_system_av_info")
check("self._runtime_base_size = (320, 224)" in ast.get_source_segment(bridge_text, bridge["load_rom"]) or
      "self._runtime_base_size = (320, 224)" in bridge_text,
      "Geometry cache starts from a safe default and does not intentionally retain the prior title's dimensions")
print("PASS: first-frame prewarm regression suite complete")
