#!/usr/bin/env python3
"""Guard against hidden mGBA controls reserving space on short core pages."""
from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[1]
source = (ROOT / "gui/settings_pages.py").read_text(encoding="utf-8-sig")
tree = ast.parse(source)
cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "CoreSettingsStack")
methods = {n.name: ast.get_source_segment(source, n) or "" for n in cls.body if isinstance(n, ast.FunctionDef)}
factory = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "_make_core_settings_cards")
factory_src = ast.get_source_segment(source, factory) or ""
checks = {
    "core settings host is a normal QWidget, not QStackedWidget": "class CoreSettingsStack(QWidget):" in source and "QStackedWidget," not in source,
    "pages are held in a normal QVBoxLayout": "self._pages_layout = QVBoxLayout(self)" in methods.get("__init__", ""),
    "new pages are hidden until selected": "self._pages_layout.addWidget(page" in methods.get("addWidget", "") and "page.hide()" in methods.get("addWidget", ""),
    "old page is hidden when another card is selected": "previous.hide()" in methods.get("setCurrentIndex", ""),
    "selected page becomes visible after selection": "current.show()" in methods.get("setCurrentIndex", ""),
    "hidden core stacks skip full layout activation": "if activate_layout is None:" in methods.get("setCurrentIndex", "") and "activate_layout = self.isVisible()" in methods.get("setCurrentIndex", ""),
    "hidden core stacks avoid synchronous geometry recalculation": "if not activate_layout:" in methods.get("setCurrentIndex", "") and methods.get("setCurrentIndex", "").index("if not activate_layout:") < methods.get("setCurrentIndex", "").index("self.updateGeometry()"),
    "stack size hint is derived from current page": 'return self._active_hint(\"sizeHint\")' in methods.get("sizeHint", ""),
    "stack minimum size hint is derived from current page": 'return self._active_hint(\"minimumSizeHint\")' in methods.get("minimumSizeHint", ""),
    "inactive hidden mGBA page is not consulted by sizing": "self.currentWidget()" in methods.get("_active_hint", "") and "self._pages" not in methods.get("_active_hint", ""),
    "section controls are explicitly shown after reparenting": "page_layout.addWidget(section_widget, 0, Qt.AlignTop)" in factory_src and "section_widget.setVisible(True)" in factory_src,
    "empty state is explicitly shown after reparenting": "empty_surface.setVisible(True)" in factory_src,
    "selected card stack is maximum-height in the parent panel": "stack.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)" in factory_src,
    "stack pages are not given a vertical stretch": "page_layout.addStretch" not in factory_src,
}
for name, ok in checks.items():
    print(("[PASS] " if ok else "[FAIL] ") + name)
failures = [k for k, v in checks.items() if not v]
print(f"RESULT: {len(checks)-len(failures)}/{len(checks)} passed")
raise SystemExit(bool(failures))
