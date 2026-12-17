#!/usr/bin/env python3
"""Regression: controller remapping is completed by SDL polling, not a QWidget signal."""
from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_PATH = ROOT / "gui" / "settings_panel.py"
SOURCE = SOURCE_PATH.read_text(encoding="utf-8-sig")
TREE = ast.parse(SOURCE, filename=str(SOURCE_PATH))
PANEL = next(node for node in TREE.body if isinstance(node, ast.ClassDef) and node.name == "SettingsPanel")
METHODS = {node.name: node for node in PANEL.body if isinstance(node, ast.FunctionDef)}


class QWidget:
    def __init__(self, parent=None):
        self.parent = parent

    def isAncestorOf(self, candidate):
        node = candidate.parent
        while node is not None:
            if node is self:
                return True
            node = node.parent
        return False


class QTimerLike:
    """QObject sender intentionally not derived from QWidget."""


class Tabs:
    def __init__(self, pages):
        self.pages = pages

    def count(self):
        return len(self.pages)

    def widget(self, index):
        return self.pages[index]

    def currentIndex(self):
        return 1


class SaveButton:
    def __init__(self):
        self.enabled = False
        self.label = ""

    def isEnabled(self):
        return self.enabled

    def setEnabled(self, value):
        self.enabled = bool(value)

    def text(self):
        return self.label

    def setText(self, value):
        self.label = value


def build_harness(sender):
    methods = [ast.fix_missing_locations(ast.parse(ast.get_source_segment(SOURCE, METHODS[name])).body[0])
               for name in ("_tab_index_for_widget", "_mark_dirty")]
    cls = ast.ClassDef(name="Harness", bases=[], keywords=[], body=methods, decorator_list=[])
    module = ast.fix_missing_locations(ast.Module(body=[cls], type_ignores=[]))
    namespace = {"QWidget": QWidget}
    exec(compile(module, "settings_panel.py#dirty-sender-regression", "exec"), namespace)
    panel = namespace["Harness"]()
    root_page, controls_page = QWidget(), QWidget()
    edit = QWidget(parent=controls_page)
    panel.tabs = Tabs([root_page, controls_page])
    panel.current_lang = "RU"
    panel.save_btn = SaveButton()
    panel._dirty_settings_tabs = set()
    panel.sender = lambda: sender
    panel._refresh_settings_tab_labels = lambda: None
    return panel, edit


def main() -> int:
    # The real capture handler now passes the edited QLineEdit explicitly.
    controller_event = ast.get_source_segment(SOURCE, METHODS["controller_event"])
    assert "self._mark_dirty(edit)" in controller_event, "controller_event must pass the edited control"

    # Explicit edit widget identifies the Controls tab without consulting sender().
    timer = QTimerLike()
    panel, edit = build_harness(timer)
    panel._mark_dirty(edit)
    assert panel._dirty_settings_tabs == {1}, "explicit edit widget must mark its owning tab dirty"

    # With a timer as sender, no QWidget method may be called on that timer.
    panel, _ = build_harness(timer)
    panel._mark_dirty()
    assert panel._dirty_settings_tabs == {1}, "non-widget sender must safely fall back to current Settings tab"

    # Even if a non-widget object is passed as a positional argument, it is ignored.
    panel, _ = build_harness(timer)
    panel._mark_dirty(timer)
    assert panel._dirty_settings_tabs == {1}, "non-widget argument must not be passed to QWidget.isAncestorOf"

    print("PASS: controller remap completes from QTimer without TypeError")
    print("PASS: edited control marks its owning Settings tab dirty")
    print("PASS: non-QWidget senders/arguments are safely ignored")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
