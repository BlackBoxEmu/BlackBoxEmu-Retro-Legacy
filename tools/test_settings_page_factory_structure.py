#!/usr/bin/env python3
"""Regression guard for SettingsPanel's page-factory mixin extraction."""
from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGES_PATH = ROOT / "gui" / "settings_pages.py"
PANEL_PATH = ROOT / "gui" / "settings_panel.py"
WIDGETS_PATH = ROOT / "gui" / "settings_widgets.py"


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)
    print(f"PASS: {message}")

pages_source = PAGES_PATH.read_text(encoding="utf-8-sig")
pages_tree = ast.parse(pages_source, filename=str(PAGES_PATH))
mixin = next(
    (node for node in pages_tree.body if isinstance(node, ast.ClassDef) and node.name == "SettingsPagesMixin"),
    None,
)
check(mixin is not None, "SettingsPagesMixin exists")
page_methods = {
    node.name: node
    for node in mixin.body
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
}
page_factories = {"_video_page", "_audio_page", "_systems_page", "_controls_page"}
required_methods = page_factories | {"_paths_section"}
check(required_methods.issubset(page_methods), "Four page factories and the collapsible paths subsection are methods of SettingsPagesMixin")
module_functions = {node.name for node in pages_tree.body if isinstance(node, ast.FunctionDef)}
check(not (required_methods & module_functions), "Page factories and subsection are not accidentally left at module scope")

# _paths_section is called from _systems_page and resolves this widget at module
# scope. Keep the import on the presentation layer; importing settings_panel
# here would create an avoidable dependency cycle during SettingsPanel startup.
page_widget_imports = {
    alias.name
    for node in pages_tree.body if isinstance(node, ast.ImportFrom) and node.module == "gui.settings_widgets"
    for alias in node.names
}
check("FixedPopupComboBox" in page_widget_imports,
      "Paths subsection resolves FixedPopupComboBox from gui.settings_widgets at module scope")

for method_name in ("_video_page", "_audio_page", "_systems_page", "_controls_page"):
    method = page_methods[method_name]
    imports_combo = any(
        isinstance(node, ast.ImportFrom)
        and node.module == "gui.settings_panel"
        and any(alias.name == "FixedPopupComboBox" for alias in node.names)
        for node in ast.walk(method)
    )
    check(imports_combo, f"{method_name} resolves the legacy FixedPopupComboBox lazily")

panel_source = PANEL_PATH.read_text(encoding="utf-8-sig")
panel_tree = ast.parse(panel_source, filename=str(PANEL_PATH))
panel_class = next(node for node in panel_tree.body if isinstance(node, ast.ClassDef) and node.name == "SettingsPanel")
base_names = {ast.unparse(base) for base in panel_class.bases}
check("SettingsPagesMixin" in base_names, "SettingsPanel inherits the page-factory mixin")
panel_methods = {node.name for node in panel_class.body if isinstance(node, ast.FunctionDef)}
check("_paths_page" not in panel_methods, "SettingsPanel has no standalone Paths page factory")
check("_paths_section" not in panel_methods, "The paths subsection remains owned by SettingsPagesMixin")
build_method = next(node for node in panel_class.body if isinstance(node, ast.FunctionDef) and node.name == "_build")
build_calls = {
    node.func.attr
    for node in ast.walk(build_method)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) and node.func.value.id == "self"
}
check(page_factories.issubset(build_calls), "SettingsPanel._build creates only the four visible settings pages")
systems_method = page_methods["_systems_page"]
check(any(isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and ast.unparse(node.func) == "self._paths_section" for node in ast.walk(systems_method)), "Systems page owns the collapsible path subsection")

widgets_source = WIDGETS_PATH.read_text(encoding="utf-8-sig")
widgets_tree = ast.parse(widgets_source, filename=str(WIDGETS_PATH))
widget_imports = {
    alias.name
    for node in widgets_tree.body if isinstance(node, ast.ImportFrom)
    for alias in node.names
}
toggle_switch = next(node for node in widgets_tree.body if isinstance(node, ast.ClassDef) and node.name == "ToggleSwitch")
uses_size_policy = any(isinstance(node, ast.Name) and node.id == "QSizePolicy" for node in ast.walk(toggle_switch))
check("QSizePolicy is imported by settings_widgets.py", "QSizePolicy" in widget_imports and uses_size_policy)

print("Settings page factory structure checks complete: all passed")
