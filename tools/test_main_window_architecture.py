#!/usr/bin/env python3
"""Architecture guards for the MainWindow responsibility split."""
from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GUI = ROOT / "gui"
MAIN_PATH = GUI / "main_window.py"
MAIN_SOURCE = MAIN_PATH.read_text(encoding="utf-8-sig")
MAIN_TREE = ast.parse(MAIN_SOURCE, filename=str(MAIN_PATH))
MAIN_CLASS = next(node for node in MAIN_TREE.body if isinstance(node, ast.ClassDef) and node.name == "MainWindow")
MAIN_METHODS = {
    node.name: node for node in MAIN_CLASS.body
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
}


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)
    print(f"PASS: {message}")


check(len(MAIN_SOURCE.splitlines()) < 3300,
      f"main_window.py remains within the 3300-line facade budget ({len(MAIN_SOURCE.splitlines())} lines)")
check(len(MAIN_METHODS) < 115,
      f"MainWindow's directly owned method count is bounded ({len(MAIN_METHODS)} methods)")

bases = [ast.unparse(base) for base in MAIN_CLASS.bases]
required_bases = {
    "MainWindowUIMixin", "MainWindowStylesMixin", "MainWindowInputMixin", "MainWindowArchiveMixin",
    "MainWindowLibraryMixin", "MainWindowDiagnosticsMixin", "MainWindowVideoMixin",
    "MainWindowFrameLoopMixin", "MainWindowSavesMixin",
}
check(required_bases.issubset(set(bases)),
      "MainWindow composes the UI, styles, input, archive, Library, diagnostics, video, frame-loop and saves modules")

imports = {
    alias.name.split(".")[-1] if alias.asname is None else alias.asname
    for node in MAIN_TREE.body if isinstance(node, ast.ImportFrom)
    for alias in node.names
}
check(required_bases.issubset(imports),
      "Every mixin in MainWindow's class bases is imported by main_window.py")
check("ALL_CONTENT_EXTENSIONS" in imports,
      "MainWindow imports ALL_CONTENT_EXTENSIONS used by the drag-and-drop event handler")

responsibilities = {
    "main_window_ui.py": {"init_ui"},
    "main_window_styles.py": {"apply_styles", "_apply_styles_staged"},
    "main_window_video.py": {"apply_runtime_settings"},
    "main_window_frame_loop.py": {"update_frame"},
    "main_window_diagnostics.py": {"show_licenses_dialog"},
    "main_window_library_controller.py": {"launch_library_item", "_start_library_game_load", "_on_library_game_load_finished"},
    "main_window_saves.py": {"_load_state_slot", "_start_state_operation", "_finish_state_operation"},
}
for filename, expected in responsibilities.items():
    path = GUI / filename
    source = path.read_text(encoding="utf-8-sig")
    tree = ast.parse(source, filename=str(path))
    actual = {
        method.name
        for node in tree.body if isinstance(node, ast.ClassDef) and node.name.endswith("Mixin")
        for method in node.body if isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    check(expected.issubset(actual),
          f"{filename} owns {', '.join(sorted(expected))}")

for method_name in (
    "init_ui", "apply_runtime_settings", "update_frame", "show_licenses_dialog",
    "launch_library_item", "_start_library_game_load", "_load_state_slot",
):
    check(method_name not in MAIN_METHODS,
          f"{method_name} implementation is not back in main_window.py")

saves_path = GUI / "main_window_saves.py"
saves_source = saves_path.read_text(encoding="utf-8-sig")
saves_tree = ast.parse(saves_source, filename=str(saves_path))
saves_class = next(node for node in saves_tree.body if isinstance(node, ast.ClassDef) and node.name == "MainWindowSavesMixin")
load_method = next(node for node in saves_class.body if isinstance(node, ast.FunctionDef) and node.name == "_load_state_slot")
load_source = ast.get_source_segment(saves_source, load_method) or ""
check("_start_library_game_load(" in load_source and "state_slot=int(slot)" in load_source
      and "_extract_archive(" not in load_source and "bridge.load_rom(" not in load_source,
      "Library save source resolution stays asynchronous; Load State does no archive extraction/core loading in the GUI handler")

worker_path = GUI / "main_window_library.py"
worker_source = worker_path.read_text(encoding="utf-8-sig")
worker_tree = ast.parse(worker_source, filename=str(worker_path))
worker_class = next(node for node in worker_tree.body if isinstance(node, ast.ClassDef) and node.name == "LibraryGameLoadThread")
worker_run = next(node for node in worker_class.body if isinstance(node, ast.FunctionDef) and node.name == "run")
worker_run_source = ast.get_source_segment(worker_source, worker_run) or ""
check("_extract_archive_impl(" in worker_run_source and "bridge.load_rom(" in worker_run_source,
      "The background Library worker owns archive extraction and bridge.load_rom")
check("getattr(self.bridge, \"rom_loaded\", False)" in worker_run_source,
      "Current-ROM reuse requires the core to report a loaded ROM")

print("MainWindow architecture checks complete: all passed")
