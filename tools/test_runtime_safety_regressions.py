#!/usr/bin/env python3
"""Regression tests for confirmed subprocess-pipe and modal-input issues."""
from __future__ import annotations
import ast
import os
import shutil
import subprocess
import sys
import tempfile
import time
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch
from pathlib import Path

from source_helpers import read_main_window_source

ROOT = Path(__file__).resolve().parents[1]
SOURCE_PATH = ROOT / "gui" / "main_window.py"
SOURCE = read_main_window_source(ROOT, encoding="utf-8-sig")
TREE = ast.parse(SOURCE, filename=str(SOURCE_PATH))
MAIN = next(n for n in TREE.body if isinstance(n, ast.ClassDef) and n.name == "MainWindow")
METHODS = {n.name: n for n in MAIN.body if isinstance(n, ast.FunctionDef)}
ARCHIVE_PATH = ROOT / "gui" / "main_window_archive.py"
ARCHIVE_SOURCE = ARCHIVE_PATH.read_text(encoding="utf-8-sig")
ARCHIVE_TREE = ast.parse(ARCHIVE_SOURCE, filename=str(ARCHIVE_PATH))
ARCHIVE_CLASS = next(n for n in ARCHIVE_TREE.body if isinstance(n, ast.ClassDef) and n.name == "MainWindowArchiveMixin")
ARCHIVE_METHODS = {n.name: n for n in ARCHIVE_CLASS.body if isinstance(n, ast.FunctionDef)}


def check(condition, message):
    if not condition:
        raise AssertionError(message)
    print("PASS:", message)


# The polled 7za child must not send stderr to an unread PIPE.
extract = ARCHIVE_METHODS["_extract_archive_impl"]
extract_source = "\n".join(ARCHIVE_SOURCE.splitlines()[extract.lineno - 1:extract.end_lineno])
check('with tempfile.TemporaryFile(mode="w+b", dir=stderr_root) as stderr_capture' in extract_source
      and 'os.makedirs(stderr_root, exist_ok=True)' in extract_source,
      "7z polling captures stderr in a project-local runtime temporary file")
check("stderr=stderr_capture" in extract_source and "_, stderr_data = proc.communicate()" not in extract_source,
      "polled 7z process has no unread stderr pipe and retains error diagnostics")

# Runtime archive staging is project-owned and has to be removed after the
# final active archive directory is deleted. bridge.close() runs first during
# shutdown, so the second empty-root attempt belongs in this method.
cleanup_source = "\n".join(ARCHIVE_SOURCE.splitlines()[ARCHIVE_METHODS["_cleanup_active_archive_temp"].lineno - 1:
                                  ARCHIVE_METHODS["_cleanup_active_archive_temp"].end_lineno])
check("_remove_empty_runtime_temp_dir" in cleanup_source
      and cleanup_source.index("_remove_owned_archive_temp_dir(self._active_archive_temp_dir)")
      < cleanup_source.index("remove_empty_runtime_root()"),
      "archive-owned runtime temp root is removed after its last extracted child is deleted")
check('name.startswith(f"bbemu_archive_{os.getpid()}_")' in cleanup_source
      and "never a" in "\n".join(ARCHIVE_SOURCE.splitlines()[
          ARCHIVE_METHODS["_remove_owned_archive_temp_dir"].lineno - 1:
          ARCHIVE_METHODS["_remove_owned_archive_temp_dir"].end_lineno])
      and "cleanup target here" in "\n".join(ARCHIVE_SOURCE.splitlines()[
          ARCHIVE_METHODS["_remove_owned_archive_temp_dir"].lineno - 1:
          ARCHIVE_METHODS["_remove_owned_archive_temp_dir"].end_lineno]),
      "shutdown sweeps failed extractions owned by this PID without touching other process or user paths")

# Exercise the exact TemporaryFile capture strategy with output far beyond a
# typical anonymous pipe buffer. The child should exit without back-pressure.
with tempfile.TemporaryFile(mode="w+b") as capture:
    proc = subprocess.Popen(
        [sys.executable, "-c", "import sys; sys.stderr.write('E' * 1048576)"],
        stdout=subprocess.DEVNULL,
        stderr=capture,
    )
    deadline = time.monotonic() + 5.0
    while proc.poll() is None and time.monotonic() < deadline:
        time.sleep(0.01)
    if proc.poll() is None:
        proc.kill()
        proc.wait(timeout=2)
        raise AssertionError("child blocked while writing large stderr output")
    capture.seek(0, 2)
    check(proc.returncode == 0 and capture.tell() == 1048576,
          "stderr capture completes with 1 MiB diagnostic output")

# Verify the modal progress-dialog path releases tracked controller actions and
# resets the cached stick/axis edges before it starts filtering SDL events.
busy = METHODS["_begin_busy_indicator"]
keyboard_release = METHODS["_release_keyboard_inputs"]
release = METHODS["_release_controller_inputs"]
# Confirm release/reset happens only on the first (outermost) busy-dialog start,
# after the existing-dialog branch returns and before the modal dialog is created.
body = busy.body
existing_dialog_if = next(n for n in body if isinstance(n, ast.If))
check(any(isinstance(n, ast.Return) for n in ast.walk(existing_dialog_if)),
      "nested busy-dialog calls keep their existing early-return behavior")
busy_source = "\n".join(SOURCE.splitlines()[busy.lineno - 1:busy.end_lineno])
check("self._release_keyboard_inputs()" in busy_source
      and "self._release_controller_inputs()" in busy_source
      and busy_source.index("self._release_keyboard_inputs()") < busy_source.index("self._release_controller_inputs()")
      and busy_source.index("self._release_controller_inputs()") < busy_source.index("BusyProgressDialog(self"),
      "opening the busy dialog releases keyboard and gamepad inputs before it appears")
check('for direction in ("up", "down", "left", "right")' in busy_source
      and 'axis_states.clear()' in busy_source,
      "busy-dialog startup resets cached stick and analog-axis edge state")

# Isolate the exact methods for a behavior test without constructing the full GUI.
class_def = ast.ClassDef(name="Harness", bases=[], keywords=[], body=[keyboard_release, release, busy], decorator_list=[])
module = ast.fix_missing_locations(ast.Module(body=[class_def], type_ignores=[]))
compiled = compile(module, str(SOURCE_PATH) + "#busy-input-test", "exec")

class Point:
    def __sub__(self, other):
        return self

class Rect:
    def center(self):
        return Point()

class Frame:
    def center(self):
        return Point()

class FakeDialog:
    def __init__(self, parent, label, theme, language):
        self._label = label
        self.position = None
    def labelText(self): return self._label
    def setLabelText(self, value): self._label = value
    def move(self, pos): self.position = pos
    def rect(self): return Rect()
    def setValue(self, value): pass

class Bridge:
    def __init__(self): self.events = []
    def send_button_event(self, retro_id, pressed, player):
        self.events.append((int(retro_id), bool(pressed), int(player)))

namespace = {"BusyProgressDialog": FakeDialog, "time": time}
exec(compiled, namespace)
Harness = namespace["Harness"]
h = Harness()
h.current_lang = "EN"
h.current_theme = "TEAL"
h._busy_dialog = None
h._busy_depth = 0
h._busy_label_stack = []
h._busy_started_at = 0.0
h._busy_show_at = 0.14
h._busy_next_pulse = 0.0
h._busy_progress_value = 0
h._busy_progress_determinate = False
h.bridge = Bridge()
h._keyboard_held_inputs = {0: {"SC:1E": ("B", 9)}, 1: {}}
h._controller_held_inputs = {0: {"A": ("FIRE", 1), "LSTICK_RIGHT": ("RIGHT", 7)}, 1: {}}
h.stick_states = {0: {"up": False, "down": False, "left": False, "right": True}}
h.controller_axis_states = {0: {2: {"RSTICK_RIGHT"}}}
h._pump_busy_indicator = lambda **kwargs: None
h.frameGeometry = lambda: Frame()
h._begin_busy_indicator("Working")
check(h.bridge.events == [(9, False, 0), (1, False, 0), (7, False, 0)],
      "beginning a busy operation releases held keyboard and controller actions")
check(not h._keyboard_held_inputs[0], "busy-dialog startup clears held keyboard sources")
check(not h._controller_held_inputs[0] and not any(h.stick_states[0].values())
      and not h.controller_axis_states,
      "beginning a busy operation clears digital and axis edge state")
# Runtime diagnostics must confirm project-local scratch cleanup without adding
# log noise in ordinary launches; WinRAR/system temporary directories are never targets.
BRIDGE_SOURCE = (ROOT / "gui" / "bridge.py").read_text(encoding="utf-8-sig")
remove_empty = BRIDGE_SOURCE[BRIDGE_SOURCE.index("    def _remove_empty_runtime_temp_dir("):BRIDGE_SOURCE.index("    def _ensure_writable_base_dir(")]
check('os.environ.get("BLACKBOXEMU_DIAGNOSTICS", "").strip() == "1"' in remove_empty
      and '[Runtime] Temporary cleanup complete: .bb_runtime removed' in remove_empty
      and 'Temporary cleanup waiting for owned archive extraction cleanup' in remove_empty,
      "diagnostic runs report when only owned archive staging remains and confirm .bb_runtime removal after cleanup")

# Exercise the actual cleanup helper without importing Qt/SDL or touching any
# path outside a fresh test-owned temporary directory.
bridge_tree = ast.parse(BRIDGE_SOURCE, filename="gui/bridge.py")
bridge_class = next(node for node in bridge_tree.body if isinstance(node, ast.ClassDef) and node.name == "BlackBoxBridge")
cleanup_node = next(node for node in bridge_class.body if isinstance(node, ast.FunctionDef) and node.name == "_remove_empty_runtime_temp_dir")
harness_class = ast.ClassDef(name="CleanupHarness", bases=[], keywords=[], body=[cleanup_node], decorator_list=[])
harness_module = ast.fix_missing_locations(ast.Module(body=[harness_class], type_ignores=[]))
harness_ns = {"os": os}
exec(compile(harness_module, "runtime_cleanup_test", "exec"), harness_ns)
CleanupHarness = harness_ns["CleanupHarness"]
CleanupHarness._mark_directory_hidden = lambda self, path: setattr(self, "hidden_path", path)

with tempfile.TemporaryDirectory(prefix="bbemu-runtime-cleanup-") as parent:
    runtime_root = Path(parent) / ".bb_runtime"
    runtime_root.mkdir()
    harness = CleanupHarness()
    harness.runtime_temp_dir = str(runtime_root)
    output = StringIO()
    with patch.dict(os.environ, {"BLACKBOXEMU_DIAGNOSTICS": "1"}), redirect_stdout(output):
        harness._remove_empty_runtime_temp_dir()
    check(not runtime_root.exists() and "Temporary cleanup complete: .bb_runtime removed" in output.getvalue(),
          "successful diagnostic shutdown confirms removal of an empty project .bb_runtime")

with tempfile.TemporaryDirectory(prefix="bbemu-runtime-cleanup-") as parent:
    runtime_root = Path(parent) / ".bb_runtime"
    runtime_root.mkdir()
    own_archive = runtime_root / f"bbemu_archive_{os.getpid()}_test"
    own_archive.mkdir()
    harness = CleanupHarness()
    harness.runtime_temp_dir = str(runtime_root)
    output = StringIO()
    with patch.dict(os.environ, {"BLACKBOXEMU_DIAGNOSTICS": "1"}), redirect_stdout(output):
        harness._remove_empty_runtime_temp_dir()
    check(runtime_root.exists() and own_archive.exists()
          and "waiting for owned archive extraction cleanup" in output.getvalue(),
          "cleanup defers only while the current process owns an archive staging child")
    shutil.rmtree(own_archive)
    output = StringIO()
    with patch.dict(os.environ, {"BLACKBOXEMU_DIAGNOSTICS": "1"}), redirect_stdout(output):
        harness._remove_empty_runtime_temp_dir()
    check(not runtime_root.exists() and "Temporary cleanup complete: .bb_runtime removed" in output.getvalue(),
          "diagnostic cleanup verifies root removal after the last owned archive child is removed")

# The final atexit pass may remove this process' own extraction roots only
# after close() has released the native core and wrapper DLL. During normal
# runtime, the same helper must continue to preserve current/live PID folders.
cleanup_orphans = next(
    n for n in bridge_class.body
    if isinstance(n, ast.FunctionDef) and n.name == "_cleanup_orphaned_archive_roots"
)
cleanup_atexit = next(
    n for n in bridge_class.body
    if isinstance(n, ast.FunctionDef) and n.name == "_cleanup_runtime_temp_roots_at_exit"
)
cleanup_retry = next(
    n for n in bridge_class.body
    if isinstance(n, ast.FunctionDef) and n.name == "_rmtree_retry"
)
reparse_check = next(
    n for n in bridge_class.body
    if isinstance(n, ast.FunctionDef) and n.name == "_is_reparse_or_link"
)
cleanup_orphan_source = "\n".join(BRIDGE_SOURCE.splitlines()[cleanup_orphans.lineno - 1:cleanup_orphans.end_lineno])
cleanup_atexit_source = "\n".join(BRIDGE_SOURCE.splitlines()[cleanup_atexit.lineno - 1:cleanup_atexit.end_lineno])
check("include_current_pid=False" in cleanup_orphan_source
      and "cls._is_reparse_or_link(path)" in cleanup_orphan_source
      and "os.path.dirname(path) != temp_root" in cleanup_orphan_source,
      "archive cleanup preserves current PID by default and refuses links or non-child paths")
check("resources_closed" in cleanup_atexit_source
      and "include_current_pid=True" in cleanup_atexit_source
      and "attempts=40, delay=0.15" in cleanup_atexit_source,
      "atexit retries current-process archive cleanup only after native resources are released")

atexit_harness_class = ast.ClassDef(
    name="AtexitCleanupHarness", bases=[], keywords=[],
    body=[cleanup_atexit], decorator_list=[]
)
atexit_module = ast.fix_missing_locations(ast.Module(body=[atexit_harness_class], type_ignores=[]))
atexit_ns = {}
exec(compile(atexit_module, "archive_atexit_cleanup_test", "exec"), atexit_ns)
AtexitCleanupHarness = atexit_ns["AtexitCleanupHarness"]

for closed, expected_include_current in ((True, True), (False, False)):
    harness = AtexitCleanupHarness()
    harness._closed = closed
    harness.rom_loaded = not closed
    harness.core_loaded = not closed
    harness.wrapper = None if closed else object()
    harness.runtime_temp_dir = ".bb_runtime-test"
    calls = []
    harness._cleanup_runtime_temp_roots = lambda: calls.append(("runtime",))
    harness._cleanup_orphaned_unicode_stage_roots = lambda root: calls.append(("unicode", root))
    harness._cleanup_orphaned_archive_roots = lambda *args, **kwargs: calls.append(("archive", args, kwargs))
    harness._remove_empty_runtime_temp_dir = lambda: calls.append(("empty",))
    harness._cleanup_runtime_temp_roots_at_exit()
    archive_call = next(call for call in calls if call[0] == "archive")
    check(bool(archive_call[2].get("include_current_pid", False)) is expected_include_current,
          "atexit includes own-PID archive roots exactly when bridge resources are closed")
    if closed:
        check(archive_call[2].get("attempts") == 40 and archive_call[2].get("delay") == 0.15,
              "closed-runtime atexit path uses the bounded final cleanup retry")
    else:
        check(not archive_call[2], "abnormal-exit atexit path keeps current-PID archive roots protected")

cleanup_class = ast.ClassDef(
    name="ArchiveCleanupHarness", bases=[], keywords=[],
    body=[reparse_check, cleanup_retry, cleanup_orphans], decorator_list=[]
)
cleanup_module = ast.fix_missing_locations(ast.Module(body=[cleanup_class], type_ignores=[]))
cleanup_ns = {"os": os, "shutil": shutil, "stat": __import__("stat"), "time": time}
exec(compile(cleanup_module, "archive_cleanup_test", "exec"), cleanup_ns)
ArchiveCleanupHarness = cleanup_ns["ArchiveCleanupHarness"]

with tempfile.TemporaryDirectory(prefix="bbemu-archive-orphan-cleanup-") as parent:
    runtime_root = Path(parent) / ".bb_runtime"
    runtime_root.mkdir()
    own_pid = os.getpid()
    live_pid = own_pid + 2_000_000
    dead_pid = own_pid + 2_000_001
    own_root = runtime_root / f"bbemu_archive_{own_pid}_current"
    live_root = runtime_root / f"bbemu_archive_{live_pid}_live"
    dead_root = runtime_root / f"bbemu_archive_{dead_pid}_dead"
    linked_root = runtime_root / f"bbemu_archive_{dead_pid + 1}_linked"
    for directory in (own_root, live_root, dead_root, linked_root):
        directory.mkdir()
        (directory / "payload.bin").write_bytes(b"owned-test-data")
    ArchiveCleanupHarness._pid_is_alive = staticmethod(lambda pid: pid == live_pid)
    original_link_check = ArchiveCleanupHarness._is_reparse_or_link
    ArchiveCleanupHarness._is_reparse_or_link = staticmethod(
        lambda path: os.path.basename(path).endswith("_linked") or original_link_check(path)
    )

    ArchiveCleanupHarness._cleanup_orphaned_archive_roots(str(runtime_root))
    check(own_root.exists() and live_root.exists() and not dead_root.exists() and linked_root.exists(),
          "orphan sweep removes only dead-PID directories and preserves current, live, and linked roots")
    ArchiveCleanupHarness._cleanup_orphaned_archive_roots(
        str(runtime_root), include_current_pid=True, attempts=3, delay=0
    )
    check(not own_root.exists() and live_root.exists() and linked_root.exists(),
          "final shutdown sweep removes the current PID root without touching live or linked directories")

print("Runtime safety regressions: all checks passed")
