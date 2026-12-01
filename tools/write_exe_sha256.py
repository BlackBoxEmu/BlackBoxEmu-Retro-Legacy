#!/usr/bin/env python3
"""Write and verify a SHA-256 text sidecar beside the built BlackBoxEmu EXE."""
from __future__ import annotations

import hashlib
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_EXE = ROOT / "dist" / "BlackBoxEmu.exe"
SIDECAR_NAME = "BlackBoxEmu_SHA256.txt"
RELEASE_LABEL = "BlackBoxEmu V2.0"
RELEASE_DATE = "01.12.2026"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_sha256_sidecar(exe_path: Path) -> tuple[Path, str]:
    exe_path = Path(exe_path)
    if not exe_path.is_file():
        raise FileNotFoundError(f"Built executable does not exist: {exe_path}")
    if exe_path.suffix.casefold() != ".exe":
        raise ValueError(f"Expected a Windows .exe file, got: {exe_path.name}")

    exe_path = exe_path.resolve()
    digest = sha256_file(exe_path)
    sidecar_path = exe_path.with_name(SIDECAR_NAME)
    size_bytes = exe_path.stat().st_size
    # The first line is compatible with sha256sum-style verification tools.
    content = (
        f"{digest}  {exe_path.name}\n"
        f"# {RELEASE_LABEL}\n"
        f"# Release date: {RELEASE_DATE}\n"
        f"# Size bytes: {size_bytes}\n"
    )

    fd, temp_name = tempfile.mkstemp(
        prefix=sidecar_path.name + ".", suffix=".tmp", dir=str(sidecar_path.parent)
    )
    try:
        with os.fdopen(fd, "w", encoding="ascii", newline="\n") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, sidecar_path)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise

    lines = sidecar_path.read_text(encoding="ascii").splitlines()
    expected_first_line = f"{sha256_file(exe_path)}  {exe_path.name}"
    if not lines or lines[0] != expected_first_line:
        raise RuntimeError("Written SHA-256 sidecar failed read-back verification")
    if len(lines[0].split()[0]) != 64:
        raise RuntimeError("Written SHA-256 sidecar contains an invalid digest")
    return sidecar_path, digest


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    exe_path = Path(args[0]) if args else DEFAULT_EXE
    if len(args) > 1:
        print("Usage: write_exe_sha256.py [path-to-BlackBoxEmu.exe]")
        return 2
    try:
        sidecar, digest = write_sha256_sidecar(exe_path)
        print(f"[PASS] SHA-256: {digest}")
        print(f"[PASS] Sidecar: {sidecar}")
        return 0
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"[ERROR] Cannot create executable SHA-256 sidecar: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
