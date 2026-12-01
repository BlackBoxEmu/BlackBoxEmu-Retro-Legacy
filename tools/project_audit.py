#!/usr/bin/env python3
"""Run the project's regression tests and release preflight into one report.

This script is intentionally standard-library-only. Run it after rebuilding the
native bridge, because release preflight verifies the bridge exports against
bridge.c and the core-manifest hashes against the actual DLLs.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOG_DIR = ROOT / "build" / "logs"
TEMP_DIR = ROOT / "build" / "temp"
REPORT = LOG_DIR / "project_audit_latest.log"
COMPONENTS = {
    "genesis": "cores/genesis_plus_gx_libretro.dll",
    "bsnes": "cores/bsnes_libretro.dll",
    "bridge": "cores/bridge_wrapper.dll",
    "nestopia": "cores/nestopia_libretro.dll",
    "mgba": "cores/mgba_libretro.dll",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def remove_python_caches() -> None:
    # Keep the source tree clean so release_preflight can verify a clean tree.
    for cache in ROOT.rglob("__pycache__"):
        if cache.is_dir():
            shutil.rmtree(cache, ignore_errors=True)
    for bytecode in ROOT.rglob("*.pyc"):
        try:
            bytecode.unlink()
        except OSError:
            pass


def main() -> int:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    TEMP_DIR.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["TEMP"] = str(TEMP_DIR)
    env["TMP"] = str(TEMP_DIR)
    env["TMPDIR"] = str(TEMP_DIR)
    env["PYTHONUTF8"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    required_native_payloads = [
        "SDL2.dll", "cores/bridge_wrapper.dll", "cores/genesis_plus_gx_libretro.dll",
        "cores/bsnes_libretro.dll", "cores/nestopia_libretro.dll", "cores/mgba_libretro.dll",
        "tools/unrar/UnRAR64.dll", "tools/7z/7za.exe", "tools/7z/7za.dll", "tools/7z/7zxa.dll",
    ]
    source_only_mode = any(not (ROOT / item).is_file() for item in required_native_payloads)
    if source_only_mode:
        env["BLACKBOX_SOURCE_ONLY"] = "1"
    else:
        env.pop("BLACKBOX_SOURCE_ONLY", None)
    env.pop("BLACKBOXEMU_FRAME_PROFILE", None)
    env.pop("BLACKBOXEMU_DIAGNOSTICS", None)

    passed = 0
    failed = 0
    started = time.strftime("%Y-%m-%d %H:%M:%S")
    with REPORT.open("w", encoding="utf-8", newline="\n") as log:
        def emit(line: str) -> None:
            print(line, flush=True)
            log.write(line + "\n")
            log.flush()

        emit("BlackBoxEmu V2.0 project audit")
        emit(f"Started: {started}")
        emit(f"Project root: {ROOT}")
        emit(f"Python: {sys.version.replace(os.linesep, ' ')}")
        emit(f"Platform: {platform.platform()} ({platform.machine()})")
        emit("")
        emit("[MANIFEST] Verify native component SHA-256")
        if source_only_mode:
            emit("[SOURCE ONLY] Native DLL/EXE payloads are intentionally not stored in this GitHub repository.")
            emit("[SOURCE ONLY] Their recorded hashes remain in config/core_manifest.json and release/BINARY_SHA256_2026-12-01.txt.")
        try:
            manifest = json.loads((ROOT / "config" / "core_manifest.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            manifest = {}
            failed += 1
            emit(f"[FAIL] Cannot load config/core_manifest.json: {exc}")
        else:
            for key, relpath in COMPONENTS.items():
                path = ROOT / relpath
                entry = manifest.get(key, {}) if isinstance(manifest, dict) else {}
                expected = str(entry.get("sha256", "")).strip().lower() if isinstance(entry, dict) else ""
                if source_only_mode:
                    if len(expected) == 64 and all(ch in "0123456789abcdef" for ch in expected):
                        emit(f"[SKIP] {key}: binary not tracked; expected SHA-256 retained in config/core_manifest.json")
                    else:
                        failed += 1
                        emit(f"[FAIL] {key}: canonical SHA-256 is missing or malformed")
                    continue
                if not path.is_file():
                    failed += 1
                    emit(f"[FAIL] {relpath}: file missing")
                    continue
                actual = sha256(path)
                if expected and actual == expected:
                    passed += 1
                    emit(f"[PASS] {key}: {relpath} SHA-256={actual}")
                else:
                    failed += 1
                    emit(f"[FAIL] {key}: {relpath} expected={expected or '<missing>'} actual={actual}")
        emit("")
        tests = sorted((ROOT / "tools").glob("test_*.py"))
        emit(f"[TESTS] Running {len(tests)} tools/test_*.py scripts")
        emit("[MODE] Source-only checks; local native binaries are verified when a complete runtime payload is present." if source_only_mode else "[MODE] Full local runtime payload checks enabled.")
        for test in tests:
            try:
                result = subprocess.run(
                    [sys.executable, str(test)], cwd=ROOT, env=env,
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, encoding="utf-8", errors="replace", timeout=180,
                )
                output = result.stdout.rstrip()
                if result.returncode == 0:
                    passed += 1
                    emit(f"[PASS] {test.relative_to(ROOT)}")
                else:
                    failed += 1
                    emit(f"[FAIL] {test.relative_to(ROOT)} (exit {result.returncode})")
                if output:
                    for line in output.splitlines():
                        emit("    " + line)
            except subprocess.TimeoutExpired as exc:
                failed += 1
                emit(f"[FAIL] {test.relative_to(ROOT)} timed out after {exc.timeout}s")
            except OSError as exc:
                failed += 1
                emit(f"[FAIL] Could not run {test.relative_to(ROOT)}: {exc}")
        emit("")
        # Tests/imports may create bytecode; remove it before the release audit.
        remove_python_caches()
        emit("[PREFLIGHT] Running tools/release_preflight.py")
        try:
            result = subprocess.run(
                [sys.executable, str(ROOT / "tools" / "release_preflight.py")],
                cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", timeout=180,
            )
            for line in result.stdout.rstrip().splitlines():
                emit(line)
            if result.returncode == 0:
                passed += 1
                emit("[PASS] Release preflight")
            else:
                failed += 1
                emit(f"[FAIL] Release preflight (exit {result.returncode})")
        except (OSError, subprocess.TimeoutExpired) as exc:
            failed += 1
            emit(f"[FAIL] Could not complete release preflight: {exc}")
        remove_python_caches()
        emit("")
        emit(f"Finished: {time.strftime('%Y-%m-%d %H:%M:%S')}")
        emit(f"Summary: {passed} passed, {failed} failed.")
        emit(f"Report saved: {REPORT}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
