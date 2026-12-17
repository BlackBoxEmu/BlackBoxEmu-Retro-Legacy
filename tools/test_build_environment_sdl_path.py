#!/usr/bin/env python3
"""Regression: build validation must load the SDL2.dll bundled with the project."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
SPEC = importlib.util.spec_from_file_location(
    "blackbox_check_build_environment", ROOT / "tools" / "check_build_environment.py"
)
assert SPEC is not None and SPEC.loader is not None
CHECKER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CHECKER)
EXPECTED = {
    "PyQt5": "5.15.11",
    "PyQt5-Qt5": "5.15.2",
    "PySDL2": "0.9.17",
    "PyInstaller": "6.22.3",
    "PyQt5-sip": "12.20.1",
}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)
    print("[PASS]", message)


def main() -> int:
    require(CHECKER.PROJECT_ROOT == ROOT, "Build environment checker resolves the project root")
    require(CHECKER.BUNDLED_SDL2_DLL == ROOT / "SDL2.dll", "The build checker targets the bundled SDL2.dll")
    require(CHECKER.BUNDLED_SDL2_DLL.is_file(), "The pinned SDL2 runtime is present in the release package")

    previous = os.environ.get("PYSDL2_DLL_PATH")
    imports: list[str] = []

    def fake_import(name: str):
        require(os.environ.get("PYSDL2_DLL_PATH") == str(ROOT),
                "PYSDL2_DLL_PATH is set to the project root before PySDL2 imports")
        imports.append(name)
        return object()

    try:
        os.environ["PYSDL2_DLL_PATH"] = "wrong-external-runtime"
        output = io.StringIO()
        with patch.object(CHECKER, "version", side_effect=lambda name: EXPECTED[name]), \
             patch.object(CHECKER.importlib, "import_module", side_effect=fake_import), \
             contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            result = CHECKER.main()
        require(result == 0, "Pinned build-environment validation accepts a prepared Python runtime")
        require("sdl2" in imports, "PySDL2 import is part of the build-environment verification")
        require(os.environ.get("PYSDL2_DLL_PATH") == str(ROOT), "External SDL2 overrides are not retained")

        with tempfile.TemporaryDirectory(prefix="blackboxemu-no-sdl-") as temp_dir:
            missing_root = Path(temp_dir)
            with patch.object(CHECKER, "PROJECT_ROOT", missing_root), \
                 patch.object(CHECKER, "BUNDLED_SDL2_DLL", missing_root / "SDL2.dll"), \
                 patch.object(CHECKER, "version", side_effect=lambda name: EXPECTED[name]), \
                 patch.object(CHECKER.importlib, "import_module", side_effect=AssertionError("sdl2 must not import without bundled DLL")), \
                 contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                os.environ["PYSDL2_DLL_PATH"] = "wrong-external-runtime"
                missing_result = CHECKER.main()
            require(missing_result == 1, "Missing bundled SDL2.dll is a clear validation failure")
            require("PYSDL2_DLL_PATH" not in os.environ, "A missing bundled DLL cannot silently fall back to another runtime")
    finally:
        if previous is None:
            os.environ.pop("PYSDL2_DLL_PATH", None)
        else:
            os.environ["PYSDL2_DLL_PATH"] = previous

    print("RESULT: SDL2 build-path checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
