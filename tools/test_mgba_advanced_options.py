#!/usr/bin/env python3
"""Regression checks for all mGBA advanced core options and libretro callbacks."""
from __future__ import annotations

import ctypes
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gui.bridge import BlackBoxBridge, _RetroAudioBufferStatusCallback, _RetroRumbleInterface
from gui.settings_store import SettingsStore


class MgbaAdvancedOptionTests(unittest.TestCase):
    def make_bridge(self):
        bridge = BlackBoxBridge.__new__(BlackBoxBridge)
        bridge._core_option_values = {}
        bridge._core_option_bytes = {}
        bridge._core_options_dirty = False
        bridge._core_option_choices = {}
        bridge.core_option_choices_callback = None
        bridge.core_rumble_handler = None
        bridge._audio_buffer_status_callback = None
        bridge._audio_buffer_status_callback_type = ctypes.CFUNCTYPE(None, ctypes.c_bool, ctypes.c_uint, ctypes.c_bool)
        bridge._rumble_callback_type = ctypes.CFUNCTYPE(ctypes.c_bool, ctypes.c_uint, ctypes.c_int, ctypes.c_uint16)
        bridge._rumble_callback = bridge._rumble_callback_type(bridge._dispatch_core_rumble)
        bridge._system_dir_bytes = b"."
        bridge._save_dir_bytes = b"."
        bridge.wrapper = None
        return bridge

    def test_settings_store_defaults_and_sanitizes_mgba_values(self):
        with tempfile.TemporaryDirectory() as folder:
            store = SettingsStore(folder)
            data = store.load()
            expected = {
                "mgba_color_correction": "OFF",
                "mgba_interframe_blending": "OFF",
                "mgba_audio_low_pass_filter": False,
                "mgba_audio_low_pass_range": 60,
                "mgba_idle_optimization": "Remove Known",
                "mgba_frameskip": "disabled",
                "mgba_frameskip_threshold": 33,
                "mgba_frameskip_interval": 0,
                "mgba_gb_colors": "Grayscale",
                "mgba_gb_colors_preset": "0",
                "mgba_solar_sensor_level": 0,
                "mgba_force_gbp": False,
                "mgba_allow_opposing_directions": False,
            }
            for key, value in expected.items():
                self.assertEqual(data[key], value, key)
            data.update({
                "mgba_color_correction": "invalid", "mgba_interframe_blending": "invalid",
                "mgba_audio_low_pass_range": 62, "mgba_frameskip": "invalid",
                "mgba_frameskip_threshold": 35, "mgba_frameskip_interval": 99,
                "mgba_solar_sensor_level": -2, "mgba_gb_colors": "bad|choice",
            })
            store._sanitize(data)
            self.assertEqual(data["mgba_color_correction"], "OFF")
            self.assertEqual(data["mgba_interframe_blending"], "OFF")
            self.assertEqual(data["mgba_audio_low_pass_range"], 60)
            self.assertEqual(data["mgba_frameskip"], "disabled")
            self.assertEqual(data["mgba_frameskip_threshold"], 36)
            self.assertEqual(data["mgba_frameskip_interval"], 10)
            self.assertEqual(data["mgba_solar_sensor_level"], 0)
            self.assertEqual(data["mgba_gb_colors"], "Grayscale")

    def test_all_mgba_options_map_to_exact_core_tokens(self):
        bridge = self.make_bridge()
        bridge.set_mgba_options({
            "bios_enabled": True, "mgba_skip_bios_intro": True,
            "mgba_gb_model": "Game Boy Advance", "mgba_sgb_borders": False,
            "mgba_color_correction": "GBA", "mgba_interframe_blending": "lcd_ghosting_fast",
            "mgba_audio_low_pass_filter": True, "mgba_audio_low_pass_range": 75,
            "mgba_idle_optimization": "Detect and Remove", "mgba_frameskip": "auto_threshold",
            "mgba_frameskip_threshold": 42, "mgba_frameskip_interval": 7,
            "mgba_gb_colors": "Pocket", "mgba_gb_colors_preset": "2",
            "mgba_solar_sensor_level": 8, "mgba_force_gbp": True,
            "mgba_allow_opposing_directions": True,
        })
        expected = {
            "mgba_use_bios": "ON", "mgba_skip_bios": "ON", "mgba_gb_model": "Game Boy Advance",
            "mgba_sgb_borders": "OFF", "mgba_color_correction": "GBA",
            "mgba_interframe_blending": "lcd_ghosting_fast", "mgba_audio_low_pass_filter": "enabled",
            "mgba_audio_low_pass_range": "75", "mgba_idle_optimization": "Detect and Remove",
            "mgba_frameskip": "auto_threshold", "mgba_frameskip_threshold": "42",
            "mgba_frameskip_interval": "7", "mgba_gb_colors": "Pocket",
            "mgba_gb_colors_preset": "2", "mgba_solar_sensor_level": "8",
            "mgba_force_gbp": "ON", "mgba_allow_opposing_directions": "yes",
        }
        for key, value in expected.items():
            self.assertEqual(bridge._core_option_values[key], value, key)
        self.assertTrue(bridge._core_options_dirty)

    def test_invalid_option_values_fall_back_to_safe_core_defaults(self):
        bridge = self.make_bridge()
        bridge.set_mgba_options({
            "mgba_color_correction": "bad", "mgba_interframe_blending": "bad",
            "mgba_idle_optimization": "bad", "mgba_frameskip": "bad",
            "mgba_gb_colors_preset": "9", "mgba_gb_colors": "bad|value",
            "mgba_allow_opposing_directions": True, "mgba_solar_sensor_level": 99,
        })
        self.assertEqual(bridge._core_option_values["mgba_color_correction"], "OFF")
        self.assertEqual(bridge._core_option_values["mgba_interframe_blending"], "OFF")
        self.assertEqual(bridge._core_option_values["mgba_idle_optimization"], "Remove Known")
        self.assertEqual(bridge._core_option_values["mgba_frameskip"], "disabled")
        self.assertEqual(bridge._core_option_values["mgba_gb_colors_preset"], "0")
        self.assertEqual(bridge._core_option_values["mgba_gb_colors"], "Grayscale")
        self.assertEqual(bridge._core_option_values["mgba_allow_opposing_directions"], "yes")
        self.assertEqual(bridge._core_option_values["mgba_solar_sensor_level"], "10")

    def test_dynamic_palette_list_is_forwarded_from_set_variables(self):
        bridge = self.make_bridge()
        delivered = []
        bridge.set_core_option_choices_callback(lambda key, values: delivered.append((key, values)))
        bridge._build_core_options_environment()
        Variable = bridge._RetroVariable
        items = (Variable * 2)()
        items[0].key = b"mgba_gb_colors"
        items[0].value = b"Game Boy palette;Grayscale|Pocket|DMG Green"
        items[1].key = None
        items[1].value = None
        accepted = bridge._core_env_callback(
            bridge.RETRO_ENVIRONMENT_SET_VARIABLES,
            ctypes.cast(items, ctypes.c_void_p),
        )
        self.assertTrue(accepted)
        self.assertEqual(bridge._core_option_choices["mgba_gb_colors"], ("Grayscale", "Pocket", "DMG Green"))
        self.assertEqual(delivered, [("mgba_gb_colors", ["Grayscale", "Pocket", "DMG Green"])])

    def test_audio_buffer_callback_is_registered_and_callable(self):
        bridge = self.make_bridge()
        bridge._build_core_options_environment()
        observed = []
        callback_type = bridge._audio_buffer_status_callback_type
        cb = callback_type(lambda active, occupancy, underrun: observed.append((bool(active), int(occupancy), bool(underrun))))
        callback_struct = _RetroAudioBufferStatusCallback(ctypes.cast(cb, ctypes.c_void_p).value)
        accepted = bridge._core_env_callback(
            bridge.RETRO_ENVIRONMENT_SET_AUDIO_BUFFER_STATUS_CALLBACK,
            ctypes.cast(ctypes.byref(callback_struct), ctypes.c_void_p),
        )
        self.assertTrue(accepted)
        self.assertIsNotNone(bridge._audio_buffer_status_callback)
        bridge._audio_buffer_status_callback(True, 42, False)
        self.assertEqual(observed, [(True, 42, False)])

    def test_audio_buffer_status_is_sent_before_each_frame(self):
        bridge = self.make_bridge()
        events = []
        class Wrapper:
            def get_audio_queue_capacity_frames(self): return 1000
            def get_audio_queue_frames(self): return 100
            def step_frame(self): events.append("frame")
        bridge.wrapper = Wrapper()
        bridge.rom_loaded = True
        bridge._audio_enabled = True
        bridge._audio_sync_enabled = True
        bridge._audio_rate = 44100
        bridge._audio_latency_mode = 0
        bridge._runtime_fps = 60.0
        bridge._audio_buffer_status_callback = bridge._audio_buffer_status_callback_type(
            lambda active, occupancy, underrun: events.append((bool(active), int(occupancy), bool(underrun)))
        )
        bridge.step_frame()
        self.assertEqual(events[0], (True, 10, True))
        self.assertEqual(events[1], "frame")

    def test_rumble_interface_returns_frontend_callback(self):
        bridge = self.make_bridge()
        events = []
        bridge.set_core_rumble_handler(lambda port, effect, strength: events.append((port, effect, strength)) or True)
        bridge._build_core_options_environment()
        interface = _RetroRumbleInterface()
        accepted = bridge._core_env_callback(
            bridge.RETRO_ENVIRONMENT_GET_RUMBLE_INTERFACE,
            ctypes.cast(ctypes.byref(interface), ctypes.c_void_p),
        )
        self.assertTrue(accepted)
        self.assertTrue(interface.set_rumble_state)
        callback_type = bridge._rumble_callback_type
        callback = callback_type(interface.set_rumble_state)
        self.assertTrue(callback(0, bridge.RETRO_RUMBLE_STRONG, 32768))
        self.assertEqual(events, [(0, bridge.RETRO_RUMBLE_STRONG, 32768)])

    def test_core_and_ui_sources_wire_every_requested_option(self):
        bridge_source = (ROOT / "gui" / "bridge.py").read_text(encoding="utf-8")
        panel_source = (ROOT / "gui" / "settings_panel.py").read_text(encoding="utf-8")
        pages_source = (ROOT / "gui" / "settings_pages.py").read_text(encoding="utf-8")
        main_source = (ROOT / "gui" / "main_window.py").read_text(encoding="utf-8")
        config = json.loads((ROOT / "config" / "libretro_contracts.json").read_text(encoding="utf-8"))
        required = (
            "mgba_color_correction", "mgba_interframe_blending", "mgba_audio_low_pass_filter",
            "mgba_idle_optimization", "mgba_frameskip", "mgba_gb_colors", "mgba_gb_colors_preset",
            "mgba_solar_sensor_level", "mgba_force_gbp", "mgba_allow_opposing_directions",
        )
        for key in required:
            self.assertIn(key, bridge_source)
            self.assertIn(key, panel_source)
            self.assertIn(key, pages_source)
            self.assertTrue(any(
                entry.get("option") == key and entry.get("settings_key") == key
                for entry in config["cores"]["mgba"]["frontend_options"].values()
                if isinstance(entry, dict)
            ), key)
        self.assertIn("RETRO_ENVIRONMENT_SET_AUDIO_BUFFER_STATUS_CALLBACK", bridge_source)
        self.assertIn("RETRO_ENVIRONMENT_GET_RUMBLE_INTERFACE", bridge_source)
        self.assertIn("self.bridge.set_core_rumble_handler(self._handle_libretro_rumble)", main_source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
