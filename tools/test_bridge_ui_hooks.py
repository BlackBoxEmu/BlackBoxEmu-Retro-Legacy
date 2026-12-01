#!/usr/bin/env python3
"""Regression tests for optional, safely isolated bridge/UI progress hooks."""
from __future__ import annotations

import ast
import sys
from pathlib import Path

from source_helpers import read_main_window_source

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from gui.bridge import BlackBoxBridge


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def main() -> int:
    # Bypass filesystem/native initialization: hook behavior does not need Qt or DLLs.
    bridge = BlackBoxBridge.__new__(BlackBoxBridge)
    bridge.set_ui_busy_hooks()
    bridge._notify_ui_busy(True, "start")
    bridge._pulse_ui_busy()

    events: list[tuple[str, object, object]] = []
    pulses: list[str] = []

    def busy(active, message=""):
        events.append(("busy", active, message))

    def pulse():
        pulses.append("pulse")

    bridge.set_ui_busy_hooks(busy_callback=busy, pulse_callback=pulse)
    bridge._notify_ui_busy(True, "BIOS")
    bridge._pulse_ui_busy()
    bridge._notify_ui_busy(False, "")
    check(events == [("busy", True, "BIOS"), ("busy", False, "")],
          "registered busy hook receives the original active/message values")
    check(pulses == ["pulse"], "registered pulse hook is invoked once")

    def broken_busy(*_args, **_kwargs):
        raise RuntimeError("simulated frontend teardown")

    def broken_pulse():
        raise RuntimeError("simulated repaint failure")

    bridge.set_ui_busy_hooks(busy_callback=broken_busy, pulse_callback=broken_pulse)
    bridge._notify_ui_busy(True, "ignored UI failure")
    bridge._pulse_ui_busy()
    check(True, "hook exceptions do not escape into bridge/core work")

    bridge.set_ui_busy_hooks(busy_callback="not callable", pulse_callback=object())
    check(bridge.ui_busy_callback is None and bridge.ui_busy_pulse_callback is None,
          "non-callable hooks normalize to a headless no-op")

    main_source = read_main_window_source(ROOT, encoding="utf-8-sig")
    bridge_source = (ROOT / "gui" / "bridge.py").read_text(encoding="utf-8-sig")
    main_tree = ast.parse(main_source)
    main_class = next(node for node in main_tree.body
                      if isinstance(node, ast.ClassDef) and node.name == "MainWindow")
    init = next(node for node in main_class.body
                if isinstance(node, ast.FunctionDef) and node.name == "__init__")
    init_text = "\n".join(main_source.splitlines()[init.lineno - 1:init.end_lineno])
    check("self.bridge.set_ui_busy_hooks(" in init_text
          and "self.bridge.ui_busy_callback =" not in init_text
          and "self.bridge.ui_busy_pulse_callback =" not in init_text,
          "Qt host uses the explicit bridge hook-registration API")
    prepare_start = bridge_source.index("    def _prepare_sega_cd_bios(self):")
    impl_start = bridge_source.index("    def _prepare_sega_cd_bios_impl(self):", prepare_start)
    prepare_text = bridge_source[prepare_start:impl_start]
    impl_end = bridge_source.find("\n    def ", impl_start + 5)
    impl_text = bridge_source[impl_start:impl_end if impl_end >= 0 else len(bridge_source)]
    check("self._notify_ui_busy(True, \"Подготовка BIOS Sega CD…\")" in prepare_text
          and "self._notify_ui_busy(False, \"\")" in prepare_text,
          "Sega CD BIOS busy lifecycle uses guarded bridge notifications")
    check("self._pulse_ui_busy()" in impl_text
          and "getattr(self, \"ui_busy_pulse_callback\", None)" not in impl_text,
          "BIOS scanning invokes the centralized pulse adapter")
    preflight_source = (ROOT / "tools" / "release_preflight.py").read_text(encoding="utf-8-sig")
    for expected_export in (
        "get_runtime_aspect_ratio",
        "get_runtime_geometry_revision",
        "mark_special_subsystem_loaded",
        "unload_game_for_special_subsystem",
        "populate_core_log_interface",
    ):
        check(expected_export in preflight_source,
              f"the source-only prebuild audit documents expected missing export {expected_export}")
    build_script = (ROOT / "build_blackbox_exe.bat").read_text(encoding="ascii", errors="replace")
    check(":bridge_auto_rebuild" in build_script
          and "tools\\rebuild_native_bridge.py" in build_script
          and "tools\\check_native_bridge_exports.py" in build_script
          and "tools\\update_release_hashes.py" in build_script,
          "the standard ONEFILE builder automatically rebuilds the bridge, verifies exports and refreshes hashes")

    print("PASS: bridge UI hooks are explicit, optional and exception-safe")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
