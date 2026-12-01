#!/usr/bin/env python3
"""Regression coverage for the remaining safe Genesis Plus GX core options."""
from __future__ import annotations

import ctypes
import sys
import os
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE_ONLY_MODE = os.environ.get("BLACKBOX_SOURCE_ONLY", "").strip() == "1"
sys.path.insert(0, str(ROOT))

from gui.bridge import BlackBoxBridge
from gui.settings_store import SettingsStore


class GenesisRemainingOptionTests(unittest.TestCase):
    def make_bridge(self):
        bridge = BlackBoxBridge.__new__(BlackBoxBridge)
        bridge._core_option_values = {}
        bridge._core_option_bytes = {}
        bridge._core_options_dirty = False
        bridge._selected_engine = "auto"
        bridge._selected_system = "auto"
        bridge._pending_core_options = ("auto", "auto")
        bridge._build_core_options_environment()
        return bridge

    def test_new_options_stage_exact_bundled_dll_tokens(self):
        bridge = self.make_bridge()
        bridge.set_genesis_options({
            "genesis_cart_size": "2meg",
            "genesis_cd_precache": True,
            "genesis_frameskip": "manual",
            "genesis_frameskip_threshold": 45,
        })
        expected = {
            "genesis_plus_gx_cart_size": "2meg",
            "genesis_plus_gx_cd_precache": "enabled",
            "genesis_plus_gx_frameskip": "manual",
            "genesis_plus_gx_frameskip_threshold": "45",
        }
        for key, value in expected.items():
            with self.subTest(key=key):
                self.assertEqual(bridge._core_option_values[key], value)
                variable = bridge._RetroVariable(key.encode("ascii"), None)
                accepted = bridge._core_env_callback(
                    bridge.RETRO_ENVIRONMENT_GET_VARIABLE,
                    ctypes.cast(ctypes.byref(variable), ctypes.c_void_p),
                )
                self.assertTrue(accepted)
                self.assertEqual(variable.value.decode("ascii"), value)
        self.assertTrue(bridge._core_options_dirty)

        if not SOURCE_ONLY_MODE:
            dll = (ROOT / "cores" / "genesis_plus_gx_libretro.dll").read_bytes()
            for key in expected:
                self.assertIn(key.encode("ascii"), dll)
            for token in (b"disabled", b"128k", b"256k", b"512k", b"1meg", b"2meg", b"4meg", b"manual", b"auto"):
                self.assertIn(token, dll)

    def test_invalid_bridge_values_fall_back_to_supported_defaults(self):
        bridge = self.make_bridge()
        bridge.set_genesis_options({
            "genesis_cart_size": "8meg",
            "genesis_cd_precache": False,
            "genesis_frameskip": "always",
            "genesis_frameskip_threshold": 100,
        })
        values = bridge._core_option_values
        self.assertEqual(values["genesis_plus_gx_cart_size"], "4meg")
        self.assertEqual(values["genesis_plus_gx_cd_precache"], "disabled")
        self.assertEqual(values["genesis_plus_gx_frameskip"], "disabled")
        self.assertEqual(values["genesis_plus_gx_frameskip_threshold"], "60")

    def test_shared_sgb_bios_preference_stages_and_selects_matching_file(self):
        # The choice must exist in the exact bsnes DLL shipped with this package,
        # not merely in the Python-side option dictionary.
        if not SOURCE_ONLY_MODE:
            bsnes_dll = (ROOT / "cores" / "bsnes_libretro.dll").read_bytes()
            for token in (b"bsnes_sgb_bios", b"SGB1.sfc", b"SGB2.sfc"):
                self.assertIn(token, bsnes_dll)

        bridge = self.make_bridge()
        bridge.set_bsnes_options({"sgb_bios_preference": "SGB1.sfc"})
        self.assertEqual(bridge._core_option_values["bsnes_sgb_bios"], "SGB1.sfc")
        self.assertEqual(bridge._bsnes_sgb_bios_preference, "SGB1.sfc")

        with tempfile.TemporaryDirectory() as temp:
            bridge.bios_dir = temp
            bridge._bios_system_stage_dir = ""
            sgb1 = Path(temp) / "SGB1.sfc"
            sgb2 = Path(temp) / "SGB2.sfc"
            sgb1.write_bytes(b"sgb1")
            sgb2.write_bytes(b"sgb2")
            paths, label = bridge._special_auxiliary_paths("sgb", "game.gb")
            self.assertEqual(paths[1], str(sgb1))
            self.assertIn("SGB1.sfc", label)

            # Preserve automatic fallback when the preferred BIOS is absent.
            sgb1.unlink()
            bridge._core_options_dirty = False
            paths, label = bridge._special_auxiliary_paths("sgb", "game.gb")
            self.assertEqual(paths[1], str(sgb2))
            self.assertEqual(bridge._core_option_values["bsnes_sgb_bios"], "SGB2.sfc")
            self.assertTrue(bridge._core_options_dirty)

    def test_settings_store_persists_and_sanitizes_new_values(self):
        with tempfile.TemporaryDirectory() as temp:
            store = SettingsStore(temp)
            data = store._deep_copy(store.defaults)
            data.update({
                "genesis_cart_size": "512k",
                "genesis_cd_precache": True,
                "genesis_frameskip": "manual",
                "genesis_frameskip_threshold": 44,
                "sgb_bios_preference": "SGB1.sfc",
            })
            store._sanitize(data)
            self.assertEqual(data["genesis_cart_size"], "512k")
            self.assertTrue(data["genesis_cd_precache"])
            self.assertEqual(data["genesis_frameskip"], "manual")
            self.assertEqual(data["genesis_frameskip_threshold"], 45)
            self.assertEqual(data["sgb_bios_preference"], "SGB1.sfc")

            invalid = store._deep_copy(store.defaults)
            invalid.update({
                "genesis_cart_size": "bad-size",
                "genesis_cd_precache": "yes",
                "genesis_frameskip": "continuous",
                "genesis_frameskip_threshold": 8,
                "sgb_bios_preference": "SGB3.sfc",
            })
            store._sanitize(invalid)
            self.assertEqual(invalid["genesis_cart_size"], "4meg")
            self.assertFalse(invalid["genesis_cd_precache"])
            self.assertEqual(invalid["genesis_frameskip"], "disabled")
            self.assertEqual(invalid["genesis_frameskip_threshold"], 15)
            self.assertEqual(invalid["sgb_bios_preference"], "SGB2.sfc")

    def test_ui_save_load_dependencies_and_runtime_diff_are_wired(self):
        pages = (ROOT / "gui" / "settings_pages.py").read_text(encoding="utf-8")
        panel = (ROOT / "gui" / "settings_panel.py").read_text(encoding="utf-8")
        runtime = (ROOT / "gui" / "main_window_video.py").read_text(encoding="utf-8")
        store = (ROOT / "gui" / "settings_store.py").read_text(encoding="utf-8")
        settings_json = (ROOT / "config" / "settings.json").read_text(encoding="utf-8")
        bridge = (ROOT / "gui" / "bridge.py").read_text(encoding="utf-8")

        for name in ("genesis_frameskip", "genesis_frameskip_threshold", "genesis_cart_size", "genesis_cd_precache"):
            with self.subTest(name=name):
                self.assertIn(f"self.{name}", pages)
                self.assertIn(f"self.{name}", panel)
                self.assertIn(f'"{name}"', store)
                self.assertIn(f'"{name}"', settings_json)
                self.assertIn(f'"{name}"', runtime)
        # The standalone SGB chooser is removed from the UI, but its persisted
        # value remains backward-compatible and is preserved on Save Settings.
        self.assertNotIn("self.sgb_bios_preference", pages + panel)
        self.assertIn('"sgb_bios_preference"', store + settings_json + runtime + bridge)
        self.assertIn('d.get("sgb_bios_preference", "SGB2.sfc")', panel)

        self.assertIn("_update_genesis_video_controls", panel)
        self.assertIn('== "manual"', panel)
        self.assertIn('"genesis_plus_gx_cart_size"', bridge)
        self.assertIn('"genesis_plus_gx_cd_precache"', bridge)
        self.assertIn('"genesis_plus_gx_frameskip"', bridge)
        self.assertIn('"genesis_plus_gx_frameskip_threshold"', bridge)
        self.assertIn('"bsnes_sgb_bios"', bridge)
        self.assertNotIn('self.sgb_bios_preference_label', pages)

        # Keep SGB BIOS selection in the established shared BIOS manager rather
        # than introducing a duplicate per-core BIOS chooser.
        self.assertIn('"bsnes_sgb_bios"', bridge)
        self.assertIn('self._find_bios_candidate((preferred, fallback))', bridge)
        # None of the excluded pointer/light-gun controls is introduced in these
        # new option rows.
        new_ui_fragment = pages[pages.index("self.genesis_frameskip_label"):pages.index("self.genesis_video_note")]
        self.assertNotRegex(new_ui_fragment.lower(), r"mouse|light.?gun|zapper|arkanoid|pointer")


if __name__ == "__main__":
    raise SystemExit(unittest.main())
