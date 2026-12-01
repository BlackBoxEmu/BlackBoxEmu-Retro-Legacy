#!/usr/bin/env python3
"""Verify opt-in Qt event-loop stall diagnostics without changing normal runtime."""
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

def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)

init_timer = ast.get_source_segment(source, methods["init_timer"]) or ""
heartbeat = ast.get_source_segment(source, methods["_frame_profile_ui_heartbeat"]) or ""
finish = ast.get_source_segment(source, methods["_frame_profile_finish_tick"]) or ""
event_filter = ast.get_source_segment(source, methods["eventFilter"]) or ""

require("if self._frame_profile_enabled:" in init_timer and "setInterval(10)" in init_timer and "_frame_profile_ui_heartbeat" in init_timer,
        "UI heartbeat must be created only for opt-in profiling")
require('"ui_gap_ms"' in heartbeat and "_frame_profile_ui_stalls_16ms" in heartbeat and "_frame_profile_ui_stalls_33ms" in heartbeat,
        "UI heartbeat must measure event-loop gaps and count 16.7/33.3 ms stalls")
require("ui_gap_ms={:.2f}/{:.2f}" in finish and "ui_gaps_gt16ms={}" in finish and "ui_gaps_gt25ms={}" in finish and "ui_gaps_gt33ms={}" in finish,
        "Profiling output must contain UI event-loop gap averages/maxima and stall counts")
require("event_type == QEvent.MouseMove" in event_filter and "_frame_profile_mouse_moves += 1" in event_filter,
        "Profiling output must count delivered mouse moves without altering normal event handling")
require("self._ui_profile_timer.stop()" in source, "UI heartbeat timer must stop at shutdown")
require("BLACKBOXEMU_FRAME_PROFILE" in (ROOT / "main.py").read_text(encoding="utf-8-sig")
        and "[PERF] window=" in source,
        "Opt-in performance profiling remains available without a separate launcher/document")
print("PASS: opt-in UI heartbeat, mouse event counter, stall thresholds and shutdown guard")
