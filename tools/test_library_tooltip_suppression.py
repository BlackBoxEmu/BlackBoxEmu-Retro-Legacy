#!/usr/bin/env python3
"""Static regressions for quiet Library drop targets (V1.1.5)."""
from __future__ import annotations
import ast
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
source = (ROOT / "gui" / "main_window_library.py").read_text(encoding="utf-8-sig")
tree = ast.parse(source)
classes = {node.name: node for node in tree.body if isinstance(node, ast.ClassDef)}
checks = []
def check(ok, message):
    checks.append((bool(ok), message))
for name, emit_name in (("LibraryGamesDropList", "roots_dropped"), ("LibraryFoldersDropList", "folders_dropped")):
    node = classes[name]
    methods = {item.name: item for item in node.body if isinstance(item, ast.FunctionDef)}
    event = ast.get_source_segment(source, methods["event"]) or ""
    viewport = ast.get_source_segment(source, methods["viewportEvent"]) or ""
    init = ast.get_source_segment(source, methods["__init__"]) or ""
    drop = ast.get_source_segment(source, methods["dropEvent"]) or ""
    check("QEvent.ToolTip" in event and "event.accept()" in event and "return True" in event,
          f"{name}: native tooltip events on the widget are consumed")
    check("QEvent.ToolTip" in viewport and "event.accept()" in viewport and "return True" in viewport,
          f"{name}: viewport/delegate tooltip events are consumed")
    check("self.viewport().setAcceptDrops(True)" in init and "self.setAcceptDrops(True)" in init
          and f"self.{emit_name}.emit(" in drop and "event.acceptProposedAction()" in drop,
          f"{name}: drag/drop acceptance and signal dispatch remain enabled")
check("setToolTip(" not in source and "Перетащите сюда игру" not in source
      and "Drop a game, archive, or folder here" not in source,
      "No long Library drag instruction or widget/item tooltip remains in the module")
failed = [message for ok, message in checks if not ok]
for ok, message in checks:
    print(("[PASS] " if ok else "[FAIL] ") + message)
if failed:
    raise SystemExit(f"{len(failed)} Library tooltip regression(s) failed")
print(f"Library tooltip suppression: {len(checks)} checks passed")
