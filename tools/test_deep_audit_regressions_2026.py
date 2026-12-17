#!/usr/bin/env python3
"""Regression tests for the V1.1.6 launcher, state, shader and UI audit fixes."""
from __future__ import annotations

import ast
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import main as launcher
from gui.settings_store import SettingsStore


def source(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8-sig")


def method_text(rel: str, class_name: str, method_name: str) -> str:
    text = source(rel)
    tree = ast.parse(text)
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == class_name)
    fn = next(n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == method_name)
    return ast.get_source_segment(text, fn) or ""


def check(condition: bool, label: str) -> None:
    if not condition:
        raise AssertionError(label)
    print("PASS:", label)


# Launcher command line is used by desktop and Inno Setup shortcuts.
full, region, rom = launcher._parse_launch_args(["-f", "--region=dendy", "games/test.nes"])
check(full and region == "dendy" and rom and Path(rom).as_posix().endswith("games/test.nes"),
      "-f works alongside --region=... and a quoted ROM positional argument")
full2, region2, rom2 = launcher._parse_launch_args(["--fullscreen", "-r", "E", "games/test.gen"])
check(full2 and region2 == "E" and rom2 and Path(rom2).as_posix().endswith("games/test.gen"),
      "--fullscreen and -r region arguments are order-compatible")

main_src = source("main.py")
load_finish = method_text("gui/main_window_library_controller.py", "MainWindowLibraryMixin", "_on_library_game_load_finished")
load_start = method_text("gui/main_window_library_controller.py", "MainWindowLibraryMixin", "_start_library_game_load")
check("_pending_launcher_fullscreen_after_load = bool(fullscreen and launch_rom)" in main_src
      and "QTimer.singleShot(0, self.enter_immersive_fullscreen)" in load_finish
      and "launch_fullscreen_pending and worker.success" in load_finish,
      "-f with a ROM defers immersive fullscreen until the asynchronous load succeeds")
check("window.show_initial_window_state" in main_src and "saved_window_data.get(\"fullscreen\"" in main_src,
      "saved normal/game fullscreen modes are applied after initial window creation")
check("_launch_region_override_pending" in main_src and "_launch_region_override_pending = False" in load_start
      and "saved_region = saved.get(\"system_region\", \"auto\")" in load_start,
      "--region is scoped to the launched ROM and later launches restore saved settings")
check("Could not restore saved region after rejected launch" in main_src
      and "window.bridge.set_system_options(" in main_src,
      "a rejected shortcut ROM restores the saved region after pre-staging the CLI override")
check('not worker.success and getattr(self, "_launch_region_override", None)' in load_finish
      and "Could not restore saved region after failed ROM load" in load_finish,
      "an asynchronous ROM-load failure also clears the one-run region override")

# Libretro calls touching one core must not overlap across load and save-state workers.
state_start = method_text("gui/main_window_saves.py", "MainWindowSavesMixin", "_start_state_operation")
controller_start = load_start
queue_drop = method_text("gui/main_window_archive.py", "MainWindowArchiveMixin", "_process_next_drop")
check("getattr(self, \"_game_load_busy\", False)" in state_start
      and "_state_operation_busy" in controller_start,
      "Save/Load State and asynchronous ROM load share a mutual-exclusion guard")
check("or state_busy" in queue_drop and "_drop_retry_scheduled" in queue_drop,
      "queued drag/drop waits for state operations rather than racing retro_serialize/unserialize")

settings_tab = method_text("gui/main_window.py", "MainWindow", "switch_settings_tab")
check("self._release_all_input_states()" in settings_tab and "self.game_paused = True" in settings_tab,
      "entering Settings from game releases held keys/gamepad buttons before pausing")

video = source("gui/main_window_video.py")
replace_surface = method_text("gui/main_window_video.py", "MainWindowVideoMixin", "_replace_video_surface")
click_opengl = method_text("gui/main_window_video.py", "MainWindowVideoMixin", "_opengl_setting_clicked")
check("configured_shader" in replace_surface and "configured_params" in replace_surface and "new.set_shader" in replace_surface,
      "video-surface replacement carries the selected shader and its parameters")
check("if self._replace_video_surface(bool(checked))" in click_opengl and "control.setChecked(isinstance(self.screen_label, EmulatorOpenGLWidget))" in click_opengl,
      "OpenGL toggle rolls back to the actual renderer state when surface replacement fails")
video_widgets = source("gui/video_widgets.py")
check('"u_textureSize"' in video_widgets and "setUniformValue(\"u_textureSize\"" in video_widgets
      and "self._shader_uploaded_texture_size = None" in method_text("gui/video_widgets.py", "EmulatorOpenGLWidget", "_destroy_shader_objects"),
      "u_textureSize is uploaded when present and its cache is invalidated on GL resource teardown")
check("force_reload=False" in method_text("gui/video_widgets.py", "EmulatorOpenGLWidget", "set_shader")
      and "force_shader_reload" in video,
      "re-scanning an edited shader forces recompilation even when its path is unchanged")
check("shader_file_signature = self._shader_file_signature(shader_value)" in video
      and "shader_file_changed" in video and "force_reload=force_shader_reload" in video,
      "Save detects a changed shader file signature and forces reload even if path and parameters are unchanged")
check("_refresh_shader_list" in video and "shader_folder_changed" in video,
      "changing the configured shader directory refreshes the shader combo during Save")
shader_dialog = source("gui/settings_shader_dialogs.py")
check('mark_dirty("shader_params")' in shader_dialog,
      "editing shader parameters marks the Settings page dirty before emitting changes")
shader_manager = source("gui/shader_manager.py")
check("def invalidate_caches(self)" in shader_manager
      and "invalidate()" in shader_dialog
      and "invalidate()" in video_widgets,
      "explicit shader Scan and forced reload invalidate source/metadata/probe caches")

saves = source("gui/main_window_saves.py")
finish_state = method_text("gui/main_window_saves.py", "MainWindowSavesMixin", "_finish_state_operation")
select_slot = method_text("gui/main_window_saves.py", "MainWindowSavesMixin", "select_state_slot")
check("operation_finished.emit(self.operation, bool(ok), path, self.slot" in saves
      and "operation_finished.emit(self.operation, False, None, self.slot" in saves
      and "slot = int(completed_slot)" in finish_state
      and finish_state.count("slot = int(self.selected_state_slot)") == 1
      and "if self._state_operation_busy():" in select_slot,
      "state worker result remains bound to the actual slot across UI refresh and controller navigation")
check("button.setEnabled(enabled)" in method_text("gui/main_window_saves.py", "MainWindowSavesMixin", "_set_state_action_buttons_enabled")
      and "for button in getattr(self, \"state_slot_buttons\"" in method_text("gui/main_window_saves.py", "MainWindowSavesMixin", "_set_state_action_buttons_enabled"),
      "state slots are disabled during the operation so selection cannot drift")
bridge = source("gui/bridge.py")
delete_state = method_text("gui/bridge.py", "BlackBoxBridge", "delete_state")
check('return False, "no_state"' in delete_state,
      "deleting a genuinely empty state slot returns no_state instead of a false success toast")

# Theme and language writes must preserve each other under the same storage lock.
with tempfile.TemporaryDirectory(prefix="bb_audit_settings_") as tmp:
    store = SettingsStore(tmp)
    store.save_theme("GRAPHITE")
    store.save_language("EN")
    saved = store.load()
    check(saved.get("theme") == "GRAPHITE" and saved.get("language") == "EN",
          "atomic language save preserves the previously persisted theme")
    store.save_theme("STEEL_AQUA")
    saved = store.load()
    check(saved.get("theme") == "STEEL_AQUA" and saved.get("language") == "EN",
          "theme save preserves the language when updates happen in the opposite order")

open_saves = method_text("gui/main_window_saves.py", "MainWindowSavesMixin", "open_saves_from_game")
check("_apply_saves_theme_styles" in open_saves and "_apply_saves_page_presentation" in open_saves,
      "opening Saves directly from game reapplies the active theme and page presentation")
guide = method_text("gui/main_window_input.py", "MainWindowInputMixin", "_update_controller_guide_button_state")
check("pages.currentIndex() == 0" in guide and "_busy_dialog" in guide
      and "_game_load_busy" in guide and "_state_operation_busy" in guide,
      "GUIDE toggles the game menu only on the game page and outside busy/state operations")

# The CLI parser's contract needs to remain in the release-test inventory.
preflight = source("tools/release_preflight.py")
build = source("build_blackbox_exe.bat")
check('"tools/test_deep_audit_regressions_2026.py"' in preflight
      and "tools\\test_deep_audit_regressions_2026.py" in build.lower(),
      "the comprehensive audit regression is inventoried and gated by the Windows build script")

# Second-wave review: keep only findings confirmed by the shipped source.
from gui.unrar_backend import (  # noqa: E402
    RARHeaderDataEx, _posix_file_type, _header_is_directory, _header_is_unsupported_link,
)
from gui.style_settings import _settings_selector_bucket  # noqa: E402

# UnRAR HostOS is format-dependent: 1 is RAR5 Unix, while the RAR3 enum uses
# 1 for OS/2. DOS is 0. Keep the RAR5 Unix mode-bit path and do not treat 1 as DOS.
rar5_unix = RARHeaderDataEx()
rar5_unix.HostOS = 1
rar5_unix.FileAttr = 0x8000
check(_posix_file_type(rar5_unix) == 0x8000,
      "RAR5 HostOS=1 remains recognized as Unix; the DeepSeek DOS mapping is incorrect")
dos = RARHeaderDataEx()
dos.HostOS = 0
# A high DOS/Windows attribute bit is not a POSIX type or directory marker.
dos.FileAttr = 0x4000
check(_posix_file_type(dos) is None and not _header_is_directory(dos)
      and not _header_is_unsupported_link(dos),
      "DOS/Windows HostOS=0 attributes are not interpreted as POSIX mode bits")

for class_name in ("EmulatorQtWidget", "EmulatorOpenGLWidget"):
    vsync_method = method_text("gui/video_widgets.py", class_name, "set_vsync")
    check("made_current = False" in vsync_method
          and "finally:" in vsync_method
          and "self.doneCurrent()" in vsync_method.split("finally:", 1)[1],
          f"{class_name}.set_vsync always releases a successfully made-current context")

gl_paint = method_text("gui/video_widgets.py", "EmulatorOpenGLWidget", "paintGL")
shader_set = method_text("gui/video_widgets.py", "EmulatorOpenGLWidget", "set_shader")
check("use_shader_pipeline" in gl_paint
      and "not self._shader_disabled_until_reload" in gl_paint
      and "self._shader_disabled_until_reload = True" in gl_paint,
      "a failed shader is disabled after the first failed draw instead of retried each frame")
check(shader_set.count("self._shader_disabled_until_reload = False") >= 2
      and "self._shader_disabled_until_reload = old_shader_disabled" in shader_set,
      "explicit shader selection/reload re-enables shader attempts and rollback preserves prior state")
check(_settings_selector_bucket("#MgbaAdvancedSystemSection") == "systems",
      "mGBA Advanced System section is routed to Systems settings, not Audio")
with tempfile.TemporaryDirectory(prefix="bb_audit_system_casefold_") as tmp:
    store = SettingsStore(tmp)
    data = store._deep_copy(store.defaults)
    data["system"] = "MEGA DRIVE / GENESIS"
    store._sanitize(data)
    check(data["system"] == "mega drive / genesis",
          "system sanitizer preserves uppercase legacy labels through canonical case-folding")

print("Deep audit regressions: 34/34 checks passed")
