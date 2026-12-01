#!/usr/bin/env python3
"""Refresh native component and consolidated PE hashes after a bridge rebuild.

The four console cores and all non-bridge PE files are protected against silent
replacement. Only cores/bridge_wrapper.dll may change during the native rebuild;
its digest and size are refreshed in both canonical release manifests.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORE_MANIFEST = ROOT / "config" / "core_manifest.json"
PE_MANIFEST = ROOT / "release" / "BINARY_SHA256_2026-12-01.txt"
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


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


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
            actual = sha256(path)
            item = manifest.get(key)
            if not isinstance(item, dict):
                raise RuntimeError(f"Invalid core manifest entry: {key}")
            expected = str(item.get("sha256", "")).strip().lower()
            if key != "bridge" and (not expected or actual != expected):
                raise RuntimeError(f"Refusing to bless changed protected core: {relpath}")
            core_hashes[relpath] = actual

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
            if relpath != BRIDGE_RELPATH and (actual_hash != expected_hash or actual_size != expected_size):
                raise RuntimeError(f"Refusing to bless changed protected PE file: {relpath}")

        if BRIDGE_RELPATH not in actual_pe:
            raise RuntimeError(f"Required bridge entry missing from PE inventory: {BRIDGE_RELPATH}")

        # Prepare both manifests only after every protected component has passed.
        for key, relpath in COMPONENTS.items():
            manifest[key]["sha256"] = core_hashes[relpath]
        new_core_text = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"

        refreshed_lines: list[str] = []
        updated_count = 0
        for line in inventory_lines:
            match = PE_LINE_RE.match(line)
            if not match:
                refreshed_lines.append(line)
                continue
            old_hash, _old_size, relpath = match.groups()
            relpath = relpath.strip()
            actual_hash, actual_size = actual_pe[relpath]
            if relpath == BRIDGE_RELPATH:
                updated_count += 1
                refreshed_lines.append(f"{actual_hash} {actual_size:12d}   {relpath}")
            else:
                refreshed_lines.append(line)
        if updated_count != 1:
            raise RuntimeError(f"Expected exactly one bridge row in PE inventory, found {updated_count}")
        new_pe_text = "\n".join(refreshed_lines) + "\n"

        _atomic_write(CORE_MANIFEST, new_core_text)
        _atomic_write(PE_MANIFEST, new_pe_text)

        for relpath, digest in core_hashes.items():
            print(f"[PASS] {relpath}: {digest}")
        bridge_hash, bridge_size = actual_pe[BRIDGE_RELPATH]
        print(f"[PASS] Updated config/core_manifest.json")
        print(f"[PASS] Updated {PE_MANIFEST.relative_to(ROOT).as_posix()} bridge row: {bridge_hash} ({bridge_size} bytes)")
        print(f"[PASS] Verified all {len(actual_pe)} PE files; only the bridge entry was eligible for refresh.")
        return 0
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as exc:
        print(f"[ERROR] Release hash refresh failed: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
