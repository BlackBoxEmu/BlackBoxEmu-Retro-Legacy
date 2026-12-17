#!/usr/bin/env python3
"""Keep directory-pickers asynchronous so user browse time is not logged as a frozen UI event."""
from __future__ import annotations
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def source(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8-sig")

def method(src: str, class_name: str, method_name: str) -> str:
    tree = ast.parse(src)
    cls = next(node for node in ast.walk(tree) if isinstance(node, ast.ClassDef) and node.name == class_name)
    fn = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == method_name)
    return ast.get_source_segment(src, fn) or ""

def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)

settings = source("gui/settings_panel.py")
main_window_library = source("gui/main_window_library_controller.py")
for path in (ROOT / "gui").rglob("*.py"):
    text = path.read_text(encoding="utf-8-sig")
    require("QFileDialog.getExistingDirectory" not in text,
            f"{path.relative_to(ROOT)} must not use blocking getExistingDirectory() in a click handler")

bios_open = method(settings, "SettingsPanel", "_choose_bios_folder")
bios_finish = method(settings, "SettingsPanel", "_finish_bios_folder_dialog")
require("QFileDialog(self)" in bios_open and "dialog.open()" in bios_open
        and "dialog.accepted.connect" in bios_open and "dialog.rejected.connect" in bios_open,
        "BIOS picker must use asynchronous QFileDialog.open()")
require("dialog.selectedFiles()" in bios_finish and "self._set_bios_path_widget(path)" in bios_finish,
        "BIOS selection must retain path validation, scan and setting updates after dialog acceptance")

path_open = method(settings, "SettingsPanel", "_browse_path")
path_finish = method(settings, "SettingsPanel", "_finish_browse_path")
require("dialog.open()" in path_open and "dialog.accepted.connect" in path_open
        and "dialog.rejected.connect" in path_open,
        "Generic settings path picker must return to Qt's event loop immediately")
require("path_edit.setText(os.path.abspath(str(selected[0])))" in path_finish,
        "Generic path picker must preserve absolute path selection")

library_open = method(main_window_library, "MainWindowLibraryMixin", "add_library_folder")
library_finish = method(main_window_library, "MainWindowLibraryMixin", "_finish_add_library_folder_dialog")
require("dialog.open()" in library_open and "dialog.accepted.connect" in library_open
        and "dialog.rejected.connect" in library_open,
        "Library folder picker must be asynchronous")
require("self.refresh_library()" in library_finish and "self._save_library_config()" in library_finish,
        "Library folder selection must retain save-and-rescan behavior")
print("PASS: BIOS, Settings-path and Library directory pickers are non-blocking at click dispatch")
