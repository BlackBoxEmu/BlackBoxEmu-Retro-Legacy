#!/usr/bin/env python3
"""Regression checks for the themed empty-code notice in the cheat editor."""
from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "gui/main_window_libretro_tools.py").read_text(encoding="utf-8-sig")
TREE = ast.parse(SOURCE)


def method(class_name: str, method_name: str) -> str:
    cls = next(node for node in TREE.body
               if isinstance(node, ast.ClassDef) and node.name == class_name)
    node = next(node for node in cls.body
                if isinstance(node, ast.FunctionDef) and node.name == method_name)
    return ast.get_source_segment(SOURCE, node) or ""


def require(condition: bool, label: str) -> None:
    if not condition:
        raise AssertionError(label)
    print("[PASS]", label)


add_code = method("CheatManagerDialog", "_add_code")
notice = method("CheatManagerDialog", "_show_cheat_notice")
import_success = method("CheatManagerDialog", "_show_import_success")

require("if not code:" in add_code and "self._show_cheat_notice(" in add_code,
        "Empty cheat code is handled by the in-app notice")
require("QMessageBox.information" not in add_code,
        "Empty-code validation no longer opens a native Windows message box")
require('title=\"Пустой код\"' in add_code and 'Enter a cheat code.' in add_code,
        "Empty-code notice has Russian and English titles/messages")
require("Qt.FramelessWindowHint" in notice and "build_libretro_tools_dialog_stylesheet" not in notice,
        "Notice uses the existing custom frameless dialog shell")
require("CheatImportNoticeSurface" in notice and "CheatImportNoticeTitleBar" in notice,
        "Notice reuses BlackBoxEmu framed surface and titlebar")
require("self._tool_theme" in notice and "TEAL" in notice and "GRAPHITE" in notice and "STEEL_AQUA" in notice,
        "Notice supports all three existing application themes")
require("enable_dialog_drag(dialog, title_bar, title_label)" in notice,
        "Notice remains draggable by its branded titlebar")
require("self._show_cheat_notice(" in import_success and "Добавлено читов:" in import_success,
        "Successful .cht import keeps its existing themed success feedback")

print("RESULT: empty-code notice checks passed")
