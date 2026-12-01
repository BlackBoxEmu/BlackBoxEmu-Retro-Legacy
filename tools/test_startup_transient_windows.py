#!/usr/bin/env python3
"""Regression guard for transient Win32/Qt helper windows during startup."""
from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = ROOT / "main.py"
STYLES = ROOT / "gui" / "main_window_styles.py"


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)
    print("PASS:", message)


def main() -> int:
    main_source = MAIN.read_text(encoding="utf-8-sig")
    style_source = STYLES.read_text(encoding="utf-8-sig")
    main_tree = ast.parse(main_source, filename=str(MAIN))

    guard = next(
        node for node in ast.walk(main_tree)
        if isinstance(node, ast.ClassDef) and node.name == "_StartupTransientWindowGuard"
    )
    event_node = next(node for node in guard.body if isinstance(node, ast.FunctionDef) and node.name == "eventFilter")
    event_filter = ast.get_source_segment(main_source, event_node) or ""

    require("QEvent.Show" in event_filter and "watched.isWindow()" in event_filter,
            "Only top-level QWidget Show events are considered")
    require("watched.hide()" in event_filter and "return True" in event_filter,
            "Unexpected helper windows are hidden before they can flash on screen")
    require("watched is self.main_window" in event_filter,
            "The actual BlackBoxEmu main window is never suppressed")
    require("self.suppressed.append" in event_filter,
            "Suppressed startup helper windows are available in diagnostics")

    install = main_source.find("app.installEventFilter(startup_window_guard)")
    construct = main_source.find("window = MainWindow()", install)
    show = main_source.find("window.show()", construct)
    remove = main_source.find("app.removeEventFilter(startup_window_guard)", show)
    require(install >= 0 and construct > install and show > construct and remove > show,
            "Startup window guard covers construction and first main-window show only")
    error_dialog = main_source.find("QMessageBox.critical(", construct)
    error_remove = main_source.find("app.removeEventFilter(startup_window_guard)", construct)
    require(error_remove >= 0 and error_remove < error_dialog,
            "Real startup error dialogs remain visible after guard removal")

    styles_tree = ast.parse(style_source, filename=str(STYLES))
    mixin = next(node for node in styles_tree.body if isinstance(node, ast.ClassDef) and node.name == "MainWindowStylesMixin")
    methods = {node.name: node for node in mixin.body if isinstance(node, ast.FunctionDef)}
    active = ast.get_source_segment(style_source, methods["_apply_active_settings_styles"]) or ""
    impl = ast.get_source_segment(style_source, methods["_apply_styles_impl"]) or ""
    require('initial and not getattr(self, "_ui_ready", False)' in active
            and "for index in range(1, min(tabs.count(), 5))" in active
            and "self._apply_settings_tab_styles(index)" in active,
            "All four Settings pages are prewarmed while the main window is still hidden")
    require("pages.currentIndex() != 3" in active and "self._apply_settings_tab_styles()" in active,
            "Runtime theme changes restyle only the currently visible Settings tab")
    require("self._apply_active_settings_styles(initial=initial)" in impl
            and "self._apply_library_theme_styles(theme_css)" in impl
            and "self._apply_saves_theme_styles(theme_css)" in impl,
            "Settings, Saves and Library use guarded visible-page updates")
    require("_apply_status_and_about_theme_styles()" in impl,
            "About-page direct styles are cached before the first navigation click")

    print("Startup transient-window regression checks: all passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
