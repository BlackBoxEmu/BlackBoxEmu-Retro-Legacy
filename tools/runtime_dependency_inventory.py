#!/usr/bin/env python3
"""Validate the pinned UnRAR, 7-Zip Extra and SDL2 files against V2.0.1's PE inventory."""
from __future__ import annotations
import hashlib, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = {
    "UnRAR 7.23.0": {"tools/unrar/UnRAR64.dll": (412368, "894b7d2db8d6363eb12f30c7b89f48eab9e71963b8b438675bdd64c12dd59bcc")},
    "7-Zip Extra 26.06": {
        "tools/7z/7za.exe": (1328640, "dd3757f31c97e33776f2590317d4fb12f2da075db3dbb1e3f94d0f2a01d84ffa"),
        "tools/7z/7za.dll": (416256, "2fcf9cea76d55f16c8c9113b63ffb82c66e96bc679b22459436031c252916551"),
        "tools/7z/7zxa.dll": (218112, "25b19512a0482bca7db4b3e000f41ebe25bed40225dee4ccb86417b7e35a4f57"),
    },
    "SDL2 2.32.10": {"SDL2.dll": (1586176, "b37740a72a7a9706216df9f0134894bb7a850b356fd149398c67d874cbcfacb4")},
}
README_MARKERS = (
    "Genesis Plus GX Libretro core", "v1.7.4", "cores/genesis_plus_gx_libretro.dll",
    "bsnes Libretro core", "115.1", "cores/bsnes_libretro.dll",
    "Nestopia Libretro core", "2.0.0", "cores/nestopia_libretro.dll",
    "mGBA Libretro core", "0.11-212", "cores/mgba_libretro.dll",
    "SDL2 x64 runtime", "2.32.10", "SDL2.dll",
    "7-Zip Extra x64", "26.06", "tools/7z/7za.exe", "tools/7z/7za.dll", "tools/7z/7zxa.dll",
    "UnRAR x64", "7.23.0", "tools/unrar/UnRAR64.dll",
    "BlackBoxEmu Native Bridge", "bridge.c", "cores/bridge_wrapper.dll",
)

def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def validate_runtime_inventory(root: Path = ROOT, allow_missing: bool = True) -> list[str]:
    errors: list[str] = []
    readme_path = root / "README.md"
    try:
        readme = readme_path.read_text(encoding="utf-8")
    except OSError as exc:
        return [f"cannot read root README.md: {exc}"]
    missing = [marker for marker in README_MARKERS if marker.casefold() not in readme.casefold()]
    if missing:
        errors.append("root README.md is missing runtime/core descriptions: " + ", ".join(missing))

    inventory_path = root / "build/release/BINARY_SHA256.txt"
    try:
        inventory_text = inventory_path.read_text(encoding="utf-8")
    except OSError as exc:
        errors.append(f"cannot read build/release/BINARY_SHA256.txt: {exc}")
        inventory_text = ""
    inventory_rows = {}
    for line in inventory_text.splitlines():
        match = re.match(r"^([0-9a-f]{64})\s+(\d+)\s+(.+)$", line.strip())
        if match:
            digest, size, relpath = match.groups()
            inventory_rows[relpath.strip()] = (int(size), digest)

    for _component, files in EXPECTED.items():
        for relpath, expected in files.items():
            if inventory_rows.get(relpath) != expected:
                errors.append(f"build/release/BINARY_SHA256.txt: baseline row mismatch for {relpath}")
            path = root / relpath
            if not path.is_file():
                if not allow_missing:
                    errors.append(f"required runtime file is missing: {relpath}")
                continue
            actual = (path.stat().st_size, sha256(path))
            if actual != expected:
                errors.append(f"{relpath}: staged file does not match pinned size/SHA-256")
    return errors

def main() -> int:
    errors = validate_runtime_inventory(ROOT, allow_missing=True)
    if errors:
        for error in errors:
            print("[FAIL]", error)
        return 1
    expected_files = sum(len(items) for items in EXPECTED.values())
    staged = sum(1 for items in EXPECTED.values() for relpath in items if (ROOT / relpath).is_file())
    print(f"[PASS] Runtime baseline inventory: {expected_files} protected native files are documented with exact size/SHA-256.")
    print(f"[INFO] Locally staged protected files: {staged}/{expected_files}; source-only omissions are expected.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
