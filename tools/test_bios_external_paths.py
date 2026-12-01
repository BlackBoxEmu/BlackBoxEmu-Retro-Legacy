#!/usr/bin/env python3
"""Regression tests for external/Unicode BIOS folder selection."""
from __future__ import annotations

import tempfile
import unittest
import sys
import os
import stat
from pathlib import Path

from source_helpers import read_settings_source
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from gui.bios_catalog import FDS_BIOS_MD5, MGBA_BIOS_MD5, MGBA_BIOS_SIZES, MGBA_BIOS_CANONICAL, resolve_bios_directory, scan_bios_folder
from gui.bridge import BlackBoxBridge

SETTINGS = read_settings_source(ROOT, encoding="utf-8")
BRIDGE = (ROOT / "gui" / "bridge.py").read_text(encoding="utf-8")


class ExternalBiosPathTests(unittest.TestCase):
    def test_runtime_temp_cleanup_retries_readonly_extracted_files(self):
        with tempfile.TemporaryDirectory(prefix="BlackBoxEmu-readonly-cleanup-") as tmp:
            stage = Path(tmp) / f"bbemu_archive_{os.getpid()}_readonly"
            nested = stage / "nested"
            nested.mkdir(parents=True)
            file_path = nested / "read-only.rom"
            file_path.write_bytes(b"app-owned staging data")
            file_path.chmod(stat.S_IREAD)
            self.assertTrue(BlackBoxBridge._rmtree_retry(str(stage), attempts=2, delay=0))
            self.assertFalse(stage.exists())

    def test_legacy_runtime_root_and_build_cache_are_removed(self):
        with tempfile.TemporaryDirectory(prefix="BlackBoxEmu-legacy-cleanup-") as tmp:
            legacy = Path(tmp) / "runtime_tmp"
            build_temp = legacy / "build"
            build_temp.mkdir(parents=True)
            (build_temp / "junk.tmp").write_bytes(b"generated")
            BlackBoxBridge._hide_legacy_runtime_dir(str(legacy))
            self.assertFalse(legacy.exists())

    def test_legacy_runtime_cleanup_does_not_follow_build_symlink(self):
        with tempfile.TemporaryDirectory(prefix="BlackBoxEmu-legacy-cleanup-") as tmp:
            project = Path(tmp) / "project"
            legacy = project / "runtime_tmp"
            outside = Path(tmp) / "outside"
            outside.mkdir(parents=True)
            (outside / "keep.txt").write_text("keep", encoding="utf-8")
            legacy.mkdir(parents=True)
            try:
                (legacy / "build").symlink_to(outside, target_is_directory=True)
            except OSError:
                self.skipTest("Symlink creation is not permitted on this platform")
            BlackBoxBridge._hide_legacy_runtime_dir(str(legacy))
            self.assertTrue((outside / "keep.txt").exists())

    def test_empty_hidden_runtime_root_is_removed(self):
        with tempfile.TemporaryDirectory(prefix="BlackBoxEmu-temp-cleanup-") as tmp:
            runtime_root = Path(tmp) / ".bb_runtime"
            runtime_root.mkdir()
            bridge = BlackBoxBridge.__new__(BlackBoxBridge)
            bridge.runtime_temp_dir = str(runtime_root)
            bridge._remove_empty_runtime_temp_dir()
            self.assertFalse(runtime_root.exists())

    def test_runtime_root_with_live_payload_is_not_removed(self):
        with tempfile.TemporaryDirectory(prefix="BlackBoxEmu-temp-cleanup-") as tmp:
            runtime_root = Path(tmp) / ".bb_runtime"
            runtime_root.mkdir()
            keep_file = runtime_root / "keep-active-stage.bin"
            keep_file.write_bytes(b"active")
            bridge = BlackBoxBridge.__new__(BlackBoxBridge)
            bridge.runtime_temp_dir = str(runtime_root)
            bridge._remove_empty_runtime_temp_dir()
            self.assertTrue(keep_file.exists())

    def test_external_absolute_paths_are_kept(self):
        with tempfile.TemporaryDirectory(prefix="bios-папка-外部-") as tmp:
            base = Path(tmp) / "проект"
            external = Path(tmp) / "另一個資料夾" / "BIOS Ελληνικά"
            base.mkdir()
            external.mkdir(parents=True)
            resolved = resolve_bios_directory(str(external), str(base))
            self.assertEqual(Path(resolved), external.resolve())
            self.assertNotEqual(Path(resolved).parent, base.resolve())

    def test_relative_nondefault_bios_path_resolves_from_project(self):
        with tempfile.TemporaryDirectory(prefix="Проект-") as tmp:
            base = Path(tmp)
            relative = "資料/ファームウェア"
            expected = (base / relative).resolve()
            self.assertEqual(Path(resolve_bios_directory(relative, base)), expected)

    def test_default_bios_token_still_uses_project_bios(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(
                Path(resolve_bios_directory("bios", tmp)),
                (Path(tmp) / "bios").resolve(),
            )

    def test_settings_no_longer_warns_about_portable_external_bios(self):
        self.assertNotIn("BIOS files must be selected from inside the project folder", SETTINGS)
        self.assertNotIn("BIOS можно выбирать только внутри папки проекта", SETTINGS)
        self.assertIn('safe_paths[key] = ("bios" if value.strip().casefold() == "bios"', SETTINGS)
        self.assertIn('self.data.setdefault("paths", {})["bios"] = path', SETTINGS)

    def test_bridge_accepts_external_bios_and_does_not_write_to_source(self):
        self.assertNotIn("BIOS paths outside the project folder are disabled in portable mode", BRIDGE)
        self.assertIn("self.bios_dir = bios_candidate", BRIDGE)
        self.assertIn("self._refresh_system_bios_stage()", BRIDGE)
        self.assertIn("Source BIOS files are strictly read-only", BRIDGE)
        self.assertIn('"disksys.rom", "custom.pal"', BRIDGE)
        self.assertIn("content_aliases = set(detect_known_bios_aliases(source))", BRIDGE)
        self.assertIn("for alias in content_aliases:", BRIDGE)
        self.assertIn('verified_name = MGBA_BIOS_CANONICAL.get(detected_key or "")', BRIDGE)
        self.assertIn("desired_files.setdefault(verified_name, source)", BRIDGE)
        self.assertIn("if verified_name:", BRIDGE)
        self.assertIn("detected_mgba_key = detect_mgba_bios_family(source)", BRIDGE)

    def test_fds_custom_filename_is_supported_by_content(self):
        catalog = (ROOT / "gui" / "bios_catalog.py").read_text(encoding="utf-8")
        self.assertIn('FDS_BIOS_MD5 = "ca30b50f880eb660a320674ed365ef7a"', catalog)
        self.assertIn('FDS_BIOS_MD5: ("disksys.rom",)', catalog)
        self.assertIn("detect_known_bios_aliases", BRIDGE)
        self.assertIn("for alias in content_aliases:", BRIDGE)
        self.assertIn('os.replace(temporary, destination)', BRIDGE)

    def test_mgba_invalid_named_bios_is_not_staged_and_valid_renamed_file_is_staged(self):
        class FakeDigest:
            def __init__(self, value): self.value = value
            def update(self, _chunk): pass
            def hexdigest(self): return self.value

        with tempfile.TemporaryDirectory(prefix="mGBA-BIOS-stage-") as tmp:
            root = Path(tmp)
            source_dir = root / "BIOS"
            stage_dir = root / ".bb_runtime" / "system-bios"
            source_dir.mkdir()
            (root / ".bb_runtime").mkdir()
            invalid = source_dir / "gba_bios.bin"
            invalid.write_bytes(b"incorrect content")
            valid = source_dir / "firmware-renamed.dat"
            valid.write_bytes(b"x" * MGBA_BIOS_SIZES["gba_bios"])

            bridge = BlackBoxBridge.__new__(BlackBoxBridge)
            bridge.runtime_temp_dir = str(root / ".bb_runtime")
            bridge._bios_system_stage_dir = str(stage_dir)
            bridge._temp_pid = 12345
            bridge.bios_dir = str(source_dir)
            bridge._system_dir_bytes = b""
            bridge._windows_short_path = lambda path: path

            # The first file is wrong-size and must not be staged by name;
            # the renamed image is accepted only through the expected MD5.
            with patch("gui.bios_catalog.hashlib.md5", return_value=FakeDigest(MGBA_BIOS_MD5["gba_bios"])):
                bridge._refresh_system_bios_stage()
            staged = stage_dir / "gba_bios.bin"
            self.assertTrue(staged.is_file())
            self.assertEqual(staged.read_bytes(), valid.read_bytes())
            self.assertEqual(invalid.read_bytes(), b"incorrect content")
            self.assertEqual(valid.read_bytes(), b"x" * MGBA_BIOS_SIZES["gba_bios"])


    def test_mgba_valid_bios_with_wrong_canonical_name_is_staged_by_content(self):
        class FakeDigest:
            def __init__(self, value): self.value = value
            def update(self, _chunk): pass
            def hexdigest(self): return self.value

        with tempfile.TemporaryDirectory(prefix="mGBA-BIOS-misnamed-") as tmp:
            root = Path(tmp)
            source_dir = root / "BIOS"
            stage_dir = root / ".bb_runtime" / "system-bios"
            source_dir.mkdir()
            (root / ".bb_runtime").mkdir()
            # The file name claims GBC, but its exact image identity is GBA.
            misnamed = source_dir / "gbc_bios.bin"
            payload = b"g" * MGBA_BIOS_SIZES["gba_bios"]
            misnamed.write_bytes(payload)

            bridge = BlackBoxBridge.__new__(BlackBoxBridge)
            bridge.runtime_temp_dir = str(root / ".bb_runtime")
            bridge._bios_system_stage_dir = str(stage_dir)
            bridge._temp_pid = 12346
            bridge.bios_dir = str(source_dir)
            bridge._system_dir_bytes = b""
            bridge._windows_short_path = lambda path: path

            with patch("gui.bios_catalog.hashlib.md5", return_value=FakeDigest(MGBA_BIOS_MD5["gba_bios"])):
                bridge._refresh_system_bios_stage()
            self.assertTrue((stage_dir / "gba_bios.bin").is_file())
            self.assertFalse((stage_dir / "gbc_bios.bin").exists())
            self.assertEqual((stage_dir / "gba_bios.bin").read_bytes(), payload)
            self.assertEqual(misnamed.read_bytes(), payload, "source BIOS file must remain untouched")

    def test_bridge_runtime_paths_accept_external_bios_read_only(self):
        with tempfile.TemporaryDirectory(prefix="blackbox-runtime-路徑-") as tmp:
            base = Path(tmp) / "project"
            bios = Path(tmp) / "另一个目录" / "固件只读"
            runtime_temp = base / ".bb_runtime"
            base.mkdir()
            bios.mkdir(parents=True)
            runtime_temp.mkdir()
            bridge = BlackBoxBridge.__new__(BlackBoxBridge)
            bridge.base_dir = str(base)
            bridge.runtime_temp_dir = str(runtime_temp)
            bridge._bios_system_stage_dir = str(runtime_temp / "BlackBoxEmu_system_bios_test")
            bridge._temp_pid = 87654
            bridge.bios_dir = str(base / "bios")
            bridge.save_dir = str(base / "saves")
            bridge.state_dir = str(base / "states")
            bridge.config_dir = str(base / "config")
            bridge.state_slots_metadata_path = str(base / "states" / "slots.json")
            bridge._system_dir_bytes = b""
            bridge._save_dir_bytes = b""
            bridge._windows_short_path = lambda path: path

            bridge.set_runtime_paths({
                "bios": str(bios), "saves": "saves", "states": "states", "config": "config",
            })
            self.assertEqual(Path(bridge.bios_dir), bios.resolve())
            self.assertTrue(bios.is_dir())
            self.assertTrue((runtime_temp / "BlackBoxEmu_system_bios_test").is_dir())
            self.assertFalse((bios / "disksys.rom").exists())
            self.assertTrue(bridge._system_dir_bytes.decode().endswith("BlackBoxEmu_system_bios_test"))

    def test_unchanged_bios_path_does_not_rebuild_stage_on_settings_apply(self):
        with tempfile.TemporaryDirectory(prefix="blackbox-bios-no-rescan-") as tmp:
            base = Path(tmp) / "project"
            bios = base / "bios"
            runtime_temp = base / ".bb_runtime"
            stage = runtime_temp / "BlackBoxEmu_system_bios_test"
            bios.mkdir(parents=True)
            stage.mkdir(parents=True)
            runtime_temp.mkdir(exist_ok=True)
            bridge = BlackBoxBridge.__new__(BlackBoxBridge)
            bridge.base_dir = str(base)
            bridge.runtime_temp_dir = str(runtime_temp)
            bridge._bios_system_stage_dir = str(stage)
            bridge._temp_pid = 13579
            bridge.bios_dir = str(bios)
            bridge.save_dir = str(base / "saves")
            bridge.state_dir = str(base / "states")
            bridge.config_dir = str(base / "config")
            bridge.state_slots_metadata_path = str(base / "states" / "slots.json")
            bridge._system_dir_bytes = b""
            bridge._save_dir_bytes = b""
            bridge._windows_short_path = lambda path: path

            with patch.object(bridge, "_refresh_system_bios_stage") as refresh:
                bridge.set_runtime_paths({
                    "bios": "bios", "saves": "saves", "states": "states", "config": "config",
                })
                refresh.assert_not_called()

    def test_runtime_copies_bios_from_unicode_external_folder_without_mutating_source(self):
        class FakeDigest:
            def update(self, _chunk):
                pass
            def hexdigest(self):
                return FDS_BIOS_MD5

        with tempfile.TemporaryDirectory(prefix="BlackBoxEmu-проект-") as tmp:
            root = Path(tmp)
            source_dir = root / "外部 BIOS папка"
            stage_dir = root / ".bb_runtime" / "BlackBoxEmu_system_bios_test"
            source_dir.mkdir(parents=True)
            (root / ".bb_runtime").mkdir()
            source_file = source_dir / "фамикон系统固件.bin"
            payload = b"x" * 8192
            source_file.write_bytes(payload)

            bridge = BlackBoxBridge.__new__(BlackBoxBridge)
            bridge.runtime_temp_dir = str(root / ".bb_runtime")
            bridge._bios_system_stage_dir = str(stage_dir)
            bridge._temp_pid = 98765
            bridge.bios_dir = str(source_dir)
            bridge._system_dir_bytes = b""
            bridge._windows_short_path = lambda path: path

            with patch("gui.bridge.hashlib.md5", return_value=FakeDigest()):
                bridge._refresh_system_bios_stage()

            staged = stage_dir / "disksys.rom"
            self.assertTrue(staged.is_file())
            self.assertEqual(staged.read_bytes(), payload)
            self.assertEqual(source_file.read_bytes(), payload)
            self.assertEqual(sorted(p.name for p in source_dir.iterdir()), [source_file.name])
            self.assertEqual(bridge._system_dir_bytes, str(stage_dir).encode())
            self.assertTrue(bridge._has_staged_fds_bios())

    def test_bsnes_firmware_with_cyrillic_name_is_staged_and_found_by_canonical_alias(self):
        class FakeDigest:
            def update(self, _chunk):
                pass
            def hexdigest(self):
                return "d3a44ba7d42a74d3ac58cb9c14c6a5ca"

        with tempfile.TemporaryDirectory(prefix="BlackBoxEmu-BIOS-кириллица-") as tmp:
            root = Path(tmp)
            source_dir = root / "BIOS" / "Русские файлы"
            runtime = root / ".bb_runtime"
            stage_dir = runtime / "BlackBoxEmu_system_bios_test"
            source_dir.mkdir(parents=True)
            runtime.mkdir(exist_ok=True)
            source_file = source_dir / "БИОС № 4 — турбо.rom"
            payload = b"s" * 262144
            source_file.write_bytes(payload)

            bridge = BlackBoxBridge.__new__(BlackBoxBridge)
            bridge.runtime_temp_dir = str(runtime)
            bridge._bios_system_stage_dir = str(stage_dir)
            bridge._temp_pid = 98766
            bridge.bios_dir = str(source_dir.parent)
            bridge._system_dir_bytes = b""
            bridge._windows_short_path = lambda path: path

            with patch("gui.bios_catalog.hashlib.md5", return_value=FakeDigest()):
                bridge._refresh_system_bios_stage()
                candidate = bridge._find_bios_candidate(("STBIOS.bin", "STBIOS.sfc", "STBIOS.smc"))

            staged = stage_dir / "STBIOS.bin"
            self.assertTrue(staged.is_file())
            self.assertEqual(staged.read_bytes(), payload)
            self.assertEqual(candidate, str(staged))
            self.assertEqual(source_file.read_bytes(), payload)
            self.assertEqual(source_file.name, "БИОС № 4 — турбо.rom")

    def test_bios_catalog_reports_custom_filename_by_content(self):
        class FakeDigest:
            def update(self, _chunk):
                pass
            def hexdigest(self):
                return FDS_BIOS_MD5

        with tempfile.TemporaryDirectory(prefix="BIOS-日本語-") as tmp:
            source = Path(tmp) / "任意の名前.rom"
            source.write_bytes(b"x" * 8192)
            with patch("gui.bios_catalog.hashlib.md5", return_value=FakeDigest()):
                found = scan_bios_folder(tmp)
            self.assertEqual(found["nes_fds"], [source.name])


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ExternalBiosPathTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)
