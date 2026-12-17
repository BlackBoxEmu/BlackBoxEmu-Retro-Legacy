#!/usr/bin/env python3
"""Future-core replacement workflow guardrails."""
from __future__ import annotations
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import update_release_hashes as updater

assert updater.PE_MANIFEST.name == "BINARY_SHA256.txt"
assert updater.REFRESHABLE_PE_PATHS == frozenset(updater.COMPONENTS.values())
detected_mgba_version = updater.extract_mgba_display_version(ROOT / "cores/mgba_libretro.dll")
assert detected_mgba_version, "mGBA version marker must be detected without pinning a specific release"
current_manifest = json.loads((ROOT / "config/core_manifest.json").read_text(encoding="utf-8"))
assert current_manifest["mgba"]["libretro_info"]["display_version"] == detected_mgba_version

contract = json.loads((ROOT / "config/libretro_contracts.json").read_text(encoding="utf-8"))
assert all("sha256" not in item for item in contract["cores"].values())
source_manifest = json.loads((ROOT / "LICENSES/SOURCE_REVISION_MANIFEST.json").read_text(encoding="utf-8"))
assert all("sha256" not in item for item in source_manifest["core_source_records"])

# The normal build entrypoint is the only supported build/update launcher.
normal_build = (ROOT / "build_blackbox_exe.bat").read_text(encoding="ascii")
assert r"tools\update_release_hashes.py" in normal_build
assert "UPDATE_CORES_AND_BUILD.bat" not in normal_build
assert not (ROOT / "UPDATE_CORES_AND_BUILD.bat").exists()
workflow = (ROOT / "build/release/CORE_UPDATE_WORKFLOW_RU.txt").read_text(encoding="utf-8")
assert "build_blackbox_exe.bat" in workflow
assert "UPDATE_CORES_AND_BUILD.bat" not in workflow

bridge = (ROOT / "gui/bridge.py").read_text(encoding="utf-8-sig")
assert "if not self._ensure_supported_core(engine):" in bridge
assert "self._ensure_supported_core(engine)" in bridge.split("def _load_core", 1)[1].split("def ", 1)[0]

print("Core update workflow checks passed: normal build BAT only, single SHA source, dynamic mGBA version, startup hash guard.")
