#!/usr/bin/env python3
"""Regression checks for the V9 live theme-switch frame hitch fix."""
from __future__ import annotations

import ast
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT))

from gui.main_window_styles import (  # noqa: E402
    _STATIC_ROOT_STYLESHEET,
    _THEME_OBJECT_NAMES,
    _THEME_SHELL_REFRESH_NAMES,
    _tag_theme_selectors,
    STYLE_APPLY_BUDGET_MS,
)
from gui.styles import THEME_TEAL, THEME_GRAPHITE, THEME_STEEL_AQUA  # noqa: E402
from gui.settings_store import SettingsStore  # noqa: E402

checks: list[tuple[bool, str]] = []
def check(condition: bool, label: str) -> None:
    checks.append((bool(condition), label))

style_source = (ROOT / "gui" / "main_window_styles.py").read_text(encoding="utf-8")
main_source = (ROOT / "gui" / "main_window.py").read_text(encoding="utf-8")
settings_panel_source = (ROOT / "gui" / "settings_panel.py").read_text(encoding="utf-8")
store_source = (ROOT / "gui" / "settings_store.py").read_text(encoding="utf-8")
style_tree = ast.parse(style_source)
style_class = next(x for x in style_tree.body if isinstance(x, ast.ClassDef) and x.name == "MainWindowStylesMixin")
style_methods = {x.name: x for x in style_class.body if isinstance(x, ast.FunctionDef)}
main_tree = ast.parse(main_source)
main_class = next(x for x in main_tree.body if isinstance(x, ast.ClassDef) and x.name == "MainWindow")
main_methods = {x.name: x for x in main_class.body if isinstance(x, ast.FunctionDef)}
root_styles = ast.get_source_segment(style_source, style_methods["_apply_root_theme_styles"]) or ""
style_wrapper = ast.get_source_segment(style_source, style_methods["apply_styles"]) or ""
toggle_theme = ast.get_source_segment(main_source, main_methods["toggle_theme"]) or ""
settings_tab_styles = ast.get_source_segment(main_source, main_methods["_apply_settings_tab_styles"]) or ""
queue_theme = ast.get_source_segment(main_source, main_methods["_queue_theme_settings_persist"]) or ""
drain_theme = ast.get_source_segment(main_source, main_methods["_drain_theme_settings_persist_queue"]) or ""

check(STYLE_APPLY_BUDGET_MS <= 16.7, "theme style budget is capped at one 60-FPS frame")
check("self.setStyleSheet(_STATIC_ROOT_STYLESHEET)" in root_styles
      and "_static_root_stylesheet_installed" in root_styles
      and "self.setStyleSheet(root_qss)" not in root_styles,
      "the whole-window theme stylesheet is installed once, not on each runtime toggle")
check("ScreenLabel" not in _THEME_OBJECT_NAMES and "ScreenLabel" not in _THEME_SHELL_REFRESH_NAMES
      and "#ScreenLabel { background-color: #000000; border: none; border-radius: 6px; }" in _STATIC_ROOT_STYLESHEET,
      "the live video/OpenGL surface is excluded from runtime property changes and repolishing")
check("FullscreenStatusOverlay" in _THEME_SHELL_REFRESH_NAMES
      and "FPSOverlay" not in _THEME_SHELL_REFRESH_NAMES
      and "ControllerStatusOverlay" not in _THEME_SHELL_REFRESH_NAMES
      and "menu_root.findChildren(type(central))" in root_styles
      and "_theme_menu_refresh_targets" in root_styles
      and "self._repolish_cached_widgets" in root_styles,
      "theme-dependent game overlays and cached pause-menu controls refresh without touching the renderer")
check(all("#ScreenLabel" not in _tag_theme_selectors(css, name)
          for name, css in (("TEAL", THEME_TEAL), ("GRAPHITE", THEME_GRAPHITE), ("STEEL_AQUA", THEME_STEEL_AQUA))),
      "none of the three dynamic theme selector sets targets ScreenLabel")
check("if initial:" in style_wrapper and "self.setUpdatesEnabled(False)" in style_wrapper
      and "root_qss_reinstalled={int(initial)}" in style_wrapper,
      "whole-window update suppression is startup-only")
check("self._queue_theme_settings_persist(self.current_theme)" in toggle_theme
      and "store.save(" not in toggle_theme,
      "theme toggling does no synchronous full-settings save on the UI/render thread")
check("refresh_gamepad_theme_cursor" in toggle_theme
      and "pages.currentIndex() == 3" in toggle_theme
      and "self._refresh_gamepad_selection(ensure_visible=False)" in settings_panel_source,
      "the selected gamepad cursor immediately adopts the new theme without switching settings tabs")
card_refresh = ast.get_source_segment(style_source, style_methods["_refresh_core_settings_card_theme"]) or ""
check('selector = selectors.get(selector_key, {})' in settings_tab_styles
      and 'self._refresh_core_settings_card_theme(selector)' in settings_tab_styles
      and 'card_panel.setProperty("bbTheme", self.current_theme)' in card_refresh
      and 'surface.setProperty("bbTheme", self.current_theme)' in card_refresh
      and "targets.extend((card_panel, *selector.get(\"buttons\", {}).values()))" in card_refresh
      and "style.unpolish(widget)" in card_refresh
      and "style.polish(widget)" in card_refresh
      and "findChildren(QWidget)" not in card_refresh,
      "core cards and option surfaces repolish only direct theme targets, never the full descendant tree")
check("args=(store,)" in queue_theme and "daemon=False" in queue_theme
      and "store.save_theme(snapshot)" in drain_theme,
      "a serialized background worker persists only the queued theme value")

ui_source = (ROOT / "gui" / "main_window_ui.py").read_text(encoding="utf-8")
check('[Theme] Loaded persisted theme:' in ui_source,
      "startup diagnostics report the theme restored from settings.json")
check('[Theme] Live theme selected:' in toggle_theme
      and '[Theme] Persisted theme:' in drain_theme,
      "theme diagnostics distinguish a live selection from a successful disk write")
check("def save_theme(self, theme):" in store_source and "with self._save_lock:" in store_source
      and 'persisted["theme"] = theme' in store_source and "os.replace(tmp, target)" in store_source,
      "theme persistence is atomic, serialized with full saves, and does not rewrite other values from a stale snapshot")
check("widget.objectName() != \"ScreenLabel\"" not in root_styles,
      "the runtime root-style path does not special-case or reinitialize the video surface")

# Test the theme-only persistence behavior without creating project-local data.
with tempfile.TemporaryDirectory(prefix="bb-theme-switch-test-") as temp:
    config_dir = Path(temp) / "config"
    config_dir.mkdir()
    original = {"theme": "TEAL", "volume": 37, "sound": False, "custom_test_key": "preserve-me"}
    (config_dir / "settings.json").write_text(json.dumps(original), encoding="utf-8")
    store = SettingsStore(temp)
    store.save_theme("GRAPHITE")
    persisted = json.loads((config_dir / "settings.json").read_text(encoding="utf-8"))
    check(persisted.get("theme") == "GRAPHITE", "theme-only persistence stores the selected theme")
    check(persisted.get("volume") == 37 and persisted.get("sound") is False
          and persisted.get("custom_test_key") == "preserve-me",
          "theme-only persistence preserves all other persisted settings")
    reloaded = store.load()
    check(reloaded.get("theme") == "GRAPHITE",
          "the selected theme is restored by the normal settings load path")
    try:
        store.save_theme("NOT_A_THEME")
    except ValueError:
        rejected = True
    else:
        rejected = False
    check(rejected, "unknown themes are rejected instead of corrupting the settings")

failed = [label for ok, label in checks if not ok]
for ok, label in checks:
    print(("[PASS] " if ok else "[FAIL] ") + label)
if failed:
    raise SystemExit(f"theme-switch FPS regression checks: {len(failed)} failure(s), {len(checks) - len(failed)} passed")
print(f"theme-switch FPS regression checks: all {len(checks)} passed")
