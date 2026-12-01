#!/usr/bin/env python3
"""Regression checks for remaining low-risk audit fixes in TEST 9."""
from __future__ import annotations
import ast
import ctypes as real_ctypes
import os
import tempfile
from pathlib import Path
from types import SimpleNamespace

from source_helpers import read_main_window_source

ROOT = Path(__file__).resolve().parents[1]
MAIN_SOURCE = read_main_window_source(ROOT, encoding="utf-8-sig")
BRIDGE_SOURCE = (ROOT / "gui" / "bridge.py").read_text(encoding="utf-8-sig")
ARCHIVE_SOURCE = (ROOT / "gui" / "main_window_archive.py").read_text(encoding="utf-8-sig")


def check(ok, message):
    if not ok:
        raise AssertionError(message)
    print("PASS:", message)

# Archive cleanup reuses the bridge's more cautious PID-liveness implementation.
archive_tree = ast.parse(ARCHIVE_SOURCE)
archive_class = next(n for n in archive_tree.body if isinstance(n, ast.ClassDef) and n.name == "MainWindowArchiveMixin")
archive_methods = {n.name: n for n in archive_class.body if isinstance(n, ast.FunctionDef)}
pid_method = archive_methods["_archive_temp_pid_is_alive"]
pid_src = "\n".join(ARCHIVE_SOURCE.splitlines()[pid_method.lineno - 1:pid_method.end_lineno])
check("BlackBoxBridge._pid_is_alive(pid)" in pid_src and "kernel32.OpenProcess" not in pid_src,
      "archive cleanup shares the bridge PID-liveness decision")
bridge_tree = ast.parse(BRIDGE_SOURCE)
bridge_class = next(n for n in bridge_tree.body if isinstance(n, ast.ClassDef) and n.name == "BlackBoxBridge")
bridge_methods = {n.name: n for n in bridge_class.body if isinstance(n, ast.FunctionDef)}
bridge_pid = bridge_methods["_pid_is_alive"]
bridge_pid_src = "\n".join(BRIDGE_SOURCE.splitlines()[bridge_pid.lineno - 1:bridge_pid.end_lineno])
check("ctypes.get_last_error() != ERROR_INVALID_PARAMETER" in bridge_pid_src
      and "WAIT_OBJECT_0" in bridge_pid_src and "return True" in bridge_pid_src,
      "PID checks distinguish missing processes from access-denied/unknown states")

# Execute the exact helper with a fake Win32 API to cover the liveness branches.
pid_cls = ast.ClassDef(name="PidHarness", bases=[], keywords=[], body=[bridge_pid], decorator_list=[])
pid_module = ast.fix_missing_locations(ast.Module(body=[pid_cls], type_ignores=[]))
pid_ns = {"ctypes": None, "os": SimpleNamespace(name="nt", getpid=lambda: 999999)}
exec(compile(pid_module, "pid_liveness_test", "exec"), pid_ns)
PidHarness = pid_ns["PidHarness"]
class FakeFunction:
    def __init__(self, fn): self.fn = fn
    def __call__(self, *args): return self.fn(*args)
class FakeKernel32:
    def __init__(self, handle, wait_result=0, close_result=True):
        self.OpenProcess = FakeFunction(lambda *args: handle)
        self.WaitForSingleObject = FakeFunction(lambda *args: wait_result)
        self.CloseHandle = FakeFunction(lambda *args: close_result)
def pid_probe(handle, error=0, wait_result=0):
    kernel = FakeKernel32(handle, wait_result)
    fake_ctypes = SimpleNamespace(
        WinDLL=lambda *args, **kwargs: kernel,
        get_last_error=lambda: error,
        c_uint32=real_ctypes.c_uint32, c_bool=real_ctypes.c_bool, c_void_p=real_ctypes.c_void_p,
    )
    pid_ns["ctypes"] = fake_ctypes
    return PidHarness._pid_is_alive(4321)
check(pid_probe(None, error=87) is False,
      "a missing Windows PID is recognized from ERROR_INVALID_PARAMETER")
check(pid_probe(None, error=5) is True,
      "access-denied Windows process handles are treated conservatively as possibly alive")
check(pid_probe(123, wait_result=0x00000102) is True and pid_probe(123, wait_result=0) is False,
      "WaitForSingleObject distinguishes live from exited process handles")

# Resolve the core finder method alone: only declared package core folders are valid.
find_method = bridge_methods["_find_core_path"]
cls = ast.ClassDef(name="Harness", bases=[], keywords=[], body=[find_method], decorator_list=[])
module = ast.fix_missing_locations(ast.Module(body=[cls], type_ignores=[]))
namespace = {
    "os": os,
    "canonical_engine": lambda engine: engine,
    "ENGINE_CORE_FILES": {"genesis": "genesis_plus_gx_libretro.dll"},
}
exec(compile(module, "core_path_test", "exec"), namespace)
Harness = namespace["Harness"]
with tempfile.TemporaryDirectory(prefix="bb-core-path-check-") as temp:
    root = Path(temp)
    resources = root / "resources"
    base = root / "base"
    (resources / "cores").mkdir(parents=True)
    (base / "cores").mkdir(parents=True)
    h = Harness()
    h.resource_dir, h.base_dir = str(resources), str(base)
    nested = resources / ".bb_runtime" / "shadow"
    nested.mkdir(parents=True)
    fake = nested / "genesis_plus_gx_libretro.dll"
    fake.write_bytes(b"not-a-core")
    check(h._find_core_path("genesis") is None,
          "core discovery rejects matching DLL names in arbitrary nested resource folders")
    expected = resources / "cores" / "genesis_plus_gx_libretro.dll"
    expected.write_bytes(b"MZ-test")
    check(h._find_core_path("genesis") == str(expected.resolve()),
          "core discovery accepts the declared resource_dir/cores path")

# Runtime stderr capture is now explicitly placed in the project's private staging root.
extract_method = archive_methods["_extract_archive_impl"]
extract_src = "\n".join(ARCHIVE_SOURCE.splitlines()[extract_method.lineno - 1:extract_method.end_lineno])
check('tempfile.TemporaryFile(mode="w+b", dir=stderr_root)' in extract_src
      and 'getattr(self.bridge, "runtime_temp_dir"' in extract_src,
      "7z diagnostic capture stays inside .bb_runtime instead of OS TEMP")

print("TEST 9 remaining-audit checks passed")
