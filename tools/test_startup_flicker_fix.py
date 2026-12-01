#!/usr/bin/env python3
"""Regression guard: AboutVersion must not briefly become a top-level window."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "gui" / "main_window_ui.py"


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def main() -> int:
    source = UI.read_text(encoding="utf-8")
    start = source.find("    def _build_about_page(self):")
    require(start >= 0, "About page builder exists")
    next_method = source.find("\n    def ", start + 1)
    block = source[start: next_method if next_method >= 0 else len(source)]
    create = block.find('self.about_version = QLabel("Версия 2.0')
    attach = block.find("about_text.addWidget(self.about_version)", create + 1)
    require(create >= 0 and attach > create, "AboutVersion is created and then attached to about_text layout")
    before_parent = block[create:attach]
    require("setVisible(True)" not in before_parent and ".show()" not in before_parent,
            "AboutVersion is not shown while it has no parent")
    forbidden_explicit_show = re.search(
        r"self\.about_version\s*\.\s*(?:setVisible\s*\(\s*True\s*\)|show\s*\()",
        source,
    )
    require(forbidden_explicit_show is None,
            "AboutVersion must never have an explicit show/setVisible(True) call in this module")
    require('self.about_version.setObjectName("AboutVersion")' in before_parent,
            "AboutVersion object name remains intact")
    main_source = (ROOT / "main.py").read_text(encoding="utf-8")
    require("window.show()" in main_source,
            "STARTUP_PARITY direct first-show path remains intact")
    require("QTimer.singleShot(0, _apply_launcher_request)" in main_source,
            "STARTUP_PARITY immediate launcher request timing remains intact")
    version_info = (ROOT / "version_info.txt").read_text(encoding="utf-8-sig")
    require("01.12.2026" in source and "2026-12-01" in version_info,
            "The requested 01.12.2026 V2.0 About date matches public version metadata")
    build_script = (ROOT / "build_blackbox_exe.bat").read_text(encoding="utf-8-sig").lower()
    require(r"tools\test_startup_flicker_fix.py" in build_script,
            "ONEFILE release build executes the startup-flicker regression test")
    require("project_passport_ru.txt" not in build_script,
            "Public build does not depend on an internal project passport")
    print("PASS: AboutVersion startup invariant is checked directly against source")
    print("PASS: release builder gates ONEFILE packaging on the regression test")
    print("PASS: AboutVersion is not shown before parent/layout attachment")
    print("PASS: no transient parentless AboutVersion top-level window")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
