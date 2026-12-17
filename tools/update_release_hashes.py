#!/usr/bin/env python3
"""Refresh replaceable core/bridge identities before every Windows release build.

Single source of truth for live core hashes:
  * config/core_manifest.json
  * build/release/BINARY_SHA256.txt

Only the four named Libretro core DLLs and the native bridge may change. Every
other PE payload remains pinned and rejects a changed hash or size. Replacement
cores must be valid Windows x64 PE32+ binaries before any manifest is written.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import struct
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORE_MANIFEST = ROOT / "config" / "core_manifest.json"
PE_MANIFEST = ROOT / "build" / "release" / "BINARY_SHA256.txt"
BRIDGE_RELPATH = "cores/bridge_wrapper.dll"
PE_SUFFIXES = {".dll", ".exe"}
PE_LINE_RE = re.compile(r"^([0-9a-f]{64})\s+(\d+)\s+(.+)$")
COMPONENTS = {
    "genesis": "cores/genesis_plus_gx_libretro.dll",
    "bsnes": "cores/bsnes_libretro.dll",
    "bridge": BRIDGE_RELPATH,
    "nestopia": "cores/nestopia_libretro.dll",
    "mgba": "cores/mgba_libretro.dll",
}
REFRESHABLE_PE_PATHS = frozenset(COMPONENTS.values())


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def pe_format(path: Path) -> tuple[int, int]:
    """Return (COFF machine, optional-header magic); reject malformed PE files."""
    with path.open("rb") as stream:
        dos = stream.read(64)
        if len(dos) < 64 or dos[:2] != b"MZ":
            raise RuntimeError(f"Not a Windows PE file: {path.relative_to(ROOT).as_posix()}")
        pe_offset = struct.unpack_from("<I", dos, 0x3C)[0]
        if pe_offset < 64 or pe_offset > 16 * 1024 * 1024:
            raise RuntimeError(f"Invalid PE header offset: {path.relative_to(ROOT).as_posix()}")
        stream.seek(pe_offset)
        header = stream.read(26)
        if len(header) < 26 or header[:4] != b"PE\0\0":
            raise RuntimeError(f"Missing PE signature: {path.relative_to(ROOT).as_posix()}")
        machine = struct.unpack_from("<H", header, 4)[0]
        optional_magic = struct.unpack_from("<H", header, 24)[0]
        return machine, optional_magic


def require_x64_pe32_plus(path: Path) -> None:
    machine, optional_magic = pe_format(path)
    if machine != 0x8664 or optional_magic != 0x20B:
        raise RuntimeError(
            f"Expected Windows x64 PE32+ (AMD64/0x20B): {path.relative_to(ROOT).as_posix()} "
            f"has machine=0x{machine:04x}, optional_header=0x{optional_magic:04x}"
        )


def extract_mgba_display_version(path: Path) -> str | None:
    """Read mGBA's embedded VERSION string without pinning a specific release."""
    data = path.read_bytes()
    marker = b"VERSION\x00"
    search_at = 0
    while True:
        index = data.find(marker, search_at)
        if index < 0:
            return None
        search_at = index + len(marker)
        tail = data[search_at:search_at + 96].lstrip(b"\x00")
        raw = tail.split(b"\x00", 1)[0]
        try:
            text = raw.decode("ascii", errors="strict").strip()
        except UnicodeDecodeError:
            continue
        # Current upstream format: 0.11-212-<7..40 hex commit>. Also allow
        # ordinary semantic versions. Numeric build suffix remains in display.
        match = re.fullmatch(r"(\d+\.\d+(?:[.-]\d+)*?)(?:-[0-9a-fA-F]{7,40})?", text)
        if match:
            return match.group(1)
    return None


def _atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, path)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def _read_pe_inventory() -> tuple[list[str], dict[str, tuple[str, int]]]:
    try:
        lines = PE_MANIFEST.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise RuntimeError(f"Cannot read consolidated PE manifest: {exc}") from exc

    entries: dict[str, tuple[str, int]] = {}
    for line in lines:
        match = PE_LINE_RE.match(line)
        if not match:
            continue
        digest, size_text, relpath = match.groups()
        relpath = relpath.strip()
        if relpath in entries:
            raise RuntimeError(f"Duplicate path in consolidated PE manifest: {relpath}")
        entries[relpath] = (digest, int(size_text))
    if not entries:
        raise RuntimeError("Consolidated PE manifest contains no SHA-256 entries")
    return lines, entries


def main() -> int:
    try:
        manifest = json.loads(CORE_MANIFEST.read_text(encoding="utf-8"))
        if not isinstance(manifest, dict):
            raise ValueError("core manifest root must be a JSON object")

        core_hashes: dict[str, str] = {}
        for key, relpath in COMPONENTS.items():
            path = ROOT / relpath
            if not path.is_file():
                raise RuntimeError(f"Required component missing: {relpath}")
            require_x64_pe32_plus(path)
            item = manifest.get(key)
            if not isinstance(item, dict):
                raise RuntimeError(f"Invalid core manifest entry: {key}")
            expected_name = Path(relpath).name
            if str(item.get("file", "")).casefold() != expected_name.casefold():
                raise RuntimeError(
                    f"Manifest filename mismatch for {key}: expected {expected_name}, got {item.get('file')!r}"
                )
            core_hashes[relpath] = sha256(path)

        inventory_lines, expected_pe = _read_pe_inventory()
        actual_pe: dict[str, tuple[str, int]] = {}
        for path in ROOT.rglob("*"):
            if path.is_file() and path.suffix.lower() in PE_SUFFIXES:
                relpath = path.relative_to(ROOT).as_posix()
                actual_pe[relpath] = (sha256(path), path.stat().st_size)

        if set(expected_pe) != set(actual_pe):
            missing = sorted(set(expected_pe) - set(actual_pe))
            extra = sorted(set(actual_pe) - set(expected_pe))
            raise RuntimeError(f"PE inventory paths changed; missing={missing}; extra={extra}")

        for relpath, (actual_hash, actual_size) in actual_pe.items():
            expected_hash, expected_size = expected_pe[relpath]
            if relpath not in REFRESHABLE_PE_PATHS and (actual_hash != expected_hash or actual_size != expected_size):
                raise RuntimeError(f"Refusing to bless changed protected PE file: {relpath}")

        missing_refreshable = sorted(REFRESHABLE_PE_PATHS - set(actual_pe))
        if missing_refreshable:
            raise RuntimeError(f"Required refreshable component entries missing from PE inventory: {missing_refreshable}")

        # Build every updated document in memory only after all checks have passed.
        for key, relpath in COMPONENTS.items():
            manifest[key]["sha256"] = core_hashes[relpath]

        mgba_version = extract_mgba_display_version(ROOT / COMPONENTS["mgba"])
        mgba_info = manifest.get("mgba", {}).get("libretro_info")
        if isinstance(mgba_info, dict):
            mgba_info["display_version"] = mgba_version or "runtime-reported"

        new_core_text = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"

        refreshed_lines: list[str] = []
        updated_count = 0
        for line in inventory_lines:
            match = PE_LINE_RE.match(line)
            if not match:
                refreshed_lines.append(line)
                continue
            _old_hash, _old_size, relpath = match.groups()
            relpath = relpath.strip()
            actual_hash, actual_size = actual_pe[relpath]
            if relpath in REFRESHABLE_PE_PATHS:
                updated_count += 1
                refreshed_lines.append(f"{actual_hash} {actual_size:12d}   {relpath}")
            else:
                refreshed_lines.append(line)
        if updated_count != len(REFRESHABLE_PE_PATHS):
            raise RuntimeError(
                f"Expected {len(REFRESHABLE_PE_PATHS)} refreshable core/bridge rows "
                f"in PE inventory, found {updated_count}"
            )
        new_pe_text = "\n".join(refreshed_lines) + "\n"

        _atomic_write(CORE_MANIFEST, new_core_text)
        _atomic_write(PE_MANIFEST, new_pe_text)

        for relpath, digest in core_hashes.items():
            print(f"[PASS] {relpath}: {digest}")
        if mgba_version:
            print(f"[PASS] Detected mGBA display version: {mgba_version}")
        else:
            print("[WARN] mGBA VERSION string was not recognized; metadata set to runtime-reported.")
        print("[PASS] Updated config/core_manifest.json")
        print(f"[PASS] Updated {PE_MANIFEST.relative_to(ROOT).as_posix()} ({len(REFRESHABLE_PE_PATHS)} replaceable entries)")
        print(
            f"[PASS] Verified all {len(actual_pe)} PE files; refreshed four Libretro cores + bridge "
            "and protected every other PE file."
        )
        return 0
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError, struct.error) as exc:
        print(f"[ERROR] Release hash refresh failed: {exc}")
        print("[INFO] No manual SHA-256 edits are required. Replace only the named DLLs in cores/ and rerun the build.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
