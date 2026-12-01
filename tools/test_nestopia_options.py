#!/usr/bin/env python3
"""Dependency-free regression tests for Nestopia option wiring in BlackBoxEmu V1.1.4."""
from __future__ import annotations

import json
import re
import unittest
import os
from pathlib import Path

from source_helpers import read_settings_source

from source_helpers import read_main_window_source

ROOT = Path(__file__).resolve().parent.parent
BRIDGE = (ROOT / "gui" / "bridge.py").read_text(encoding="utf-8")
MAIN = read_main_window_source(ROOT, encoding="utf-8")
VIDEO = (ROOT / "gui" / "video_widgets.py").read_text(encoding="utf-8")
SETTINGS = read_settings_source(ROOT, encoding="utf-8")
CONFIG = json.loads((ROOT / "config" / "settings.json").read_text(encoding="utf-8"))
SOURCE_ONLY_MODE = os.environ.get("BLACKBOX_SOURCE_ONLY", "").strip() == "1"
nestopia_core_path = ROOT / "cores" / "nestopia_libretro.dll"
NESTOPIA_CORE_BLOB = nestopia_core_path.read_bytes() if nestopia_core_path.is_file() else b""


class NestopiaOptionTests(unittest.TestCase):
    def test_01_shared_region_selector_replaces_favored_system_ui(self):
        self.assertIn('favored = "ntsc" if shared_region == "auto" else normalize_nestopia_system(shared_region)', BRIDGE)
        self.assertIn('self._core_option_values["nestopia_favored_system"] = nestopia_favored', BRIDGE)
        self.assertNotIn('self.nestopia_favored_system', SETTINGS)
        self.assertNotIn('Предпочитаемая система (Auto)', SETTINGS)
        self.assertIn('self._region_preferences.get("shared", "auto")', SETTINGS)
        for token in ('"ntsc-u"', '"pal"', '"ntsc-j"', '"famicom"', '"dendy"'):
            self.assertIn(token, SETTINGS + (ROOT / "core_catalog.py").read_text(encoding="utf-8"))

    def test_02_fds_auto_insert_and_formats_are_wired(self):
        self.assertIn('"nestopia_fds_auto_insert": "enabled" if bool(data.get("nestopia_fds_auto_insert", True)) else "disabled"', BRIDGE)
        self.assertIn('"nestopia_fds_savefile_format": fds_format', BRIDGE)
        for token in ("sav_ups", "ups", "ips"):
            self.assertIn(f'("{token}"', SETTINGS)

    def test_03_palette_choices_are_checked_against_bridge_allowlist(self):
        expected = {
            "consumer", "canonical", "alternative", "cxa2025as", "cxa2025as_jp", "royaltea",
            "digital-prime-fbx", "magnum-fbx", "smoothv2-fbx", "composite-direct-fbx",
            "pvm-style-d93-fbx", "ntsc-hardware-fbx", "nes-classic-fbx-fs", "restored-wii-vc",
            "wii-vc", "raw", "custom",
        }
        bridge_match = re.search(r"allowed_palettes\s*=\s*\{(.*?)\n\s*\}", BRIDGE, re.S)
        self.assertIsNotNone(bridge_match)
        bridge_tokens = set(re.findall(r'"([a-z0-9_-]+)"', bridge_match.group(1)))
        self.assertEqual(bridge_tokens, expected)
        ui_match = re.search(r"NESTOPIA_PALETTE_CHOICES\s*=\s*\[(.*?)\n\]", SETTINGS, re.S)
        self.assertIsNotNone(ui_match)
        ui_tokens = set(re.findall(r'^\s*\("([a-z0-9_-]+)"', ui_match.group(1), re.M))
        self.assertEqual(ui_tokens, expected)

    @unittest.skipIf(SOURCE_ONLY_MODE, "native core DLL is not tracked in the GitHub source repository")
    def test_04_common_aspect_maps_to_real_nestopia_aspect(self):
        self.assertIn('aspect = "auto" if aspect_label in {"исходное", "native", "auto"} else "4:3"', BRIDGE)
        self.assertIn('"nestopia_aspect": aspect', BRIDGE)
        self.assertIn('option_aspect == "4:3"', BRIDGE)
        for supported in (b"auto", b"ntsc", b"pal", b"4:3", b"5:4", b"uncorrected"):
            self.assertIn(supported, NESTOPIA_CORE_BLOB)

    def test_05_common_overscan_uses_core_masks(self):
        self.assertIn('mask_v = "10" if overscan else "0"', BRIDGE)
        self.assertIn('mask_h = "10" if overscan else "0"', BRIDGE)
        for key in ("nestopia_overscan_v_top", "nestopia_overscan_v_bottom", "nestopia_overscan_h_left", "nestopia_overscan_h_right"):
            self.assertIn(f'"{key}": mask_', BRIDGE)
        self.assertIn("if self.overscan and not self.overscan_core_managed:", VIDEO)
        self.assertIn("set_overscan_core_managed(is_nestopia)", MAIN)

    def test_06_nestopia_audio_filter_is_wired(self):
        self.assertIn('"nestopia_audio_filter": "enabled" if bool(data.get("nestopia_audio_filter", False)) else "disabled"', BRIDGE)
        self.assertIn('self.nestopia_audio_filter = ToggleSwitch(', SETTINGS)
        self.assertIn('self.nestopia_audio_filter, self.nestopia_dmc_pop_reducer', SETTINGS)
        self.assertIn('widget.stateChanged.connect(self._mark_dirty)', SETTINGS)

    def test_07_existing_no_sprite_toggle_is_shared(self):
        self.assertIn('"nestopia_nospritelimit": "enabled" if bool(data.get("bsnes_no_sprite_limit", False)) else "disabled"', BRIDGE)
        self.assertIn('"bsnes_ppu_no_sprite_limit"', BRIDGE)
        self.assertIn('ToggleSwitch("Отключить лимит спрайтов (если поддерживается ядром)")', SETTINGS)
        self.assertIn('"genesis_plus_gx_no_sprite_limit": "enabled" if bool(data.get("bsnes_no_sprite_limit", False)) else "disabled"', BRIDGE)
        self.assertNotIn('ToggleSwitch("Nestopia: No Sprite Limit")', SETTINGS)

    def test_08_dmc_pop_reducer_is_wired(self):
        self.assertIn('"nestopia_dmc_pop_reducer": "enabled" if bool(data.get("nestopia_dmc_pop_reducer", False)) else "disabled"', BRIDGE)
        self.assertIn('self.nestopia_dmc_pop_reducer = ToggleSwitch(', SETTINGS)

    def test_09_ui_values_are_persisted(self):
        for key in (
            "nestopia_fds_auto_insert", "nestopia_fds_savefile_format",
            "nestopia_palette", "nestopia_audio_filter", "nestopia_dmc_pop_reducer", "system_region",
            "nestopia_audio_vol_sq1", "nestopia_audio_vol_s5b",
            "genesis_psg_preamp", "genesis_video_filter", "genesis_lcd_filter",
            "bsnes_video_filter", "bsnes_ppu_deinterlace", "bsnes_blur_emulation", "bsnes_ppu_overscan_v",
        ):
            self.assertIn(f'"{key}"', SETTINGS)
            self.assertIn(key, CONFIG)
            collect = SETTINGS[SETTINGS.index("def _collect(self):"):]
            if key.startswith("nestopia_audio_vol_"):
                self.assertIn("**{key: slider.value() for key, slider in self.nestopia_audio_sliders.items()}", collect)
            else:
                self.assertIn(f'"{key}":', collect)

    def test_10_nestopia_audio_controls_are_inline_with_small_core_notes(self):
        for object_name in ("NestopiaVideoOptionsBox", "NestopiaSystemOptionsBox"):
            self.assertNotIn(object_name, SETTINGS)
        self.assertIn('self.nestopia_audio_box = QWidget()', SETTINGS)
        self.assertIn('setObjectName("NestopiaCoreAudioInline")', SETTINGS)
        self.assertIn('self.nestopia_audio_section, self.nestopia_audio_title, self.nestopia_audio_category = self._make_core_settings_surface(', SETTINGS)
        self.assertNotIn('NestopiaAudioOptionsBox', SETTINGS)
        for name in ("nestopia_palette_note", "nestopia_audio_filter_note", "nestopia_dmc_pop_note", "nestopia_fds_auto_note", "nestopia_fds_format_note"):
            self.assertIn(f"self.{name} = self._make_nestopia_note", SETTINGS)
        self.assertIn("font-size: 10px; color: #A7B7C2; font-weight: normal;", SETTINGS)
        self.assertNotIn("Nestopia · только это ядро", SETTINGS)

    def test_11_gui_apply_calls_bridge_staging(self):
        self.assertIn("self.bridge.set_nestopia_options(data)", MAIN)
        self.assertIn('{"system_region": data.get("system_region", "auto")}', MAIN)
        self.assertNotIn('"nestopia_system_region": data.get', MAIN)
        self.assertNotIn('"nestopia_favored_system": data.get', MAIN)
        self.assertIn("self._core_options_dirty = True", BRIDGE)

    @unittest.skipIf(SOURCE_ONLY_MODE, "native core DLL is not tracked in the GitHub source repository")
    def test_12_real_core_dll_contains_selected_option_names(self):
        blob = NESTOPIA_CORE_BLOB
        for key in (
            b"nestopia_favored_system", b"nestopia_fds_auto_insert", b"nestopia_fds_savefile_format",
            b"nestopia_palette", b"nestopia_aspect", b"nestopia_overscan_v_top",
            b"nestopia_audio_filter", b"nestopia_nospritelimit", b"nestopia_dmc_pop_reducer",
        ):
            self.assertIn(key, blob)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(NestopiaOptionTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)
