#!/usr/bin/env python3
"""Build bridge_wrapper.dll safely when the project path contains Unicode.

The compiler is always invoked from an ASCII-only staging directory. Source and
output files are copied between the project tree and that directory using
Python's Unicode-aware filesystem APIs, so MinGW/Clang never need to parse a
Cyrillic project path from argv or use it as their current working directory.
"""
from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

SUPPORTED_PYTHON = {(3, 11), (3, 12), (3, 13), (3, 14)}


def _is_ascii_path(path: str | os.PathLike[str]) -> bool:
    try:
        os.fspath(path).encode("ascii")
        return True
    except UnicodeEncodeError:
        return False


def _windows_short_path(path: str) -> str | None:
    """Return an 8.3 path when Windows has one; otherwise return None."""
    if os.name != "nt":
        return None
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        get_short = kernel32.GetShortPathNameW
        get_short.argtypes = (ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint)
        get_short.restype = ctypes.c_uint
        capacity = 32768
        buffer = ctypes.create_unicode_buffer(capacity)
        length = get_short(path, buffer, capacity)
        if 0 < length < capacity:
            candidate = buffer.value
            if candidate and _is_ascii_path(candidate):
                return candidate
    except (AttributeError, OSError, ValueError):
        pass
    return None


def _candidate_stage_parents() -> list[Path]:
    r"""Return only the project-local native-build staging directory.

    Never fall back to Windows TEMP, C:\Windows\Temp, /tmp, or a user
    profile directory. If an ASCII-only compiler path cannot be provided for
    the project's own build\temp directory, fail closed instead of writing
    transient files outside the project.
    """
    root = Path(__file__).resolve().parents[1]
    local_temp = root / "build" / "temp"
    try:
        local_temp.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise RuntimeError(f"Cannot create project-local build\\temp: {exc}") from exc

    root_real = os.path.normcase(os.path.realpath(root))
    temp_real = os.path.normcase(os.path.realpath(local_temp))
    try:
        inside_project = os.path.commonpath([root_real, temp_real]) == root_real
    except (ValueError, OSError):
        inside_project = False
    if not inside_project:
        raise RuntimeError("Project-local build\\temp resolves outside the project; refusing external staging.")

    if os.name == "nt" and not _is_ascii_path(local_temp):
        # Try the 8.3 alias of the already-created project-local path. Do not
        # substitute an OS Temp folder if short names are unavailable.
        short_temp = _windows_short_path(str(local_temp))
        if not short_temp or not _is_ascii_path(short_temp):
            raise RuntimeError(
                "The project path is not ASCII and has no available ASCII 8.3 path. "
                "Native bridge build is stopped to keep all temporary data inside project\\build\\temp; "
                "move the project to an ASCII-only path or enable 8.3 short names."
            )
        local_temp = Path(short_temp)

    if not _is_ascii_path(local_temp):
        raise RuntimeError(
            "Native bridge staging needs an ASCII-only project-local build\\temp path; "
            "system temporary folders are not used."
        )
    return [local_temp]


def _make_ascii_stage() -> Path:
    errors: list[str] = []
    for parent in _candidate_stage_parents():
        if not _is_ascii_path(parent):
            continue
        try:
            if not parent.is_dir():
                parent.mkdir(parents=True, exist_ok=True)
            if not parent.is_dir():
                continue
            stage = Path(tempfile.mkdtemp(prefix="BBEmuBridge_", dir=str(parent)))
            if not _is_ascii_path(stage):
                shutil.rmtree(stage, ignore_errors=True)
                continue
            return stage
        except OSError as exc:
            errors.append(f"{parent}: {exc}")
    details = "; ".join(errors[-3:]) or "no writable ASCII-only temporary directory found"
    raise RuntimeError(
        "Cannot create an ASCII-only native-build staging folder. "
        "Check project write access and ensure an ASCII-only project-local build\\temp path is available. "
        + details
    )


def _choose_compiler() -> tuple[str, str, list[str]]:
    requested = os.environ.get("BLACKBOX_CC", "").strip().lower()
    clang = shutil.which("clang")
    gcc = shutil.which("gcc")
    if requested == "clang":
        if not clang:
            raise RuntimeError("BLACKBOX_CC=clang was requested, but clang was not found on PATH.")
        return "clang", clang, ["--target=x86_64-pc-windows-msvc", "-O2", "-std=c11", "-shared"]
    if requested in {"mingw", "gcc"}:
        if not gcc and Path(r"C:\mingw64\bin\gcc.exe").is_file():
            gcc = r"C:\mingw64\bin\gcc.exe"
        if not gcc:
            raise RuntimeError(
                "BLACKBOX_CC selects MinGW, but gcc was not found on PATH or C:\\mingw64\\bin."
            )
        return "mingw", gcc, ["-O2", "-std=c11", "-shared"]
    if clang:
        return "clang", clang, ["--target=x86_64-pc-windows-msvc", "-O2", "-std=c11", "-shared"]
    if not gcc and Path(r"C:\mingw64\bin\gcc.exe").is_file():
        gcc = r"C:\mingw64\bin\gcc.exe"
    if gcc:
        return "mingw", gcc, ["-O2", "-std=c11", "-shared"]
    raise RuntimeError(
        "No supported native compiler found. Install LLVM/Clang or MinGW-w64 and retry."
    )


def _compile(stage: Path, source: Path, compiler_kind: str, compiler: str, base_args: list[str]) -> Path:
    staged_source = stage / "bridge.c"
    staged_output = stage / "bridge_wrapper.dll"
    shutil.copy2(source, staged_source)
    args = [compiler, *base_args, "-o", str(staged_output), str(staged_source)]
    if compiler_kind == "clang":
        args.append("-lwinmm")
    else:
        args.extend(("-lwinmm", "-lm"))
    print(f"[BUILD] Compiler: {compiler_kind} ({compiler})")
    print("[BUILD] Staging paths are ASCII-only; project paths may contain Russian characters.")
    print(f"[BUILD] Working directory: {stage}")
    completed = subprocess.run(
        args,
        cwd=str(stage),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if completed.stdout:
        print(completed.stdout.rstrip())
    if completed.returncode != 0:
        raise RuntimeError(f"Native compiler exited with code {completed.returncode}.")
    if not staged_output.is_file() or staged_output.stat().st_size < 1024:
        raise RuntimeError("Compiler reported success but bridge_wrapper.dll is missing or unexpectedly small.")
    return staged_output


def rebuild() -> int:
    if sys.version_info[:2] not in SUPPORTED_PYTHON or sys.maxsize <= 2**32:
        version = f"{sys.version_info.major}.{sys.version_info.minor}"
        print(f"[ERROR] Python 3.11-3.14 x64 is required; current interpreter is {version}.")
        return 1

    root = Path(__file__).resolve().parents[1]
    source = root / "bridge.c"
    output = root / "cores" / "bridge_wrapper.dll"
    if not source.is_file():
        print(f"[ERROR] Native bridge source not found: {source}")
        return 1
    if not output.parent.is_dir():
        print(f"[ERROR] Core output folder not found: {output.parent}")
        return 1

    stage: Path | None = None
    staged_output: Path | None = None
    temporary_target: Path | None = None
    try:
        compiler_kind, compiler, compiler_args = _choose_compiler()
        stage = _make_ascii_stage()
        staged_output = _compile(stage, source, compiler_kind, compiler, compiler_args)
        # Write beside the destination and atomically replace it only after a full
        # successful compile. Python's filesystem APIs support Unicode paths.
        temporary_target = output.with_name(f"bridge_wrapper.{uuid.uuid4().hex}.new.dll")
        shutil.copy2(staged_output, temporary_target)
        os.replace(temporary_target, output)
        temporary_target = None
        print(f"[PASS] Native bridge rebuilt: {output}")
        print(f"[PASS] Output size: {output.stat().st_size} bytes")
        print("[NOTE] If rebuild_video_bridge.bat was used, its next step refreshes release hashes.")
        return 0
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"[ERROR] Native bridge build failed: {exc}")
        return 1
    finally:
        if temporary_target is not None:
            try:
                temporary_target.unlink(missing_ok=True)
            except OSError:
                pass
        if stage is not None:
            shutil.rmtree(stage, ignore_errors=True)


def main() -> int:
    return rebuild()


if __name__ == "__main__":
    raise SystemExit(main())
