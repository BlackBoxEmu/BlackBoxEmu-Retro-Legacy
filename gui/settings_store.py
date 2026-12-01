"""Portable JSON settings persistence and validation.

This module owns disk I/O, migrations and input sanitization only. It does not
import Qt or depend on SettingsPanel, so storage checks can run headlessly.
"""

import json
import os
import threading

from core_catalog import (
    SYSTEMS, canonical_system, canonical_engine, engine_display_items,
    system_specs_for_engine, region_choices_for_engine, region_engine_for_selection,
    migrate_legacy_region_preferences, engine_for_system,
)
from gui.controller_profiles import (
    CONTROLLER_ACTION_KEYS, CONTROLLER_SUPPORTED_ACTIONS,
    make_default_controller_profiles, normalize_controller_profiles,
)
from gui.keyboard_profiles import (
    KEYBOARD_ACTION_KEYS, KEYBOARD_SUPPORTED_ACTIONS,
    make_default_keyboard_profiles, normalize_keyboard_profiles,
)
from gui.video_modes import (
    RESOLUTION_CHOICES_EN, RESOLUTION_CHOICES_RU, normalize_resolution_mode,
)
from gui.bios_catalog import resolve_bios_directory
from gui.settings_constants import NESTOPIA_PALETTE_CHOICES

class SettingsStore:
    """JSON-хранилище настроек. Не меняет существующий видеопуть/bridge."""
    def __init__(self, base_dir):
        self.base_dir = os.path.abspath(base_dir)
        self._save_lock = threading.RLock()
        self._default_config_dir = os.path.join(self.base_dir, "config")
        self._location_pointer = os.path.join(self._default_config_dir, "settings_location.json")
        self.config_dir = self._read_config_location()
        self.path = os.path.join(self.config_dir, "settings.json")
        self.defaults = {
            "scale": "Автоматически",
            "aspect": "Исходное",
            "resolution": "Автоматически",
            "video_output_screen": "",
            "opengl_video": False,
            "overscan": False,
            "integer_scaling": False,
            "vsync": False,
            "vsync_mode": "Выключено",
            "frame_pacing": "Автоматически",
            "filtering": False,
            "fullscreen": False,
            "game_fullscreen": False,
            "sound": True,
            "audio_output_device": "",
            "volume": 100,
            "audio_rate": "44.1 kHz",
            "audio_latency": "Автоматически",
            "audio_buffer_sync": True,
            "audio_video_sync": True,
            "audio_buffer_size": "Автоматически",
            "audio_channels": "Стерео",
            "audio_stereo_separation": 100,
            "audio_filter": "Выключен",
            "audio_fm_psg_balance": "Нормальный",
            "bsnes_no_sprite_limit": False,
            "bsnes_gamma": "150",
            "bsnes_dsp_cubic": True,
            "bsnes_dsp_fast": False,
            "bsnes_dsp_echo_shadow": False,
            "bsnes_video_luminance": 100,
            "bsnes_video_saturation": 100,
            "bsnes_mode7_scale": "1",
            "bsnes_mode7_perspective": False,
            "bsnes_mode7_supersample": False,
            "bsnes_mode7_mosaic": False,
            "bsnes_hide_sgb_border": False,
            "bsnes_ppu_no_vram_blocking": False,
            "bsnes_cpu_overclock": 100,
            "bsnes_sa1_overclock": 100,
            "bsnes_sfx_overclock": 100,
            "bsnes_cpu_fastmath": False,
            "bsnes_hotfixes": False,
            "bsnes_entropy": "None",
            "bsnes_coprocessor_delayed_sync": False,
            "bsnes_coprocessor_prefer_hle": False,
            "bsnes_run_ahead": "0",
            "genesis_render": "single field",
            "genesis_gg_extra": False,
            "genesis_left_border": "disabled",
            "genesis_ym2413": "auto",
            "genesis_ym2413_core": "mame",
            "genesis_ym2612": "mame (ym2612)",
            "genesis_system_bram": "per game",
            "genesis_cart_bram": "per game",
            "genesis_cart_size": "4meg",
            "genesis_cd_precache": False,
            "genesis_frameskip": "disabled",
            "genesis_frameskip_threshold": 33,
            "genesis_lock_on": "disabled",
            "genesis_overclock": 100,
            "genesis_force_dtack": True,
            "genesis_addr_error": True,
            "genesis_cd_latency": True,
            "genesis_enhanced_vscroll": False,
            "genesis_enhanced_vscroll_limit": "8",
            "nestopia_blargg_filter": "disabled",
            "nestopia_genie_distortion": False,
            "nestopia_adapter": "auto",
            "nestopia_button_shift": False,
            "nestopia_turbo_pulse": "2",
            "nestopia_ram_power_state": "0x00",
            "nestopia_arkanoid_device": "mouse",
            "nestopia_arkanoid_paddle_range": "combined",
            "nestopia_zapper_device": "lightgun",
            "nestopia_show_crosshair": True,
            # Genesis Plus GX core options. Values mirror the option tokens in
            # the bundled DLL and preserve its neutral/default presentation.
            "genesis_psg_preamp": 150,
            "genesis_fm_preamp": 100,
            "genesis_cdda_volume": 100,
            "genesis_pcm_volume": 100,
            "genesis_audio_filter": "disabled",
            "genesis_lowpass_range": 60,
            "genesis_audio_eq_low": 100,
            "genesis_audio_eq_mid": 100,
            "genesis_audio_eq_high": 100,
            "genesis_video_filter": "disabled",
            "genesis_lcd_filter": False,
            "genesis_aspect_ratio": "auto",
            "genesis_borders": "disabled",
            "genesis_gun_cursor": False,
            "genesis_gun_input": "lightgun",
            "genesis_invert_mouse": False,
            # Native bsnes filter / PPU options are distinct from frontend GLSL.
            "bsnes_video_filter": "None",
            "bsnes_aspect_ratio": "Auto",
            "bsnes_touchscreen_lightgun": False,
            "bsnes_touchscreen_lightgun_superscope_reverse": False,
            "bsnes_ppu_deinterlace": True,
            "bsnes_blur_emulation": False,
            "bsnes_ppu_overscan_v": "0",
            "stick_deadzone": 12000,
            "stick_sensitivity": 100,
            "rumble_enabled": False,
            "rumble_strength_pct": 80,
            "rumble_duration_ms": 180,
            "engine": "auto",
            "system": "auto",
            "system_region": "auto",  # One shared region/system selection; translated per core.
            **{f"genesis_psg_channel_{i}": 100 for i in range(4)},
            **{f"genesis_md_channel_{i}": 100 for i in range(6)},
            **{f"genesis_sms_fm_channel_{i}": 100 for i in range(9)},
            "nestopia_fds_auto_insert": True,
            "nestopia_fds_savefile_format": "sav_ups",
            "nestopia_palette": "royaltea",
            "nestopia_audio_filter": False,
            "nestopia_dmc_pop_reducer": False,
            "nestopia_audio_vol_sq1": 100,
            "nestopia_audio_vol_sq2": 100,
            "nestopia_audio_vol_tri": 100,
            "nestopia_audio_vol_noise": 100,
            "nestopia_audio_vol_dpcm": 100,
            "nestopia_audio_vol_fds": 100,
            "nestopia_audio_vol_mmc5": 100,
            "nestopia_audio_vol_vrc6": 100,
            "nestopia_audio_vol_vrc7": 100,
            "nestopia_audio_vol_n163": 100,
            "nestopia_audio_vol_s5b": 100,
            "bios_enabled": True,
            # Preserve the app's existing SGB2-first BIOS discovery preference.
            "sgb_bios_preference": "SGB2.sfc",
            "mgba_skip_bios_intro": False,
            "mgba_gb_model": "Autodetect",
            "mgba_sgb_borders": True,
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
            "show_controller_status": True,
            "show_fps": False,
            "theme": "TEAL",
            "language": "RU",
            "shader": "__NONE__",
            "shader_params": {},
            # Current-game cheats use the normalized absolute ROM path as key;
            # input-device profiles are stored separately for each Libretro core.
            "cheat_profiles_by_game": {},
            "libretro_input_devices_by_engine": {},
            "player1": {
                "UP": "VK_UP", "DOWN": "VK_DOWN", "LEFT": "VK_LEFT", "RIGHT": "VK_RIGHT",
                "A": "A", "B": "S", "C": "D", "X": "Q", "Y": "W", "Z": "E",
                "L": "R", "R": "F", "SELECT": "Tab", "START": "Enter", "MODE": "Space",
            },
            "player2": {
                "UP": "NUM 5", "DOWN": "NUM 2", "LEFT": "NUM 1", "RIGHT": "NUM 3",
                "A": "L", "B": ";", "C": "'", "X": "P", "Y": "[", "Z": "]",
                "L": "U", "R": "I", "SELECT": "Backspace", "START": "Right Shift", "MODE": "Right Ctrl",
            },
            # Legacy controller1/2 remain as a Genesis-compatible mirror. New
            # builds persist independent controller_profiles for every core.
            "controller1": make_default_controller_profiles()["genesis"]["player1"],
            "controller2": make_default_controller_profiles()["genesis"]["player2"],
            "controller_profiles": make_default_controller_profiles(),
            "paths": {"rom": "", "saves": "saves", "states": "states", "config": "config", "shaders": "shaders", "bios": "bios"},
        }
        # Per-core keyboard layouts are derived from the current Genesis maps.
        # This preserves the existing default assignments, including P2's keys.
        self.defaults["keyboard_profiles"] = make_default_keyboard_profiles({
            "player1": self.defaults["player1"], "player2": self.defaults["player2"],
        })

    def _resolve_path(self, value, default_name):
        raw = str(value or default_name).strip()
        candidate = os.path.abspath(raw if os.path.isabs(raw) else os.path.join(self.base_dir, raw))
        root_real = os.path.normcase(os.path.realpath(self.base_dir))
        try:
            candidate_real = os.path.normcase(os.path.realpath(candidate))
            if os.path.commonpath([root_real, candidate_real]) != root_real:
                candidate = os.path.join(self.base_dir, default_name)
        except (ValueError, OSError):
            candidate = os.path.join(self.base_dir, default_name)
        # Do not trust the fallback either: a pre-existing symlink/junction
        # must not silently send writes to an external folder.
        fallback_real = os.path.normcase(os.path.realpath(candidate))
        try:
            safe = os.path.commonpath([root_real, fallback_real]) == root_real
        except (ValueError, OSError):
            safe = False
        if not safe:
            raise PermissionError(f"Portable default path resolves outside project folder: {candidate}")
        return os.path.abspath(candidate)

    def _read_config_location(self):
        """Read the portable config-location pointer, rejecting external paths.

        Older builds may have written an absolute location outside the project.
        _resolve_path() canonicalizes the pointer and falls back to the project
        config directory whenever the target escapes base_dir or traverses a
        symlink/junction outside the portable root.
        """
        try:
            with open(self._location_pointer, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
            if isinstance(payload, dict):
                configured = payload.get("config_dir")
                if isinstance(configured, str) and configured.strip():
                    return self._resolve_path(configured, "config")
        except (OSError, ValueError, TypeError):
            # A missing or malformed pointer is a normal first-run/legacy case.
            pass
        return self._resolve_path("config", "config")

    def load(self):
        # Serialize reads with the atomic preference writers.
        with self._save_lock:
            return self._load_unlocked()

    def _load_unlocked(self):
        data = self._deep_copy(self.defaults)
        candidates = [self.path]
        default_path = os.path.join(self._default_config_dir, "settings.json")
        if os.path.normcase(os.path.abspath(default_path)) != os.path.normcase(os.path.abspath(self.path)):
            candidates.append(default_path)
        for candidate in candidates:
            try:
                with open(candidate, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if isinstance(loaded, dict):
                    # Preserve legacy VSync preference when upgrading a pre-mode
                    # settings file: the new default must not overwrite old `vsync`.
                    legacy_vsync_present = "vsync_mode" not in loaded and "vsync" in loaded
                    has_controller_profiles = isinstance(loaded.get("controller_profiles"), dict)
                    has_keyboard_profiles = isinstance(loaded.get("keyboard_profiles"), dict)
                    self._merge(data, loaded)
                    # The generic settings merger intentionally refuses unknown
                    # nested keys. These two auxiliary profiles are new empty-dict
                    # defaults, so copy their validated raw maps before sanitation.
                    for auxiliary_key in ("cheat_profiles_by_game", "libretro_input_devices_by_engine"):
                        if isinstance(loaded.get(auxiliary_key), dict):
                            data[auxiliary_key] = loaded[auxiliary_key]
                    if legacy_vsync_present:
                        data["vsync_mode"] = "Включено" if bool(loaded.get("vsync", False)) else "Выключено"
                    if not has_controller_profiles:
                        self._migrate_legacy_controller_profiles(data, loaded)
                    if not has_keyboard_profiles:
                        self._migrate_legacy_keyboard_profiles(data, loaded)
                    break
            except (OSError, ValueError, TypeError):
                continue
        self._sanitize(data)
        return data

    def _migrate_legacy_controller_profiles(self, data, loaded):
        """Upgrade the old one-profile layout without carrying its old defaults forward."""
        profiles = make_default_controller_profiles()
        old_shipped_default = {
            "UP": "DPAD_UP", "DOWN": "DPAD_DOWN", "LEFT": "DPAD_LEFT", "RIGHT": "DPAD_RIGHT",
            "A": "X", "B": "A", "C": "B", "X": "Y", "Y": "LB", "Z": "RB",
            "L": "LT", "R": "RT", "SELECT": "BACK", "START": "START", "MODE": "BACK",
        }
        for player in (1, 2):
            legacy = loaded.get(f"controller{player}")
            if not isinstance(legacy, dict):
                continue
            # The old release shipped this exact shared map. When that untouched
            # default is encountered, replace it with the corrected Sega profile;
            # custom legacy mappings are retained as Genesis user preferences.
            is_old_default = all(legacy.get(action, token) == token for action, token in old_shipped_default.items())
            if not is_old_default:
                target = profiles["genesis"][f"player{player}"]
                for action in CONTROLLER_ACTION_KEYS:
                    token = legacy.get(action)
                    if isinstance(token, str) and token.strip():
                        target[action] = token.strip()
        data["controller_profiles"] = profiles
        data["controller1"] = dict(profiles["genesis"]["player1"])
        data["controller2"] = dict(profiles["genesis"]["player2"])

    def _migrate_legacy_keyboard_profiles(self, data, loaded):
        """Preserve legacy Genesis keyboard assignments and derive NES/SNES maps."""
        profiles = make_default_keyboard_profiles({
            "player1": data.get("player1", self.defaults["player1"]),
            "player2": data.get("player2", self.defaults["player2"]),
        })
        data["keyboard_profiles"] = profiles

    def _sanitize(self, data):
        """Normalize persisted settings so damaged/old JSON cannot crash the UI."""
        # The old rumble delay option was intentionally removed; discard it from legacy configs.
        data.pop("rumble_delay_ms", None)
        bool_keys = (
            "opengl_video", "overscan", "integer_scaling", "vsync", "filtering",
            "fullscreen", "game_fullscreen", "sound", "audio_buffer_sync",
            "audio_video_sync", "show_controller_status", "show_fps", "bios_enabled",
            "bsnes_no_sprite_limit", "bsnes_dsp_cubic", "bsnes_dsp_fast", "bsnes_dsp_echo_shadow",
            "bsnes_mode7_perspective", "bsnes_mode7_supersample", "bsnes_mode7_mosaic",
            "bsnes_hide_sgb_border", "bsnes_ppu_no_vram_blocking", "bsnes_cpu_fastmath",
            "bsnes_hotfixes", "bsnes_coprocessor_delayed_sync", "bsnes_coprocessor_prefer_hle",
            "genesis_gg_extra", "genesis_force_dtack", "genesis_addr_error", "genesis_cd_latency",
            "genesis_cd_precache", "genesis_enhanced_vscroll", "nestopia_genie_distortion", "nestopia_button_shift",
            "nestopia_fds_auto_insert",
            "nestopia_audio_filter", "nestopia_dmc_pop_reducer", "genesis_lcd_filter",
            "bsnes_ppu_deinterlace", "bsnes_blur_emulation",
            "genesis_gun_cursor", "genesis_invert_mouse",
            "bsnes_touchscreen_lightgun", "bsnes_touchscreen_lightgun_superscope_reverse",
            "nestopia_show_crosshair", "rumble_enabled",
            "mgba_skip_bios_intro", "mgba_sgb_borders",
            "mgba_audio_low_pass_filter", "mgba_force_gbp", "mgba_allow_opposing_directions",
        )
        for key in bool_keys:
            if not isinstance(data.get(key), bool):
                data[key] = self.defaults[key]

        # Regular fullscreen keeps the GUI/sidebar visible; game fullscreen is
        # immersive and hides it. They are mutually exclusive persisted states.
        if data.get("game_fullscreen", False):
            data["fullscreen"] = False

        int_ranges = {
            "volume": (0, 100),
            "audio_stereo_separation": (0, 100),
            "genesis_psg_preamp": (0, 200),
            "genesis_fm_preamp": (0, 200),
            "genesis_cdda_volume": (0, 100),
            "genesis_pcm_volume": (0, 100),
            "genesis_lowpass_range": (5, 95),
            "genesis_audio_eq_low": (0, 100),
            "genesis_audio_eq_mid": (0, 100),
            "genesis_audio_eq_high": (0, 100),
            "genesis_overclock": (100, 500),
            "genesis_frameskip_threshold": (15, 60),
            "bsnes_video_luminance": (0, 100),
            "bsnes_video_saturation": (0, 200),
            "bsnes_cpu_overclock": (10, 400),
            "bsnes_sa1_overclock": (10, 400),
            "bsnes_sfx_overclock": (10, 800),
            **{f"genesis_psg_channel_{i}": (0, 100) for i in range(4)},
            **{f"genesis_md_channel_{i}": (0, 100) for i in range(6)},
            **{f"genesis_sms_fm_channel_{i}": (0, 100) for i in range(9)},
            "nestopia_audio_vol_sq1": (0, 100),
            "nestopia_audio_vol_sq2": (0, 100),
            "nestopia_audio_vol_tri": (0, 100),
            "nestopia_audio_vol_noise": (0, 100),
            "nestopia_audio_vol_dpcm": (0, 100),
            "nestopia_audio_vol_fds": (0, 100),
            "nestopia_audio_vol_mmc5": (0, 100),
            "nestopia_audio_vol_vrc6": (0, 100),
            "nestopia_audio_vol_vrc7": (0, 100),
            "nestopia_audio_vol_n163": (0, 100),
            "nestopia_audio_vol_s5b": (0, 100),
            "stick_deadzone": (0, 32768),
            "stick_sensitivity": (50, 200),
            "rumble_strength_pct": (10, 100),
            "rumble_duration_ms": (40, 500),
            "mgba_audio_low_pass_range": (5, 95),
            "mgba_frameskip_threshold": (15, 60),
            "mgba_frameskip_interval": (0, 10),
            "mgba_solar_sensor_level": (0, 10),
        }
        for key, (low, high) in int_ranges.items():
            value = data.get(key)
            if isinstance(value, bool):
                value = None
            try:
                value = int(value)
            except (TypeError, ValueError, OverflowError):
                value = self.defaults[key]
            data[key] = max(low, min(high, value))

        # Core option ranges are discrete. Normalize old/manual JSON values to
        # the closest accepted token instead of passing unsupported values to a DLL.
        for key in (
            "genesis_psg_preamp", "genesis_fm_preamp", "genesis_cdda_volume",
            "genesis_pcm_volume", "genesis_audio_eq_low", "genesis_audio_eq_mid",
            "genesis_audio_eq_high",
        ):
            data[key] = max(0, min(200 if key in {"genesis_psg_preamp", "genesis_fm_preamp"} else 100,
                                   int(round(data[key] / 5.0) * 5)))
        data["genesis_lowpass_range"] = max(5, min(95, int(round(data["genesis_lowpass_range"] / 5.0) * 5)))
        data["genesis_overclock"] = max(100, min(500, int(round(data["genesis_overclock"] / 25.0) * 25)))
        genesis_frameskip_thresholds = (15, 18, 21, 24, 27, 30, 33, 36, 39, 42, 45, 48, 51, 54, 57, 60)
        data["genesis_frameskip_threshold"] = min(
            genesis_frameskip_thresholds,
            key=lambda allowed: abs(allowed - data["genesis_frameskip_threshold"]),
        )
        data["bsnes_video_luminance"] = max(0, min(100, int(round(data["bsnes_video_luminance"] / 5.0) * 5)))
        data["bsnes_video_saturation"] = max(0, min(200, int(round(data["bsnes_video_saturation"] / 5.0) * 5)))
        for key, low, high in (("bsnes_cpu_overclock", 10, 400), ("bsnes_sa1_overclock", 10, 400), ("bsnes_sfx_overclock", 10, 800)):
            data[key] = max(low, min(high, int(round(data[key] / 10.0) * 10)))
        for key in ("genesis_psg_channel_0", "genesis_psg_channel_1", "genesis_psg_channel_2", "genesis_psg_channel_3",
                    "genesis_md_channel_0", "genesis_md_channel_1", "genesis_md_channel_2", "genesis_md_channel_3", "genesis_md_channel_4", "genesis_md_channel_5",
                    "genesis_sms_fm_channel_0", "genesis_sms_fm_channel_1", "genesis_sms_fm_channel_2", "genesis_sms_fm_channel_3", "genesis_sms_fm_channel_4", "genesis_sms_fm_channel_5", "genesis_sms_fm_channel_6", "genesis_sms_fm_channel_7", "genesis_sms_fm_channel_8"):
            data[key] = max(0, min(100, int(round(data[key] / 10.0) * 10)))
        data["mgba_audio_low_pass_range"] = max(5, min(95, int(round(data["mgba_audio_low_pass_range"] / 5.0) * 5)))
        frameskip_thresholds = (15, 18, 21, 24, 27, 30, 33, 36, 39, 42, 45, 48, 51, 54, 57, 60)
        data["mgba_frameskip_threshold"] = min(frameskip_thresholds, key=lambda allowed: abs(allowed - data["mgba_frameskip_threshold"]))
        nestopia_volumes = (0, 10, 20, 30, 40, 50, 60, 70, 80, 85, 90, 95, 100)
        for key in (
            "nestopia_audio_vol_sq1", "nestopia_audio_vol_sq2", "nestopia_audio_vol_tri",
            "nestopia_audio_vol_noise", "nestopia_audio_vol_dpcm", "nestopia_audio_vol_fds",
            "nestopia_audio_vol_mmc5", "nestopia_audio_vol_vrc6", "nestopia_audio_vol_vrc7",
            "nestopia_audio_vol_n163", "nestopia_audio_vol_s5b",
        ):
            data[key] = min(nestopia_volumes, key=lambda allowed: abs(allowed - data[key]))

        if data.get("mgba_gb_model") not in {"Autodetect", "Game Boy", "Super Game Boy", "Game Boy Color", "Super Game Boy Color", "Game Boy Advance"}:
            data["mgba_gb_model"] = "Autodetect"

        # Backward-compatible timing migration: old releases persisted a boolean
        # VSync flag. Keep that choice when the richer VSync mode is absent.
        if "vsync_mode" not in data:
            data["vsync_mode"] = "Включено" if bool(data.get("vsync", False)) else "Выключено"

        choices = {
            "scale": {"Автоматически", "Automatic", "1x", "2x", "3x", "4x"},
            "frame_pacing": {"Автоматически", "Automatic", "Стабильный", "Stable", "Ультра стабильный", "Ultra Stable"},
            "vsync_mode": {"Автоматически", "Automatic", "Выключено", "Off", "Включено", "On"},
            "aspect": {"Исходное", "Native", "1:1 PAR", "10:9", "4:3", "3:2", "16:10", "16:9 Растянуть", "16:9 Stretch", "16:9 Сохранить пропорции", "16:9 Keep Aspect"},
            "resolution": set(RESOLUTION_CHOICES_RU),
            "audio_rate": {"22.05 kHz", "44.1 kHz", "48 kHz"},
            "audio_latency": {"Автоматически", "Automatic", "Низкая", "Low", "Средняя", "Medium", "Высокая", "High"},
            "audio_buffer_size": {"Автоматически", "Automatic", "512", "1024", "2048", "4096"},
            "audio_channels": {"Стерео", "Stereo", "Моно", "Mono"},
            "audio_filter": {"Выключен", "Off", "Низкий", "Low", "Средний", "Medium", "Высокий", "High"},
            "audio_fm_psg_balance": {"Нормальный", "Normal", "FM +", "PSG +"},
            "bsnes_gamma": {str(v) for v in range(100, 201, 10)},
            "genesis_audio_filter": {"disabled", "low-pass", "EQ"},
            "genesis_video_filter": {"disabled", "composite", "svideo", "rgb", "monochrome"},
            "genesis_aspect_ratio": {"auto", "NTSC PAR", "PAL PAR"},
            "genesis_borders": {"disabled", "top/bottom", "left/right", "full"},
            "genesis_gun_input": {"lightgun", "touchscreen"},
            "bsnes_video_filter": {"None", "NTSC (RF)", "NTSC (Composite)", "NTSC (S-Video)", "NTSC (RGB)"},
            "bsnes_aspect_ratio": {"Auto", "1:1", "4:3", "NTSC", "PAL"},
            "bsnes_ppu_overscan_v": {"0", "8", "12", "16"},
            "bsnes_mode7_scale": {str(v) for v in range(1, 9)},
            "bsnes_entropy": {"None", "Low", "High"},
            "bsnes_run_ahead": {"0", "1", "2", "3", "4"},
            "sgb_bios_preference": {"SGB1.sfc", "SGB2.sfc"},
            "genesis_render": {"single field", "double field"},
            "genesis_left_border": {"disabled", "left border", "left & right borders"},
            "genesis_ym2413": {"auto", "disabled", "enabled"},
            "genesis_ym2413_core": {"mame", "nuked"},
            "genesis_ym2612": {"nuked (ym2612)", "nuked (ym3438)", "mame (ym2612)", "mame (asic ym3438)", "mame (enhanced ym3438)"},
            "genesis_system_bram": {"per bios", "per game"},
            "genesis_cart_bram": {"per cart", "per game"},
            "genesis_cart_size": {"disabled", "128k", "256k", "512k", "1meg", "2meg", "4meg"},
            "genesis_frameskip": {"disabled", "auto", "manual"},
            "genesis_lock_on": {"disabled", "game genie", "action replay (pro)", "sonic & knuckles"},
            "genesis_enhanced_vscroll_limit": {str(v) for v in range(2, 17)},
            "nestopia_blargg_filter": {"disabled", "composite", "svideo", "rgb", "monochrome"},
            "nestopia_adapter": {"auto", "ntsc", "famicom"},
            "nestopia_arkanoid_device": {"mouse", "pointer"},
            "nestopia_arkanoid_paddle_range": {"combined", "arkanoidI", "arkanoidII"},
            "nestopia_zapper_device": {"lightgun", "mouse", "pointer"},
            "nestopia_turbo_pulse": {str(v) for v in range(1, 10)},
            "nestopia_ram_power_state": {"0x00", "0xFF", "random"},
            "engine": {"auto", "genesis", "bsnes", "nestopia", "mgba", "Автоматически", "Automatic", "Genesis Plus GX", "bsnes", "Nestopia", "mGBA"},
            "mgba_gb_model": {"Autodetect", "Game Boy", "Super Game Boy", "Game Boy Color", "Super Game Boy Color", "Game Boy Advance"},
            "mgba_color_correction": {"OFF", "GBA", "GBC", "Auto"},
            "mgba_interframe_blending": {"OFF", "mix", "mix_smart", "lcd_ghosting", "lcd_ghosting_fast"},
            "mgba_idle_optimization": {"Remove Known", "Detect and Remove", "Don't Remove"},
            "mgba_frameskip": {"disabled", "auto", "auto_threshold", "fixed_interval"},
            "mgba_gb_colors_preset": {"0", "1", "2", "3"},
            "system": {s.key for s in SYSTEMS} | {s.ru for s in SYSTEMS} | {s.en for s in SYSTEMS},
            "system_region": {
                "auto", "ntsc-u", "pal", "ntsc-j", "famicom", "dendy",
                "Автоматически", "Automatic", "Automatic — from game", "Автоматически — по игре",
                "NTSC-U — США", "NTSC-U — USA", "NTSC-U — США — 60 Гц", "NTSC-U — USA — 60 Hz",
                "PAL — Европа", "PAL — Europe", "PAL — Европа — 50 Гц", "PAL — Europe — 50 Hz",
                "NTSC-J — Япония", "NTSC-J — Japan", "NTSC-J — Япония — 60 Гц", "NTSC-J — Japan — 60 Hz",
                "Famicom", "Famicom — Япония (NES)", "Famicom — Japan (NES)",
                "Dendy", "Dendy — 50 Гц (NES-совместимая)", "Dendy — 50 Hz (NES-compatible)",
            },
            "nestopia_fds_savefile_format": {"sav_ups", "ups", "ips"},
            "nestopia_palette": {token for token, _ru, _en in NESTOPIA_PALETTE_CHOICES},
            "theme": {"TEAL", "GRAPHITE", "STEEL_AQUA"},
            "language": {"RU", "EN"},
        }
        canonical = {
            "frame_pacing": {"Automatic": "Автоматически", "Stable": "Стабильный", "Ultra Stable": "Ультра стабильный"},
            "vsync_mode": {"Automatic": "Автоматически", "Off": "Выключено", "On": "Включено"},
            "scale": {"Automatic": "Автоматически"},
            "aspect": {"Native": "Исходное", "16:9 Stretch": "16:9 Растянуть", "16:9 Keep Aspect": "16:9 Сохранить пропорции"},
            "audio_latency": {"Automatic": "Автоматически", "Low": "Низкая", "Medium": "Средняя", "High": "Высокая"},
            "audio_channels": {"Stereo": "Стерео", "Mono": "Моно"},
            "audio_filter": {"Off": "Выключен", "Low": "Низкий", "Medium": "Средний", "High": "Высокий"},
            "audio_fm_psg_balance": {"Normal": "Нормальный"},
            "engine": {"Automatic": "auto", "Автоматически": "auto", "Genesis Plus GX": "genesis", "bsnes": "bsnes", "Nestopia": "nestopia"},
            "system": {
                "Automatic": "auto", **{s.en: s.key for s in SYSTEMS}, **{s.ru: s.key for s in SYSTEMS},
            },
            "system_region": {
                "Automatic": "auto", "Automatic — from game": "auto", "Автоматически — по игре": "auto",
                "NTSC-U — США": "ntsc-u", "NTSC-U — USA": "ntsc-u",
                "NTSC-U — США — 60 Гц": "ntsc-u", "NTSC-U — USA — 60 Hz": "ntsc-u",
                "PAL — Европа": "pal", "PAL — Europe": "pal",
                "PAL — Европа — 50 Гц": "pal", "PAL — Europe — 50 Hz": "pal",
                "NTSC-J — Япония": "ntsc-j", "NTSC-J — Japan": "ntsc-j",
                "NTSC-J — Япония — 60 Гц": "ntsc-j", "NTSC-J — Japan — 60 Hz": "ntsc-j",
                "Famicom": "famicom", "Famicom — Япония (NES)": "famicom", "Famicom — Japan (NES)": "famicom",
                "Dendy": "dendy", "Dendy — 50 Гц (NES-совместимая)": "dendy", "Dendy — 50 Hz (NES-compatible)": "dendy",
            },
        }
        if str(data.get("bsnes_gamma", "150")) not in choices["bsnes_gamma"]:
            data["bsnes_gamma"] = "150"
        # Older builds temporarily stored the NES Dendy choice in system_region.
        # Preserve it in the new Nestopia-only setting instead of discarding it.
        migrate_legacy_region_preferences(data)
        # Resolution is a logical fullscreen viewport, not a display-mode
        # switch. Legacy "System" never had a distinct behavior and migrates to
        # Automatic so hidden/invalid values cannot survive a settings roundtrip.
        data["resolution"] = normalize_resolution_mode(data.get("resolution", self.defaults["resolution"]))
        for key, allowed in choices.items():
            value = data.get(key)
            # Persisted JSON is user-editable and may contain a list/object where
            # a string option is expected. Guard the type before any set/dict
            # membership lookup so unhashable values cannot abort startup.
            if not isinstance(value, str):
                data[key] = self.defaults[key]
                continue
            if key == "system":
                # Legacy/manual settings may have translated labels in any case.
                # core_catalog is the canonical case-insensitive source for both
                # system keys and RU/EN labels; avoid silently resetting valid
                # values such as "MEGA DRIVE / GENESIS" to Auto.
                value = canonical_system(value)
            else:
                value = canonical.get(key, {}).get(value, value)
            if not isinstance(value, str) or (value not in allowed and value not in canonical.get(key, {}).values()):
                value = self.defaults[key]
            data[key] = value

        # mgba_gb_colors is a runtime-populated core option list (its entries
        # depend on the bundled mGBA core build). Preserve safe printable tokens
        # instead of hard-coding a list that can become stale after a core update.
        palette_token = data.get("mgba_gb_colors", "Grayscale")
        if (not isinstance(palette_token, str) or not palette_token.strip()
                or len(palette_token) > 160 or any(ord(ch) < 32 or ch in "|;" for ch in palette_token)):
            data["mgba_gb_colors"] = "Grayscale"
        else:
            data["mgba_gb_colors"] = palette_token.strip()

        output_device = data.get("audio_output_device", "")
        data["audio_output_device"] = output_device.strip()[:500] if isinstance(output_device, str) else ""
        output_screen = data.get("video_output_screen", "")
        if (not isinstance(output_screen, str) or len(output_screen) > 500
                or any(ord(ch) < 32 for ch in output_screen)):
            output_screen = ""
        data["video_output_screen"] = output_screen.strip()

        # Shader metadata is user-editable JSON and is consumed with dict/setdefault
        # semantics later in the panel. Normalize malformed persisted values here
        # so a damaged settings.json can never turn startup or shader selection
        # into an AttributeError. Unknown per-shader entries are harmless and are
        # retained for forward compatibility; only the container shape is strict.
        shader = data.get("shader")
        if not isinstance(shader, str) or not shader.strip():
            data["shader"] = self.defaults["shader"]
        shader_params = data.get("shader_params")
        if not isinstance(shader_params, dict):
            data["shader_params"] = {}
        else:
            data["shader_params"] = {
                key: value for key, value in shader_params.items()
                if isinstance(key, str) and isinstance(value, dict)
            }

        for player_key in ("player1", "player2", "controller1", "controller2"):
            defaults = self.defaults[player_key]
            value = data.get(player_key)
            if not isinstance(value, dict):
                data[player_key] = self._deep_copy(defaults)
                continue
            for action, default_value in defaults.items():
                current = value.get(action)
                if not isinstance(current, str) or not current.strip():
                    value[action] = default_value
            data[player_key] = {
                action: value[action]
                for action in defaults
            }

        keyboard_fallback = make_default_keyboard_profiles({
            "player1": data.get("player1"), "player2": data.get("player2"),
        })
        data["keyboard_profiles"] = normalize_keyboard_profiles(
            data.get("keyboard_profiles"), keyboard_fallback
        )
        # Keep the legacy flat keys as a mirror of the unchanged Genesis map.
        data["player1"] = self._deep_copy(data["keyboard_profiles"]["genesis"]["player1"])
        data["player2"] = self._deep_copy(data["keyboard_profiles"]["genesis"]["player2"])

        data["controller_profiles"] = normalize_controller_profiles(
            data.get("controller_profiles"), self.defaults["controller_profiles"]
        )
        # Keep the historic keys in settings.json as a Genesis profile mirror so
        # old scripts/tools still read a meaningful, corrected controller layout.
        data["controller1"] = self._deep_copy(data["controller_profiles"]["genesis"]["player1"])
        data["controller2"] = self._deep_copy(data["controller_profiles"]["genesis"]["player2"])

        paths = data.get("paths")
        if not isinstance(paths, dict):
            paths = {}
        safe_paths = {}
        for key, default_value in self.defaults["paths"].items():
            value = paths.get(key, default_value)
            if not isinstance(value, str):
                value = default_value
            # ROM is a read-only library root. An empty value means "do not add
            # an extra root"; unlike write destinations, the user may choose an
            # external folder. Keep external absolute paths and portable-relative
            # paths under the project root intact through save/load migration.
            if key == "rom":
                if not value.strip():
                    safe_paths[key] = ""
                    continue
                candidate = os.path.abspath(value if os.path.isabs(value) else os.path.join(self.base_dir, value.strip()))
                root_real = os.path.normcase(os.path.realpath(self.base_dir))
                target_real = os.path.normcase(os.path.realpath(candidate))
                try:
                    inside = os.path.commonpath([root_real, target_real]) == root_real
                except (ValueError, OSError):
                    inside = False
                safe_paths[key] = os.path.relpath(candidate, self.base_dir) if inside else candidate
                continue
            if not value.strip():
                value = default_value
            if key == "bios":
                # BIOS is read-only user input. Unlike saves/config/states, it is
                # deliberately allowed outside the portable project directory.
                # Keep absolute Unicode paths intact through load/save roundtrips.
                safe_paths[key] = ("bios" if value.strip().casefold() == "bios"
                                   else resolve_bios_directory(value, self.base_dir))
                continue
            resolved = self._resolve_path(value, default_value)
            safe_paths[key] = os.path.relpath(resolved, self.base_dir)
        data["paths"] = safe_paths
        self._sanitize_auxiliary_preferences(data)

    def _sanitize_auxiliary_preferences(self, data):
        """Bound and normalize persisted per-game cheats and per-core devices."""
        clean_cheats = {}
        raw_cheats = data.get("cheat_profiles_by_game", {})
        if isinstance(raw_cheats, dict):
            for raw_key, raw_entries in list(raw_cheats.items())[:10000]:
                key = str(raw_key or "").strip()[:4096]
                if not key or not isinstance(raw_entries, (list, tuple)):
                    continue
                entries = []
                for raw_entry in list(raw_entries)[:1024]:
                    if not isinstance(raw_entry, dict):
                        continue
                    code = str(raw_entry.get("code", "") or "").strip()[:4096]
                    if not code:
                        continue
                    description = str(raw_entry.get("description", "") or "").strip()[:256]
                    enabled = raw_entry.get("enabled", True)
                    if not isinstance(enabled, bool):
                        enabled = True
                    entries.append({
                        "description": description or f"Cheat {len(entries) + 1}",
                        "code": code,
                        "enabled": enabled,
                    })
                if entries:
                    clean_cheats[key] = entries
        data["cheat_profiles_by_game"] = clean_cheats

        clean_devices = {}
        raw_devices = data.get("libretro_input_devices_by_engine", {})
        allowed_engines = {"genesis", "bsnes", "nestopia", "mgba"}
        if isinstance(raw_devices, dict):
            for raw_engine, raw_profile in raw_devices.items():
                engine = str(raw_engine or "").strip().casefold()
                if engine not in allowed_engines or not isinstance(raw_profile, dict):
                    continue
                profile = {}
                for raw_port, raw_device in raw_profile.items():
                    try:
                        port = int(raw_port)
                        device = int(raw_device)
                    except (TypeError, ValueError, OverflowError):
                        continue
                    if 0 <= port < 16 and 0 <= device <= 0xFFFF:
                        profile[str(port)] = device
                if profile:
                    clean_devices[engine] = profile
        data["libretro_input_devices_by_engine"] = clean_devices

    def save_auxiliary_preferences(self, *, cheat_profiles_by_game=None,
                                    libretro_input_devices_by_engine=None):
        """Atomically save only auxiliary game/input profiles without clobbering UI edits."""
        with self._save_lock:
            target = self.path
            os.makedirs(os.path.dirname(target), exist_ok=True)
            if os.path.exists(target):
                with open(target, "r", encoding="utf-8") as handle:
                    persisted = json.load(handle)
                if not isinstance(persisted, dict):
                    raise ValueError("Settings file root must be a JSON object")
            else:
                persisted = self._deep_copy(self.defaults)
            if cheat_profiles_by_game is not None:
                persisted["cheat_profiles_by_game"] = self._deep_copy(cheat_profiles_by_game)
            if libretro_input_devices_by_engine is not None:
                persisted["libretro_input_devices_by_engine"] = self._deep_copy(libretro_input_devices_by_engine)
            self._sanitize_auxiliary_preferences(persisted)
            tmp = target + ".tmp"
            try:
                with open(tmp, "w", encoding="utf-8") as handle:
                    json.dump(persisted, handle, ensure_ascii=False, indent=2)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(tmp, target)
            finally:
                try:
                    if os.path.exists(tmp):
                        os.remove(tmp)
                except OSError:
                    pass
            return {
                "cheat_profiles_by_game": self._deep_copy(persisted.get("cheat_profiles_by_game", {})),
                "libretro_input_devices_by_engine": self._deep_copy(persisted.get("libretro_input_devices_by_engine", {})),
            }

    def save_language(self, language):
        """Atomically persist only language without overwriting a queued theme."""
        language = str(language or "RU").upper()
        if language not in {"RU", "EN"}:
            raise ValueError(f"Unsupported language: {language}")
        with self._save_lock:
            target = self.path
            os.makedirs(os.path.dirname(target), exist_ok=True)
            if os.path.exists(target):
                with open(target, "r", encoding="utf-8") as handle:
                    persisted = json.load(handle)
                if not isinstance(persisted, dict):
                    raise ValueError("Settings file root must be a JSON object")
            else:
                persisted = self._deep_copy(self.defaults)
            persisted["language"] = language
            tmp = target + ".tmp"
            try:
                with open(tmp, "w", encoding="utf-8") as handle:
                    json.dump(persisted, handle, ensure_ascii=False, indent=2)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(tmp, target)
            finally:
                try:
                    if os.path.exists(tmp):
                        os.remove(tmp)
                except OSError:
                    pass

    def save_theme(self, theme):
        """Atomically persist only the theme without rewriting other settings.

        Theme toggles must not block Qt's render thread on disk I/O, and a
        delayed theme write must never overwrite newer unsaved/explicitly saved
        settings with an old full-settings snapshot.
        """
        theme = str(theme or "TEAL").upper()
        if theme not in {"TEAL", "GRAPHITE", "STEEL_AQUA"}:
            raise ValueError(f"Unsupported theme: {theme}")
        with self._save_lock:
            target = self.path
            os.makedirs(os.path.dirname(target), exist_ok=True)
            if os.path.exists(target):
                with open(target, "r", encoding="utf-8") as handle:
                    persisted = json.load(handle)
                if not isinstance(persisted, dict):
                    raise ValueError("Settings file root must be a JSON object")
            else:
                persisted = self._deep_copy(self.defaults)
            persisted["theme"] = theme
            tmp = target + ".tmp"
            try:
                with open(tmp, "w", encoding="utf-8") as handle:
                    json.dump(persisted, handle, ensure_ascii=False, indent=2)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(tmp, target)
            finally:
                try:
                    if os.path.exists(tmp):
                        os.remove(tmp)
                except OSError:
                    pass

    def save(self, data):
        with self._save_lock:
            self._sanitize(data)
            requested = data.get("paths", {}).get("config", "config") if isinstance(data, dict) else "config"
            target_dir = self._resolve_path(requested, "config")
            os.makedirs(target_dir, exist_ok=True)
            target = os.path.join(target_dir, "settings.json")
            tmp = target + ".tmp"
            pointer_tmp = self._location_pointer + ".tmp"
            try:
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(tmp, target)
                os.makedirs(self._default_config_dir, exist_ok=True)
                with open(pointer_tmp, "w", encoding="utf-8") as f:
                    json.dump({"config_dir": target_dir}, f, ensure_ascii=False, indent=2)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(pointer_tmp, self._location_pointer)
                self.config_dir = target_dir
                self.path = target
            finally:
                for path in (tmp, pointer_tmp):
                    try:
                        if os.path.exists(path):
                            os.remove(path)
                    except OSError:
                        pass
    @staticmethod
    def _deep_copy(value):
        return json.loads(json.dumps(value, ensure_ascii=False))

    def _merge(self, dst, src):
        if not isinstance(src, dict):
            return
        for key, value in src.items():
            if isinstance(value, dict) and isinstance(dst.get(key), dict):
                self._merge(dst[key], value)
            elif key in dst:
                dst[key] = value
