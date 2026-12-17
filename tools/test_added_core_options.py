#!/usr/bin/env python3
"""Regression coverage for newly exposed per-core options and their libretro tokens."""
from __future__ import annotations

import ctypes
import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from source_helpers import read_main_window_source, read_settings_source

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from gui.bridge import BlackBoxBridge


class AddedCoreOptionTests(unittest.TestCase):
    def test_missing_manifest_hash_is_allowed_for_unpinned_development_core(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "cores").mkdir()
            (root / "config").mkdir()
            core_path = root / "cores" / "genesis_plus_gx_libretro.dll"
            core_path.write_bytes(b"MZdeveloper core without a manifest digest")
            (root / "config" / "core_manifest.json").write_text(
                '{"genesis":{"file":"genesis_plus_gx_libretro.dll","sha256":""}}',
                encoding="utf-8",
            )
            bridge = BlackBoxBridge.__new__(BlackBoxBridge)
            bridge.resource_dir = str(root)
            bridge.base_dir = str(root)
            bridge._verified_core_cache = {}
            self.assertTrue(bridge._ensure_supported_core("genesis"))

    def test_every_native_core_load_is_guarded_before_init_core(self):
        source = (ROOT / "gui" / "bridge.py").read_text(encoding="utf-8-sig")
        load_start = source.index('    def _load_core(self, engine="genesis"): '.rstrip())
        load_end = source.find("    def ", load_start + 8)
        method = source[load_start:load_end if load_end >= 0 else None]
        self.assertIn("if not self._ensure_supported_core(engine):", method)
        self.assertLess(method.index("_ensure_supported_core(engine)"), method.index("self.wrapper.init_core"))

    def test_core_integrity_hash_is_cached_until_dll_changes(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            cores = root / "cores"
            config = root / "config"
            cores.mkdir()
            config.mkdir()
            core_path = cores / "genesis_plus_gx_libretro.dll"
            payload = b"MZtest core payload v1"
            core_path.write_bytes(payload)
            manifest = config / "core_manifest.json"
            manifest.write_text(
                json.dumps({"genesis": {"sha256": hashlib.sha256(payload).hexdigest()}}),
                encoding="utf-8",
            )

            bridge = BlackBoxBridge.__new__(BlackBoxBridge)
            bridge.resource_dir = str(root)
            bridge.base_dir = str(root)
            bridge._verified_core_cache = {}

            with patch("gui.bridge.hashlib.sha256", wraps=hashlib.sha256) as sha256_mock:
                self.assertTrue(bridge._ensure_supported_core("genesis"))
                self.assertTrue(bridge._ensure_supported_core("genesis"))
                self.assertEqual(sha256_mock.call_count, 1, "unchanged core should be hashed only once")

                core_path.write_bytes(b"MZtest core payload changed")
                stat = core_path.stat()
                os.utime(core_path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 5_000_000))
                self.assertFalse(bridge._ensure_supported_core("genesis"), "changed DLL must be checked against manifest again")
                self.assertEqual(sha256_mock.call_count, 2, "changed core must be re-hashed")

    def make_bridge(self):
        bridge = BlackBoxBridge.__new__(BlackBoxBridge)
        bridge._core_option_values = {}
        bridge._core_options_dirty = False
        bridge._selected_engine = "auto"
        bridge._selected_system = "auto"
        bridge._pending_core_options = ("auto", "auto")
        return bridge

    def test_genesis_system_hardware_uses_exact_core_tokens(self):
        # These are the native tokens exposed by the bundled Genesis Plus GX
        # core. Frontend catalogue keys are not always byte-for-byte identical.
        expected = {
            "mega drive / genesis": "mega drive / genesis",
            "master system": "master system",
            "master system II": "master system II",
            "mark-III": "mark-III",
            "game gear": "game gear",
            "sg-1000": "sg-1000 II",
            "sg-1000 ii + ram ext.": "sg-1000 II + ram ext.",
            "pico": "auto",
            "sega cd": "mega drive / genesis",
        }
        genesis_dll = (ROOT / "cores" / "genesis_plus_gx_libretro.dll").read_bytes()
        for system, native_token in expected.items():
            with self.subTest(system=system):
                bridge = self.make_bridge()
                bridge.set_system_options(system, "auto")
                self.assertEqual(bridge._selected_system, system)
                self.assertEqual(bridge._core_option_values["genesis_plus_gx_system_hw"], native_token)
                self.assertIn(native_token.encode("ascii"), genesis_dll)
        sega_cd = self.make_bridge()
        sega_cd.set_system_options("sega cd", "auto")
        self.assertEqual(sega_cd._core_option_values["genesis_plus_gx_add_on"], "sega/mega cd")

    def test_genesis_audio_video_options_map_to_real_tokens(self):
        bridge = self.make_bridge()
        bridge.set_genesis_options({
            "genesis_psg_preamp": 175, "genesis_fm_preamp": 125,
            "genesis_cdda_volume": 75, "genesis_pcm_volume": 65,
            "genesis_audio_filter": "EQ", "genesis_lowpass_range": 45,
            "genesis_audio_eq_low": 80, "genesis_audio_eq_mid": 90, "genesis_audio_eq_high": 70,
            "genesis_video_filter": "monochrome", "genesis_lcd_filter": True,
            "genesis_aspect_ratio": "PAL PAR", "genesis_borders": "full",
            "genesis_gun_cursor": True, "genesis_gun_input": "touchscreen",
            "genesis_invert_mouse": True,
            "bsnes_no_sprite_limit": True,
        })
        values = bridge._core_option_values
        self.assertEqual(values["genesis_plus_gx_psg_preamp"], "175")
        self.assertEqual(values["genesis_plus_gx_fm_preamp"], "125")
        self.assertEqual(values["genesis_plus_gx_cdda_volume"], "75")
        self.assertEqual(values["genesis_plus_gx_pcm_volume"], "65")
        self.assertEqual(values["genesis_plus_gx_audio_filter"], "EQ")
        self.assertEqual(values["genesis_plus_gx_lowpass_range"], "45")
        self.assertEqual(values["genesis_plus_gx_audio_eq_low"], "80")
        self.assertEqual(values["genesis_plus_gx_audio_eq_mid"], "90")
        self.assertEqual(values["genesis_plus_gx_audio_eq_high"], "70")
        self.assertEqual(values["genesis_plus_gx_blargg_ntsc_filter"], "monochrome")
        self.assertEqual(values["genesis_plus_gx_lcd_filter"], "enabled")
        self.assertEqual(values["genesis_plus_gx_no_sprite_limit"], "enabled")
        self.assertEqual(values["genesis_plus_gx_aspect_ratio"], "PAL PAR")
        self.assertEqual(values["genesis_plus_gx_overscan"], "full")
        self.assertEqual(values["genesis_plus_gx_gun_cursor"], "enabled")
        self.assertEqual(values["genesis_plus_gx_gun_input"], "touchscreen")
        self.assertEqual(values["genesis_plus_gx_invert_mouse"], "enabled")
        self.assertTrue(bridge._core_options_dirty)

    def test_bsnes_native_video_options_map_to_bundled_tokens(self):
        bridge = self.make_bridge()
        bridge.set_bsnes_options({
            "bsnes_video_filter": "NTSC (S-Video)",
            "bsnes_ppu_deinterlace": False,
            "bsnes_blur_emulation": True,
            "bsnes_ppu_overscan_v": "12",
            "bsnes_no_sprite_limit": True,
            "bsnes_dsp_cubic": True,
            "bsnes_gamma": "170", "bsnes_aspect_ratio": "NTSC",
            "bsnes_touchscreen_lightgun": True,
            "bsnes_touchscreen_lightgun_superscope_reverse": True,
        })
        values = bridge._core_option_values
        self.assertEqual(values["bsnes_video_filter"], "NTSC (S-Video)")
        self.assertEqual(values["bsnes_ppu_deinterlace"], "OFF")
        self.assertEqual(values["bsnes_blur_emulation"], "ON")
        self.assertEqual(values["bsnes_ppu_overscan_v"], "12")
        self.assertEqual(values["bsnes_ppu_no_sprite_limit"], "ON")
        self.assertEqual(values["bsnes_video_gamma"], "170")
        self.assertEqual(values["bsnes_aspect_ratio"], "NTSC")
        self.assertEqual(values["bsnes_touchscreen_lightgun"], "ON")
        self.assertEqual(values["bsnes_touchscreen_lightgun_superscope_reverse"], "ON")

    def test_nestopia_audio_channels_are_staged(self):
        bridge = self.make_bridge()
        bridge.set_nestopia_options({
            "nestopia_audio_vol_sq1": 85, "nestopia_audio_vol_sq2": 95,
            "nestopia_audio_vol_tri": 30, "nestopia_audio_vol_noise": 40,
            "nestopia_audio_vol_dpcm": 50, "nestopia_audio_vol_fds": 60,
            "nestopia_audio_vol_mmc5": 70, "nestopia_audio_vol_vrc6": 80,
            "nestopia_audio_vol_vrc7": 90, "nestopia_audio_vol_n163": 20,
            "nestopia_audio_vol_s5b": 10, "system_region": "ntsc-j",
        })
        values = bridge._core_option_values
        expected = {
            "nestopia_audio_vol_sq1": "85", "nestopia_audio_vol_sq2": "95",
            "nestopia_audio_vol_tri": "30", "nestopia_audio_vol_noise": "40",
            "nestopia_audio_vol_dpcm": "50", "nestopia_audio_vol_fds": "60",
            "nestopia_audio_vol_mmc5": "70", "nestopia_audio_vol_vrc6": "80",
            "nestopia_audio_vol_vrc7": "90", "nestopia_audio_vol_n163": "20",
            "nestopia_audio_vol_s5b": "10", "nestopia_favored_system": "famicom",
            "nestopia_show_advanced_av_settings": "enabled",
        }
        for key, value in expected.items():
            with self.subTest(key=key):
                self.assertEqual(values[key], value)
        self.assertTrue(bridge._core_options_dirty)

    def test_environment_query_callback_returns_staged_values(self):
        bridge = self.make_bridge()
        bridge.set_genesis_options({
            "genesis_psg_preamp": 175,
            "genesis_video_filter": "svideo",
            "genesis_aspect_ratio": "NTSC PAR", "genesis_borders": "left/right",
            "genesis_gun_cursor": True, "genesis_gun_input": "touchscreen",
            "genesis_invert_mouse": True,
            "bsnes_no_sprite_limit": True,
        })
        bridge.set_bsnes_options({
            "bsnes_video_filter": "NTSC (Composite)",
            "bsnes_blur_emulation": True,
            "bsnes_ppu_overscan_v": "16", "bsnes_aspect_ratio": "PAL",
            "bsnes_touchscreen_lightgun": True,
            "bsnes_touchscreen_lightgun_superscope_reverse": True,
        })
        bridge.set_nestopia_options({
            "nestopia_audio_vol_dpcm": 85,
            "nestopia_arkanoid_device": "pointer",
            "nestopia_arkanoid_paddle_range": "arkanoidI",
            "nestopia_zapper_device": "mouse", "nestopia_show_crosshair": False,
        })
        bridge._core_option_bytes = {}
        bridge._build_core_options_environment()
        expected = {
            "genesis_plus_gx_psg_preamp": "175",
            "genesis_plus_gx_blargg_ntsc_filter": "svideo",
            "genesis_plus_gx_no_sprite_limit": "enabled",
            "genesis_plus_gx_aspect_ratio": "NTSC PAR",
            "genesis_plus_gx_overscan": "left/right",
            "genesis_plus_gx_gun_cursor": "enabled",
            "genesis_plus_gx_gun_input": "touchscreen",
            "genesis_plus_gx_invert_mouse": "enabled",
            "bsnes_video_filter": "NTSC (Composite)",
            "bsnes_blur_emulation": "ON",
            "bsnes_ppu_overscan_v": "16",
            "bsnes_aspect_ratio": "PAL",
            "bsnes_touchscreen_lightgun": "ON",
            "bsnes_touchscreen_lightgun_superscope_reverse": "ON",
            "nestopia_audio_vol_dpcm": "85",
            "nestopia_arkanoid_device": "pointer",
            "nestopia_arkanoid_paddle_range": "arkanoidI",
            "nestopia_zapper_device": "mouse",
            "nestopia_show_crosshair": "disabled",
        }
        for key, value in expected.items():
            with self.subTest(key=key):
                variable = bridge._RetroVariable(key.encode("ascii"), None)
                accepted = bridge._core_env_callback(
                    bridge.RETRO_ENVIRONMENT_GET_VARIABLE,
                    ctypes.cast(ctypes.byref(variable), ctypes.c_void_p),
                )
                self.assertTrue(accepted)
                self.assertEqual(variable.value.decode("ascii"), value)

    def test_settings_persist_each_added_value_and_dlls_contain_keys(self):
        panel = read_settings_source(ROOT, encoding="utf-8")
        main = read_main_window_source(ROOT, encoding="utf-8")
        settings = json.loads((ROOT / "config" / "settings.json").read_text(encoding="utf-8"))
        for key in (
            "genesis_psg_preamp", "genesis_fm_preamp", "genesis_cdda_volume", "genesis_pcm_volume",
            "genesis_audio_filter", "genesis_audio_eq_low", "genesis_audio_eq_mid", "genesis_audio_eq_high",
            "genesis_video_filter", "genesis_lcd_filter", "genesis_aspect_ratio", "genesis_borders",
            "genesis_gun_cursor", "genesis_gun_input", "genesis_invert_mouse",
            "bsnes_video_filter", "bsnes_aspect_ratio", "bsnes_touchscreen_lightgun",
            "bsnes_touchscreen_lightgun_superscope_reverse", "bsnes_ppu_deinterlace",
            "bsnes_blur_emulation", "bsnes_ppu_overscan_v", "nestopia_audio_vol_sq1", "nestopia_audio_vol_s5b",
            "nestopia_arkanoid_device", "nestopia_arkanoid_paddle_range", "nestopia_zapper_device",
            "nestopia_show_crosshair",
        ):
            self.assertIn(key, settings)
            collect = panel[panel.index("def _collect(self):"):]
            if key.startswith("nestopia_audio_vol_"):
                self.assertIn("**{key: slider.value() for key, slider in self.nestopia_audio_sliders.items()}", collect)
            else:
                self.assertIn(f'"{key}":', collect)
        self.assertIn("self.bridge.set_genesis_options(data)", main)
        # BIOS, system and region remain single shared controls: there are no
        # new per-core BIOS or per-core PAL/NTSC selectors in the settings UI.
        for duplicate in ("genesis_region_combo", "nestopia_region_combo", "bsnes_region_combo",
                          "genesis_bios_combo", "bsnes_sgb_bios_combo"):
            self.assertNotIn(duplicate, panel)
        self.assertIn('"system_region": self._region_preferences.get("shared", "auto")', panel)
        self.assertIn('"bios_enabled": self.bios_enabled.isChecked()', panel)
        for connected_device in ("nestopia_zapper_device", "nestopia_arkanoid_device",
                                 "genesis_gun_input", "bsnes_touchscreen_lightgun"):
            self.assertIn(connected_device, panel)
        dlls = {
            "genesis": (ROOT / "cores" / "genesis_plus_gx_libretro.dll").read_bytes(),
            "bsnes": (ROOT / "cores" / "bsnes_libretro.dll").read_bytes(),
            "nestopia": (ROOT / "cores" / "nestopia_libretro.dll").read_bytes(),
        }
        for key in (
            b"genesis_plus_gx_psg_preamp", b"genesis_plus_gx_fm_preamp", b"genesis_plus_gx_cdda_volume",
            b"genesis_plus_gx_pcm_volume", b"genesis_plus_gx_audio_filter", b"genesis_plus_gx_lowpass_range",
            b"genesis_plus_gx_audio_eq_low", b"genesis_plus_gx_audio_eq_mid", b"genesis_plus_gx_audio_eq_high",
            b"genesis_plus_gx_blargg_ntsc_filter", b"genesis_plus_gx_lcd_filter", b"genesis_plus_gx_no_sprite_limit",
            b"genesis_plus_gx_aspect_ratio", b"genesis_plus_gx_overscan", b"genesis_plus_gx_gun_cursor",
            b"genesis_plus_gx_gun_input", b"genesis_plus_gx_invert_mouse",
        ):
            self.assertIn(key, dlls["genesis"])
        for token in (b"disabled", b"low-pass", b"EQ", b"composite", b"svideo", b"rgb", b"monochrome", b"enabled",
                      b"auto", b"NTSC PAR", b"PAL PAR", b"top/bottom", b"left/right", b"full", b"lightgun", b"touchscreen"):
            self.assertIn(token, dlls["genesis"])
        for key in (b"bsnes_video_filter", b"bsnes_ppu_deinterlace", b"bsnes_blur_emulation", b"bsnes_ppu_overscan_v",
                    b"bsnes_aspect_ratio", b"bsnes_touchscreen_lightgun", b"bsnes_touchscreen_lightgun_superscope_reverse"):
            self.assertIn(key, dlls["bsnes"])
        for token in (b"None", b"NTSC (RF)", b"NTSC (Composite)", b"NTSC (S-Video)", b"NTSC (RGB)", b"ON", b"OFF", b"0", b"8", b"12", b"16",
                      b"Auto", b"1:1", b"4:3", b"NTSC", b"PAL"):
            self.assertIn(token, dlls["bsnes"])
        for key in (
            b"nestopia_arkanoid_device", b"nestopia_arkanoid_paddle_range",
            b"nestopia_zapper_device", b"nestopia_show_crosshair",
            b"nestopia_audio_vol_sq1", b"nestopia_audio_vol_sq2", b"nestopia_audio_vol_tri",
            b"nestopia_audio_vol_noise", b"nestopia_audio_vol_dpcm", b"nestopia_audio_vol_fds",
            b"nestopia_audio_vol_mmc5", b"nestopia_audio_vol_vrc6", b"nestopia_audio_vol_vrc7",
            b"nestopia_audio_vol_n163", b"nestopia_audio_vol_s5b", b"nestopia_show_advanced_av_settings",
        ):
            self.assertIn(key, dlls["nestopia"])
        for token in (b"famicom", b"dendy", b"mouse", b"pointer", b"lightgun",
                      b"combined", b"arkanoidI", b"arkanoidII", b"enabled", b"disabled"):
            self.assertIn(token, dlls["nestopia"])


    def test_added_options_stage_exact_dll_keys_and_tokens(self):
        # Genesis Plus GX: newly exposed video, audio and system parameters.
        genesis = self.make_bridge()
        genesis.set_genesis_options({
            "genesis_render": "double field", "genesis_gg_extra": True,
            "genesis_left_border": "left & right borders", "genesis_ym2413": "enabled",
            "genesis_ym2413_core": "nuked", "genesis_ym2612": "mame (enhanced ym3438)",
            "audio_channels": "Моно", "genesis_system_bram": "per bios",
            "genesis_cart_bram": "per cart", "genesis_lock_on": "action replay (pro)",
            "genesis_overclock": 225, "genesis_force_dtack": True,
            "genesis_addr_error": False, "genesis_cd_latency": True,
            "genesis_enhanced_vscroll": True, "genesis_enhanced_vscroll_limit": 12,
            "genesis_psg_channel_0": 80, "genesis_md_channel_5": 70,
            "genesis_sms_fm_channel_8": 60,
        })
        gv = genesis._core_option_values
        expected_genesis = {
            "genesis_plus_gx_render": "double field",
            "genesis_plus_gx_gg_extra": "enabled",
            "genesis_plus_gx_left_border": "left & right borders",
            "genesis_plus_gx_ym2413": "enabled",
            "genesis_plus_gx_ym2413_core": "nuked",
            "genesis_plus_gx_ym2612": "mame (enhanced ym3438)",
            "genesis_plus_gx_sound_output": "mono",
            "genesis_plus_gx_system_bram": "per bios",
            "genesis_plus_gx_cart_bram": "per cart",
            "genesis_plus_gx_lock_on": "action replay (pro)",
            "genesis_plus_gx_overclock": "225%",
            "genesis_plus_gx_force_dtack": "enabled",
            "genesis_plus_gx_addr_error": "disabled",
            "genesis_plus_gx_cd_latency": "enabled",
            # The core defines Off/disabled as the enabled enhancement.
            "genesis_plus_gx_enhanced_vscroll": "disabled",
            "genesis_plus_gx_enhanced_vscroll_limit": "12",
            "genesis_plus_gx_psg_channel_0_volume": "80",
            "genesis_plus_gx_md_channel_5_volume": "70",
            "genesis_plus_gx_sms_fm_channel_8_volume": "60",
        }
        for key, value in expected_genesis.items():
            with self.subTest(key=key):
                self.assertEqual(gv[key], value)

        # bsnes Run-Ahead explicitly uses OFF (not the UI's numeric 0 sentinel).
        bsnes = self.make_bridge()
        bsnes.set_bsnes_options({
            "bsnes_video_luminance": 85, "bsnes_video_saturation": 135,
            "bsnes_mode7_scale": 6, "bsnes_mode7_perspective": True,
            "bsnes_mode7_supersample": True, "bsnes_mode7_mosaic": True,
            "bsnes_hide_sgb_border": True, "bsnes_ppu_no_vram_blocking": True,
            "bsnes_dsp_fast": True, "bsnes_dsp_echo_shadow": True,
            "bsnes_cpu_overclock": 250, "bsnes_sa1_overclock": 200,
            "bsnes_sfx_overclock": 300, "bsnes_cpu_fastmath": True,
            "bsnes_hotfixes": True, "bsnes_entropy": "High",
            "bsnes_coprocessor_delayed_sync": True,
            "bsnes_coprocessor_prefer_hle": True, "bsnes_run_ahead": "0",
        })
        bv = bsnes._core_option_values
        self.assertEqual(bv["bsnes_run_ahead_frames"], "OFF")
        self.assertEqual(bv["bsnes_video_luminance"], "85%")
        self.assertEqual(bv["bsnes_video_saturation"], "135%")
        self.assertEqual(bv["bsnes_mode7_scale"], "6x")
        self.assertEqual(bv["bsnes_mode7_perspective"], "true")
        self.assertEqual(bv["bsnes_mode7_supersample"], "true")
        self.assertEqual(bv["bsnes_mode7_mosaic"], "true")
        self.assertEqual(bv["bsnes_cpu_overclock"], "250%")
        self.assertEqual(bv["bsnes_cpu_sa1_overclock"], "200%")
        self.assertEqual(bv["bsnes_cpu_sfx_overclock"], "300%")

        # Nestopia exposes its native Arkanoid Paddle / Zapper options too.
        nestopia = self.make_bridge()
        nestopia.set_nestopia_options({
            "nestopia_blargg_filter": "rgb", "nestopia_genie_distortion": True,
            "nestopia_adapter": "famicom", "nestopia_button_shift": True,
            "nestopia_turbo_pulse": 8, "nestopia_ram_power_state": "random",
            "nestopia_arkanoid_device": "pointer",
            "nestopia_arkanoid_paddle_range": "arkanoidII",
            "nestopia_zapper_device": "mouse", "nestopia_show_crosshair": False,
        })
        nv = nestopia._core_option_values
        self.assertEqual(nv["nestopia_blargg_ntsc_filter"], "rgb")
        self.assertEqual(nv["nestopia_genie_distortion"], "enabled")
        self.assertEqual(nv["nestopia_select_adapter"], "famicom")
        self.assertEqual(nv["nestopia_button_shift"], "enabled")
        self.assertEqual(nv["nestopia_turbo_pulse"], "8")
        self.assertEqual(nv["nestopia_ram_power_state"], "random")
        self.assertEqual(nv["nestopia_arkanoid_device"], "pointer")
        self.assertEqual(nv["nestopia_arkanoid_paddle_range"], "arkanoidII")
        self.assertEqual(nv["nestopia_zapper_device"], "mouse")
        self.assertEqual(nv["nestopia_show_crosshair"], "disabled")

        # Every staged option key is present in its own shipped core DLL.
        mgba = self.make_bridge()
        mgba.set_mgba_options({"bios_enabled": True})
        self.assertEqual(mgba._core_option_values["mgba_use_bios"], "ON")

        for core_name, bridge, dll_name in (
            ("genesis", genesis, "genesis_plus_gx_libretro.dll"),
            ("bsnes", bsnes, "bsnes_libretro.dll"),
            ("nestopia", nestopia, "nestopia_libretro.dll"),
            ("mgba", mgba, "mgba_libretro.dll"),
        ):
            dll = (ROOT / "cores" / dll_name).read_bytes()
            for key in bridge._core_option_values:
                with self.subTest(core=core_name, key=key):
                    self.assertIn(key.encode("ascii"), dll)



if __name__ == "__main__":
    unittest.main(verbosity=2)
