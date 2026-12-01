#!/usr/bin/env python3
"""Dependency-free regional override regression tests for BlackBoxEmu V1.1.4."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

from source_helpers import read_settings_source

from source_helpers import read_main_window_source

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core_catalog import (
    migrate_legacy_region_preferences,
    normalize_genesis_region,
    normalize_nestopia_system,
    normalize_region_override,
    region_choices_for_engine,
    region_engine_for_selection,
)
from gui.bridge import BlackBoxBridge
import main as launcher


class RegionSupportTests(unittest.TestCase):
    def test_one_shared_region_menu_is_used_by_all_engines(self):
        expected = ["auto", "ntsc-u", "pal", "ntsc-j", "famicom", "dendy"]
        for engine in ("genesis", "bsnes", "nestopia", "mgba", "auto"):
            with self.subTest(engine=engine):
                self.assertEqual([key for key, _ in region_choices_for_engine(engine, "EN")], expected)

    def test_region_combo_callback_exists_and_marks_settings_dirty(self):
        source = read_settings_source(ROOT, encoding="utf-8")
        self.assertIn("self.region_combo.currentIndexChanged.connect(self._region_changed)", source)
        self.assertIn("    def _region_changed(self, *_args):", source)
        handler = source.split("    def _region_changed(self, *_args):", 1)[1].split("    def _system_changed", 1)[0]
        self.assertIn("self._store_current_region()", handler)
        self.assertIn("self._update_region_info()", handler)
        self.assertIn("self._mark_dirty()", handler)

    def test_shared_regions_map_to_supported_core_tokens(self):
        self.assertEqual(normalize_genesis_region("NTSC-U — USA — 60 Hz"), "ntsc-u")
        self.assertEqual(normalize_genesis_region("Europe"), "pal")
        self.assertEqual(normalize_genesis_region("Japan"), "ntsc-j")
        self.assertEqual(normalize_genesis_region("Famicom"), "ntsc-j")
        self.assertEqual(normalize_genesis_region("Dendy"), "pal")
        for value, expected in (("auto", "auto"), ("ntsc-u", "ntsc"), ("pal", "pal"),
                                ("ntsc-j", "famicom"), ("famicom", "famicom"), ("dendy", "dendy")):
            self.assertEqual(normalize_nestopia_system(value), expected)

    @unittest.skipIf(os.environ.get("BLACKBOX_SOURCE_ONLY", "").strip() == "1", "native core DLL is not tracked in the GitHub source repository")
    def test_bundled_bsnes_does_not_advertise_a_fake_region_option(self):
        self.assertEqual(len(region_choices_for_engine("bsnes", "EN")), 6)
        binary = (ROOT / "cores" / "bsnes_libretro.dll").read_bytes()
        self.assertNotIn(b"bsnes_region", binary)

    def test_auto_engine_uses_selected_system_for_status(self):
        self.assertEqual(region_engine_for_selection("auto", "nes / famicom"), "nestopia")
        self.assertEqual(region_engine_for_selection("auto", "snes / super famicom"), "bsnes")
        self.assertEqual(region_engine_for_selection("auto", "auto"), "genesis")
        self.assertEqual(region_engine_for_selection("nestopia", "auto"), "nestopia")
        self.assertEqual(region_engine_for_selection("auto", "game boy advance"), "mgba")

    def test_legacy_region_values_migrate_to_one_shared_field(self):
        cases = (
            ("Dendy", "dendy"), ("Famicom", "famicom"), ("NES-NTSC", "ntsc-u"),
            ("NES-PAL", "pal"), ("NTSC-J — Япония — 60 Гц", "ntsc-j"),
        )
        for legacy, expected in cases:
            with self.subTest(legacy=legacy):
                data = {"system_region": legacy, "nestopia_system_region": "auto", "nestopia_favored_system": "pal"}
                self.assertIs(migrate_legacy_region_preferences(data), data)
                self.assertEqual(data["system_region"], expected)
                self.assertNotIn("nestopia_system_region", data)
                self.assertNotIn("nestopia_favored_system", data)

    def test_legacy_nestopia_choice_is_preserved_when_global_was_auto(self):
        data = {"system_region": "auto", "nestopia_system_region": "dendy", "nestopia_favored_system": "pal"}
        migrate_legacy_region_preferences(data)
        self.assertEqual(data["system_region"], "dendy")
        self.assertNotIn("nestopia_system_region", data)
        self.assertNotIn("nestopia_favored_system", data)

    def test_existing_genesis_choice_wins_over_old_nestopia_choice(self):
        data = {"system_region": "ntsc-j", "nestopia_system_region": "dendy"}
        migrate_legacy_region_preferences(data)
        self.assertEqual(data["system_region"], "ntsc-j")

    def test_runtime_maps_one_shared_region_to_both_supported_cores(self):
        bridge = BlackBoxBridge.__new__(BlackBoxBridge)
        bridge._selected_engine = "auto"
        bridge._selected_system = "auto"
        bridge._core_option_values = {
            "genesis_plus_gx_system_hw": "auto",
            "genesis_plus_gx_region_detect": "auto",
            "genesis_plus_gx_add_on": "none",
            "genesis_plus_gx_bios": "disabled",
            "nestopia_force_system": "auto",
        }
        bridge._pending_core_options = ("auto", "auto")
        bridge.set_system_options("auto", "auto", True, "auto", {"system_region": "ntsc-j"})
        self.assertEqual(bridge._core_option_values["genesis_plus_gx_region_detect"], "ntsc-j")
        self.assertEqual(bridge._core_option_values["nestopia_force_system"], "famicom")
        self.assertEqual(bridge._core_option_values["nestopia_favored_system"], "famicom")
        bridge.set_system_options("auto", "auto", True, "auto", {"system_region": "dendy"})
        self.assertEqual(bridge._core_option_values["genesis_plus_gx_region_detect"], "pal")
        self.assertEqual(bridge._core_option_values["nestopia_force_system"], "dendy")
        self.assertEqual(bridge._core_option_values["nestopia_favored_system"], "dendy")
        bridge.set_system_options("auto", "auto", True, "auto", {"system_region": "auto"})
        self.assertEqual(bridge._core_option_values["nestopia_force_system"], "auto")
        self.assertEqual(bridge._core_option_values["nestopia_favored_system"], "ntsc")
        bridge.set_system_options("auto", "PAL", True, "auto", {"system_region": "dendy"})
        self.assertEqual(bridge._core_option_values["genesis_plus_gx_region_detect"], "pal")
        self.assertEqual(bridge._core_option_values["nestopia_force_system"], "pal")

    def test_main_window_passes_only_the_shared_region_setting(self):
        source = read_main_window_source(ROOT, encoding="utf-8")
        self.assertIn('{"system_region": data.get("system_region", "auto")}', source)
        self.assertNotIn('"genesis_region": data.get', source)
        self.assertNotIn('"nestopia_system_region": data.get', source)
        self.assertNotIn('"nestopia_favored_system": data.get', source)

    def test_cli_override_aliases(self):
        self.assertEqual(normalize_region_override("USA"), "ntsc-u")
        self.assertEqual(normalize_region_override("NTSC"), "ntsc-u")
        self.assertEqual(normalize_region_override("NES-NTSC"), "ntsc-u")
        self.assertEqual(normalize_region_override("Europe"), "pal")
        self.assertEqual(normalize_region_override("Dendy"), "dendy")
        self.assertEqual(normalize_region_override("Famicom"), "famicom")
        self.assertEqual(normalize_region_override("NTSC-J"), "ntsc-j")
        self.assertIsNone(normalize_region_override("unknown-region"))

    def test_launcher_parser_and_one_run_region_normalization(self):
        fullscreen, region, path = launcher._parse_launch_args(["--region=dendy", "game.nes"])
        self.assertFalse(fullscreen)
        self.assertEqual(region, "dendy")
        self.assertTrue(path.lower().endswith("game.nes"))
        self.assertEqual(launcher._normalize_launch_region(region), "dendy")
        self.assertEqual(launcher._normalize_launch_region("famicom"), "famicom")
        self.assertEqual(launcher._normalize_launch_region("--never-a-region"), None)


if __name__ == "__main__":
    unittest.main(verbosity=2)
