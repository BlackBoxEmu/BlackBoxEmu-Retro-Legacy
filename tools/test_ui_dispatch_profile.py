#!/usr/bin/env python3
"""Static regression tests for opt-in slow Qt event-dispatch tracing."""
from pathlib import Path

from source_helpers import read_main_window_source

ROOT = Path(__file__).resolve().parents[1]
source = (ROOT / "main.py").read_text(encoding="utf-8-sig")

def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)

profile_gate = source.find('if os.environ.get("BLACKBOXEMU_FRAME_PROFILE", "").strip() == "1":')
class_pos = source.find("class _ProfiledQApplication(QApplication):", profile_gate)
notify_pos = source.find("def notify(self, receiver, event):", class_pos)
plain_app_pos = source.find("app = QApplication([sys.argv[0]])", profile_gate)
require(profile_gate >= 0 and class_pos > profile_gate and notify_pos > class_pos,
        "Slow event-dispatch tracing must only be selected in opt-in frame-profile mode")
require(plain_app_pos > profile_gate,
        "Normal launches must continue using the unmodified QApplication")
require("super().notify(receiver, event)" in source and "time.perf_counter()" in source,
        "Profiler must measure complete Qt notify dispatch durations")
require("_ui_notify_timing_stack" in source and "exclusive_ms={exclusive_ms:.2f}" in source
        and "depth={frame['depth']}" in source,
        "Profiler must distinguish inclusive event duration from nested Qt event delivery")
require("flush=True" not in source[source.find("def notify(self, receiver, event):"):source.find("app = _ProfiledQApplication([sys.argv[0]])")],
        "Slow-event tracing must not synchronously flush the log for every event")
require("SLOW_EVENT_THRESHOLD_MS = 8.0" in source and "SLOW_EVENT_LIMIT = 80" in source,
        "Profiler must use a useful threshold and cap console output")
for required in ("[UIEVENT] slow_dispatch_ms=", "event={event_name}", "receiver={receiver_label}", "parent={parent_label}", "interval_ms="):
    require(required in source, f"Slow event records must identify dispatch target and timing: {required}")
require("slow event trace limit reached" in source and "except Exception:\n                            pass" in source,
        "Profiler output must be rate-limited and never interfere with Qt dispatch")
require("[UIEVENT]" in source and "BLACKBOXEMU_FRAME_PROFILE" in source
        and "nested Paint/Resize" in source,
        "Source keeps the opt-in slow-event trace and its nested-dispatch explanation without a separate guide file")
print("PASS: opt-in Qt notify timing, event/widget attribution, rate limit and normal-launch isolation")

# Decode previously opaque Qt event IDs with the enum names from the pinned Qt 5.15 runtime.
# This test deliberately uses a tiny stand-in so it runs in source-audit environments
# where PyQt5 is not installed; the constants are from Qt 5.15 QEvent documentation.
import ast
from types import SimpleNamespace

profile_tree = ast.parse(source, filename="main.py")
profile_class = next(n for n in ast.walk(profile_tree) if isinstance(n, ast.ClassDef) and n.name == "_ProfiledQApplication")
event_method = next(n for n in profile_class.body if isinstance(n, ast.FunctionDef) and n.name == "_event_label")
event_method.decorator_list = []
fake_qevent = SimpleNamespace(
    DragEnter=60, DragMove=61, DragLeave=62, Drop=63, WindowDeactivate=25, FontChange=97,
    LayoutRequest=76, UpdateRequest=77, MouseButtonDblClick=4, WindowChangeInternal=215,
)
module = ast.fix_missing_locations(ast.Module(body=[event_method], type_ignores=[]))
namespace = {"QEvent": fake_qevent}
exec(compile(module, "main.py#event-label-test", "exec"), namespace)
label_event = namespace["_event_label"]
for event_id, expected in (
    (60, "DragEnter"), (61, "DragMove"), (62, "DragLeave"), (63, "Drop"),
    (25, "WindowDeactivate"), (97, "FontChange"),
    (76, "LayoutRequest"), (77, "UpdateRequest"), (4, "MouseButtonDblClick"),
    (215, "WindowChangeInternal"),
):
    actual = label_event(SimpleNamespace(type=lambda value=event_id: value))
    require(actual == expected, f"Qt event {event_id} must be reported as {expected}, got {actual}")

main_window_source = read_main_window_source(ROOT, encoding="utf-8-sig")
require('target_fps={:.3f}' in main_window_source and 'display_hz={:.2f}' in main_window_source,
        "Frame profile must log target core FPS and current display refresh rate")
require("vsync_requested={}" in main_window_source and "vsync_effective={}" in main_window_source
        and "vsync_apply_ok={}" in main_window_source and "wgl_interval={}" in main_window_source,
        "Frame profile must distinguish requested VSync, effective WGL state and setter success")
require("audio_output_hz={}" in main_window_source and "audio_queue_frames={}" in main_window_source,
        "Frame profile must log output audio rate and queue depth for A/V diagnosis")
require("_vsync_apply_attempted" in main_window_source and '"not_initialized" if not vsync_apply_attempted' in main_window_source,
        "Frame profile must not report VSync application as failed before a GL context has attempted it")
require('game_paused = bool(game_loaded and getattr(self, "game_paused", False))' in main_window_source
        and 'game_menu_open = bool(game_loaded and getattr(self, "game_menu_open", False))' in main_window_source,
        "Frame profile must not display stale pause/menu state when no ROM is loaded")
print("PASS: Qt 5.15 event IDs decode correctly; profiling correlates FPS, refresh, VSync and audio queue")

