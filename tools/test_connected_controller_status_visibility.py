# -*- coding: utf-8 -*-
"""Regression tests for connection-driven player badges in windowed/fullscreen UI."""
from __future__ import annotations

import ast
from pathlib import Path
from types import MethodType, SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "gui" / "status_bar.py").read_text(encoding="utf-8-sig")
TREE = ast.parse(SOURCE)


def extract_method(name):
    for node in ast.walk(TREE):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            namespace = {}
            module = ast.Module(body=[node], type_ignores=[])
            exec(compile(ast.fix_missing_locations(module), "gui/status_bar.py", "exec"), namespace)
            return namespace[name]
    raise AssertionError(f"Method not found: {name}")


class FakeLabel:
    def __init__(self):
        self.visible = True
        self.text = ""
        self.tooltip = ""
        self.accessible_name = ""

    def setVisible(self, visible):
        self.visible = bool(visible)

    def setText(self, value):
        self.text = value

    def setToolTip(self, value):
        self.tooltip = value

    def setAccessibleName(self, value):
        self.accessible_name = value


def make_status_bar_state():
    status = SimpleNamespace(
        _controller_indicators_enabled=True,
        _controller_connected={"controller": False, "controller_2": False},
        _badge_state={},
        badges={key: FakeLabel() for key in (
            "bios", "audio", "controller", "controller_2", "shader", "vsync"
        )},
        _theme="TEAL",
    )
    status._sync_controller_indicator_visibility = MethodType(
        extract_method("_sync_controller_indicator_visibility"), status
    )
    status._paint_badge = lambda *_args: None
    return status


sync = extract_method("_sync_controller_indicator_visibility")
set_enabled = extract_method("set_controller_indicators_enabled")
update_badges = extract_method("update_badges")
move_indicators = extract_method("move_game_indicators_to_overlay")


def run():
    status = make_status_bar_state()
    status._sync_controller_indicator_visibility()
    assert not status.badges["controller"].visible
    assert not status.badges["controller_2"].visible

    # Only Player 1 connected: Player 1 is shown, Player 2 remains absent.
    update_badges(status, None, False, False, {}, False, True, False)
    assert status.badges["controller"].visible
    assert not status.badges["controller_2"].visible

    # A second physical pad appears: both badges become visible.
    update_badges(status, None, False, False, {}, False, True, True)
    assert status.badges["controller"].visible
    assert status.badges["controller_2"].visible

    # Disconnecting Player 1 hides only its badge; Player 2 is independent.
    update_badges(status, None, False, False, {}, False, False, True)
    assert not status.badges["controller"].visible
    assert status.badges["controller_2"].visible

    # User preference still hides both, and restoring it only reveals connected pads.
    set_enabled(status, False)
    assert not status.badges["controller"].visible
    assert not status.badges["controller_2"].visible
    set_enabled(status, True)
    assert not status.badges["controller"].visible
    assert status.badges["controller_2"].visible

    # A full disconnect leaves neither status area showing controller glyphs.
    update_badges(status, None, False, False, {}, False, False, False)
    assert not status.badges["controller"].visible
    assert not status.badges["controller_2"].visible
    print("PASS | disconnected controller badges start hidden")
    print("PASS | one connected controller shows only its player badge")
    print("PASS | two connected controllers show both player badges")
    print("PASS | disconnect updates the affected player badge")
    print("PASS | visibility preference composes with live connection state")
    print("PASS | complete disconnect hides both badges")

    # The same visibility reconciler must run on both overlay entry and exit;
    # a hidden/disconnected badge must not reappear merely because it is moved.
    move_tree = ast.parse(SOURCE)
    status_class = next(node for node in move_tree.body if isinstance(node, ast.ClassDef) and node.name == "StatusBar")
    move_node = next(node for node in status_class.body if isinstance(node, ast.FunctionDef) and node.name == "move_game_indicators_to_overlay")
    sync_calls = [
        node for node in ast.walk(move_node)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name) and node.func.value.id == "self"
        and node.func.attr == "_sync_controller_indicator_visibility"
    ]
    assert len(sync_calls) >= 2, "fullscreen enter/exit must preserve live connected-state visibility"
    print("PASS | fullscreen entry and exit both reuse live connected-state visibility")
    print("RESULT: 7/7 passed")


if __name__ == "__main__":
    run()
