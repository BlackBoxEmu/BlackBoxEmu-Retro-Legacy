"""Helpers for source-level regression tests after the MainWindow mixin split.

Most GUI tests intentionally run on hosts without PyQt/SDL.  The source bundle
below presents the implementations inherited by MainWindow as one synthetic
class body for legacy, dependency-free AST assertions.  Runtime code still uses
the real mixin modules; architecture tests verify that ownership separately.
"""
from __future__ import annotations

import ast
from pathlib import Path

_MIXIN_MODULES = (
    "main_window_ui.py",
    "main_window_input.py",
    "main_window_archive.py",
    "main_window_library_controller.py",
    "main_window_diagnostics.py",
    "main_window_video.py",
    "main_window_frame_loop.py",
    "main_window_saves.py",
)


def read_main_window_source(root: Path | None = None, encoding: str = "utf-8-sig") -> str:
    """Return MainWindow source plus inherited mixin method bodies for AST tests."""
    root = Path(root) if root is not None else Path(__file__).resolve().parents[1]
    main_path = root / "gui" / "main_window.py"
    main_source = main_path.read_text(encoding=encoding).lstrip("\ufeff")
    marker = "\nif __name__ == \"__main__\":"
    if marker in main_source:
        prefix, suffix = main_source.split(marker, 1)
        pieces = [prefix.rstrip(), "\n\n# ---- inherited mixin source (test view only) ----\n"]
    else:
        suffix = ""
        pieces = [main_source.rstrip(), "\n\n# ---- inherited mixin source (test view only) ----\n"]
    main_tree = ast.parse(main_source, filename=str(main_path))
    original_window = next((node for node in main_tree.body if isinstance(node, ast.ClassDef) and node.name == "MainWindow"), None)
    own_method_names = {node.name for node in original_window.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))} if original_window else set()
    seen_names = set(own_method_names)
    for filename in _MIXIN_MODULES:
        path = root / "gui" / filename
        module_source = path.read_text(encoding=encoding)
        module_lines = module_source.splitlines(keepends=True)
        tree = ast.parse(module_source, filename=str(path))
        for node in tree.body:
            if not isinstance(node, ast.ClassDef) or not node.name.endswith("Mixin"):
                continue
            for member in node.body:
                if not isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                # MainWindow's directly defined methods win over inherited mixins;
                # preserve that Python MRO rule in this synthetic test view.
                if member.name in seen_names:
                    continue
                seen_names.add(member.name)
                start = min([decorator.lineno for decorator in member.decorator_list] or [member.lineno])
                pieces.extend(module_lines[start - 1:member.end_lineno])
                if not module_lines[member.end_lineno - 1].endswith("\n"):
                    pieces.append("\n")
                pieces.append("\n")
    return "".join(pieces) + (marker + suffix if suffix else "")


_SETTINGS_COMPANION_MODULES = (
    "settings_pages.py",
    "settings_store.py",
    "settings_widgets.py",
    "settings_constants.py",
    "settings_shader_dialogs.py",
)

def read_settings_source(root: Path | None = None, encoding: str = "utf-8-sig", errors: str = "strict") -> str:
    """Return SettingsPanel source plus the extracted modules for legacy source assertions.

    The real application imports the dedicated modules directly. This combined
    view is only for lightweight regression checks; the SettingsPanel file is
    kept first so AST line positions for its own methods remain stable.
    """
    root = Path(root) if root is not None else Path(__file__).resolve().parents[1]
    panel = root / "gui" / "settings_panel.py"
    pieces = [panel.read_text(encoding=encoding, errors=errors).lstrip("\ufeff").rstrip()]
    for filename in _SETTINGS_COMPANION_MODULES:
        path = root / "gui" / filename
        pieces.append(f"# ---- extracted settings component: {filename} (test view only) ----\n" + path.read_text(encoding=encoding, errors=errors).lstrip("\ufeff").rstrip())
    return "\n\n".join(pieces) + "\n"


_STYLE_SOURCE_MODULES = (
    "style_themes.py",
    "style_settings.py",
    "style_saves.py",
    "style_library.py",
    "style_game_menu.py",
)

def read_styles_source(root: Path | None = None, encoding: str = "utf-8-sig") -> str:
    """Return stylesheet implementation sources for dependency-free regression checks.

    Runtime imports remain routed through ``gui.styles``; this helper lets legacy
    source assertions cover the actual split modules rather than the facade.
    """
    root = Path(root) if root is not None else Path(__file__).resolve().parents[1]
    pieces = []
    for filename in _STYLE_SOURCE_MODULES:
        path = root / "gui" / filename
        pieces.append(f"# ---- stylesheet component: {filename} ----\n" + path.read_text(encoding=encoding).lstrip("\ufeff").rstrip())
    return "\n\n".join(pieces) + "\n"
