#!/usr/bin/env python3
"""Regression tests for incremental runtime-settings application / UI churn."""
from __future__ import annotations

import ast
from pathlib import Path

from source_helpers import read_main_window_source, read_settings_source

ROOT = Path(__file__).resolve().parents[1]
MAIN_PATH = ROOT / "gui" / "main_window.py"
SETTINGS_PATH = ROOT / "gui" / "settings_panel.py"
MAIN_SOURCE = read_main_window_source(ROOT, encoding="utf-8-sig")
SETTINGS_SOURCE = read_settings_source(ROOT, encoding="utf-8-sig")
MAIN_TREE = ast.parse(MAIN_SOURCE, filename=str(MAIN_PATH))


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


# Exercise the pure diff helper independently from PyQt/SDL so nested mutation
# behavior is covered even on source-audit hosts without the GUI runtime.
RUNTIME_SETTINGS_PATH = ROOT / "gui" / "runtime_settings.py"
RUNTIME_SETTINGS_SOURCE = RUNTIME_SETTINGS_PATH.read_text(encoding="utf-8-sig")
RUNTIME_SETTINGS_TREE = ast.parse(RUNTIME_SETTINGS_SOURCE, filename=str(RUNTIME_SETTINGS_PATH))
helper = next(
    node for node in RUNTIME_SETTINGS_TREE.body
    if isinstance(node, ast.FunctionDef) and node.name == "_runtime_settings_changed_keys"
)
missing_sentinel = next(
    node for node in RUNTIME_SETTINGS_TREE.body
    if isinstance(node, ast.Assign)
    and any(isinstance(target, ast.Name) and target.id == "_MISSING" for target in node.targets)
)
helper_module = ast.fix_missing_locations(ast.Module(body=[missing_sentinel, helper], type_ignores=[]))
helper_ns: dict[str, object] = {}
exec(compile(helper_module, str(RUNTIME_SETTINGS_PATH) + "#runtime-settings-diff", "exec"), helper_ns)
changed_keys = helper_ns["_runtime_settings_changed_keys"]

require(changed_keys(None, {"shader": "xBRZ"}) is None,
        "first settings application must request the complete initial apply")
require(changed_keys({"shader": "xBRZ", "shader_params": {"xBRZ": {"scale": 2}}},
                     {"shader": "xBRZ", "shader_params": {"xBRZ": {"scale": 2}}}) == set(),
        "identical snapshots must produce no changed settings")
require(changed_keys({"shader": "xBRZ", "volume": 80},
                     {"shader": "xBRZ", "volume": 80, "sound": True}) == {"sound"},
        "new keys must be detected")
require(changed_keys({"shader_params": {"xBRZ": {"scale": 2}}},
                     {"shader_params": {"xBRZ": {"scale": 3}}}) == {"shader_params"},
        "in-place mutation of nested shader parameters must be detected against an owned snapshot")
require("missing = object()" not in RUNTIME_SETTINGS_SOURCE and "_MISSING = object()" in RUNTIME_SETTINGS_SOURCE,
        "runtime diff reuses one module-level missing-key sentinel")

main_class = next(
    node for node in MAIN_TREE.body
    if isinstance(node, ast.ClassDef) and node.name == "MainWindow"
)
methods = {node.name: node for node in main_class.body if isinstance(node, ast.FunctionDef)}
apply_source = ast.get_source_segment(MAIN_SOURCE, methods["apply_runtime_settings"]) or ""
require("copy.deepcopy(data)" in apply_source and "_runtime_settings_changed_keys(previous, data)" in apply_source,
        "runtime apply must keep an owned deep snapshot so nested changes are not hidden")
require('if theme != self.current_theme:' in apply_source
        and 'self._apply_styles_staged()' in apply_source
        and 'self.apply_styles()' not in apply_source,
        "runtime setting-driven theme changes must use the common batched theme path")
require('if opengl_setting_changed and not self._replace_video_surface(opengl_value):' in apply_source
        and 'opengl_setting_changed = False' in apply_source,
        "video surface replacement runs only for changes and a failed replacement rolls back to the active renderer")
require('if reset_video_presentation or changed("vsync_mode", "vsync"):' in apply_source
        and 'screen.set_vsync(bool(effective_vsync))' in apply_source,
        "WGL VSync context switching must be skipped for shader-only settings updates")
require('if selected_shader_changed and hasattr(screen, "set_shader"):' in apply_source,
        "shader apply must depend on selected shader/selected parameters, not unrelated settings")
require('and changed(\n            "system", "system_region", "bios_enabled", "engine"\n        ):' in apply_source,
        "system/core routing options must not be restaged for shader-only live preview")
require('if input_bindings_changed:\n            self._apply_input_settings(data)' in apply_source,
        "controller/keyboard maps must only be rebuilt for profile or routing changes")
require('if changed("volume"):' in apply_source and 'if changed("sound"):' in apply_source,
        "unchanged audio stream state must not be re-applied on unrelated settings changes")
require('if first_application or changed(\n            "system_region", "system", "engine", "paths", "bios_enabled",\n            "shader", "shader_params", "opengl_video", "vsync_mode", "vsync",\n            "sound", "audio_output_device", "audio_rate",\n        ):' in apply_source,
        "status badge/context refresh must be scoped to fields it actually displays")

settings_tree = ast.parse(SETTINGS_SOURCE, filename=str(SETTINGS_PATH))
settings_class = next(
    node for node in settings_tree.body
    if isinstance(node, ast.ClassDef) and node.name == "SettingsPanel"
)
settings_methods = {node.name: node for node in settings_class.body if isinstance(node, ast.FunctionDef)}
mark_dirty = ast.get_source_segment(SETTINGS_SOURCE, settings_methods["_mark_dirty"]) or ""
refresh_tabs = ast.get_source_segment(SETTINGS_SOURCE, settings_methods["_refresh_settings_tab_labels"]) or ""
require('index not in self._dirty_settings_tabs' in mark_dirty,
        "editing a tab that is already dirty must not re-invalidate every settings tab")
require('if self.tabs.tabText(index) != tab_text:' in refresh_tabs
        and 'if self.tabs.tabToolTip(index) != tab_tooltip:' in refresh_tabs,
        "QTabBar title/tooltip setters must run only when displayed values change")

print("PASS: snapshot diff, nested shader changes, scoped runtime side effects, and low-churn settings tabs")
