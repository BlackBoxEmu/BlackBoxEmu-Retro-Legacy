#!/usr/bin/env python3
"""Focused regression checks for bridge, controller, BIOS, and UI runtime behavior."""
from __future__ import annotations

import ast
import contextlib
import ctypes
import io
import sys
import tempfile
import unittest
from pathlib import Path

from source_helpers import read_settings_source
from types import SimpleNamespace

from source_helpers import read_main_window_source

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from gui.bridge import BlackBoxBridge
from gui.controller_profiles import CONTROLLER_RETRO_ACTION_IDS, CONTROLLER_SUPPORTED_ACTIONS


class FakeNativeExport:
    """Small stand-in for a ctypes export that writes a retro_log_callback."""
    def __init__(self):
        self.argtypes = None
        self.restype = None
        self.calls = 0

    def __call__(self, data):
        self.calls += 1
        ctypes.cast(data, ctypes.POINTER(ctypes.c_void_p))[0] = ctypes.c_void_p(0x12345678)
        return True


class FakeBridgeOutput:
    def __init__(self):
        self.events = []

    def send_button_event(self, retro_id, pressed, player):
        self.events.append((int(retro_id), bool(pressed), int(player)))




def _read_source_path(path: Path) -> str:
    if path.name == "main_window.py":
        return read_main_window_source(ROOT, encoding="utf-8-sig")
    return path.read_text(encoding="utf-8-sig")

class RuntimeRegressions(unittest.TestCase):
    def test_libretro_environment_audio_video_message_and_username_abi(self):
        bridge = BlackBoxBridge.__new__(BlackBoxBridge)
        bridge._core_option_values = {}
        bridge._core_option_choices = {}
        bridge._system_dir_bytes = b"system"
        bridge._save_dir_bytes = b"saves"
        bridge._frontend_username_bytes = b"BlackBoxEmu"
        bridge._last_core_message = ("", 0)
        delivered = []
        bridge.core_message_callback = lambda message, frames: delivered.append((message, frames))
        bridge._build_core_options_environment()

        audio_video = ctypes.c_uint(0)
        self.assertTrue(bridge._core_env_callback(
            bridge.RETRO_ENVIRONMENT_GET_AUDIO_VIDEO_ENABLE, ctypes.byref(audio_video)
        ))
        self.assertEqual(audio_video.value, 0x3)

        message = bridge._RetroMessage("Привет из core".encode("utf-8"), 120)
        self.assertTrue(bridge._core_env_callback(
            bridge.RETRO_ENVIRONMENT_SET_MESSAGE, ctypes.byref(message)
        ))
        self.assertEqual(bridge._last_core_message, ("Привет из core", 120))
        self.assertEqual(delivered, [("Привет из core", 120)])

        username = ctypes.c_char_p()
        self.assertTrue(bridge._core_env_callback(
            bridge.RETRO_ENVIRONMENT_GET_USERNAME, ctypes.byref(username)
        ))
        self.assertEqual(username.value, b"BlackBoxEmu")

        native_source = (ROOT / "bridge.c").read_text(encoding="utf-8-sig")
        self.assertIn("LoadLibraryW(path)", native_source)
        self.assertIn("bool sync_disk_control_interface(unsigned interface_kind, void* data)", native_source)

    def test_missing_auxiliary_core_api_notifies_but_keeps_core_load_nonfatal(self):
        bridge = BlackBoxBridge.__new__(BlackBoxBridge)
        bridge.core_loaded = True
        bridge._active_engine = "mgba"
        bridge._core_api = None
        bridge._core_path = None
        delivered = []
        bridge.core_message_callback = lambda message, frames: delivered.append((message, frames))
        self.assertTrue(bridge._apply_pending_core_options())
        self.assertEqual(len(delivered), 1)
        self.assertIn("defaults", delivered[0][0])
        self.assertGreater(delivered[0][1], 0)

    def test_bios_candidate_respects_requested_priority_not_walk_order(self):
        with tempfile.TemporaryDirectory(prefix="bbemu-bios-priority-") as temp:
            root = Path(temp)
            # Put SGB1 in the alphabetically earlier folder; SGB2 must still win.
            (root / "a-folder").mkdir()
            (root / "z-folder").mkdir()
            sgb1 = root / "a-folder" / "SGB1.sfc"
            sgb2 = root / "z-folder" / "SGB2.sfc"
            sgb1.write_bytes(b"sgb1")
            sgb2.write_bytes(b"sgb2")
            bridge = BlackBoxBridge.__new__(BlackBoxBridge)
            bridge.bios_dir = str(root)
            self.assertEqual(
                Path(BlackBoxBridge._find_bios_candidate(bridge, ("SGB2.sfc", "SGB1.sfc"))),
                sgb2,
            )
            self.assertEqual(
                Path(BlackBoxBridge._find_bios_candidate(bridge, ("SGB1.sfc", "SGB2.sfc"))),
                sgb1,
            )

    def test_widget_lifecycle_and_video_surface_state(self):
        path = ROOT / "gui/main_window.py"
        source = _read_source_path(path)
        tree = ast.parse(source, filename=str(path))
        video_path = ROOT / "gui/video_widgets.py"
        video_source = video_path.read_text(encoding="utf-8-sig")
        video_tree = ast.parse(video_source, filename=str(video_path))
        classes = {n.name: n for n in video_tree.body if isinstance(n, ast.ClassDef)}
        main_classes = {n.name: n for n in tree.body if isinstance(n, ast.ClassDef)}
        qt_methods = {n.name for n in classes["EmulatorQtWidget"].body if isinstance(n, ast.FunctionDef)}
        gl_methods = {n.name for n in classes["EmulatorOpenGLWidget"].body if isinstance(n, ast.FunctionDef)}
        self.assertNotIn("initializeGL", qt_methods, "plain QWidget must not own the QOpenGLWidget lifecycle hook")
        self.assertIn("initializeGL", gl_methods, "actual QOpenGLWidget must retain its context initialization hook")
        replace = next(n for n in main_classes["MainWindow"].body
                       if isinstance(n, ast.FunctionDef) and n.name == "_replace_video_surface")
        replace_source = "\n".join(source.splitlines()[replace.lineno - 1:replace.end_lineno])
        self.assertIn('("overscan_core_managed", new.set_overscan_core_managed, False)', replace_source)

    def test_partial_sega_cd_bios_logs_region_caveat_without_rejecting_partial_set(self):
        source = (ROOT / "gui" / "bridge.py").read_text(encoding="utf-8-sig")
        tree = ast.parse(source)
        bridge_class = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "BlackBoxBridge")
        method = next(n for n in bridge_class.body
                      if isinstance(n, ast.FunctionDef) and n.name == "_prepare_sega_cd_bios_impl")
        method_source = "\n".join(source.splitlines()[method.lineno - 1:method.end_lineno])
        self.assertIn("Partial Sega CD BIOS set", method_source)
        self.assertIn("selected disc requires a missing regional BIOS", method_source)
        self.assertIn("return True", method_source)

    def test_python_environment_preserves_native_printf_style_core_logger(self):
        bridge = BlackBoxBridge.__new__(BlackBoxBridge)
        export = FakeNativeExport()
        bridge.wrapper = SimpleNamespace(populate_core_log_interface=export)
        bridge._build_core_options_environment()
        output = ctypes.c_void_p()
        data = ctypes.cast(ctypes.byref(output), ctypes.c_void_p)
        accepted = bridge._core_env_callback(
            bridge.RETRO_ENVIRONMENT_GET_LOG_INTERFACE, data
        )
        self.assertTrue(accepted)
        self.assertEqual(output.value, 0x12345678)
        self.assertEqual(export.calls, 1)
        self.assertEqual(export.argtypes, [ctypes.c_void_p])
        self.assertIs(export.restype, ctypes.c_bool)

        # Legacy DLLs without the trampoline are handled gracefully and don't crash.
        legacy = BlackBoxBridge.__new__(BlackBoxBridge)
        legacy.wrapper = SimpleNamespace()
        legacy._build_core_options_environment()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertFalse(legacy._core_env_callback(legacy.RETRO_ENVIRONMENT_GET_LOG_INTERFACE, data))

        c_source = (ROOT / "bridge.c").read_text(encoding="utf-8-sig")
        self.assertIn("bool populate_core_log_interface(void* data)", c_source)
        self.assertIn("cb.log = core_log_cb;", c_source)

    def test_genesis_audio_label_remains_editable_as_saved_core_preference(self):
        source = read_settings_source(ROOT, encoding="utf-8-sig")
        tree = ast.parse(source)
        settings = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "SettingsPanel")
        method = next(n for n in settings.body
                      if isinstance(n, ast.FunctionDef) and n.name == "_update_nestopia_controls")
        method_source = "\n".join(source.splitlines()[method.lineno - 1:method.end_lineno])
        self.assertIn("self.audio_fm_psg_balance_label.setEnabled(True)", method_source)
        self.assertNotIn("self.audio_fm_psg_balance_label.setEnabled(genesis_enabled)", method_source)

    def test_discard_stream_reports_no_file_descriptor(self):
        path = ROOT / "main.py"
        tree = ast.parse(_read_source_path(path), filename=str(path))
        stream_class = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "_DiscardTextStream")
        module = ast.fix_missing_locations(ast.Module(body=[stream_class], type_ignores=[]))
        namespace = {}
        exec(compile(module, str(path) + "#stream-test", "exec"), namespace)
        stream = namespace["_DiscardTextStream"]()
        self.assertEqual(stream.write("abc"), 3)
        self.assertFalse(stream.isatty())
        with self.assertRaises(OSError):
            stream.fileno()

    def test_stick_settings_releases_triggers_and_stick_sources(self):
        path = ROOT / "gui" / "main_window.py"
        source = _read_source_path(path)
        tree = ast.parse(source, filename=str(path))
        main_class = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "MainWindow")
        wanted = {"_controller_profile_retro_id", "_controller_action_for_token",
                  "_send_controller_action", "_apply_stick_settings"}
        methods = [n for n in main_class.body if isinstance(n, ast.FunctionDef) and n.name in wanted]
        self.assertEqual({n.name for n in methods}, wanted)
        harness_class = ast.ClassDef(name="Harness", bases=[], keywords=[], body=methods, decorator_list=[])
        module = ast.fix_missing_locations(ast.Module(body=[harness_class], type_ignores=[]))
        namespace = {
            "CONTROLLER_RETRO_ACTION_IDS": CONTROLLER_RETRO_ACTION_IDS,
            "CONTROLLER_SUPPORTED_ACTIONS": CONTROLLER_SUPPORTED_ACTIONS,
        }
        exec(compile(module, str(path) + "#stick-settings-review-test", "exec"), namespace)
        harness = namespace["Harness"]()
        harness._controller_runtime_engine = "genesis"
        harness.controller_bindings = {0: {"LT": "X", "LSTICK_RIGHT": "RIGHT"}}
        harness.bridge = FakeBridgeOutput()
        l_id = CONTROLLER_RETRO_ACTION_IDS["genesis"]["X"]
        right_id = CONTROLLER_RETRO_ACTION_IDS["genesis"]["RIGHT"]
        harness._controller_held_inputs = {0: {"LT": ("X", l_id), "LSTICK_RIGHT": ("RIGHT", right_id)}, 1: {}}
        harness.controller_axis_states = {0: {4: {"LT"}, 2: {"LSTICK_RIGHT"}}}
        harness.stick_states = {0: {"up": False, "down": False, "left": False, "right": True}}
        harness.AXIS_DEADZONE = 12000
        harness.STICK_SENSITIVITY = 100
        harness._apply_stick_settings(14000, 110)
        self.assertEqual(set(harness.bridge.events), {(l_id, False, 0), (right_id, False, 0)})
        self.assertFalse(harness._controller_held_inputs[0])
        self.assertFalse(harness.controller_axis_states)
        self.assertFalse(harness.stick_states)


    def test_library_folder_drop_defers_scan_until_after_qt_drop_event(self):
        source = read_main_window_source(ROOT, encoding="utf-8-sig")
        tree = ast.parse(source, filename="gui/main_window.py")
        main_class = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "MainWindow")
        methods = {n.name: n for n in main_class.body if isinstance(n, ast.FunctionDef)}
        self.assertIn("self._queue_library_folders_from_drop", source)
        queue_source = ast.get_source_segment(source, methods["_queue_library_folders_from_drop"]) or ""
        self.assertIn("QTimer.singleShot(", queue_source)
        self.assertIn("self.add_library_folders_from_drop(pending)", queue_source)
        self.assertNotIn("self.refresh_library(", queue_source)
        self.assertIn("self.library_folders.folders_dropped.connect(self._queue_library_folders_from_drop)", source)
        self.assertIn("self.refresh_library()", ast.get_source_segment(source, methods["add_library_folders_from_drop"]) or "")

    def test_library_batch_render_suppresses_repaints_and_restores_state(self):
        path = ROOT / "gui" / "main_window.py"
        source = _read_source_path(path)
        tree = ast.parse(source, filename=str(path))
        main_class = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "MainWindow")
        methods = {n.name: n for n in main_class.body if isinstance(n, ast.FunctionDef)}
        method_source = ast.get_source_segment(source, methods["_render_library_entries"]) or ""
        batch_source = ast.get_source_segment(source, methods["_begin_library_scan_render"]) or ""
        finish_source = ast.get_source_segment(source, methods["_finish_library_scan_render"]) or ""
        self.assertIn("self._begin_library_scan_render(", method_source)
        self.assertIn("updates_were_enabled = (", batch_source)
        self.assertIn("self.library_games.updatesEnabled()", batch_source)
        self.assertIn("self.library_games.setUpdatesEnabled(False)", batch_source)
        self.assertIn("finally:", finish_source)
        self.assertIn("self.library_games.setUpdatesEnabled(True)", finish_source)
        self.assertIn("self.library_games.viewport().update()", finish_source)
        self.assertIn("self.library_games.signalsBlocked()", batch_source)
        self.assertIn('self.library_games.blockSignals(bool(state.get("signals_were_blocked", False)))', finish_source)

    def test_native_build_gate_always_rebuilds_bridge_for_implementation_changes(self):
        source = (ROOT / "build_blackbox_exe.bat").read_text(encoding="utf-8-sig")
        self.assertIn("tools\\check_native_bridge_exports.py", source)
        self.assertIn("Native bridge is rebuilt unconditionally so implementation changes are not hidden by an unchanged export set", source)
        self.assertIn("tools\\rebuild_native_bridge.py", source)
        self.assertIn("if errorlevel 1 goto :bridge_auto_rebuild", source)
        self.assertIn("goto :bridge_auto_rebuild", source)
        self.assertIn("goto :bridge_recheck_failed", source)
        self.assertNotIn("[WARNING] Packaging uses cores\\bridge_wrapper.dll as-is", source)
        preflight = (ROOT / "tools" / "release_preflight.py").read_text(encoding="utf-8-sig")
        self.assertIn("EXPECTED_BRIDGE_EXPORTS = 51", preflight)
        self.assertIn('"get_audio_output_device_count"', preflight)
        self.assertIn('"get_audio_output_device_name"', preflight)
        self.assertIn('"set_audio_output_device"', preflight)
        self.assertIn('"populate_core_log_interface"', preflight)
        for export_name in (
            "set_core_controller_port_device", "set_mouse_state_player",
            "set_pointer_state_player", "set_lightgun_state_player",
            "set_analog_state_player", "core_cheat_api_available",
            "core_cheat_reset", "core_cheat_set",
        ):
            self.assertIn(f'"{export_name}"', preflight)


if __name__ == "__main__":
    unittest.main(verbosity=2)
