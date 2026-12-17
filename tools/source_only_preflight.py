#!/usr/bin/env python3
"""Static source-only preflight for the public BlackBoxEmu V2.0.1 GitHub tree."""
from __future__ import annotations
import json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from runtime_dependency_inventory import validate_runtime_inventory

PASSES: list[str] = []
FAILS: list[str] = []
def check(ok: bool, label: str, detail: str = "") -> None:
    (PASSES if ok else FAILS).append(label)
    print(("[PASS] " if ok else "[FAIL] ") + label + (f" — {detail}" if detail else ""))

def main() -> int:
    required = [
        "README.md", "README_RU.txt", "START_HERE_RU.txt", ".gitignore", ".gitattributes", "LICENSE",
        "main.py", "bridge.c", "build_blackbox_exe.bat", "build_blackbox_exe.spec", "requirements-build.txt",
        "version_info.txt", "config/core_manifest.json", "build/release/BINARY_SHA256.txt",
        "build/release/CORE_UPDATE_WORKFLOW_RU.txt", "build/release/SOURCE_ACCESS_2026-12-01_RU.txt",
        "LICENSES/UNRAR_LICENSE.txt", "LICENSES/SDL2_RELEASE_METADATA.txt", "LICENSES/7ZIP_EXTRA_METADATA.txt",
        "cores/README.txt", "tools/7z/README.txt", "tools/unrar/README.txt",
        "tools/runtime_dependency_inventory.py", "tools/source_only_preflight.py",
        "tools/project_audit.py", "tools/release_preflight.py", "tools/check_build_environment.py",
        "tools/test_build_environment_sdl_path.py", "verify_source_only.bat", "verify_project.bat",
    ]
    missing = [name for name in required if not (ROOT / name).is_file()]
    check(not missing, "Required GitHub source files", ", ".join(missing) if missing else f"{len(required)} files present")

    forbidden_suffixes = {".dll", ".exe", ".pyd", ".so", ".lib", ".obj", ".o", ".pdb", ".dylib"}
    forbidden = [p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*") if p.is_file() and p.suffix.lower() in forbidden_suffixes]
    check(not forbidden, "Source-only tree excludes native runtime/build binaries", ", ".join(forbidden) if forbidden else "no DLL/EXE/PYD/shared-library/object files")

    build_path = ROOT / "build_blackbox_exe.bat"
    build = build_path.read_text(encoding="ascii", errors="replace").lower() if build_path.is_file() else ""
    expected_native = (
        "sdl2.dll", r"tools\unrar\unrar64.dll", r"tools\7z\7za.exe", r"tools\7z\7za.dll",
        r"tools\7z\7zxa.dll", r"cores\genesis_plus_gx_libretro.dll", r"cores\bsnes_libretro.dll",
        r"cores\nestopia_libretro.dll", r"cores\mgba_libretro.dll",
    )
    check(all(token in build for token in expected_native), "Strict Windows builder still requires every local runtime payload", "source-only audit does not weaken the full-build checks")
    check('set "release_version=2.0.1"' in build and 'set "release_date=2026-12-18"' in build,
          "Windows builder version/date", "application 2.0.1 · release 2026-12-18")
    check("project_passport_ru.txt" not in build and not (ROOT / "PROJECT_PASSPORT_RU.txt").exists(),
          "Internal development passport excluded", "public guides contain user-facing build instructions")

    try:
        manifest = json.loads((ROOT / "config/core_manifest.json").read_text(encoding="utf-8"))
        keys = ("genesis", "bsnes", "nestopia", "mgba", "bridge")
        hashes_ok = all(re.fullmatch(r"[0-9a-fA-F]{64}", str(manifest.get(key, {}).get("sha256", ""))) for key in keys)
        check(hashes_ok, "Core/bridge baseline hashes retained", "five canonical SHA-256 values remain in config/core_manifest.json")
    except (OSError, json.JSONDecodeError, AttributeError) as exc:
        check(False, "Core/bridge baseline hashes retained", str(exc))

    runtime_errors = validate_runtime_inventory(ROOT, allow_missing=True)
    check(not runtime_errors, "SDL2/UnRAR/7-Zip runtime baseline inventory", "; ".join(runtime_errors) if runtime_errors else "protected size/SHA-256 records match the canonical PE inventory")

    version = (ROOT / "version_info.txt").read_text(encoding="utf-8", errors="replace") if (ROOT / "version_info.txt").is_file() else ""
    about = (ROOT / "gui/main_window.py").read_text(encoding="utf-8", errors="replace") if (ROOT / "gui/main_window.py").is_file() else ""
    ru = (ROOT / "README_RU.txt").read_text(encoding="utf-8", errors="replace") if (ROOT / "README_RU.txt").is_file() else ""
    check("2.0.1.0" in version and "2026-12-18" in version and "18.12.2026" in about and "18.12.2026" in ru,
          "Release version/date consistency", "version_info, About and Russian source-package guide all identify 2.0.1 / 18.12.2026")

    placeholders = all((ROOT / item).is_file() for item in ("cores/README.txt", "tools/7z/README.txt", "tools/unrar/README.txt"))
    check(placeholders, "Empty runtime folders have tracked README placeholders")
    check(not (ROOT / ".github").exists() and not (ROOT / "PROJECT_PASSPORT_RU.txt").exists(),
          "Public repository excludes internal passport and unrelated GitHub automation")
    tests = list((ROOT / "tools").glob("test_*.py"))
    check(len(tests) == 90, "Full regression test sources retained", f"{len(tests)} test files")

    print("\nMode: GITHUB SOURCE-ONLY PREFLIGHT")
    print(f"Summary: {len(PASSES)} passed, {len(FAILS)} failed.")
    return 1 if FAILS else 0

if __name__ == "__main__":
    raise SystemExit(main())
