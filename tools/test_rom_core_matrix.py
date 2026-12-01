#!/usr/bin/env python3
"""Regression matrix for all bundled libretro cores and ROM/platform routing."""
from __future__ import annotations

import hashlib
import json
import sys
import unittest
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import core_catalog as cc


class RomCoreMatrixTests(unittest.TestCase):
    @unittest.skipIf(os.environ.get("BLACKBOX_SOURCE_ONLY", "").strip() == "1", "core DLLs are intentionally not delivered in the source repository")
    def test_all_four_core_dlls_match_manifest_and_are_windows_pe_files(self):
        manifest = json.loads((ROOT / "config" / "core_manifest.json").read_text(encoding="utf-8"))
        for engine, filename in cc.ENGINE_CORE_FILES.items():
            with self.subTest(engine=engine):
                entry = manifest[engine]
                path = ROOT / "cores" / filename
                self.assertTrue(path.is_file(), f"missing bundled core {filename}")
                data = path.read_bytes()
                self.assertTrue(data.startswith(b"MZ"), f"{filename} is not a Windows PE DLL")
                self.assertEqual(hashlib.sha256(data).hexdigest(), entry["sha256"])
                self.assertEqual(entry["file"], filename)
                self.assertTrue(entry.get("supported_extensions"), f"{engine} must declare its ROM formats")

    def test_every_declared_system_has_a_connected_core(self):
        for spec in cc.SYSTEMS:
            if spec.key == "auto":
                continue
            with self.subTest(system=spec.key):
                self.assertIn(spec.engine, cc.ENGINE_CORE_FILES)
                self.assertTrue(spec.extensions)
                for ext in spec.extensions:
                    path = "test-game" + ext
                    self.assertTrue(cc.engine_supports_path(spec.engine, path))
                    self.assertEqual(cc.engine_for_path(path, selected_system=spec.key), spec.engine)

    def test_game_gear_rom_is_not_an_archive_and_routes_to_genesis_plus_gx(self):
        self.assertEqual(cc.system_for_path(r"C:\ROMs\Sonic.gg"), "game gear")
        self.assertEqual(cc.engine_for_path(r"C:\ROMs\Sonic.gg"), "genesis")
        self.assertTrue(cc.engine_supports_path("genesis", r"C:\ROMs\Sonic.gg"))

    def test_game_gear_archive_member_detects_console_and_core(self):
        members = ["readme.txt", "Sonic The Hedgehog.gg", "cover.png"]
        self.assertEqual(cc.system_for_archive_members(members), "game gear")
        self.assertEqual(cc.engine_for_archive_members(members), "genesis")

    def test_mgba_archive_extension_cards_and_core_are_connected(self):
        for member, system in (("GB/Game.gb", "game boy"),
                               ("GBC/Game.gbc", "game boy color"),
                               ("GBA/Game.gba", "game boy advance")):
            with self.subTest(member=member):
                self.assertEqual(cc.engine_for_archive_members(["readme.txt", member]), "mgba")
                self.assertEqual(cc.system_for_archive_members(["readme.txt", member]), system)

    def test_manifest_declares_complete_core_extension_matrix(self):
        manifest = json.loads((ROOT / "config" / "core_manifest.json").read_text(encoding="utf-8"))
        for engine, supported in (
            ("genesis", cc.GENESIS_EXTENSIONS),
            ("bsnes", cc.BSNES_EXTENSIONS),
            ("nestopia", cc.NESTOPIA_EXTENSIONS),
            ("mgba", cc.MGBA_EXTENSIONS),
        ):
            with self.subTest(engine=engine):
                self.assertEqual(set(manifest[engine]["supported_extensions"]), set(supported))


if __name__ == "__main__":
    unittest.main(verbosity=2)
