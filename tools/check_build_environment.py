"""Validate the pinned Windows x64 ONEFILE build environment.

Kept in a standalone script instead of a Python -c string inside BAT because
CMD.EXE interprets percent signs in inline Python source as environment-variable
syntax, corrupting %-format strings before Python can parse them.
"""
from __future__ import annotations

import importlib
import os
import re
import struct
import sys
from pathlib import Path
from importlib.metadata import PackageNotFoundError, version

EXPECTED_PACKAGES = {
    "PyQt5": "5.15.11",
    "PyQt5-Qt5": "5.15.2",
    "PySDL2": "0.9.17",
    "PyInstaller": "6.22.3",
}
SUPPORTED_PYTHON = {(3, 13), (3, 14)}
PROJECT_ROOT = Path(__file__).resolve().parents[1]
BUNDLED_SDL2_DLL = PROJECT_ROOT / "SDL2.dll"
# PyQt5 5.15.11 declares PyQt5-sip<13,>=12.15 in its upstream wheel metadata.
SIP_MIN_VERSION = (12, 15, 0)
SIP_MAX_VERSION = (13, 0, 0)
SIP_REQUIREMENT = ">=12.15,<13"


def is_supported_pyqt5_sip(version_string: str) -> bool:
    """Return whether an installed PyQt5-sip version meets PyQt5 5.15.11's metadata."""
    match = re.fullmatch(
        r"(\d+)\.(\d+)(?:\.(\d+))?(?:\+[A-Za-z0-9.]+)?",
        version_string.strip(),
    )
    if match is None:
        return False
    parsed = tuple(int(part or 0) for part in match.groups())
    return SIP_MIN_VERSION <= parsed < SIP_MAX_VERSION


IMPORTS = {
    "PyQt5": "PyQt5.QtCore",
    "PySDL2": "sdl2",
    "PyInstaller": "PyInstaller",
}


def main() -> int:
    errors: list[str] = []
    python_version = sys.version.split()[0]

    # BlackBoxEmu ships the exact audited SDL2 runtime beside this project.
    # Pin PySDL2 to that directory before importing sdl2; relying on PATH or
    # another Python installation makes the build depend on machine state.
    bundled_sdl2_available = BUNDLED_SDL2_DLL.is_file()
    if bundled_sdl2_available:
        os.environ["PYSDL2_DLL_PATH"] = str(PROJECT_ROOT)
        print(f"[CHECK] PySDL2 runtime: project-local SDL2.dll ({PROJECT_ROOT})")
    else:
        # A GitHub source-only checkout intentionally has no native runtime files.
        # Defer the SDL2 import until the build's explicit required-payload check,
        # which reports the missing SDL2.dll by its exact project-relative path.
        os.environ.pop("PYSDL2_DLL_PATH", None)
        print(f"[DEFER] Project-local SDL2.dll is not staged yet: {BUNDLED_SDL2_DLL}")
    bits = struct.calcsize("P") * 8
    print(f"[CHECK] Interpreter: Python {python_version}, {bits}-bit")

    if sys.version_info[:2] not in SUPPORTED_PYTHON:
        errors.append(
            f"Python version {sys.version_info.major}.{sys.version_info.minor} is unsupported; "
            "use Python 3.13 x64 (preferred) or Python 3.14 x64"
        )
    if bits != 64:
        errors.append(f"Python is {bits}-bit; a 64-bit interpreter is required")

    actual_versions: dict[str, str] = {}
    for distribution, expected in EXPECTED_PACKAGES.items():
        try:
            actual = version(distribution)
        except PackageNotFoundError:
            errors.append(f"{distribution} is not installed; required version is {expected}")
            continue
        actual_versions[distribution] = actual
        if actual != expected:
            errors.append(f"{distribution} version mismatch: found {actual}, required {expected}")
            continue
        import_name = IMPORTS.get(distribution)
        if import_name:
            if distribution == "PySDL2" and not bundled_sdl2_available:
                print("[DEFER] PySDL2 native import will be checked after SDL2.dll is staged")
                continue
            try:
                importlib.import_module(import_name)
            except Exception as exc:
                errors.append(f"{distribution} {actual} cannot be imported: {type(exc).__name__}: {exc}")

    try:
        sip_actual = version("PyQt5-sip")
    except PackageNotFoundError:
        errors.append(f"PyQt5-sip is not installed; PyQt5 5.15.11 requires {SIP_REQUIREMENT}")
    else:
        actual_versions["PyQt5-sip"] = sip_actual
        if not is_supported_pyqt5_sip(sip_actual):
            errors.append(
                f"PyQt5-sip version mismatch: found {sip_actual}, "
                f"PyQt5 5.15.11 requires {SIP_REQUIREMENT}"
            )

    if errors:
        for error in errors:
            print(f"[FAIL] {error}", file=sys.stderr)
        print("[ERROR] Build environment validation failed; no packages were installed.", file=sys.stderr)
        return 1

    print(
        "[PASS] Build dependencies OK: "
        f"Python {python_version} / PyQt5 {actual_versions['PyQt5']} / "
        f"Qt runtime wheel {actual_versions['PyQt5-Qt5']} / PyQt5-sip {actual_versions['PyQt5-sip']} / "
        f"PySDL2 {actual_versions['PySDL2']} / PyInstaller {actual_versions['PyInstaller']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
