#!/usr/bin/env python3
"""Regression checks for the V1.1.5 library/UI/controller polish layer."""
from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import stat as stat_module
import sys
import tempfile
import types
from pathlib import Path

from source_helpers import read_settings_source, read_styles_source

from source_helpers import read_main_window_source

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
MAIN = read_main_window_source(ROOT, encoding="utf-8-sig")
BRIDGE = (ROOT / "gui" / "bridge.py").read_text(encoding="utf-8-sig")
STYLES = read_styles_source(ROOT, encoding="utf-8-sig")
ARCHIVE = (ROOT / "gui" / "main_window_archive.py").read_text(encoding="utf-8-sig")
LIBRARY = (ROOT / "gui" / "main_window_library.py").read_text(encoding="utf-8-sig")
INPUT = (ROOT / "gui" / "main_window_input.py").read_text(encoding="utf-8-sig")


def check(condition: bool, label: str) -> None:
    print(("[PASS] " if condition else "[FAIL] ") + label)
    if not condition:
        raise SystemExit(1)


# Exercise actual pure VID/PID and SDL-mapping helpers without any attached hardware.
from gui.controller_hardware import (
    identify_controller,
    mapping_uses_physical_labels,
    normalize_face_button_token,
)

switch = identify_controller(0x057E, 0x2009, "fallback")
xbox = identify_controller(0x045E, 0x028E, "fallback")
unknown = identify_controller(0x1234, 0x5678, "My Controller")
check(switch["layout"] == "nintendo-label-aware" and switch["normalize_face_labels"],
      "Nintendo Switch Pro is recognized by VID/PID without probing or opening a controller twice")
check(xbox["name"] == "Xbox 360 Controller" and xbox["layout"] == "standard",
      "known Xbox hardware receives a diagnostic identity while retaining SDL standard mappings")
check(unknown["name"] == "My Controller" and unknown["layout"] == "SDL-standard",
      "unknown VID/PID safely falls back to the SDL mapping and displayed device name")
physical_mapping = "030000007e0500002009000000000000,Switch Pro,a:b1,b:b0,hint:SDL_GAMECONTROLLER_USE_BUTTON_LABELS:=1,"
check(mapping_uses_physical_labels(physical_mapping),
      "physical face-label mode activates only when SDL's resolved mapping declares the hint")
check(normalize_face_button_token("A", switch, physical_mapping) == "B"
      and normalize_face_button_token("X", switch, physical_mapping) == "Y"
      and normalize_face_button_token("A", switch, "0300,Switch Pro,a:b1,") == "A"
      and normalize_face_button_token("A", xbox, physical_mapping) == "A",
      "button labels normalize only for explicitly opted-in Switch Pro mappings; other profiles are untouched")

# Parse source and inspect targeted code paths.
tree = ast.parse(MAIN)
main_class = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "MainWindow")
methods = {node.name: node for node in main_class.body if isinstance(node, ast.FunctionDef)}

def method(name: str) -> str:
    node = methods[name]
    lines = MAIN.splitlines()
    return "\n".join(lines[node.lineno - 1:node.end_lineno])

init_ui = method("init_ui")
refresh = method("refresh_library")
scan = method("scan_library")
poll_start = INPUT.index("    def poll_sdl2_events(self):")
poll_end = INPUT.index("    def _poll_controller_live_input_state(self):", poll_start)
poll = INPUT[poll_start:poll_end]
rumble = method("_rumble_controller")
render = method("_render_library_entries")
state_finish = method("_finish_state_operation")
favorites = method("toggle_selected_library_favorite")

check("self.refresh_library(force_scan=False)" in MAIN and '"entries": list(getattr(self, "_library_entries", []))' in MAIN
      and '"scan_signature": str(getattr(self, "_library_scan_signature", "") or "")' in MAIN,
      "startup library index is persisted together with its recursive signature")
cache_result = method("_on_library_scan_completed")
scan_worker_tree = ast.parse(LIBRARY)
scan_functions = {node.name: node for node in scan_worker_tree.body if isinstance(node, ast.FunctionDef)}
scan_tree_source = ast.get_source_segment(LIBRARY, scan_functions["_scan_library_tree"]) or ""
check("stat.st_mtime_ns" in scan_tree_source and "stat.st_ctime_ns" in scan_tree_source
      and "hashlib.sha256(payload).hexdigest()" in scan_tree_source
      and "signature == self._library_scan_signature" in cache_result
      and "LibraryScanThread" in scan,
      "startup signature checks use the canonical worker scanner and reuse an unchanged cache")
check("_library_tree_signature" not in MAIN,
      "obsolete GUI-thread tree-signature duplicate is removed; LibraryScanThread owns signature computation")

# Exercise the canonical worker scanner, rather than only checking its source.
# Freeze directory timestamps to retain the historical contract that membership
# changes affect the signature even when filesystem metadata is stale.
real_stat = os.stat
def stat_with_frozen_directory_times(path, *args, **kwargs):
    result = real_stat(path, *args, **kwargs)
    if stat_module.S_ISDIR(result.st_mode):
        return types.SimpleNamespace(
            st_mode=result.st_mode, st_mtime_ns=0, st_ctime_ns=0
        )
    return result
scan_os = types.SimpleNamespace(
    path=os.path, walk=os.walk, isdir=os.path.isdir, stat=stat_with_frozen_directory_times
)
scan_namespace = {"os": scan_os, "hashlib": hashlib}
exec(compile(ast.Module(body=[scan_functions["_scan_library_tree"]], type_ignores=[]),
              "_scan_library_tree_regression.py", "exec"), scan_namespace)
scan_library_tree = scan_namespace["_scan_library_tree"]
with tempfile.TemporaryDirectory(prefix="bb-library-signature-") as temp_root:
    first_entries, first_signature = scan_library_tree([temp_root], {".nes"})
    same_entries, same_signature = scan_library_tree([temp_root], {".nes"})
    check(first_entries == same_entries and first_signature == same_signature,
          "canonical library worker produces a stable signature for an unchanged tree")
    game_path = Path(temp_root) / "first.nes"
    game_path.write_bytes(b"first payload")
    added_entries, added_signature = scan_library_tree([temp_root], {".nes"})
    check(str(game_path.resolve()) in added_entries and added_signature != first_signature,
          "library worker signature detects a new supported file even with frozen directory timestamps")
    game_path.write_bytes(b"different payload, same filename")
    content_entries, content_signature = scan_library_tree([temp_root], {".nes"})
    check(content_entries == added_entries and content_signature == added_signature,
          "library signature is intentionally path/metadata-based, not a full ROM-content hash")
    renamed_path = Path(temp_root) / "renamed.nes"
    game_path.rename(renamed_path)
    renamed_entries, renamed_signature = scan_library_tree([temp_root], {".nes"})
    check(str(renamed_path.resolve()) in renamed_entries and renamed_signature != added_signature,
          "library worker signature detects file renames")
    renamed_path.unlink()
    removed_entries, removed_signature = scan_library_tree([temp_root], {".nes"})
    check(not removed_entries and removed_signature != renamed_signature,
          "library worker signature detects file removals")
check("LibraryScanThread(" in scan and "cached_badges=badge_cache_snapshot" in scan
      and "worker.progress_changed.connect(self._on_library_scan_progress)" in scan
      and "self._library_scan_pulse_timer.start()" in scan
      and "self._pulse_library_scan" in MAIN
      and "checking_message" not in refresh,
      "recursive library scanning runs off-thread while a themed progress indicator stays responsive")
check('getattr(self, "_busy_dialog", None) is not None' in poll
      and "SDL_CONTROLLERAXISMOTION" in poll and "Hot-plug events still reconcile normally" in poll,
      "controller navigation is suppressed during busy/progress operations while hot-plug recovery remains active")
check("def _extract_archive(self" not in ARCHIVE
      and "def _extract_archive_impl(self" in ARCHIVE
      and "window._extract_archive_impl(" in LIBRARY,
      "unused synchronous archive wrapper is removed; library extraction stays in the worker path")
check("def _prepare_sega_cd_bios(self)" in BRIDGE
      and "return self._prepare_sega_cd_bios_impl()" in BRIDGE
      and "ui_busy_pulse_callback" in BRIDGE,
      "Sega CD BIOS staging reports progress while preserving the established staging implementation")
check('class BusyProgressDialog(QDialog)' in MAIN and 'self.percent_label' in MAIN
      and 'QProgressBar' in MAIN and 'self._set_busy_progress(int(value), determinate=True)' in ARCHIVE and 'report_progress(percent)' in ARCHIVE,
      "theme-aware progress surfaces show percentages and ZIP extraction reports byte-based progress")
check("def _fade_page_in" not in MAIN and "_fade_page_in(" not in MAIN,
      "page transitions remain immediate; only unrelated game-menu/toast animations are retained")
check("SDL_GameControllerRumble" in rumble and "return False" in rumble
      and state_finish.count('self._rumble_all_controllers(duration_ms=100, intensity=0x3600)') == 2,
      "rumble is best-effort and successful saves/loads use the baseline single-rumble behavior")
SETTINGS = read_settings_source(ROOT, encoding="utf-8-sig")
CONFIG_SETTINGS = (ROOT / "config" / "settings.json").read_text(encoding="utf-8")
check('"rumble_enabled": False' in SETTINGS and '"rumble_enabled": false' in CONFIG_SETTINGS and '"rumble_strength_pct": 80' in CONFIG_SETTINGS and '"rumble_duration_ms": 180' in CONFIG_SETTINGS
      and '"rumble_delay_ms":' not in SETTINGS and '"rumble_delay_ms":' not in CONFIG_SETTINGS
      and 'self.rumble_enabled = ToggleSwitch' in SETTINGS
      and 'add_rumble_slider("rumble_strength", "RumbleStrengthSlider"' in SETTINGS
      and 'add_rumble_slider("rumble_duration", "RumbleDurationSlider"' in SETTINGS
      and '"rumble_enabled": self.rumble_enabled.isChecked()' in SETTINGS
      and '"rumble_strength_pct": self.rumble_strength.value()' in SETTINGS
      and '"rumble_duration_ms": self.rumble_duration.value()' in SETTINGS
      and '_after_delay' not in rumble and 'delay_widget' not in rumble
      and 'enabled_widget.isChecked()' in rumble
      and 'motor_strength = int(round(65535 * strength_pct / 100.0))' in rumble
      and 'duration_ms = max(40, min(500, configured_duration))' in rumble,
      "Controls persists default-off toggle, strength and duration; rumble fires immediately with configured power and length")
check('self._show_toast(message)' in favorites and 'self._show_toast(message)' in state_finish
      and 'self._show_toast(message)' in method("delete_selected_state"),
      "favorites, save/load, and successful slot deletion use transient toasts")
delete_state = method("delete_selected_state")
check('self._rumble_all_controllers(duration_ms=100, intensity=0x3600)' in delete_state
      and '_trigger_interface_haptic' not in delete_state,
      "successful slot deletion uses the baseline single-rumble response")
check('self._rumble_controller(player_index, duration_ms=65, intensity=0x2400)' in poll
      and MAIN.count('self._rumble_all_controllers(duration_ms=110, intensity=0x3800)') == 1
      and MAIN.count('self._rumble_all_controllers(duration_ms=100, intensity=0x3600)') == 3
      and '_trigger_interface_haptic' not in MAIN and '_queue_interface_haptic' not in MAIN
      and 'single_pulses' not in MAIN and 'QTimer.singleShot(on_ms + gap_ms' not in MAIN,
      "successful Library launch/restore shares one baseline single-rumble path without multi-pulse patterns")
check('item.setToolTip(' not in render,
      "library hover never opens an oversized native white tooltip; ROM titles stay clipped in-row")
toast_position = method("_position_toast")
toast_show = method("_show_toast")
check('if label is None:' in toast_position and 'not label.isVisible()' not in toast_position
      and 'bounds.right() - label.width() - right_margin' in toast_position
      and 'bounds.top() + 20' in toast_position
      and 'self._position_toast()' in toast_show
      and 'label.setWordWrap(True)' in toast_show and 'fits_two_lines' in toast_show
      and 'QTimer.singleShot(0, self._position_toast)' in method("resizeEvent"),
      "toast wraps long text, elides excess after two lines, anchors top-right and repositions after resize")
check('self._show_fullscreen_status(message)' not in state_finish
      and 'self._show_fullscreen_status(message)' not in delete_state,
      "save/load/delete success uses only the new toast, not the legacy fullscreen notification")
state_error = method("_show_state_error")
menu_action = method("menu_action")
check('self.set_status("error", message, 8000, toast=True)' in state_error
      and 'self._trigger_interface_haptic' not in state_error
      and 'self.set_status("info", str(text or ""), 4000)' in menu_action,
      "state-action errors use the central typed status API and retain the toast confirmation")
check('self._rumble_controller(player_index, duration_ms=65, intensity=0x2400)' in poll
      and '_trigger_interface_haptic' not in MAIN and '_queue_interface_haptic' not in MAIN,
      "Start/Select use the baseline single-rumble path without pulse scheduling")
check("class LibraryGameDelegate(QStyledItemDelegate)" in LIBRARY
      and '("GEN",' in LIBRARY and '("SNES",' in LIBRARY and '("NES",' in LIBRARY
      and '("SCD",' in LIBRARY and '("FDS",' in LIBRARY and '("NSF",' in LIBRARY
      and 'item.setData(Qt.UserRole + 1, badge_system)' in method("_make_library_list_item")
      and 'badge_system = self._library_badge_system(path)' in method("_make_library_list_item")
      and 'self._make_library_list_item(path)' in method("_continue_library_scan_render")
      and 'if filter_key == "archive":' not in MAIN
      and 'cached = self._library_archive_badge_record(path)' in method("_library_badge_engine")
      and 'cached = self._library_archive_badge_record(path)' in method("_library_detected_badge_system")
      and 'engine_for_archive_members(names)' in LIBRARY[LIBRARY.index('def _scan_archive_badges('):LIBRARY.index('def _scan_library_tree(')]
      and 'system_for_archive_members(names)' in LIBRARY[LIBRARY.index('def _scan_archive_badges('):LIBRARY.index('def _scan_library_tree(')]
      and '_archive_member_names_for_badge_path' not in render
      and '"[" + ext.upper()' not in render,
      "library badges identify supported console families from ROM/archive members; core filter routing remains intact")
launch_method = method("launch_library_item")
launch_finished_method = method("_on_library_game_load_finished")
drop_method = method("_handle_dropped_paths")
check('self._start_library_game_load(path, source_kind="library")' in launch_method
      and 'self.set_status("success", (f"Загружена игра: {name}" if self.current_lang == "RU" else f"Loaded game: {name}"), 3000)' in launch_finished_method
      and 'self._show_toast((f"Загружена игра: {name}")' not in MAIN
      and 'self._start_library_game_load(path, source_kind="drag_drop")' in drop_method
      and 'bridge.load_rom(' not in drop_method
      and launch_finished_method.count('self._rumble_all_controllers(duration_ms=110, intensity=0x3800)') == 1,
      "Library and drag/drop launches share the asynchronous loader and typed status feedback")

# The old hidden game-surface controller/FPS labels are deleted. Only the transient
# fullscreen status notice retains the bordered overlay style.
check("ControllerStatusOverlay" not in STYLES and "FPSOverlay" not in STYLES
      and "#FullscreenStatusOverlay" in STYLES
      and 'self.controller_status_label_1' not in MAIN
      and 'self.controller_status_label_2' not in MAIN
      and 'self.fps_label = QLabel(self.screen_label)' not in MAIN,
      "dead game-surface controller/FPS overlay code is removed while transient fullscreen notice remains")

contracts = json.loads((ROOT / "config" / "libretro_contracts.json").read_text(encoding="utf-8"))
core_manifest = json.loads((ROOT / "config" / "core_manifest.json").read_text(encoding="utf-8"))
check(contracts.get("release") == "2.0"
      and all(name in core_manifest for name in ("genesis", "bsnes", "nestopia", "mgba", "bridge")),
      "release contract identifies V2.0 and retains canonical native-core hash entries")
print("V1.1.6 polish regressions: all checks passed")
