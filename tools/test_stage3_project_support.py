#!/usr/bin/env python3
"""Stage 3 regression checks for opt-in diagnostics and project audit tooling."""
from __future__ import annotations
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
main_path = ROOT / "main.py"
main_source = main_path.read_text(encoding="utf-8-sig")
tree = ast.parse(main_source, filename=str(main_path))
functions = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}

def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)

def main() -> int:
    check("_DiscardTextStream" in main_source and "_configure_quiet_runtime()" in main_source,
          "Normal startup must retain its quiet, no-persistent-log path")
    check("BLACKBOXEMU_DIAGNOSTICS" in ast.get_source_segment(main_source, functions["_write_diagnostic_details"]),
          "Detailed exception output must be opt-in")
    check("_write_diagnostic_details(\"UNHANDLED_GUI_EXCEPTION\"" in ast.get_source_segment(main_source, functions["_global_exception_hook"]),
          "Unhandled GUI exceptions must be included in diagnostic output")
    for marker in ("GUI_IMPORT_FAILED", "QAPPLICATION_CREATE_FAILED", "MAIN_WINDOW_INIT_FAILED"):
        check(marker in main_source, f"Startup failure stage not captured: {marker}")
    audit_bat = ROOT / "verify_project.bat"
    audit_tool = ROOT / "tools" / "project_audit.py"
    check(audit_bat.is_file() and audit_tool.is_file(),
          "Project audit launcher and audit tool must be present")
    spec_source = (ROOT / "build_blackbox_exe.spec").read_text(encoding="utf-8-sig")
    check((ROOT / "run_full_diagnostics.bat").is_file()
          and not (ROOT / "run_diagnostics.bat").exists()
          and not (ROOT / "run_frame_profile.bat").exists()
          and "run_full_diagnostics.bat" not in spec_source,
          "Only the full-diagnostics BAT is retained; the extra diagnostics/profile wrappers are removed from the source archive")
    audit = audit_tool.read_text(encoding="utf-8-sig")
    check('glob("test_*.py")' in audit and 'tools" / "release_preflight.py' in audit,
          "Project audit must run all tests and release preflight")
    check('config" / "core_manifest.json' in audit and 'sha256' in audit,
          "Project audit must verify native component hashes against the canonical manifest")
    markdown = list(ROOT.rglob("*.md"))
    check(not (ROOT / ".github").exists() and markdown == [ROOT / "README.md"],
          "Only the public README markdown file is retained; no GitHub templates or internal markdown clutter")
    check(not any((ROOT / "tools").glob("TEST_*.txt")),
          "Historical per-TEST instructions must remain consolidated")
    print("PASS: stage 3 diagnostic launch and project audit tooling")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
