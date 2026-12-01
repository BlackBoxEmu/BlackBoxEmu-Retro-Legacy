#!/usr/bin/env python3
"""Targeted regression checks for the audited frame, Qt, archive and native-memory fixes."""
from pathlib import Path
import ast
import ctypes
import sys
import textwrap

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "gui/main_window.py").read_text(encoding="utf-8-sig")
FRAME = (ROOT / "gui/main_window_frame_loop.py").read_text(encoding="utf-8-sig")
VIDEO = (ROOT / "gui/main_window_video.py").read_text(encoding="utf-8-sig")
LIBRARY = (ROOT / "gui/main_window_library.py").read_text(encoding="utf-8-sig")
CONTROLLER = (ROOT / "gui/main_window_library_controller.py").read_text(encoding="utf-8-sig")
ARCHIVE = (ROOT / "gui/main_window_archive.py").read_text(encoding="utf-8-sig")
BRIDGE_C = (ROOT / "bridge.c").read_text(encoding="utf-8-sig")


def method_source(source, class_name, method_name):
    tree = ast.parse(source)
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == class_name)
    fn = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == method_name)
    return ast.get_source_segment(source, fn) or ""


def check(condition, message):
    if not condition:
        raise AssertionError(message)
    print("PASS:", message)


main_init = method_source(MAIN, "MainWindow", "__init__")
check("self._drop_retry_scheduled = False" in main_init,
      "the real MainWindow initializes the drop retry flag before any event can use it")

paced = method_source(FRAME, "MainWindowFrameLoopMixin", "_paced_frame")
check("except Exception as exc:" in paced
      and "self._next_frame_time = time.perf_counter() + period" in paced
      and "self._arm_render_timer()" in paced
      and "self._frame_profile_finish_tick(tick_started, frame_executed=False" in paced,
      "frame errors are logged, frame deadline is advanced, and the timer is rearmed")
poll_start = paced.index("self._poll_controller_live_input_state()")
update_start = paced.index("self.update_frame()")
check(poll_start < update_start and "[Input] controller poll error:" in paced
      and paced.index("except Exception as exc:", poll_start) < update_start,
      "controller polling failures are isolated and do not skip the due emulation frame")

exit_fullscreen = method_source(VIDEO, "MainWindowVideoMixin", "exit_immersive_fullscreen")
check("QApplication.sendPostedEvents(None, QEvent.LayoutRequest)" in exit_fullscreen
      and "QApplication.processEvents()" not in exit_fullscreen
      and "from PyQt5.QtCore import Qt, QTimer, QEvent" in VIDEO,
      "fullscreen exit dispatches layout requests without entering a nested user-input event pump")

badge_reader = next(n for n in ast.parse(LIBRARY).body
                    if isinstance(n, ast.FunctionDef) and n.name == "_archive_member_names_for_badge_path")
badge_reader_src = ast.get_source_segment(LIBRARY, badge_reader) or ""
check("timeout=10.0" in badge_reader_src and "off-thread" in badge_reader_src,
      "7z member listing has a relaxed timeout only on the worker-side badge path")

finish_load = method_source(CONTROLLER, "MainWindowLibraryMixin", "_on_library_game_load_finished")
check('if self._game_load_timer_state.get("sram") and hasattr(self, "_sram_timer")' in finish_load
      and finish_load.index('if self._game_load_timer_state.get("sram")') < finish_load.index('self._game_load_timer_state = {}'),
      "SRAM autosave timer is restored to its recorded pre-load active state")

process_drop = method_source(ARCHIVE, "MainWindowArchiveMixin", "_process_next_drop")
process_drop_retry = method_source(ARCHIVE, "MainWindowArchiveMixin", "_on_drop_retry_timeout")
check('if not getattr(self, "_drop_retry_scheduled", False):' in process_drop
      and 'self._drop_retry_scheduled = True' in process_drop
      and 'QTimer.singleShot(100, self._on_drop_retry_timeout)' in process_drop
      and process_drop_retry.index('self._drop_retry_scheduled = False') < process_drop_retry.index('self._process_next_drop()'),
      "drag/drop retry flag is coalesced on scheduling and cleared only when its timer callback fires")

# Run the actual method with Qt timer/application stubs. A load longer than
# one 100 ms retry must not strand the following drop batch.
class _FakeTimer:
    pending = []

    @classmethod
    def singleShot(cls, delay, callback):
        cls.pending.append((delay, callback))

    @classmethod
    def run_next(cls):
        delay, callback = cls.pending.pop(0)
        callback()
        return delay


class _FakeApplication:
    @staticmethod
    def setOverrideCursor(_cursor):
        pass

    @staticmethod
    def restoreOverrideCursor():
        pass


class _DropQueueHarness:
    def __init__(self):
        self._closing = False
        self._drop_processing = False
        # Deliberately omit _drop_retry_scheduled to verify first-use safety.
        self._drop_queue = [["first.rom"], ["second.rom"]]
        self._game_load_busy = True
        self.processed = []

    def _handle_dropped_paths(self, paths):
        self.processed.append(paths)
        self._game_load_busy = True

    def set_status(self, *_args):
        pass


_fake_globals = {"QTimer": _FakeTimer, "QApplication": _FakeApplication,
                 "Qt": type("_Qt", (), {"WaitCursor": object()})}
_fake_class_source = ("class _DropQueueHarnessWithMethod:\n"
                      + textwrap.indent(process_drop + "\n\n" + process_drop_retry, "    ") + "\n")
exec(compile(_fake_class_source, "<drop-queue-regression>", "exec"), _fake_globals)
_drop_harness = _DropQueueHarness()
_drop_harness._process_next_drop = _fake_globals["_DropQueueHarnessWithMethod"]._process_next_drop.__get__(
    _drop_harness, _DropQueueHarness
)
_drop_harness._on_drop_retry_timeout = _fake_globals["_DropQueueHarnessWithMethod"]._on_drop_retry_timeout.__get__(
    _drop_harness, _DropQueueHarness
)
_FakeTimer.pending.clear()
_drop_harness._process_next_drop()
check(_drop_harness._drop_queue == [["first.rom"], ["second.rom"]] and len(_FakeTimer.pending) == 1
      and getattr(_drop_harness, "_drop_retry_scheduled", False),
      "first busy drop safely initializes retry state, preserves queued paths and schedules one retry")
_drop_harness._drop_queue.append(["third.rom"])
_drop_harness._process_next_drop()  # another drop arrives while the timer is pending
check(len(_FakeTimer.pending) == 1 and _drop_harness._drop_retry_scheduled,
      "new drops during a pending retry do not create duplicate timers")
_FakeTimer.run_next()  # still busy: callback must schedule the next retry
check(_drop_harness._drop_queue == [["first.rom"], ["second.rom"], ["third.rom"]]
      and len(_FakeTimer.pending) == 1 and _drop_harness._drop_retry_scheduled,
      "a retry firing during a long load schedules its successor instead of stalling")
_drop_harness._game_load_busy = False
_FakeTimer.run_next()  # first batch begins a simulated asynchronous game load
check(_drop_harness.processed == [["first.rom"]] and _drop_harness._drop_queue == [["second.rom"], ["third.rom"]],
      "first batch is consumed exactly once once the load clears")
_FakeTimer.run_next()  # zero-delay pump sees the first batch's new load
check(_drop_harness._drop_queue == [["second.rom"], ["third.rom"]] and len(_FakeTimer.pending) == 1,
      "second batch remains queued while first batch's load is in progress")
_drop_harness._game_load_busy = False
_FakeTimer.run_next()
check(_drop_harness.processed == [["first.rom"], ["second.rom"]] and _drop_harness._drop_queue == [["third.rom"]],
      "second batch resumes after load completion without loss or duplication")
_FakeTimer.run_next()  # third batch was queued while the second load started
check(_drop_harness._drop_queue == [["third.rom"]] and len(_FakeTimer.pending) == 1,
      "third batch stays queued until the second game's asynchronous load finishes")
_drop_harness._game_load_busy = False
_FakeTimer.run_next()
check(_drop_harness.processed == [["first.rom"], ["second.rom"], ["third.rom"]] and not _drop_harness._drop_queue,
      "all queued batches eventually resume in order without loss or duplication")

special_start = BRIDGE_C.index("bool unload_game_for_special_subsystem(void)")
special_end = BRIDGE_C.index("bool mark_special_subsystem_loaded(void)", special_start)
special = BRIDGE_C[special_start:special_end]
check(special.index("retro_unload_game_ptr();") < special.index("free(rom_memory);") < special.index("return true;"),
      "bootstrap ROM storage is freed only after the core unload callback returns")

load_start = BRIDGE_C.index("bool load_rom_file(const char* path)")
load_end = BRIDGE_C.index("static unsigned audio_mode_to_frames", load_start)
load = BRIDGE_C[load_start:load_end]
load_pos = load.index("rom_loaded = retro_load_game_ptr(&info);")
commit_pos = load.index("rom_memory = new_memory;")
check(load_pos < commit_pos and "if (rom_loaded)" in load[load_pos:commit_pos]
      and "else if (new_memory)" in load[commit_pos:],
      "ROM memory ownership is committed only after retro_load_game reports success")

check("_library_tree_signature" not in CONTROLLER and "import hashlib" not in CONTROLLER,
      "unused synchronous library-tree signature duplicate is removed in favor of LibraryScanThread")

# Обычные ROM загружаются без индикатора, а распаковка ZIP/RAR/7Z передаёт
# прогресс через очередь сигналов рабочего потока. Состояние контроллера по-прежнему
# опрашивается только на нужном кадре эмуляции, а не при каждом пробуждении таймера.
load_start_method = method_source(CONTROLLER, "MainWindowLibraryMixin", "_start_library_game_load")
check('archive_ext = os.path.splitext(str(source_path))[1].casefold()' in load_start_method
      and 'archive_source = archive_ext in (".zip", ".rar", ".7z")' in load_start_method
      and 'archive_size_bytes >= MIN_ARCHIVE_PROGRESS_BYTES' in load_start_method
      and 'if show_archive_progress:' in load_start_method
      and "worker.progress_changed.connect(self._on_game_load_progress)" in load_start_method
      and "worker.progress_pulse.connect(self._on_game_load_progress_pulse)" in load_start_method
      and "progress_callback=self._report_archive_progress" in LIBRARY
      and "progress_callback=lambda _percent: None" not in LIBRARY,
      "only large archive loads expose percentage/pulse progress; small archives and plain ROM launches stay visually quiet")


# Verify the actual environment callback against libretro.h's GET_VARIABLE
# return contract, rather than relying only on text-pattern assertions.
sys.path.insert(0, str(ROOT))
from gui.bridge import BlackBoxBridge

_variable_bridge = BlackBoxBridge.__new__(BlackBoxBridge)
_variable_bridge._core_option_values = {"known_option": "known-value"}
_variable_bridge._core_option_bytes = {}
_variable_bridge._core_options_dirty = False
_variable_bridge._build_core_options_environment()
_variable_env = _variable_bridge._core_env_callback
_variable_type = _variable_bridge._RetroVariable

check(bool(_variable_env(_variable_bridge.RETRO_ENVIRONMENT_GET_VARIABLE, None)),
      "GET_VARIABLE with NULL data reports that the environment command is supported")

_null_key = _variable_type()
_null_key.key = None
_null_key.value = b"stale"
check(bool(_variable_env(_variable_bridge.RETRO_ENVIRONMENT_GET_VARIABLE, ctypes.byref(_null_key)))
      and _null_key.value is None,
      "GET_VARIABLE with a NULL key succeeds and explicitly clears the output value")

_unknown_key = _variable_type()
_unknown_key.key = b"unknown_option"
_unknown_key.value = b"stale"
check(bool(_variable_env(_variable_bridge.RETRO_ENVIRONMENT_GET_VARIABLE, ctypes.byref(_unknown_key)))
      and _unknown_key.value is None,
      "GET_VARIABLE for an unregistered key succeeds with a NULL value per libretro.h")

_known_key = _variable_type()
_known_key.key = b"known_option"
_known_key.value = None
check(bool(_variable_env(_variable_bridge.RETRO_ENVIRONMENT_GET_VARIABLE, ctypes.byref(_known_key)))
      and _known_key.value == b"known-value",
      "GET_VARIABLE returns the frontend value for a registered option")
_cached_option_bytes = _variable_bridge._core_option_bytes["known_option"]
_known_key_again = _variable_type()
_known_key_again.key = b"known_option"
_known_key_again.value = None
check(bool(_variable_env(_variable_bridge.RETRO_ENVIRONMENT_GET_VARIABLE, ctypes.byref(_known_key_again)))
      and _variable_bridge._core_option_bytes["known_option"] is _cached_option_bytes,
      "Repeated GET_VARIABLE calls retain the backing bytes object while the value is unchanged")

_bitmask_supported = ctypes.c_bool(False)
check(bool(_variable_env(_variable_bridge.RETRO_ENVIRONMENT_GET_INPUT_BITMASKS | 0x10000,
                         ctypes.byref(_bitmask_supported))) and _bitmask_supported.value,
      "Experimental GET_INPUT_BITMASKS has its marker masked and reports JOYPAD_MASK support")

C_SOURCE = (ROOT / "bridge.c").read_text(encoding="utf-8-sig")
check("cmd &= ~RETRO_ENVIRONMENT_EXPERIMENTAL;" in C_SOURCE
      and "if (data) { *(bool*)data = true; return true; }" in C_SOURCE,
      "Native libretro callback masks experimental command flags and writes the bitmask-support result")

POPUP = (ROOT / "gui/settings_widgets.py").read_text(encoding="utf-8-sig")
check("idx < 0 or idx >= self.owner.count()" in POPUP
      and "self.owner.itemText(idx) != item.text()" in POPUP,
      "Stale combo popup rows are closed rather than selecting an invalid or mismatched item")

MAIN_STYLE = (ROOT / "gui/main_window.py").read_text(encoding="utf-8-sig")
MAIN_STYLES = (ROOT / "gui/main_window_styles.py").read_text(encoding="utf-8-sig")
settings_style_method = method_source(MAIN_STYLE, "MainWindow", "_apply_settings_tab_styles")
settings_cache_method = method_source(MAIN_STYLE, "MainWindow", "_settings_stylesheet_for_tab")
settings_builder = MAIN_STYLES.split("def build_settings_page_stylesheet(", 1)[1].split("def build_settings_page_static_stylesheet(", 1)[0]
check("desired_qss = self._settings_stylesheet_for_tab(tab_index)" in settings_style_method
      and "page.setStyleSheet(desired_qss)" in settings_style_method
      and "cache_key = (theme, index)" in settings_cache_method
      and "build_settings_page_stylesheet(index, theme)" in settings_cache_method
      and "GAMEPAD_SELECTION_QSS + page_qss" in settings_builder
      and "_STATIC_ROOT_STYLESHEET" in MAIN_STYLES
      and "_tag_theme_selectors(THEME_TEAL, \"TEAL\")" in MAIN_STYLES,
      "Settings pages use cached palette-specific QSS and synchronous visible-page V4 theme switches")

PANEL = (ROOT / "gui/settings_panel.py").read_text(encoding="utf-8-sig")
check("class _AudioOutputDeviceRefreshThread(QThread)" in PANEL
      and "worker.devices_ready.connect(self._apply_audio_output_devices)" in PANEL
      and "names = bridge.get_audio_output_devices()" in PANEL
      and "_wait_for_audio_output_device_refresh" in PANEL,
      "SDL/WASAPI device enumeration runs off the GUI thread and is joined before native bridge teardown")

# A saved non-string VSync mode is already type-checked in SettingsStore._sanitize;
# disk-swap failure also already attempts to close the tray before returning.
SETTINGS = (ROOT / "gui/settings_store.py").read_text(encoding="utf-8-sig")
BRIDGE = (ROOT / "gui/bridge.py").read_text(encoding="utf-8-sig")
check('if not isinstance(value, str):' in SETTINGS and 'data[key] = self.defaults[key]' in SETTINGS,
      "Malformed non-string settings values, including vsync_mode, are sanitized before choice membership checks")
check('if not self.disk_set_image_index(index):' in BRIDGE
      and 'if not self.disk_set_eject_state(False):' in BRIDGE
      and 'Disk-swap recovery failed' in BRIDGE
      and 'Disk-swap insert failed' in BRIDGE,
      "Disk-swap failures attempt tray recovery and log when the recovery/insert operation fails")

print("Audit contract regression checks: all checks passed")
