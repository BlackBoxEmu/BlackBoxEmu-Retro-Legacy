#!/usr/bin/env python3
"""Regression checks for moving frameless BlackBoxEmu dialogs by their headers."""
from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8-sig")


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)
    print("PASS:", message)


def function_source(source: str, function_name: str) -> str:
    tree = ast.parse(source)
    matches = [node for node in ast.walk(tree)
               if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
               and node.name == function_name]
    if len(matches) != 1:
        raise AssertionError(f"Expected one {function_name} function, found {len(matches)}")
    return ast.get_source_segment(source, matches[0]) or ""


def main() -> int:
    helper = read("gui/dialog_drag.py")
    helper_tree = ast.parse(helper)
    drag_filter = next(node for node in helper_tree.body
                       if isinstance(node, ast.ClassDef) and node.name == "_DialogDragFilter")
    event_filter_node = next(node for node in drag_filter.body
                             if isinstance(node, ast.FunctionDef) and node.name == "eventFilter")
    event_filter = ast.get_source_segment(helper, event_filter_node) or ""
    require("QEvent.MouseButtonPress" in event_filter and "QEvent.MouseButtonDblClick" in event_filter,
            "Drag starts only on a left-button press/double-click on an explicit handle")
    require("event.globalPos() - self._dialog.frameGeometry().topLeft()" in event_filter
            and "self._dialog.move(event.globalPos() - self._offset)" in event_filter,
            "Dialog position follows the cursor while preserving the original grab offset")
    require("QEvent.MouseButtonRelease" in event_filter and "self._offset = None" in event_filter,
            "Drag state is cleared on mouse release")
    require("widget.installEventFilter(self)" in drag_filter_source(helper),
            "Only explicitly supplied title widgets receive the drag filter")
    require("dialog._bb_dialog_drag_filter = drag_filter" in helper,
            "Drag filter lifetime is tied to the dialog")

    diagnostics = read("gui/main_window_diagnostics.py")
    system_info = function_source(diagnostics, "show_system_information")
    license_dialog = function_source(diagnostics, "show_licenses_dialog")
    require("enable_dialog_drag(dialog, title_bar, title_label)" in system_info,
            "System Information can be dragged from its title bar or title text")
    require("title_bar.mousePressEvent = _press" in license_dialog,
            "Existing License dialog drag behavior is preserved")

    tools = read("gui/main_window_libretro_tools.py")
    import_notice = function_source(tools, "_show_cheat_notice")
    require("enable_dialog_drag(dialog, title_bar, title_label)" in import_notice,
            "Cheat import/empty-code notification can be dragged from its header")
    require("def mousePressEvent(self, event)" in tools
            and "self._dialog.move(event.globalPos() - self._drag_offset)" in tools,
            "Existing Libretro Cheats and Input Devices titlebar dragging is preserved")

    shaders = read("gui/settings_shader_dialogs.py")
    info_dialog = function_source(shaders, "_show_themed_info_dialog")
    settings_dialog = function_source(shaders, "_open_shader_settings_info")
    rejected_dialog = function_source(shaders, "_show_shader_rejections_dialog")
    require("enable_dialog_drag(dialog, title_bar, title_label)" in info_dialog,
            "Themed shader information message can be dragged")
    require("enable_dialog_drag(dialog, title_bar, title_label)" in settings_dialog,
            "Shader settings dialog can be dragged")
    require("enable_dialog_drag(dialog, title_bar, title_label, icon)" in rejected_dialog,
            "Unsupported shader dialog can be dragged from its header")

    print("RESULT: frameless dialog drag checks passed")
    return 0


def drag_filter_source(source: str) -> str:
    tree = ast.parse(source)
    cls = next(node for node in tree.body
               if isinstance(node, ast.ClassDef) and node.name == "_DialogDragFilter")
    return ast.get_source_segment(source, cls) or ""


if __name__ == "__main__":
    raise SystemExit(main())
