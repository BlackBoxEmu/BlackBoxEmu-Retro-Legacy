#!/usr/bin/env python3
"""Regression coverage for UI-thread disk I/O and library list rebuild stalls."""
from __future__ import annotations

import ast
import json
import os
import threading
import tempfile
from unittest.mock import patch
from pathlib import Path

from source_helpers import read_main_window_source

ROOT = Path(__file__).resolve().parents[1]
SOURCE_PATH = ROOT / "gui" / "main_window.py"
SOURCE = read_main_window_source(ROOT, encoding="utf-8-sig")
TREE = ast.parse(SOURCE, filename=str(SOURCE_PATH))
VIDEO_PATH = ROOT / "gui" / "video_widgets.py"
VIDEO_SOURCE = VIDEO_PATH.read_text(encoding="utf-8-sig")
VIDEO_TREE = ast.parse(VIDEO_SOURCE, filename=str(VIDEO_PATH))
LIBRARY_PATH = ROOT / "gui" / "main_window_library.py"
LIBRARY_SOURCE = LIBRARY_PATH.read_text(encoding="utf-8-sig")
LIBRARY_TREE = ast.parse(LIBRARY_SOURCE, filename=str(LIBRARY_PATH))
MAIN = next(node for node in TREE.body if isinstance(node, ast.ClassDef) and node.name == "MainWindow")
METHODS = {node.name: node for node in MAIN.body if isinstance(node, ast.FunctionDef)}


def method(name: str) -> str:
    return ast.get_source_segment(SOURCE, METHODS[name]) or ""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)
    print(f"[PASS] {message}")


queue_node = next(node for node in LIBRARY_TREE.body if isinstance(node, ast.ClassDef) and node.name == "LibraryConfigSaveQueue")
queue_source = ast.get_source_segment(LIBRARY_SOURCE, queue_node) or ""
save_source = method("_save_library_config")
flush_source = method("_flush_library_config_saves")

require("threading.Thread(" in queue_source and "daemon=True" in queue_source,
        "Library config serialization runs on a background writer")
require("json.dump(payload" in queue_source and "fh.flush()" in queue_source
        and "os.fsync(fh.fileno())" in queue_source and "os.replace(tmp, path)" in queue_source,
        "Background config writer retains flushed, atomic persistence")
require("writer.submit(self._library_config_path, payload)" in save_source
        and "open(" not in save_source and "os.fsync(" not in save_source and "os.replace(" not in save_source,
        "Favorite/folder actions queue a snapshot without synchronous disk writes")
require("writer.flush()" in flush_source and "self._flush_library_config_saves()" in method("closeEvent"),
        "Pending config snapshots are flushed on shutdown")

render = method("_render_library_entries")
begin_render = method("_begin_library_scan_render")
step_render = method("_continue_library_scan_render")
finish_render = method("_finish_library_scan_render")
require("scan_result=False" in render and "self._begin_library_scan_render" in render
        and "self.library_games.addItem" not in render and "for path in visible" not in render,
        "Filter and favourite changes use asynchronous batched rendering")
require('start + int(state["batch_size"])' in step_render
        and "QTimer.singleShot(1, lambda token=generation: self._continue_library_scan_render(token))" in step_render
        and 'state.get("scan_result", False)' in step_render,
        "Rows are added in bounded timer-driven batches and scan progress stays scan-only")
require('"scan_result": bool(scan_result)' in begin_render
        and 'previous_state.get("selected_key", "")' in begin_render
        and 'if scan_result:' in finish_render
        and 'self._update_library_count_label(state.get("visible", []))' in finish_render,
        "Shared batch renderer preserves scan-specific cleanup and reuses visible counts")

badge = method("_library_archive_badge_record")
completion = method("_on_library_scan_completed")
require("os.stat(" not in badge and "os.path.isfile(" not in completion
        and "cached == list(entries)" in completion,
        "Archive badges and scan cache validation no longer stat cached ROMs from the UI thread")

# Library game launch must not perform archive extraction, core initialization,
# or shader program compilation inside the UI thread's double-click dispatch.
load_worker = next(node for node in LIBRARY_TREE.body if isinstance(node, ast.ClassDef) and node.name == "LibraryGameLoadThread")
load_worker_source = ast.get_source_segment(LIBRARY_SOURCE, load_worker) or ""
launch = method("launch_library_item")
start_load = method("_start_library_game_load")
finish_load = method("_on_library_game_load_finished")
gl_widget = next(node for node in VIDEO_TREE.body if isinstance(node, ast.ClassDef) and node.name == "EmulatorOpenGLWidget")
init_gl_node = next(node for node in gl_widget.body if isinstance(node, ast.FunctionDef) and node.name == "initializeGL")
init_gl = ast.get_source_segment(VIDEO_SOURCE, init_gl_node) or ""
require('_start_library_game_load(path, source_kind="library")' in launch
        and "_extract_archive(" not in launch and "bridge.load_rom(" not in launch,
        "Library double-click dispatch queues work without extracting archives or loading the core")
require("window._extract_archive_impl(" in load_worker_source
        and "self.bridge.load_rom(self.rom_path)" in load_worker_source
        and "progress_callback=self._report_archive_progress" in load_worker_source
        and "pulse_callback=self._report_archive_pulse" in load_worker_source
        and "progress_changed = pyqtSignal(int)" in load_worker_source
        and "progress_pulse = pyqtSignal()" in load_worker_source,
        "Archive extraction relays throttled progress through worker signals without cross-thread QWidget calls")
require('"render_timer", "_sram_timer", "_controller_rescan_timer", "_fps_update_timer"' in start_load
        and "worker.start()" in start_load
        and "worker.finished.connect(self._on_library_game_load_finished)" in start_load,
        "Core-touching timers are stopped before worker load and restored through its completion signal")
require('archive_ext = os.path.splitext(str(source_path))[1].casefold()' in start_load
        and 'archive_source = archive_ext in (".zip", ".rar", ".7z")' in start_load
        and 'archive_size_bytes >= MIN_ARCHIVE_PROGRESS_BYTES' in start_load
        and 'if show_archive_progress:' in start_load
        and 'self._begin_busy_indicator(progress_message, display_mode="status")' in start_load
        and "progress_timer.start()" in start_load
        and "QTimer.singleShot(160, self._ensure_game_load_progress_visible)" in start_load
        and '_game_load_progress_has_percent = bool(show_archive_progress and archive_ext == ".zip")' in start_load
        and "worker.progress_changed.connect(self._on_game_load_progress)" in start_load
        and "worker.progress_pulse.connect(self._on_game_load_progress_pulse)" in start_load
        and "self._finish_game_load_progress_indicator()" in finish_load,
        "Only archives at or above the size threshold open the temporary status-bar percentage; small archives and plain ROM launches remain quiet")
require('if self._game_load_timer_state.get("sram") and hasattr(self, "_sram_timer")' in finish_load
        and 'self._sram_timer.start(15000)' in finish_load,
        "Game-load completion restores the SRAM timer only when it was active before the load")
require("self._bridge_busy_requested.emit(active, message)" in method("_bridge_busy_callback")
        and "self._bridge_pulse_requested.emit()" in method("_bridge_busy_pulse_callback"),
        "Busy/progress hooks from the native-load worker are marshalled to Qt's UI thread")
require('self.rom_loaded = bool(getattr(self.bridge, "rom_loaded", False))' in load_worker_source
        and '"_game_load_previous_paused"' in finish_load
        and "if self.is_rom_loaded else True" in finish_load,
        "Failed launches preserve a still-loaded previous game and restore its prior pause state")
require('if self._shader_program is None:' in init_gl and "self._ensure_shader_program()" in init_gl,
        "Persisted shader compilation/linking is prewarmed in initializeGL, not on the first game click")

# OpenGL replacements must be born under their final parent. A temporary
# top-level widget followed by layout reparenting creates a costly Qt 5.15
# WindowChangeInternal event and can stall the first renderer toggle.
create_surface = method("_create_video_surface")
replace_surface = method("_replace_video_surface")
require("widget = cls(parent)" in create_surface
        and "self._create_video_surface(use_opengl, old.parentWidget())" in replace_surface
        and "self.screen_label = self._create_video_surface(False, game_page)" in SOURCE,
        "Video surfaces are constructed with their final page parent to avoid synchronous WGL window-change initialization")

# Execute the real queue class extracted from the project source to verify that
# successive updates never lose the newest snapshot and the temporary file is removed.
module = ast.Module(
    body=[ast.Import(names=[ast.alias(name="os"), ast.alias(name="json"), ast.alias(name="threading")]), queue_node],
    type_ignores=[],
)
ast.fix_missing_locations(module)
namespace = {"__name__": "library_config_queue_test"}
exec(compile(module, str(LIBRARY_PATH), "exec"), namespace)
queue_type = namespace["LibraryConfigSaveQueue"]
with tempfile.TemporaryDirectory(prefix="bbemu-lib-config-queue-") as temp:
    target = Path(temp) / "config" / "library.json"
    writer = queue_type()
    # This is a concurrency/atomic-replace regression test, not a benchmark of
    # the host filesystem's durability barrier. Keep fsync present in the source
    # contract check above, but mock the OS call here so constrained overlay filesystems
    # cannot leave the entire serial regression runner blocked in an uninterruptible IO wait.
    with patch("os.fsync", return_value=None):
        for index in range(20):
            writer.submit(str(target), {"revision": index, "folders": [str(index)], "favorites": []})
        writer.flush()
    saved = json.loads(target.read_text(encoding="utf-8"))
    require(saved["revision"] == 19 and saved["folders"] == ["19"],
            "Coalesced background writes persist the newest library configuration snapshot")
    require(not Path(str(target) + ".tmp").exists(),
            "Normal queue completion leaves no library config temporary file")

print("Library UI latency regression checks: 18 passed, 0 failed")
