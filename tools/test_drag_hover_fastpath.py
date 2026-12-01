#!/usr/bin/env python3
"""Regression checks for low-latency OLE drag-hover handlers."""
from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def parse_class(path: Path, class_name: str | None = None):
    source = path.read_text(encoding="utf-8-sig")
    tree = ast.parse(source, filename=str(path))
    if class_name is None:
        return source, tree
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == class_name)
    methods = {n.name: n for n in cls.body if isinstance(n, ast.FunctionDef)}
    return source, methods


def method_source(source: str, methods: dict, name: str) -> str:
    return ast.get_source_segment(source, methods[name]) or ""


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)
    print(f"PASS: {message}")


main_path = ROOT / "gui" / "main_window.py"
main_source, main_tree = parse_class(main_path)
main_class = next(n for n in main_tree.body if isinstance(n, ast.ClassDef) and n.name == "MainWindow")
main_methods = {n.name: n for n in main_class.body if isinstance(n, ast.FunctionDef)}
main_drag = method_source(main_source, main_methods, "dragEnterEvent")
check("hasUrls()" in main_drag and "acceptProposedAction()" in main_drag,
      "MainWindow drag-enter accepts URL MIME without resolving the paths")
for forbidden in (".urls(", "toLocalFile(", "os.path.", "ALL_CONTENT_EXTENSIONS"):
    check(forbidden not in main_drag,
          f"MainWindow drag-enter does not perform {forbidden} work")

library_path = ROOT / "gui" / "main_window_library.py"
library_source = library_path.read_text(encoding="utf-8-sig")
library_tree = ast.parse(library_source, filename=str(library_path))
for class_name, method_names in (
    ("LibraryGamesDropList", ("dragEnterEvent", "dragMoveEvent")),
    ("LibraryFoldersDropList", ("dragEnterEvent", "dragMoveEvent")),
):
    cls = next(n for n in library_tree.body if isinstance(n, ast.ClassDef) and n.name == class_name)
    methods = {n.name: n for n in cls.body if isinstance(n, ast.FunctionDef)}
    for method_name in method_names:
        src = method_source(library_source, methods, method_name)
        check("hasUrls()" in src and "acceptProposedAction()" in src,
              f"{class_name}.{method_name} uses cheap MIME-only acceptance")
        for forbidden in (".urls(", "toLocalFile(", "os.path.", "_library_roots(", "_local_folders("):
            check(forbidden not in src,
                  f"{class_name}.{method_name} does not perform {forbidden} work")

# Full path/type validation must remain in the actual drop handlers.
games = next(n for n in library_tree.body if isinstance(n, ast.ClassDef) and n.name == "LibraryGamesDropList")
games_methods = {n.name: n for n in games.body if isinstance(n, ast.FunctionDef)}
folders = next(n for n in library_tree.body if isinstance(n, ast.ClassDef) and n.name == "LibraryFoldersDropList")
folders_methods = {n.name: n for n in folders.body if isinstance(n, ast.FunctionDef)}
check("_library_roots(" in method_source(library_source, games_methods, "dropEvent"),
      "LibraryGamesDropList still validates roots on drop")
check("_local_folders(" in method_source(library_source, folders_methods, "dropEvent"),
      "LibraryFoldersDropList still validates folders on drop")
check("_handle_dropped_paths(paths)" in (ROOT / "gui" / "main_window_archive.py").read_text(encoding="utf-8-sig"),
      "Main-window drop processing still routes files through the existing validator/worker path")

print("Drag-hover regression checks complete: all passed")
