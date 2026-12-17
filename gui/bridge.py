import os
import ctypes
import hashlib
import mmap
import re
import shutil
import json
import time
import sys
import atexit
import filecmp
import math
import stat
from pathlib import Path

SAVE_SLOT_COUNT = 20

from gui.bios_catalog import (
    MGBA_BIOS_CANONICAL,
    detect_mgba_bios_family, detect_known_bios_aliases, normalize_bios_name, resolve_bios_directory,
    classify_sega_cd_bios_region,
)

from core_catalog import (
    canonical_system, canonical_engine, engine_for_path, engine_for_system, engine_supports_path,
    ENGINE_CORE_FILES, normalize_genesis_region, normalize_nestopia_system, normalize_region_override,
)


# A Windows console may use CP1251/CP866 while BIOS paths contain CJK or other
# Unicode characters. Make logging non-fatal: unrepresentable characters are
# escaped in console/log output rather than raising UnicodeEncodeError.
for _stream in (getattr(sys, "stdout", None), getattr(sys, "stderr", None)):
    try:
        if _stream is not None and hasattr(_stream, "reconfigure"):
            _stream.reconfigure(errors="backslashreplace")
    except (OSError, ValueError):
        pass


_AUDIO_MUTED = False
_AUDIO_VOLUME = 100



# Cached native callback signatures for the libretro disk-control table.
# Reusing the ctypes function types avoids rebuilding CFUNCTYPE objects on
# every UI refresh/call while preserving the exact native ABI.
class _RetroGameInfo(ctypes.Structure):
    _fields_ = [
        ("path", ctypes.c_char_p),
        ("data", ctypes.c_void_p),
        ("size", ctypes.c_size_t),
        ("meta", ctypes.c_char_p),
    ]


class _RetroGameGeometry(ctypes.Structure):
    """ABI layout for RETRO_ENVIRONMENT_SET_GEOMETRY (libretro command 37)."""
    _fields_ = [
        ("base_width", ctypes.c_uint),
        ("base_height", ctypes.c_uint),
        ("max_width", ctypes.c_uint),
        ("max_height", ctypes.c_uint),
        ("aspect_ratio", ctypes.c_float),
    ]


class _RetroAudioBufferStatusCallback(ctypes.Structure):
    """Libretro ABI wrapper for SET_AUDIO_BUFFER_STATUS_CALLBACK (command 62)."""
    _fields_ = [("callback", ctypes.c_void_p)]


class _RetroRumbleInterface(ctypes.Structure):
    """Libretro rumble interface returned by GET_RUMBLE_INTERFACE (command 23)."""
    _fields_ = [("set_rumble_state", ctypes.c_void_p)]


# Keep very large special-subsystem ROMs addressable without creating both a
# Python bytes copy and a second ctypes buffer. ACCESS_COPY preserves the
# writable-buffer contract of create_string_buffer while pages remain
# demand-paged unless a core writes to them.
SPECIAL_ROM_MMAP_THRESHOLD = 32 * 1024 * 1024


class _MappedSpecialFileBuffer:
    """Own a memory mapping and its exported ctypes view for libretro load calls."""

    __slots__ = ("mapping", "view")

    def __init__(self, mapping):
        self.mapping = mapping
        self.view = (ctypes.c_char * 1).from_buffer(mapping)

    @property
    def address(self):
        return ctypes.addressof(self.view)

    def close(self):
        # Release the exported view before closing the underlying mapping.
        view = getattr(self, "view", None)
        self.view = None
        mapping = getattr(self, "mapping", None)
        self.mapping = None
        del view
        if mapping is not None:
            try:
                mapping.close()
            except (BufferError, OSError):
                pass

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass


_SPECIAL_SUBSYSTEM_IDS = {
    "bsx": 0x1101,
    "sufami": 0x1103,
    "sgb": 0x1104,
}


_SPECIAL_SUBSYSTEM_LABELS = {
    "sgb": "Super Game Boy",
    "bsx": "BS-X Satellaview",
    "sufami": "Sufami Turbo",
}


_DISK_SIGS = {
    "set_eject_state": ctypes.CFUNCTYPE(ctypes.c_bool, ctypes.c_bool),
    "get_eject_state": ctypes.CFUNCTYPE(ctypes.c_bool),
    "get_image_index": ctypes.CFUNCTYPE(ctypes.c_uint),
    "set_image_index": ctypes.CFUNCTYPE(ctypes.c_bool, ctypes.c_uint),
    "get_num_images": ctypes.CFUNCTYPE(ctypes.c_uint),
}



class BlackBoxBridge:

    WIDTH = 320
    HEIGHT = 224
    # Conservative limits for the supplied legacy bridge binary. _load_wrapper
    # raises these only when the rebuilt native DLL advertises its geometry API;
    # never trust a 2048x1920 frame size from an older 720x576 buffer.
    MAX_WIDTH = 720
    MAX_HEIGHT = 576
    RETRO_MEMORY_SAVE_RAM = 0
    RETRO_MEMORY_SYSTEM_RAM = 2

    BUTTON_UP = 0
    BUTTON_DOWN = 1
    BUTTON_LEFT = 2
    BUTTON_RIGHT = 3

    BUTTON_A = 4
    BUTTON_B = 5
    BUTTON_C = 6
    BUTTON_START = 7

    # Libretro MD 6-button layout (keyboard_event translates Win32 VK -> RetroPad IDs)

    # Libretro environment option bridge (system/region and supported bsnes options).
    # Installed immediately before content load. Video/audio callbacks remain native;
    # pixel-format requests are mirrored to the native converter through set_pixel_format.
    RETRO_ENVIRONMENT_EXPERIMENTAL = 0x10000
    RETRO_ENVIRONMENT_GET_INPUT_BITMASKS = 51
    RETRO_ENVIRONMENT_GET_CAN_DUPE = 3
    RETRO_ENVIRONMENT_GET_RUMBLE_INTERFACE = 23
    RETRO_RUMBLE_STRONG = 0
    RETRO_RUMBLE_WEAK = 1
    RETRO_ENVIRONMENT_SET_MESSAGE = 6
    RETRO_ENVIRONMENT_SET_INPUT_DESCRIPTORS = 11
    RETRO_ENVIRONMENT_GET_LOG_INTERFACE = 27
    RETRO_ENVIRONMENT_SET_CONTROLLER_INFO = 35
    RETRO_ENVIRONMENT_SET_GEOMETRY = 37
    RETRO_ENVIRONMENT_GET_CORE_OPTIONS_VERSION = 52
    RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY = 9
    RETRO_ENVIRONMENT_GET_VARIABLE = 15
    RETRO_ENVIRONMENT_SET_VARIABLES = 16
    RETRO_ENVIRONMENT_GET_VARIABLE_UPDATE = 17
    RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY = 31
    RETRO_ENVIRONMENT_GET_CORE_ASSETS_DIRECTORY = 30
    RETRO_ENVIRONMENT_GET_LANGUAGE = 39
    RETRO_ENVIRONMENT_GET_USERNAME = 38
    RETRO_ENVIRONMENT_SET_PIXEL_FORMAT = 10
    # Libretro pixel-format enum: 1 = XRGB8888 (32-bit).
    RETRO_PIXEL_FORMAT_XRGB8888 = 1
    RETRO_ENVIRONMENT_SET_DISK_CONTROL_INTERFACE = 13
    RETRO_ENVIRONMENT_GET_DISK_CONTROL_INTERFACE_VERSION = 57
    RETRO_ENVIRONMENT_SET_DISK_CONTROL_EXT_INTERFACE = 58
    RETRO_ENVIRONMENT_GET_AUDIO_VIDEO_ENABLE = 47
    RETRO_ENVIRONMENT_SET_AUDIO_BUFFER_STATUS_CALLBACK = 62
    RETRO_ENVIRONMENT_SET_PERFORMANCE_LEVEL = 8


    def __init__(self):

        self.wrapper = None
        self._wrapper_dll_directory_cookie = None
        self._closed = False
        # Optional frontend hooks are registered explicitly by the Qt host.
        # The bridge remains usable without a GUI (tests, tooling, diagnostics).
        self.ui_busy_callback = None
        self.ui_busy_pulse_callback = None
        self.rom_loaded = False
        self.last_load_status = "idle"
        self.core_loaded = False
        self.current_rom_path = None
        self._controller_port_devices_by_engine = {}
        # Bounded cache for expensive whole-ROM SHA-256 fingerprints. Each
        # path/stat signature is invalidated when the active file changes.
        self._rom_fingerprint_cache = {}
        # Core integrity is checked on first use and again if the DLL or its
        # manifest hash changes. Re-hashing the same mapped core for every
        # Library launch is synchronous work on the UI thread with no benefit.
        self._verified_core_cache = {}
        self.current_source_path = None
        self.current_source_kind = "none"
        self.current_archive_member = None
        self._core_options_dll = None
        self._core_env_callback = None
        self._audio_buffer_status_callback = None
        self._frontend_username_bytes = b"BlackBoxEmu"
        self.core_message_callback = None
        self._last_core_message = ("", 0)
        self._core_option_values = {
            "genesis_plus_gx_system_hw": "auto",
            "genesis_plus_gx_region_detect": "auto",
            "genesis_plus_gx_add_on": "none",
            "genesis_plus_gx_bios": "disabled",
            "genesis_plus_gx_cart_size": "4meg",
            "genesis_plus_gx_cd_precache": "disabled",
            "genesis_plus_gx_frameskip": "disabled",
            "genesis_plus_gx_frameskip_threshold": "33",
            # These keys and choice tokens are confirmed against the bundled
            # bsnes DLL's option table. Use its real bsnes_video_gamma variable only.
            "bsnes_sgb_bios": "SGB2.sfc",
            "bsnes_ppu_fast": "ON",
            "bsnes_ppu_no_sprite_limit": "OFF",
            "bsnes_video_gamma": "150",
            "bsnes_video_filter": "None",
            "bsnes_ppu_deinterlace": "ON",
            "bsnes_blur_emulation": "OFF",
            "bsnes_ppu_overscan_v": "0",
            "bsnes_dsp_cubic": "ON",
            "bsnes_dsp_fast": "OFF",
            "bsnes_dsp_echo_shadow": "OFF",
            "bsnes_video_luminance": "100%",
            "bsnes_video_saturation": "100%",
            "bsnes_mode7_scale": "1x",
            "bsnes_mode7_perspective": "false",
            "bsnes_mode7_supersample": "false",
            "bsnes_mode7_mosaic": "false",
            "bsnes_hide_sgb_border": "OFF",
            "bsnes_ppu_no_vram_blocking": "OFF",
            "bsnes_cpu_overclock": "100%",
            "bsnes_cpu_sa1_overclock": "100%",
            "bsnes_cpu_sfx_overclock": "100%",
            "bsnes_cpu_fastmath": "OFF",
            "bsnes_hotfixes": "OFF",
            "bsnes_entropy": "None",
            "bsnes_coprocessor_delayed_sync": "OFF",
            "bsnes_coprocessor_prefer_hle": "OFF",
            "bsnes_run_ahead_frames": "OFF",
            # Genesis Plus GX native options. Values use tokens accepted by
            # the option table embedded in the shipped core DLL.
            "genesis_plus_gx_psg_preamp": "150",
            "genesis_plus_gx_fm_preamp": "100",
            "genesis_plus_gx_cdda_volume": "100",
            "genesis_plus_gx_pcm_volume": "100",
            "genesis_plus_gx_audio_filter": "disabled",
            "genesis_plus_gx_lowpass_range": "60",
            "genesis_plus_gx_audio_eq_low": "100",
            "genesis_plus_gx_audio_eq_mid": "100",
            "genesis_plus_gx_audio_eq_high": "100",
            "genesis_plus_gx_blargg_ntsc_filter": "disabled",
            "genesis_plus_gx_lcd_filter": "disabled",
            "genesis_plus_gx_no_sprite_limit": "disabled",
            "genesis_plus_gx_render": "single field",
            "genesis_plus_gx_gg_extra": "disabled",
            "genesis_plus_gx_left_border": "disabled",
            "genesis_plus_gx_ym2413": "auto",
            "genesis_plus_gx_ym2413_core": "mame",
            "genesis_plus_gx_ym2612": "mame (ym2612)",
            "genesis_plus_gx_sound_output": "stereo",
            "genesis_plus_gx_show_advanced_audio_settings": "enabled",
            **{f"genesis_plus_gx_psg_channel_{i}_volume": "100" for i in range(4)},
            **{f"genesis_plus_gx_md_channel_{i}_volume": "100" for i in range(6)},
            **{f"genesis_plus_gx_sms_fm_channel_{i}_volume": "100" for i in range(9)},
            "genesis_plus_gx_system_bram": "per game",
            "genesis_plus_gx_cart_bram": "per game",
            "genesis_plus_gx_lock_on": "disabled",
            "genesis_plus_gx_overclock": "100%",
            "genesis_plus_gx_force_dtack": "enabled",
            "genesis_plus_gx_addr_error": "enabled",
            "genesis_plus_gx_cd_latency": "enabled",
            "genesis_plus_gx_enhanced_vscroll": "disabled",
            "genesis_plus_gx_enhanced_vscroll_limit": "8",
            # The bundled libretro Nestopia option table may default Blargg's
            # composite NTSC filter to "composite". That filter intentionally
            # creates chroma bleed/colour fringing; the standalone Nestopia's
            # clean, saturated RGB-style presentation requires it to be OFF.
            # Pin the option before SET_VARIABLES/GET_VARIABLE so the core cannot
            # silently fall back to its build-specific default.
            "nestopia_blargg_ntsc_filter": "disabled",
            # Royaltea is the safe default; set_nestopia_options() may stage a
            # user-selected palette before the core asks for GET_VARIABLE.
            # Composite cable simulation remains disabled unless explicitly enabled.
            "nestopia_palette": "royaltea",
            # Nestopia-only variables are staged through its real legacy libretro
            # core-option table. UI controls reuse the existing common Aspect,
            # Overscan and No Sprite Limit settings where those concepts overlap.
            "nestopia_aspect": "4:3",
            "nestopia_overscan_v_top": "0",
            "nestopia_overscan_v_bottom": "0",
            "nestopia_overscan_h_left": "0",
            "nestopia_overscan_h_right": "0",
            "nestopia_audio_filter": "disabled",
            "nestopia_dmc_pop_reducer": "disabled",
            "nestopia_genie_distortion": "disabled",
            "nestopia_select_adapter": "auto",
            "nestopia_button_shift": "disabled",
            "nestopia_turbo_pulse": "2",
            "nestopia_ram_power_state": "0x00",
            "nestopia_nospritelimit": "disabled",
            "nestopia_show_advanced_av_settings": "enabled",
            "nestopia_audio_vol_sq1": "100",
            "nestopia_audio_vol_sq2": "100",
            "nestopia_audio_vol_tri": "100",
            "nestopia_audio_vol_noise": "100",
            "nestopia_audio_vol_dpcm": "100",
            "nestopia_audio_vol_fds": "100",
            "nestopia_audio_vol_mmc5": "100",
            "nestopia_audio_vol_vrc6": "100",
            "nestopia_audio_vol_vrc7": "100",
            "nestopia_audio_vol_n163": "100",
            "nestopia_audio_vol_s5b": "100",
            "nestopia_fds_auto_insert": "enabled",
            "nestopia_fds_savefile_format": "sav_ups",
            # Actual supported Nestopia region/system options. Force System is
            # maintained by set_system_options(); Favored System matters only
            # while Force System remains Auto.
            "nestopia_force_system": "auto",
            "nestopia_favored_system": "ntsc",
            # mGBA options are exact keys/tokens from the supplied DLL.
            "mgba_use_bios": "ON",
            "mgba_skip_bios": "OFF",
            "mgba_gb_model": "Autodetect",
            "mgba_sgb_borders": "ON",
            "mgba_color_correction": "OFF",
            "mgba_interframe_blending": "OFF",
            "mgba_audio_low_pass_filter": "disabled",
            "mgba_audio_low_pass_range": "60",
            "mgba_idle_optimization": "Remove Known",
            "mgba_frameskip": "disabled",
            "mgba_frameskip_threshold": "33",
            "mgba_frameskip_interval": "0",
            "mgba_gb_colors": "Grayscale",
            "mgba_gb_colors_preset": "0",
            "mgba_solar_sensor_level": "0",
            "mgba_force_gbp": "OFF",
            "mgba_allow_opposing_directions": "no",
        }
        self._core_option_bytes = {}
        self._core_option_choices = {}
        self.core_option_choices_callback = None
        self.core_rumble_handler = None
        self._audio_enabled = True
        self._rumble_callback_type = ctypes.CFUNCTYPE(
            ctypes.c_bool, ctypes.c_uint, ctypes.c_int, ctypes.c_uint16
        )
        self._rumble_callback = self._rumble_callback_type(self._dispatch_core_rumble)
        self._audio_buffer_status_callback_type = ctypes.CFUNCTYPE(
            None, ctypes.c_bool, ctypes.c_uint, ctypes.c_bool
        )
        self._core_options_dirty = True
        self._requested_audio_fm_psg_balance = 0
        self._effective_audio_fm_psg_balance = 0
        self._system_dir_bytes = b"."
        self._save_dir_bytes = b"."
        self._core_api = None
        self._core_path = None
        self._staged_core_path = None
        self._staged_content_path = None
        # Sega CD BIOS files supplied by the user stay untouched in the BIOS
        # directory. Genesis Plus GX still expects its three canonical BIOS
        # filenames, so the frontend exposes a private temporary system
        # directory containing canonical aliases for the core only.
        self._sega_cd_bios_stage_dir = None
        self._sega_cd_bios_original_system_dir_bytes = None
        self._temp_pid = int(os.getpid())
        # Staging is private to this project folder. Never use the OS TEMP or
        # a per-user AppData location for ROM copies, BIOS aliases, or archives.
        atexit.register(self._cleanup_runtime_temp_roots_at_exit)
        self._pending_core_options = ("auto", "auto")
        self._selected_system = "auto"
        self._selected_engine = "auto"
        self._active_engine = None
        self._special_content_kind = None
        self._special_stage_paths = []
        self._special_buffers = []
        self._battery_save_path = None
        self._battery_save_baseline = None
        # Sega/Mega CD BRAM is owned and persisted by Genesis Plus GX via the
        # libretro save-directory callback. It is not generic RETRO_MEMORY_SAVE_RAM.
        self._is_sega_cd = False
        self._runtime_fps = 59.92
        self._runtime_aspect_ratio = 4.0 / 3.0
        # Current libretro AV geometry, used to prewarm the video texture before
        # the first presented frame. The actual callback dimensions remain
        # authoritative and may still replace this estimate on crop/mode changes.
        self._runtime_base_size = (320, 224)
        # SET_GEOMETRY is a live notification. Keep the last accepted values
        # and a monotonically increasing revision so renderers can react to
        # mode changes (e.g. bsnes 224/239-line or HD Mode 7 output) without
        # querying the core or rebuilding the graphics driver every frame.
        self._runtime_geometry = None
        self._runtime_geometry_revision = 0
        self._bios_stage_warning_notified = False
        self._audio_rate = 44100
        self._audio_latency_mode = 0
        self._audio_sync_enabled = True

        # Libretro Sega CD disk-control interface. The core registers this
        # callback table through RETRO_ENVIRONMENT_SET_DISK_CONTROL_INTERFACE
        # during retro_load_game(). We keep the pointer and expose only the
        # frontend operations needed by the GUI; the Genesis Plus GX core is
        # not modified.
        self._disk_control_ptr = None
        self._disk_control_struct = None

        # Runtime resource/data separation. In a frozen PyInstaller build,
        # read-only bundled files live under sys._MEIPASS (the private one-file
        # extraction tree or onedir resource tree), while writable user data stays beside the EXE.
        self.resource_dir = getattr(
            sys, "_MEIPASS",
            os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        )
        if getattr(sys, "frozen", False):
            self.base_dir = os.path.dirname(os.path.abspath(sys.executable))
        else:
            self.base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.base_dir = os.path.abspath(self.base_dir)
        self.portable_mode = True
        self._hide_legacy_runtime_dir(os.path.join(self.base_dir, "runtime_tmp"))
        self.runtime_temp_dir = os.path.join(self.base_dir, ".bb_runtime")
        self._unicode_stage_root = os.path.join(self.runtime_temp_dir, f"BlackBoxEmu_unicode_stage_{self._temp_pid}")
        self._unicode_core_root = os.path.join(self.runtime_temp_dir, f"BlackBoxEmu_unicode_core_{self._temp_pid}")

        # Strict portable policy: if the project directory is read-only, stop
        # with an explicit error. Do not silently redirect any data to AppData,
        # the user profile, or the operating-system temporary directory.
        if not self._ensure_writable_base_dir():
            raise PermissionError(
                f"BlackBoxEmu needs write access to its project folder for settings, BIOS, saves and states: {self.base_dir}"
            )
        self.bios_dir = os.path.join(self.base_dir, "bios")
        self._bios_system_stage_dir = os.path.join(self.runtime_temp_dir, f"BlackBoxEmu_system_bios_{self._temp_pid}")
        self.save_dir = os.path.join(self.base_dir, "saves")
        self.state_dir = os.path.join(self.base_dir, "states")
        self.state_slots_metadata_path = os.path.join(self.state_dir, "slots.json")
        self.config_dir = os.path.join(self.base_dir, "config")
        for _d in (self.runtime_temp_dir, self.config_dir, self.bios_dir, self.save_dir, self.state_dir):
            self._ensure_project_directory(_d)
        self._mark_directory_hidden(self.runtime_temp_dir)
        self._cleanup_orphaned_unicode_stage_roots(self.runtime_temp_dir)
        self._cleanup_orphaned_archive_roots(self.runtime_temp_dir)
        self._ensure_runtime_documents()
        # Every core sees a project-local firmware staging directory. BIOS files
        # are copied into it from the user-selected (possibly external/Unicode)
        # source folder, keeping the original source folder read-only.
        self._refresh_system_bios_stage()
        self._save_dir_bytes = os.fsencode(self.save_dir)
        print(f"[Runtime] Portable project root: {self.base_dir}")
        print(f"[Runtime] Portable data ready; saves: {self.save_dir}; states: {self.state_dir}; BIOS: {self.bios_dir}")
        self._load_wrapper()


    def set_ui_busy_hooks(self, busy_callback=None, pulse_callback=None):
        """Register optional UI progress hooks without coupling the bridge to Qt."""
        self.ui_busy_callback = busy_callback if callable(busy_callback) else None
        self.ui_busy_pulse_callback = pulse_callback if callable(pulse_callback) else None


    def set_core_option_choices_callback(self, callback=None):
        """Register a host callback for dynamic core-option lists (notably mGBA palettes)."""
        self.core_option_choices_callback = callback if callable(callback) else None
        if self.core_option_choices_callback:
            for key, values in tuple(self._core_option_choices.items()):
                try:
                    self.core_option_choices_callback(key, list(values))
                except Exception as exc:
                    print(f"[CORE][OPTIONS] choice callback failed for {key}: {exc!r}")

    def set_core_rumble_handler(self, callback=None):
        """Register the UI/controller rumble adapter while keeping ctypes ownership here."""
        self.core_rumble_handler = callback if callable(callback) else None

    def _dispatch_core_rumble(self, port, effect, strength):
        callback = self.core_rumble_handler
        if not callable(callback):
            return False
        try:
            return bool(callback(int(port), int(effect), int(strength)))
        except Exception as exc:
            print(f"[CORE][RUMBLE] frontend callback failed: {exc!r}")
            return False

    def _notify_core_option_choices(self, key, values):
        callback = self.core_option_choices_callback
        if callable(callback):
            try:
                callback(str(key), list(values))
            except Exception as exc:
                print(f"[CORE][OPTIONS] choice callback failed for {key}: {exc!r}")

    def _notify_frontend_message(self, message, frames=300):
        """Send a non-fatal runtime warning through the existing GUI-thread adapter."""
        callback = getattr(self, "core_message_callback", None)
        if not callable(callback):
            return False
        try:
            callback(str(message or ""), max(0, int(frames)))
            return True
        except Exception as exc:
            print(f"[CORE][MESSAGE] frontend warning callback failed: {exc!r}")
            return False


    def _notify_ui_busy(self, active, message=""):
        """Notify the frontend if connected; UI failures must not break core work."""
        callback = getattr(self, "ui_busy_callback", None)
        if callable(callback):
            try:
                callback(active, message)
            except Exception:
                pass


    def _pulse_ui_busy(self):
        """Request a progress repaint; headless bridge use is a no-op."""
        callback = getattr(self, "ui_busy_pulse_callback", None)
        if callable(callback):
            try:
                callback()
            except Exception:
                pass


    def _ensure_project_directory(self, path):
        """Create a writable directory only when its resolved target stays in the project."""
        os.makedirs(path, exist_ok=True)
        root_real = os.path.realpath(self.base_dir)
        target_real = os.path.realpath(path)
        if not self._path_is_within(root_real, target_real):
            raise PermissionError(f"Portable storage path escapes project directory: {path}")
        return target_real


    @staticmethod
    def _is_reparse_or_link(path):
        """Recognize symlinks and Windows reparse points before recursive cleanup."""
        if os.path.islink(path):
            return True
        try:
            st = os.stat(path, follow_symlinks=False)
            if getattr(st, "st_file_attributes", 0) & 0x400:  # FILE_ATTRIBUTE_REPARSE_POINT
                return True
        except OSError:
            pass
        is_junction = getattr(os.path, "isjunction", None)
        try:
            return bool(is_junction(path)) if is_junction else False
        except OSError:
            return True

    @classmethod
    def _hide_legacy_runtime_dir(cls, path):
        """Retire old visible staging root without touching live or unrelated files."""
        if not path or not os.path.isdir(path) or cls._is_reparse_or_link(path):
            return
        try:
            project_real = os.path.realpath(os.path.dirname(os.path.abspath(path)))
            legacy_real = os.path.realpath(path)
            if not cls._path_is_within(project_real, legacy_real):
                return
            # Older build scripts placed only generated PyInstaller temp files
            # under runtime_tmp\build. They are disposable and no longer used.
            legacy_build_temp = os.path.join(path, "build")
            if os.path.isdir(legacy_build_temp) and not cls._is_reparse_or_link(legacy_build_temp):
                build_real = os.path.realpath(legacy_build_temp)
                if cls._path_is_within(legacy_real, build_real):
                    shutil.rmtree(legacy_build_temp, ignore_errors=True)
            cls._cleanup_orphaned_unicode_stage_roots(path)
            cls._cleanup_orphaned_archive_roots(path)
            try:
                if not os.listdir(path):
                    os.rmdir(path)
                    return
            except OSError:
                pass
            cls._mark_directory_hidden(path)
        except Exception:
            # Cleanup is best-effort; startup must not fail because of stale temp files.
            pass

    @staticmethod
    def _mark_directory_hidden(path):
        """Hide transient project-local staging on Windows; ignore other platforms."""
        if not sys.platform.startswith("win") or not path:
            return
        try:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            get_attrs = kernel32.GetFileAttributesW
            get_attrs.argtypes = [ctypes.c_wchar_p]
            get_attrs.restype = ctypes.c_uint32
            set_attrs = kernel32.SetFileAttributesW
            set_attrs.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32]
            set_attrs.restype = ctypes.c_int
            attrs = get_attrs(str(path))
            if attrs != 0xFFFFFFFF:
                set_attrs(str(path), attrs | 0x2)
        except Exception:
            pass

    def _remove_empty_runtime_temp_dir(self):
        """Remove transient root after staging has been deleted; never touch user data."""
        root = getattr(self, "runtime_temp_dir", None)
        if not root:
            return
        diagnostic = os.environ.get("BLACKBOXEMU_DIAGNOSTICS", "").strip() == "1"
        try:
            if not os.path.isdir(root):
                return
            remaining = os.listdir(root)
            if not remaining:
                os.rmdir(root)
                if diagnostic:
                    print("[Runtime] Temporary cleanup complete: .bb_runtime removed")
                return
            # close() runs before MainWindow deletes its active extracted ROM;
            # don't report those per-current-PID archive directories as leaks.
            active_archive_prefix = f"bbemu_archive_{os.getpid()}_"
            active_archives = [name for name in remaining if name.startswith(active_archive_prefix)]
            unexplained = [name for name in remaining if not name.startswith(active_archive_prefix)]
            if unexplained:
                print(
                    "[Bridge] Runtime temp cleanup incomplete; preserving remaining entries:",
                    ", ".join(sorted(unexplained)),
                )
            elif diagnostic and active_archives:
                print(
                    "[Runtime] Temporary cleanup waiting for owned archive extraction cleanup: "
                    f"{len(active_archives)} directory(ies) remain under .bb_runtime"
                )
            self._mark_directory_hidden(root)
        except OSError:
            # A file may still be in use during shutdown; keep the hidden dir
            # rather than risking deletion of anything outside the runtime root.
            self._mark_directory_hidden(root)
            print("[Bridge] Runtime temp root could not be removed:", root)

    def _ensure_writable_base_dir(self):
        try:
            os.makedirs(self.base_dir, exist_ok=True)
            probe = os.path.join(self.base_dir, ".blackbox_write_test")
            with open(probe, "ab"):
                pass
            os.remove(probe)
            return True
        except OSError as exc:
            print(f"[Runtime] Base directory not writable: {self.base_dir!r}: {exc}")
            return False


    def _ensure_runtime_documents(self):
        """Seed bundled read-only documents/assets into writable user storage.

        In a frozen PyInstaller build the bundled ``shaders`` directory lives
        below the read-only _MEIPASS resource tree. Users must be able to
        add/edit GLSL and FRAG files outside that tree, so missing bundled files
        are copied into the writable runtime directory without overwriting
        anything the user already has there. This also makes future releases
        additive: newly bundled default files are seeded while custom files stay
        untouched.
        """
        items = (
            ("LICENSES", "LICENSES"),
            ("shaders", "shaders"),
            # Only settings need a writable project copy. Core metadata is
            # loaded from the bundled resource tree and is not user data.
            (os.path.join("config", "settings.json"), os.path.join("config", "settings.json")),
        )
        for src_rel, dst_rel in items:
            src = os.path.join(self.resource_dir, src_rel)
            dst = os.path.join(self.base_dir, dst_rel)
            try:
                if os.path.isdir(src):
                    self._ensure_project_directory(dst)
                    for current_root, dirs, files in os.walk(src):
                        rel_root = os.path.relpath(current_root, src)
                        target_root = dst if rel_root == "." else os.path.join(dst, rel_root)
                        self._ensure_project_directory(target_root)
                        for name in files:
                            source_file = os.path.join(current_root, name)
                            target_file = os.path.join(target_root, name)
                            if not self._path_is_within(os.path.realpath(self.base_dir), os.path.realpath(target_file)):
                                raise PermissionError(f"Portable resource destination escapes project directory: {target_file}")
                            if not os.path.exists(target_file):
                                shutil.copy2(source_file, target_file)
                elif os.path.isfile(src) and not os.path.exists(dst):
                    self._ensure_project_directory(os.path.dirname(dst))
                    if not self._path_is_within(os.path.realpath(self.base_dir), os.path.realpath(dst)):
                        raise PermissionError(f"Portable resource destination escapes project directory: {dst}")
                    shutil.copy2(src, dst)
            except (OSError, shutil.Error) as exc:
                print(f"[Runtime] Document copy warning: {src_rel}: {exc}")



    def _load_wrapper(self):

        # Bridge DLL is kept next to the Genesis Plus GX core in /cores.
        dll_candidates = [
            os.path.join(self.resource_dir, "cores", "bridge_wrapper.dll"),
            os.path.join(self.base_dir, "cores", "bridge_wrapper.dll"),
        ]

        dll_path = next(
            (p for p in dll_candidates if os.path.exists(p)),
            None
        )

        if not dll_path:
            print("[Bridge Error] bridge_wrapper.dll not found")
            return

        try:
            if hasattr(os, "add_dll_directory"):
                try:
                    self._wrapper_dll_directory_cookie = os.add_dll_directory(os.path.dirname(dll_path))
                except (OSError, FileNotFoundError):
                    pass
            self.wrapper = ctypes.CDLL(dll_path)

            self.wrapper.init_core.argtypes = [
                ctypes.c_char_p
            ]
            self.wrapper.init_core.restype = ctypes.c_bool
            if hasattr(self.wrapper, "init_core_w"):
                self.wrapper.init_core_w.argtypes = [ctypes.c_wchar_p]
                self.wrapper.init_core_w.restype = ctypes.c_bool
            if hasattr(self.wrapper, "sync_disk_control_interface"):
                self.wrapper.sync_disk_control_interface.argtypes = [ctypes.c_uint, ctypes.c_void_p]
                self.wrapper.sync_disk_control_interface.restype = ctypes.c_bool


            self.wrapper.load_rom_file.argtypes = [
                ctypes.c_char_p
            ]
            self.wrapper.load_rom_file.restype = ctypes.c_bool

            # C-bridge owns the disk-control callback captured during retro_init.
            # Python never replaces or dereferences the core callback table directly.
            if hasattr(self.wrapper, "disk_control_available"):
                self.wrapper.disk_control_available.argtypes = []
                self.wrapper.disk_control_available.restype = ctypes.c_bool
                self.wrapper.disk_get_num_images.argtypes = []
                self.wrapper.disk_get_num_images.restype = ctypes.c_uint
                self.wrapper.disk_get_image_index.argtypes = []
                self.wrapper.disk_get_image_index.restype = ctypes.c_uint
                self.wrapper.disk_get_eject_state.argtypes = []
                self.wrapper.disk_get_eject_state.restype = ctypes.c_bool
                self.wrapper.disk_set_eject_state.argtypes = [ctypes.c_bool]
                self.wrapper.disk_set_eject_state.restype = ctypes.c_bool
                self.wrapper.disk_set_image_index.argtypes = [ctypes.c_uint]
                self.wrapper.disk_set_image_index.restype = ctypes.c_bool

            self.wrapper.step_frame.argtypes = []
            self.wrapper.step_frame.restype = None

            if hasattr(self.wrapper, "test_audio"):
                self.wrapper.test_audio.argtypes = []
                self.wrapper.test_audio.restype = None

            if hasattr(self.wrapper, "configure_audio"):
                self.wrapper.configure_audio.argtypes = [ctypes.c_uint, ctypes.c_uint, ctypes.c_uint, ctypes.c_uint]
                self.wrapper.configure_audio.restype = None
            if hasattr(self.wrapper, "get_audio_backend_name"):
                self.wrapper.get_audio_backend_name.argtypes = []
                self.wrapper.get_audio_backend_name.restype = ctypes.c_char_p
            if hasattr(self.wrapper, "get_audio_output_device_count"):
                self.wrapper.get_audio_output_device_count.argtypes = []
                self.wrapper.get_audio_output_device_count.restype = ctypes.c_uint
            if hasattr(self.wrapper, "get_audio_output_device_name"):
                self.wrapper.get_audio_output_device_name.argtypes = [ctypes.c_uint]
                self.wrapper.get_audio_output_device_name.restype = ctypes.c_char_p
            if hasattr(self.wrapper, "set_audio_output_device"):
                self.wrapper.set_audio_output_device.argtypes = [ctypes.c_char_p]
                self.wrapper.set_audio_output_device.restype = None
            if hasattr(self.wrapper, "get_audio_sync_target_frames"):
                self.wrapper.get_audio_sync_target_frames.argtypes = []
                self.wrapper.get_audio_sync_target_frames.restype = ctypes.c_uint
            if hasattr(self.wrapper, "set_audio_volume"):
                self.wrapper.set_audio_volume.argtypes = [ctypes.c_uint]
                self.wrapper.set_audio_volume.restype = None
            if hasattr(self.wrapper, "set_audio_mute"):
                self.wrapper.set_audio_mute.argtypes = [ctypes.c_uint]
                self.wrapper.set_audio_mute.restype = None
            if hasattr(self.wrapper, "set_audio_rate"):
                self.wrapper.set_audio_rate.argtypes = [ctypes.c_uint]
                self.wrapper.set_audio_rate.restype = None
                if hasattr(self.wrapper, "set_audio_latency"):
                    self.wrapper.set_audio_latency.argtypes = [ctypes.c_uint]
                    self.wrapper.set_audio_latency.restype = None
                if hasattr(self.wrapper, "set_audio_buffer_size"):
                    self.wrapper.set_audio_buffer_size.argtypes = [ctypes.c_uint]
                    self.wrapper.set_audio_buffer_size.restype = None
                if hasattr(self.wrapper, "set_audio_buffer_sync"):
                    self.wrapper.set_audio_buffer_sync.argtypes = [ctypes.c_uint]
                    self.wrapper.set_audio_buffer_sync.restype = None
                if hasattr(self.wrapper, "set_audio_stereo_separation"):
                    self.wrapper.set_audio_stereo_separation.argtypes = [ctypes.c_uint]
                    self.wrapper.set_audio_stereo_separation.restype = None
                if hasattr(self.wrapper, "set_audio_channels"):
                    self.wrapper.set_audio_channels.argtypes = [ctypes.c_uint]
                    self.wrapper.set_audio_channels.restype = None
                if hasattr(self.wrapper, "set_audio_filter"):
                    self.wrapper.set_audio_filter.argtypes = [ctypes.c_uint]
                    self.wrapper.set_audio_filter.restype = None
                if hasattr(self.wrapper, "set_audio_fm_psg_balance"):
                    self.wrapper.set_audio_fm_psg_balance.argtypes = [ctypes.c_uint]
                    self.wrapper.set_audio_fm_psg_balance.restype = None
                if hasattr(self.wrapper, "get_audio_queue_frames"):
                    self.wrapper.get_audio_queue_frames.argtypes = []
                    self.wrapper.get_audio_queue_frames.restype = ctypes.c_uint
                if hasattr(self.wrapper, "get_audio_queue_capacity_frames"):
                    self.wrapper.get_audio_queue_capacity_frames.argtypes = []
                    self.wrapper.get_audio_queue_capacity_frames.restype = ctypes.c_uint


            self.wrapper.get_frame_buffer.argtypes = []
            self.wrapper.get_frame_buffer.restype = ctypes.POINTER(
                ctypes.c_uint32
            )

            if hasattr(self.wrapper, "get_runtime_aspect_ratio"):
                self.wrapper.get_runtime_aspect_ratio.argtypes = []
                self.wrapper.get_runtime_aspect_ratio.restype = ctypes.c_float
            if hasattr(self.wrapper, "get_runtime_geometry_revision"):
                self.wrapper.get_runtime_geometry_revision.argtypes = []
                self.wrapper.get_runtime_geometry_revision.restype = ctypes.c_uint
                # The new revision export is part of the bridge build that also
                # owns the 2048x1920 framebuffer. Keep the old cap when running
                # the DLL supplied in this archive until the rebuild completes.
                self.MAX_WIDTH = 2048
                self.MAX_HEIGHT = 1920
                print("[VIDEO][BUFFER] native capacity=2048x1920 source=updated_bridge")
            else:
                self.MAX_WIDTH = 720
                self.MAX_HEIGHT = 576
                print("[VIDEO][BUFFER] legacy bridge capacity guard=720x576; rebuild_video_bridge.bat enables HD frames")

            if hasattr(self.wrapper, "set_pixel_format"):
                self.wrapper.set_pixel_format.argtypes = [ctypes.c_int]
                self.wrapper.set_pixel_format.restype = ctypes.c_bool

            if hasattr(self.wrapper, "get_frame_width"):
                self.wrapper.get_frame_width.argtypes = []
                self.wrapper.get_frame_width.restype = ctypes.c_uint
            if hasattr(self.wrapper, "get_frame_height"):
                self.wrapper.get_frame_height.argtypes = []
                self.wrapper.get_frame_height.restype = ctypes.c_uint

            if hasattr(self.wrapper, "set_button_state_player"):
                self.wrapper.set_button_state_player.argtypes = [
                    ctypes.c_int, ctypes.c_int, ctypes.c_bool
                ]
                self.wrapper.set_button_state_player.restype = None

            if hasattr(self.wrapper, "keyboard_event_player"):
                self.wrapper.keyboard_event_player.argtypes = [
                    ctypes.c_int, ctypes.c_int, ctypes.c_bool
                ]
                self.wrapper.keyboard_event_player.restype = None

            # Extended Libretro input/cheat surface. These exports are implemented
            # by bridge.c and are intentionally not invoked through raw core DLLs.
            if hasattr(self.wrapper, "set_core_controller_port_device"):
                self.wrapper.set_core_controller_port_device.argtypes = [ctypes.c_uint, ctypes.c_uint]
                self.wrapper.set_core_controller_port_device.restype = ctypes.c_bool
            for name in ("set_mouse_state_player",):
                if hasattr(self.wrapper, name):
                    getattr(self.wrapper, name).argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
                    getattr(self.wrapper, name).restype = None
            if hasattr(self.wrapper, "set_pointer_state_player"):
                self.wrapper.set_pointer_state_player.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_bool, ctypes.c_bool]
                self.wrapper.set_pointer_state_player.restype = None
            if hasattr(self.wrapper, "set_lightgun_state_player"):
                self.wrapper.set_lightgun_state_player.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint, ctypes.c_bool]
                self.wrapper.set_lightgun_state_player.restype = None
            if hasattr(self.wrapper, "set_analog_state_player"):
                self.wrapper.set_analog_state_player.argtypes = [ctypes.c_int, ctypes.c_uint, ctypes.c_int, ctypes.c_int]
                self.wrapper.set_analog_state_player.restype = None
            if hasattr(self.wrapper, "core_cheat_api_available"):
                self.wrapper.core_cheat_api_available.argtypes = []
                self.wrapper.core_cheat_api_available.restype = ctypes.c_bool
            if hasattr(self.wrapper, "core_cheat_reset"):
                self.wrapper.core_cheat_reset.argtypes = []
                self.wrapper.core_cheat_reset.restype = ctypes.c_bool
            if hasattr(self.wrapper, "core_cheat_set"):
                self.wrapper.core_cheat_set.argtypes = [ctypes.c_uint, ctypes.c_bool, ctypes.c_char_p]
                self.wrapper.core_cheat_set.restype = ctypes.c_bool

            if hasattr(self.wrapper, "keyboard_event"):

                self.wrapper.keyboard_event.argtypes = [
                    ctypes.c_int,
                    ctypes.c_bool
                ]

                self.wrapper.keyboard_event.restype = None


            elif hasattr(self.wrapper, "set_key"):

                self.wrapper.set_key.argtypes = [
                    ctypes.c_int,
                    ctypes.c_bool
                ]

                self.wrapper.set_key.restype = None


            self.wrapper.shutdown_core.argtypes = []
            self.wrapper.shutdown_core.restype = None

            # These exports keep the C bridge's actual content ownership in sync
            # with special-subsystem loads. Older native DLLs lack them; the
            # special-subsystem path checks for both before touching core state.
            if hasattr(self.wrapper, "unload_game_for_special_subsystem"):
                self.wrapper.unload_game_for_special_subsystem.argtypes = []
                self.wrapper.unload_game_for_special_subsystem.restype = ctypes.c_bool
            if hasattr(self.wrapper, "mark_special_subsystem_loaded"):
                self.wrapper.mark_special_subsystem_loaded.argtypes = []
                self.wrapper.mark_special_subsystem_loaded.restype = ctypes.c_bool
            self._load_core()


        except Exception as e:

            print("[Bridge Error]", e)



    def _core_manifest_path(self):
        candidates = [
            os.path.join(self.resource_dir, "config", "core_manifest.json"),
            os.path.join(self.base_dir, "config", "core_manifest.json"),
        ]
        return next((p for p in candidates if os.path.isfile(p)), None)

    def _ensure_supported_core(self, engine):
        """Verify a local libretro core, reusing a hash only while its file is unchanged."""
        engine = canonical_engine(engine)
        filename = ENGINE_CORE_FILES.get(engine)
        if not filename:
            print(f"[Bridge Error] Unsupported engine: {engine}")
            return False
        candidates = [
            os.path.join(self.resource_dir, "cores", filename),
            os.path.join(self.base_dir, "cores", filename),
        ]
        current = next((p for p in candidates if os.path.isfile(p)), None)
        if current is None:
            print(f"[Bridge Error] {engine} core missing from local package: {filename}")
            return False

        current = os.path.abspath(current)
        cache_key = os.path.normcase(current)
        manifest_path = self._core_manifest_path()
        expected = ""
        if manifest_path:
            try:
                manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
                expected = str(manifest.get(engine, {}).get("sha256", "")).strip().lower()
            except (OSError, ValueError, TypeError) as exc:
                print(f"[Bridge] Core manifest read warning: {exc}")

        try:
            stat = os.stat(current)
        except OSError as exc:
            print(f"[Bridge Error] {engine} core stat failed: {exc}")
            return False
        signature = (
            int(stat.st_size),
            int(getattr(stat, "st_mtime_ns", int(stat.st_mtime * 1_000_000_000))),
            int(getattr(stat, "st_ctime_ns", int(stat.st_ctime * 1_000_000_000))),
        )

        cache = getattr(self, "_verified_core_cache", None)
        if not isinstance(cache, dict):
            cache = {}
            self._verified_core_cache = cache
        cached = cache.get(cache_key)
        if cached and cached[0] == signature and cached[1] == expected:
            print(f"[Bridge] {engine} local core unchanged; cached SHA256 verified: {cached[2]}")
            return True

        try:
            digest = hashlib.sha256()
            with open(current, "rb") as core_file:
                header = core_file.read(2)
                if header != b"MZ":
                    cache.pop(cache_key, None)
                    print(f"[Bridge Error] {engine} core is not a Windows PE DLL")
                    return False
                digest.update(header)
                for chunk in iter(lambda: core_file.read(1024 * 1024), b""):
                    digest.update(chunk)
            sha = digest.hexdigest().lower()
        except OSError as exc:
            print(f"[Bridge Error] {engine} core read failed: {exc}")
            return False
        if expected and sha != expected:
            cache.pop(cache_key, None)
            print(f"[Bridge Error] {engine} local core SHA256 mismatch: {sha}")
            return False

        # Cache only when the file did not change during the read/hash pass.
        try:
            after = os.stat(current)
            after_signature = (
                int(after.st_size),
                int(getattr(after, "st_mtime_ns", int(after.st_mtime * 1_000_000_000))),
                int(getattr(after, "st_ctime_ns", int(after.st_ctime * 1_000_000_000))),
            )
        except OSError:
            after_signature = None
        if after_signature == signature:
            cache[cache_key] = (signature, expected, sha)
        else:
            cache.pop(cache_key, None)
        print(f"[Bridge] {engine} local core verified: SHA256={sha}")
        return True

    def _find_core_path(self, engine):
        """Resolve a bundled core only from the package's declared core folders.

        Recursive discovery under the entire resource tree could select a duplicate
        DLL from a runtime cache or user-controlled subdirectory. Both supported
        layouts (frozen resources and portable base directory) have a stable
        ``cores/`` location, and _ensure_supported_core verifies its manifest hash.
        """
        engine = canonical_engine(engine)
        filename = ENGINE_CORE_FILES.get(engine)
        if not filename:
            return None
        candidates = (
            os.path.join(self.resource_dir, "cores", filename),
            os.path.join(self.base_dir, "cores", filename),
        )
        for path in candidates:
            if os.path.isfile(path):
                return os.path.abspath(path)
        return None

    def _configure_core_input_profile(self, engine):
        if not self.wrapper or not hasattr(self.wrapper, "set_core_controller_port_device"):
            return
        # Keep the established port 1/2 defaults, and expose all remaining
        # libretro ports through the same native bridge entry point.
        default_device = 513 if engine == "genesis" else 1
        configured = self._controller_port_devices_by_engine.setdefault(engine, {})
        try:
            for port in range(16):
                device = int(configured.get(port, default_device))
                if not self.wrapper.set_core_controller_port_device(port, device):
                    raise RuntimeError(f"native bridge rejected controller port {port}")
            label = "MD Joypad 6 Button" if engine == "genesis" else "RetroPad / Joypad"
            print(f"[INPUT] Configured libretro ports 1-16; default={label} ({default_device})")
        except Exception as exc:
            print("[Bridge] Controller profile warning:", repr(exc))

    def set_controller_port_devices(self, engine, devices):
        """Set per-port Libretro device IDs through the native bridge only."""
        engine = str(engine or self._active_engine or "genesis")
        normalized = {}
        for port, device in dict(devices or {}).items():
            try:
                port, device = int(port), int(device)
            except (TypeError, ValueError):
                continue
            if 0 <= port < 16 and 0 <= device <= 0xFFFF:
                normalized[port] = device
        self._controller_port_devices_by_engine[engine] = normalized
        if self.core_loaded and self._active_engine == engine:
            setter = getattr(self.wrapper, "set_core_controller_port_device", None)
            if not callable(setter):
                return False
            default_device = 513 if engine == "genesis" else 1
            for port in range(16):
                device = int(normalized.get(port, default_device))
                if not setter(port, device):
                    return False
        return True

    def get_controller_port_devices(self, engine=None):
        engine = str(engine or self._active_engine or "genesis")
        defaults = 513 if engine == "genesis" else 1
        current = self._controller_port_devices_by_engine.get(engine, {})
        return {port: int(current.get(port, defaults)) for port in range(16)}

    def _load_core(self, engine="genesis"):
        # Validate before any native LoadLibrary/init call, including the initial
        # Genesis bootstrap in __init__. The hash is regenerated at build time;
        # a missing hash remains an intentional developer-mode compatibility path.
        if not self._ensure_supported_core(engine):
            print(f"[Bridge Error] Refusing to load unverified {engine} core")
            return False
        core = self._find_core_path(engine)
        if not core:
            label = {"genesis": "Genesis Plus GX", "bsnes": "bsnes", "nestopia": "Nestopia", "mgba": "mGBA"}.get(engine, engine)
            print(f"[Bridge Error] {label} core missing")
            return False

        # Shutdown the previous core cleanly before switching engines. The
        # wrapper's audio/video surface is reused; only the libretro DLL state
        # is replaced.
        if self.core_loaded:
            # Keep the previous core's working directory active until its native
            # retro_unload_game/retro_deinit sequence has completed. the standard core uses
            # relative runtime assets, so restoring CWD first creates a subtle
            # lifecycle race during core switches.
            old_engine = self._active_engine
            old_core_api = self._core_api
            try:
                self.wrapper.shutdown_core()
            except Exception as exc:
                print("[Bridge] Core switch shutdown warning:", repr(exc))
            self._force_unload_ctypes_dll(old_core_api, f"{old_engine or 'previous'} ctypes handle")
            self.core_loaded = False
            self.rom_loaded = False
            self._core_api = None
            self._core_path = None
            self._active_engine = None
            self._cleanup_special_stage()

        # Geometry belongs to the active core/content, not to the reusable
        # frontend widget. Invalidate stale geometry before a new native core
        # is initialized; the revision change also forces the next repaint path
        # to re-read the newly loaded core's initial AV geometry.
        self._runtime_geometry = None
        self._runtime_aspect_ratio = 4.0 / 3.0
        self._runtime_base_size = (320, 224)
        self._runtime_geometry_revision += 1

        label = {"genesis": "Genesis Plus GX", "bsnes": "bsnes", "nestopia": "Nestopia", "mgba": "mGBA"}.get(engine, engine)
        try:
            wide_loader = getattr(self.wrapper, "init_core_w", None)
            if callable(wide_loader):
                core_load_path = os.path.abspath(core)
                print(f"[CORE] Native init: engine={engine} path={core_load_path} path_api=LoadLibraryW")
                result = bool(wide_loader(core_load_path))
            else:
                # Compatibility with an older bridge binary. New release builds
                # export init_core_w and no longer depend on 8.3 short names.
                core_load_path = self._stage_unicode_core(core)
                print(f"[CORE] Native init: engine={engine} path={core_load_path} path_api=legacy-ANSI")
                result = bool(self.wrapper.init_core(os.fsencode(core_load_path)))
        except Exception as exc:
            print(f"[Bridge Error] {label} native init exception: {exc!r}")
            self.core_loaded = False
            self._active_engine = None
            self._core_path = None
            self._staged_core_path = None
            return False
        if not result:
            print(f"[Bridge Error] {label} native init failed")
            self.core_loaded = False
            self._active_engine = None
            self._core_path = None
            self._staged_core_path = None
            return False
        # Nestopia builds bundled by Libretro may write 32-bit XRGB8888 frames
        # without issuing SET_PIXEL_FORMAT. The legacy bridge binary defaults to
        # RGB565, so those frames otherwise get decoded as 16-bit pixels and look
        # like a tiny/corrupted image stretched across the viewport. Set the
        # known Nestopia output format through the bridge's existing export now,
        # after init_core resets its per-core state and before any content frames.
        # If the core later explicitly negotiates a different format, env_cb mirrors
        # that request to the same setter and the core's own request takes over.
        if engine == "nestopia":
            pixel_format_setter = getattr(self.wrapper, "set_pixel_format", None)
            if callable(pixel_format_setter):
                try:
                    accepted = bool(pixel_format_setter(self.RETRO_PIXEL_FORMAT_XRGB8888))
                except (OSError, TypeError, ValueError) as exc:
                    accepted = False
                    print(f"[VIDEO][PIXEL_FORMAT] engine=nestopia preset=XRGB8888 setter_error={exc!r}")
                if accepted:
                    print("[VIDEO][PIXEL_FORMAT] engine=nestopia effective=XRGB8888(1) source=frontend_preset applied_before_content=yes")
                else:
                    print("[VIDEO][PIXEL_FORMAT] engine=nestopia preset=XRGB8888 failed; native bridge may be outdated or incompatible")
            else:
                print("[VIDEO][PIXEL_FORMAT] engine=nestopia preset=XRGB8888 unavailable; native set_pixel_format export missing")

        print(f"[CORE] Native init: engine={engine} result=SUCCESS")

        self.core_loaded = True
        self._active_engine = engine
        self._core_path = core_load_path
        self._staged_core_path = core_load_path if self._path_is_within(self._unicode_core_root, core_load_path) else None
        # ctypes is an auxiliary API used for state/SRAM/timing helpers. It is
        # NEVER allowed to veto the authoritative native core lifecycle. This is
        # especially important for the standard core: native init/load/run must stay on the
        # stable C bridge even when a Windows ctypes handle cannot be opened.
        self._core_api = None
        try:
            self._core_api = ctypes.CDLL(core_load_path)
            if hasattr(self._core_api, "retro_init"):
                self._core_api.retro_init.argtypes = []
                self._core_api.retro_init.restype = None
            if hasattr(self._core_api, "retro_deinit"):
                self._core_api.retro_deinit.argtypes = []
                self._core_api.retro_deinit.restype = None
            if hasattr(self._core_api, "retro_unload_game"):
                self._core_api.retro_unload_game.argtypes = []
                self._core_api.retro_unload_game.restype = None
            if hasattr(self._core_api, "retro_set_environment"):
                self._core_api.retro_set_environment.argtypes = [ctypes.c_void_p]
                self._core_api.retro_set_environment.restype = None
            if hasattr(self._core_api, "retro_load_game"):
                self._core_api.retro_load_game.argtypes = [ctypes.c_void_p]
                self._core_api.retro_load_game.restype = ctypes.c_bool
            if hasattr(self._core_api, "retro_load_game_special"):
                self._core_api.retro_load_game_special.argtypes = [ctypes.c_uint, ctypes.POINTER(_RetroGameInfo), ctypes.c_uint]
                self._core_api.retro_load_game_special.restype = ctypes.c_bool
            if hasattr(self._core_api, "retro_get_system_av_info"):
                self._core_api.retro_get_system_av_info.argtypes = [ctypes.c_void_p]
                self._core_api.retro_get_system_av_info.restype = None
            if hasattr(self._core_api, "retro_serialize_size"):
                self._core_api.retro_serialize_size.argtypes = []
                self._core_api.retro_serialize_size.restype = ctypes.c_size_t
            if hasattr(self._core_api, "retro_serialize"):
                self._core_api.retro_serialize.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
                self._core_api.retro_serialize.restype = ctypes.c_bool
            if hasattr(self._core_api, "retro_unserialize"):
                self._core_api.retro_unserialize.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
                self._core_api.retro_unserialize.restype = ctypes.c_bool
            if hasattr(self._core_api, "retro_get_memory_data") and hasattr(self._core_api, "retro_get_memory_size"):
                self._core_api.retro_get_memory_data.argtypes = [ctypes.c_uint]
                self._core_api.retro_get_memory_data.restype = ctypes.POINTER(ctypes.c_uint8)
                self._core_api.retro_get_memory_size.argtypes = [ctypes.c_uint]
                self._core_api.retro_get_memory_size.restype = ctypes.c_size_t
        except Exception as exc:
            print(f"[Bridge] Auxiliary ctypes API unavailable for {engine}; native runtime remains authoritative: {exc!r}")
            self._core_api = None

        # Configure controller ports via bridge.c, independently of auxiliary
        # ctypes access to the core DLL.
        if engine in {"genesis", "bsnes", "nestopia", "mgba"}:
            self._configure_core_input_profile(engine)

        label = {"genesis": "Genesis Plus GX", "bsnes": "bsnes", "nestopia": "Nestopia", "mgba": "mGBA"}.get(engine, engine)
        if engine in ("bsnes", "nestopia", "mgba"):
            print(f"[Bridge] {label} native pipeline armed (engine={engine}; auxiliary ctypes={bool(self._core_api)})")
        else:
            print(f"[Bridge] {label} loaded (engine={engine})")
        return True

    def set_system_options(self, system, region, bios_enabled=None, engine_override=None, region_options=None):
        """Stage system/region options for the next ROM load without changing core ownership."""
        selected_system = canonical_system(system)
        self._selected_system = selected_system
        forced_source = getattr(self, "_selected_engine", "auto") if engine_override is None else engine_override
        forced_engine = canonical_engine(forced_source)
        self._selected_engine = forced_engine if forced_engine in ENGINE_CORE_FILES else engine_for_system(selected_system)

        raw_region = str(region or "auto").strip()
        region_token = normalize_region_override(raw_region) or "auto"
        if isinstance(region_options, dict) and "system_region" in region_options:
            # The UI now stores one global selector. Translate it per core only
            # where the bundled core supports a genuine override.
            shared_region = normalize_region_override(region_options.get("system_region", "auto")) or "auto"
        elif isinstance(region_options, dict):
            # Compatibility with pre-1.1.3 split settings/callers: prefer a
            # non-Auto Genesis choice, otherwise migrate the old Nestopia token.
            old_genesis = normalize_genesis_region(region_options.get("genesis_region", region_options.get("system_region", "auto")))
            old_nestopia = normalize_nestopia_system(region_options.get("nestopia_system_region", "auto"))
            if old_genesis != "auto":
                shared_region = old_genesis
            elif old_nestopia != "auto":
                shared_region = {"ntsc": "ntsc-u", "pal": "pal", "famicom": "famicom", "dendy": "dendy"}.get(old_nestopia, "auto")
            else:
                shared_region = "auto"
        else:
            # Compatibility path for older call sites and command-line overrides.
            shared_region = region_token

        # A non-Auto `region` argument is a one-run launcher/CLI override and
        # takes precedence over the persisted shared choice.
        if region_token != "auto":
            shared_region = region_token

        genesis_region = normalize_genesis_region(shared_region)
        nestopia_region = normalize_nestopia_system(shared_region)

        # Stage supported overrides unconditionally so Auto core routing still
        # sees the value when the ROM extension chooses its engine at load time.
        # The bundled bsnes DLL has no forced-region core option and stays native.
        # Keep the single UI region selector authoritative for both Nestopia
        # controls. Favored System is the one fallback when Force System is Auto;
        # setting it from the same field avoids a duplicate, contradictory selector.
        nestopia_favored = "ntsc" if shared_region == "auto" else nestopia_region
        self._core_option_values["genesis_plus_gx_region_detect"] = genesis_region
        self._core_option_values["nestopia_force_system"] = nestopia_region
        self._core_option_values["nestopia_favored_system"] = nestopia_favored
        print(
            "[CORE OPTION][REGION] staged "
            f"shared={shared_region} genesis={genesis_region} "
            f"nestopia_force_system={nestopia_region} nestopia_favored_system={nestopia_favored} bsnes=core-detected"
        )

        if self._selected_engine == "genesis":
            # The catalogue uses stable frontend keys, but Genesis Plus GX has
            # a few native option tokens that are not identical to those keys.
            # In particular, its SG-1000 selector is named "sg-1000 II".
            system_hw_tokens = {
                "sega cd": "mega drive / genesis",
                "sg-1000": "sg-1000 II",
                "sg-1000 ii + ram ext.": "sg-1000 II + ram ext.",
                # PICO is a documented Genesis Plus GX system, but has no
                # dedicated system_hw option. Preserve the requested Genesis
                # core and let the core identify PICO from ROM metadata.
                "pico": "auto",
            }
            sysv = system_hw_tokens.get(selected_system, selected_system)
            self._core_option_values["genesis_plus_gx_system_hw"] = sysv
            self._core_option_values["genesis_plus_gx_add_on"] = "sega/mega cd" if selected_system == "sega cd" else "none"
            if bios_enabled is not None:
                self._core_option_values["genesis_plus_gx_bios"] = "enabled" if bool(bios_enabled) else "disabled"
            self._pending_core_options = (sysv, genesis_region)
        elif self._selected_engine == "bsnes":
            # This bundled bsnes DLL has no region override option. Keep its
            # hardware/region detection at the core default rather than expose
            # or stage a setting unsupported by this binary.
            self._pending_core_options = ("Auto", selected_system)
        elif self._selected_engine == "nestopia":
            self._pending_core_options = ("auto", nestopia_region)
        elif self._selected_engine == "mgba":
            if bios_enabled is not None:
                self._core_option_values["mgba_use_bios"] = "ON" if bool(bios_enabled) else "OFF"
            self._pending_core_options = ("mgba", selected_system)
        else:
            # True Auto mode: region overrides are held ready for the core chosen
            # by the content extension, while unrelated hardware options stay neutral.
            self._core_option_values.setdefault("genesis_plus_gx_system_hw", "auto")
            self._core_option_values.setdefault("genesis_plus_gx_add_on", "none")
            if bios_enabled is not None:
                self._core_option_values.setdefault("genesis_plus_gx_bios", "enabled" if bool(bios_enabled) else "disabled")
                self._core_option_values["mgba_use_bios"] = "ON" if bool(bios_enabled) else "OFF"
            self._pending_core_options = ("auto", genesis_region)

    def _build_core_options_environment(self):
        """Create a libretro environment callback for core options and disk control."""
        class RetroDiskControlCallback(ctypes.Structure):
            _fields_ = [
                ("set_eject_state", ctypes.c_void_p),
                ("get_eject_state", ctypes.c_void_p),
                ("get_image_index", ctypes.c_void_p),
                ("set_image_index", ctypes.c_void_p),
                ("get_num_images", ctypes.c_void_p),
                ("replace_image_index", ctypes.c_void_p),
                ("add_image_index", ctypes.c_void_p),
            ]
        class RetroDiskControlExtCallback(ctypes.Structure):
            _fields_ = [
                ("set_eject_state", ctypes.c_void_p),
                ("get_eject_state", ctypes.c_void_p),
                ("get_image_index", ctypes.c_void_p),
                ("set_image_index", ctypes.c_void_p),
                ("get_num_images", ctypes.c_void_p),
                ("replace_image_index", ctypes.c_void_p),
                ("add_image_index", ctypes.c_void_p),
                ("set_initial_image", ctypes.c_void_p),
                ("get_image_path", ctypes.c_void_p),
                ("get_image_label", ctypes.c_void_p),
            ]
        self._RetroDiskControlCallback = RetroDiskControlCallback
        self._RetroDiskControlExtCallback = RetroDiskControlExtCallback

        class RetroVariable(ctypes.Structure):
            _fields_ = [("key", ctypes.c_char_p), ("value", ctypes.c_char_p)]

        class RetroMessage(ctypes.Structure):
            _fields_ = [("msg", ctypes.c_char_p), ("frames", ctypes.c_uint)]

        self._RetroVariable = RetroVariable
        self._RetroMessage = RetroMessage
        env_type = ctypes.CFUNCTYPE(ctypes.c_bool, ctypes.c_uint, ctypes.c_void_p)
        self._core_env_callback_type = env_type

        @env_type
        def env_cb(cmd, data):
            try:
                # libretro.h encodes experimental commands with bit 0x10000.
                # Frontends must clear that marker before switching on the ID.
                cmd = int(cmd) & ~self.RETRO_ENVIRONMENT_EXPERIMENTAL
                if cmd == self.RETRO_ENVIRONMENT_GET_INPUT_BITMASKS:
                    if data:
                        ctypes.cast(data, ctypes.POINTER(ctypes.c_bool))[0] = True
                        return True
                    return False

                if cmd == self.RETRO_ENVIRONMENT_GET_LOG_INTERFACE:
                    if not data:
                        return False
                    populate_log_interface = getattr(self.wrapper, "populate_core_log_interface", None)
                    if not callable(populate_log_interface):
                        print("[CORE][LOG] Native log callback unavailable; rebuild bridge_wrapper.dll")
                        return False
                    try:
                        populate_log_interface.argtypes = [ctypes.c_void_p]
                        populate_log_interface.restype = ctypes.c_bool
                        installed = bool(populate_log_interface(data))
                        if not installed:
                            print("[CORE][LOG] Native bridge declined the log-interface request")
                        return installed
                    except Exception as exc:
                        print("[CORE][LOG] Native log-interface setup failed:", repr(exc))
                        return False

                if cmd == self.RETRO_ENVIRONMENT_GET_CAN_DUPE:
                    if data:
                        ctypes.cast(data, ctypes.POINTER(ctypes.c_bool))[0] = True
                        return True
                    return False

                if cmd == self.RETRO_ENVIRONMENT_GET_RUMBLE_INTERFACE:
                    if not data:
                        return False
                    rumble_interface = ctypes.cast(data, ctypes.POINTER(_RetroRumbleInterface)).contents
                    rumble_interface.set_rumble_state = ctypes.cast(self._rumble_callback, ctypes.c_void_p).value
                    return True

                if cmd == self.RETRO_ENVIRONMENT_GET_CORE_OPTIONS_VERSION:
                    # The bundled option table supports the legacy variables
                    # interface. Core options version 0 is intentional here.
                    if data:
                        ctypes.cast(data, ctypes.POINTER(ctypes.c_uint))[0] = 0
                        return True
                    return False

                if cmd == self.RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY:
                    if data:
                        ctypes.cast(data, ctypes.POINTER(ctypes.c_char_p))[0] = self._system_dir_bytes
                        return True
                    return False

                if cmd == self.RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY:
                    if data:
                        ctypes.cast(data, ctypes.POINTER(ctypes.c_char_p))[0] = self._save_dir_bytes
                        return True
                    return False

                if cmd == self.RETRO_ENVIRONMENT_GET_CORE_ASSETS_DIRECTORY:
                    if data:
                        ctypes.cast(data, ctypes.POINTER(ctypes.c_char_p))[0] = self._system_dir_bytes
                        return True
                    return False

                if cmd == self.RETRO_ENVIRONMENT_GET_DISK_CONTROL_INTERFACE_VERSION:
                    # Support the extended disk-control API v1. Genesis Plus GX can
                    # then register its richer callback table; the first seven
                    # fields are ABI-compatible with the legacy interface and are
                    # all the GUI needs for eject/index/count operations.
                    if data:
                        ctypes.cast(data, ctypes.POINTER(ctypes.c_uint))[0] = 1
                        return True
                    return False

                if cmd == self.RETRO_ENVIRONMENT_SET_DISK_CONTROL_INTERFACE:
                    self._disk_control_ptr = ctypes.cast(data, ctypes.POINTER(RetroDiskControlCallback)) if data else None
                    self._disk_control_struct = self._disk_control_ptr.contents if self._disk_control_ptr else None
                    sync = getattr(self.wrapper, "sync_disk_control_interface", None)
                    if callable(sync):
                        try:
                            sync(1 if data else 0, data)
                        except Exception as exc:
                            print(f"[Bridge] Native disk-control v1 sync warning: {exc!r}")
                    if self._disk_control_ptr:
                        print("[Bridge] Sega CD disk control v1 registered")
                    return True

                if cmd == self.RETRO_ENVIRONMENT_SET_DISK_CONTROL_EXT_INTERFACE:
                    self._disk_control_ptr = ctypes.cast(data, ctypes.POINTER(RetroDiskControlExtCallback)) if data else None
                    self._disk_control_struct = self._disk_control_ptr.contents if self._disk_control_ptr else None
                    sync = getattr(self.wrapper, "sync_disk_control_interface", None)
                    if callable(sync):
                        try:
                            sync(2 if data else 0, data)
                        except Exception as exc:
                            print(f"[Bridge] Native disk-control v2 sync warning: {exc!r}")
                    if self._disk_control_ptr:
                        print("[Bridge] Sega CD disk control v2 registered")
                    return True

                if cmd == self.RETRO_ENVIRONMENT_SET_PIXEL_FORMAT:
                    if not data:
                        return False
                    fmt = int(ctypes.cast(data, ctypes.POINTER(ctypes.c_int))[0])
                    if fmt not in (0, 1, 2):
                        return False
                    # The core can call SET_PIXEL_FORMAT again after the Python
                    # option callback is installed (for example during load_game).
                    # Keep the native video converter in lockstep with the format
                    # accepted by the libretro environment callback; returning True
                    # alone leaves bridge.c's current_pixel_format stale and can
                    # reinterpret 32-bit frames as 16-bit pixels (blue vertical bars).
                    setter = getattr(self.wrapper, "set_pixel_format", None)
                    if not callable(setter):
                        print("[VIDEO][PIXEL_FORMAT] native setter unavailable; rejecting request")
                        return False
                    accepted = bool(setter(fmt))
                    print(f"[VIDEO][PIXEL_FORMAT] requested={fmt} native_sync={'ok' if accepted else 'rejected'}")
                    return accepted

                if cmd == self.RETRO_ENVIRONMENT_SET_VARIABLES:
                    # Keep core defaults for all unmodified options, and capture
                    # the option list because mGBA's palette choices are generated
                    # dynamically from the loaded core's GB palette table.
                    if data:
                        items = ctypes.cast(data, ctypes.POINTER(RetroVariable))
                        for i in range(512):
                            item = items[i]
                            if not item.key:
                                break
                            key = item.key.decode("utf-8", errors="replace")
                            raw = item.value.decode("utf-8", errors="replace") if item.value else ""
                            default = ""
                            choices = []
                            if ";" in raw:
                                choice_text = raw.split(";", 1)[1].strip()
                                choices = [part.strip() for part in choice_text.split("|") if part.strip()]
                                if choices:
                                    default = choices[0]
                                    previous = self._core_option_choices.get(key)
                                    current = tuple(choices)
                                    if previous != current:
                                        self._core_option_choices[key] = current
                                        self._notify_core_option_choices(key, choices)
                            if default and key not in self._core_option_values:
                                self._core_option_values[key] = default
                    return True

                if cmd == self.RETRO_ENVIRONMENT_SET_MESSAGE:
                    if not data:
                        return False
                    message = ctypes.cast(data, ctypes.POINTER(RetroMessage)).contents
                    raw_message = message.msg
                    if raw_message:
                        decoded = raw_message.decode("utf-8", errors="replace").strip()
                        frames = max(0, int(message.frames))
                        self._last_core_message = (decoded, frames)
                        callback = getattr(self, "core_message_callback", None)
                        if decoded and callable(callback):
                            try:
                                callback(decoded, frames)
                            except Exception as exc:
                                print(f"[CORE][MESSAGE] frontend callback failed: {exc!r}")
                    return True

                if cmd == self.RETRO_ENVIRONMENT_GET_USERNAME:
                    if not data:
                        return False
                    username = getattr(self, "_frontend_username_bytes", b"BlackBoxEmu")
                    self._frontend_username_bytes = username
                    ctypes.cast(data, ctypes.POINTER(ctypes.c_char_p))[0] = username
                    return True

                if cmd == self.RETRO_ENVIRONMENT_GET_AUDIO_VIDEO_ENABLE:
                    # Libretro uses an unsigned bitmask: bit 0 = video, bit 1 = audio.
                    if data:
                        ctypes.cast(data, ctypes.POINTER(ctypes.c_uint))[0] = 0x3
                        return True
                    return False

                if cmd == self.RETRO_ENVIRONMENT_SET_AUDIO_BUFFER_STATUS_CALLBACK:
                    if not data:
                        self._audio_buffer_status_callback = None
                        return True
                    try:
                        callback_struct = ctypes.cast(
                            data, ctypes.POINTER(_RetroAudioBufferStatusCallback)
                        ).contents
                        callback_address = int(callback_struct.callback or 0)
                        if callback_address == 0:
                            self._audio_buffer_status_callback = None
                            return True
                        # Retain the callable for as long as the core may invoke it.
                        self._audio_buffer_status_callback = self._audio_buffer_status_callback_type(callback_address)
                        return True
                    except (ValueError, TypeError, ctypes.ArgumentError):
                        self._audio_buffer_status_callback = None
                        return False

                if cmd == self.RETRO_ENVIRONMENT_SET_PERFORMANCE_LEVEL:
                    return True

                if cmd == self.RETRO_ENVIRONMENT_GET_VARIABLE:
                    # libretro defines this command as supported even when data
                    # is NULL (feature probing) or the requested key is unknown.
                    # In the latter case, report a NULL value rather than making
                    # the core believe GET_VARIABLE itself is unsupported.
                    if not data:
                        return True
                    var = ctypes.cast(data, ctypes.POINTER(RetroVariable)).contents
                    if not var.key:
                        var.value = None
                        return True
                    key = var.key.decode("utf-8", errors="replace")
                    if not key or key not in self._core_option_values:
                        var.value = None
                        return True
                    value = str(self._core_option_values[key]).encode("utf-8")
                    # Keep the backing bytes object stable across unchanged
                    # lookups. A core may keep the returned string pointer, and
                    # reassigning an equal new bytes object is unnecessary.
                    if self._core_option_bytes.get(key) != value:
                        self._core_option_bytes[key] = value
                    var.value = self._core_option_bytes[key]
                    if key == "nestopia_blargg_ntsc_filter":
                        print(
                            "[CORE][VIDEO] engine=nestopia option=nestopia_blargg_ntsc_filter "
                            f"effective={self._core_option_values[key]} source=frontend_override"
                        )
                    elif key == "nestopia_palette":
                        print(
                            "[CORE][VIDEO] engine=nestopia option=nestopia_palette "
                            f"effective={self._core_option_values[key]} source=frontend_setting"
                        )
                    elif key == "nestopia_force_system":
                        print(
                            "[CORE][REGION] engine=nestopia option=nestopia_force_system "
                            f"effective={self._core_option_values[key]} source=frontend_region_setting"
                        )
                    return True

                if cmd == self.RETRO_ENVIRONMENT_GET_VARIABLE_UPDATE:
                    if data:
                        ctypes.cast(data, ctypes.POINTER(ctypes.c_bool))[0] = bool(self._core_options_dirty)
                        self._core_options_dirty = False
                        return True
                    return False

                if cmd == self.RETRO_ENVIRONMENT_GET_LANGUAGE:
                    if data:
                        # Libretro language enum: 0 = English.
                        ctypes.cast(data, ctypes.POINTER(ctypes.c_uint))[0] = 0
                        return True
                    return False

                if cmd == self.RETRO_ENVIRONMENT_SET_GEOMETRY:
                    # Libretro guarantees SET_GEOMETRY does not require driver
                    # reinitialization. Copy the small POD immediately; never
                    # retain the core-owned pointer after this callback returns.
                    if not data:
                        return False
                    geometry = ctypes.cast(
                        data, ctypes.POINTER(_RetroGameGeometry)
                    ).contents
                    base_width = int(geometry.base_width)
                    base_height = int(geometry.base_height)
                    if not (1 <= base_width <= 16384 and 1 <= base_height <= 16384):
                        return False
                    try:
                        aspect = float(geometry.aspect_ratio)
                    except (TypeError, ValueError, OverflowError):
                        return False
                    if not math.isfinite(aspect):
                        return False
                    # Per libretro's geometry contract, a zero aspect ratio
                    # means the frontend should fall back to base_width/height.
                    if aspect == 0.0:
                        aspect = base_width / float(base_height)
                    if not 0.5 <= aspect <= 3.0:
                        return False
                    new_geometry = (base_width, base_height, aspect)
                    self._runtime_base_size = (base_width, base_height)
                    if new_geometry != self._runtime_geometry:
                        self._runtime_geometry = new_geometry
                        self._runtime_aspect_ratio = aspect
                        self._runtime_geometry_revision += 1
                    return True

                if cmd in (self.RETRO_ENVIRONMENT_SET_INPUT_DESCRIPTORS,
                           self.RETRO_ENVIRONMENT_SET_CONTROLLER_INFO):
                    # These notifications are accepted; input descriptors and
                    # controller descriptions are not currently rendered in UI.
                    return True

                # Keep the same conservative behavior as the stable C bridge
                # for unsupported environment commands.
                return False
            except Exception as exc:
                print("[Bridge] Core option env error:", exc)
                return False

        self._core_env_callback = env_cb
        return env_type

    def get_selected_system(self):
        """Return the selected console/system value staged for the next ROM load."""
        try:
            return str(getattr(self, "_selected_system", self._pending_core_options[0]) or "auto")
        except Exception:
            return "auto"

    def _apply_pending_core_options(self):
        """Install the options callback for the next ROM load without reinitializing the core.

        Reinitializing the core from Python used to detach/perturb the stable audio
        path. Genesis Plus GX reads these options during game loading, so keep the
        existing C bridge/audio/video initialization intact and only replace the
        environment callback immediately before retro_load_game.
        """
        if not self.core_loaded:
            return True
        # Install the frontend environment callback only after native init and
        # immediately before load. This supplies project-local system/save paths,
        # legacy core-option defaults, and synchronized pixel-format handling.
        # The C bridge continues to own retro_load_game/retro_run and audio/video.
        if self._active_engine not in ("genesis", "bsnes", "nestopia", "mgba"):
            return True
        if not self._core_api or not self._core_path:
            print(f"[CORE OPTION][{self._active_engine}] auxiliary ctypes handle unavailable; keep upstream core defaults")
            self._notify_frontend_message(
                "Core options unavailable; core defaults will be used / Настройки ядра недоступны; действуют значения по умолчанию",
                360,
            )
            return True

        try:
            self._build_core_options_environment()
            self._core_api.retro_set_environment(ctypes.cast(self._core_env_callback, ctypes.c_void_p))
            return True
        except Exception as exc:
            print(f"[CORE OPTION][{self._active_engine}] callback install failed; core defaults retained:", exc)
            self._notify_frontend_message(
                "Core options could not be applied; defaults will be used / Не удалось применить настройки ядра",
                360,
            )
            return False

    def set_nestopia_options(self, options):
        """Stage UI settings into the exact Nestopia variables exposed by the bundled DLL.

        Common frontend controls remain the source of truth for Aspect, Overscan,
        and No Sprite Limit. Nestopia gets matching core options without adding
        duplicate controls or applying overscan twice in the presentation path.
        """
        data = options if isinstance(options, dict) else {}

        # One shared selector feeds both Force System and Favored System. Auto
        # keeps the documented NTSC fallback; explicit selections translate to
        # Nestopia's exact tokens (e.g. NTSC-J -> Famicom).
        shared_region = normalize_region_override(data.get("system_region", "auto")) or "auto"
        favored = "ntsc" if shared_region == "auto" else normalize_nestopia_system(shared_region)

        fds_format = str(data.get("nestopia_fds_savefile_format", "sav_ups") or "sav_ups").strip().casefold()
        if fds_format not in {"sav_ups", "ups", "ips"}:
            fds_format = "sav_ups"

        palette = str(data.get("nestopia_palette", "royaltea") or "royaltea").strip().casefold()
        allowed_palettes = {
            "consumer", "canonical", "alternative", "cxa2025as", "cxa2025as_jp",
            "royaltea", "digital-prime-fbx", "magnum-fbx", "smoothv2-fbx",
            "composite-direct-fbx", "pvm-style-d93-fbx", "ntsc-hardware-fbx",
            "nes-classic-fbx-fs", "restored-wii-vc", "wii-vc", "raw", "custom",
        }
        if palette not in allowed_palettes:
            palette = "royaltea"

        # The frontend's existing aspect mode owns final screen geometry. Nestopia
        # uses Auto for Native/Исходное so its own region/database logic can supply
        # pixel aspect; explicit 4:3 and all frontend-managed 16:9 modes keep a
        # stable 4:3 source geometry before the frontend applies its chosen viewport.
        aspect_label = str(data.get("aspect", "Исходное") or "Исходное").strip().casefold()
        aspect = "auto" if aspect_label in {"исходное", "native", "auto"} else "4:3"

        overscan = bool(data.get("overscan", False))
        # The common frontend Overscan historically crops about 4% per edge.
        # Nestopia's options are pixel masks, so 10px approximates that crop for
        # 256x240 NES frames. The video widget bypasses its own crop for Nestopia.
        mask_v = "10" if overscan else "0"
        mask_h = "10" if overscan else "0"

        audio_choices = (0, 10, 20, 30, 40, 50, 60, 70, 80, 85, 90, 95, 100)
        channel_keys = (
            "nestopia_audio_vol_sq1", "nestopia_audio_vol_sq2", "nestopia_audio_vol_tri",
            "nestopia_audio_vol_noise", "nestopia_audio_vol_dpcm", "nestopia_audio_vol_fds",
            "nestopia_audio_vol_mmc5", "nestopia_audio_vol_vrc6", "nestopia_audio_vol_vrc7",
            "nestopia_audio_vol_n163", "nestopia_audio_vol_s5b",
        )
        channel_values = {}
        for key in channel_keys:
            try:
                requested = max(0, min(100, int(data.get(key, 100))))
            except (TypeError, ValueError, OverflowError):
                requested = 100
            channel_values[key] = str(min(audio_choices, key=lambda v: abs(v - requested)))

        blargg_filter = str(data.get("nestopia_blargg_filter", "disabled") or "disabled").strip().casefold()
        if blargg_filter not in {"disabled", "composite", "svideo", "rgb", "monochrome"}:
            blargg_filter = "disabled"
        adapter = str(data.get("nestopia_adapter", "auto") or "auto").strip().casefold()
        if adapter not in {"auto", "ntsc", "famicom"}:
            adapter = "auto"
        ram_power = str(data.get("nestopia_ram_power_state", "0x00") or "0x00").strip()
        if ram_power not in {"0x00", "0xFF", "random"}:
            ram_power = "0x00"
        try:
            turbo_pulse = str(max(1, min(9, int(data.get("nestopia_turbo_pulse", 2)))))
        except (TypeError, ValueError, OverflowError):
            turbo_pulse = "2"
        arkanoid_device = str(data.get("nestopia_arkanoid_device", "mouse") or "mouse").strip()
        if arkanoid_device not in {"mouse", "pointer"}:
            arkanoid_device = "mouse"
        arkanoid_range = str(data.get("nestopia_arkanoid_paddle_range", "combined") or "combined").strip()
        if arkanoid_range not in {"combined", "arkanoidI", "arkanoidII"}:
            arkanoid_range = "combined"
        zapper_device = str(data.get("nestopia_zapper_device", "lightgun") or "lightgun").strip()
        if zapper_device not in {"lightgun", "mouse", "pointer"}:
            zapper_device = "lightgun"

        desired = {
            "nestopia_favored_system": favored,
            "nestopia_arkanoid_device": arkanoid_device,
            "nestopia_arkanoid_paddle_range": arkanoid_range,
            "nestopia_zapper_device": zapper_device,
            "nestopia_show_crosshair": "enabled" if bool(data.get("nestopia_show_crosshair", True)) else "disabled",
            "nestopia_show_advanced_av_settings": "enabled",
            "nestopia_blargg_ntsc_filter": blargg_filter,
            "nestopia_genie_distortion": "enabled" if bool(data.get("nestopia_genie_distortion", False)) else "disabled",
            "nestopia_select_adapter": adapter,
            "nestopia_button_shift": "enabled" if bool(data.get("nestopia_button_shift", False)) else "disabled",
            "nestopia_turbo_pulse": turbo_pulse,
            "nestopia_ram_power_state": ram_power,
            **channel_values,
            "nestopia_fds_auto_insert": "enabled" if bool(data.get("nestopia_fds_auto_insert", True)) else "disabled",
            "nestopia_fds_savefile_format": fds_format,
            "nestopia_palette": palette,
            "nestopia_aspect": aspect,
            "nestopia_overscan_v_top": mask_v,
            "nestopia_overscan_v_bottom": mask_v,
            "nestopia_overscan_h_left": mask_h,
            "nestopia_overscan_h_right": mask_h,
            "nestopia_audio_filter": "enabled" if bool(data.get("nestopia_audio_filter", False)) else "disabled",
            "nestopia_dmc_pop_reducer": "enabled" if bool(data.get("nestopia_dmc_pop_reducer", False)) else "disabled",
            "nestopia_nospritelimit": "enabled" if bool(data.get("bsnes_no_sprite_limit", False)) else "disabled",
        }
        changed = False
        for key, value in desired.items():
            if self._core_option_values.get(key) != value:
                self._core_option_values[key] = value
                changed = True
        if changed:
            self._core_options_dirty = True

    def set_mgba_options(self, options):
        """Stage all supported mGBA core options before load and mark live updates dirty."""
        data = options if isinstance(options, dict) else {}

        def choice(key, default, allowed):
            value = str(data.get(key, default) if data.get(key, default) is not None else default).strip()
            return value if value in allowed else default

        def integer(key, default, low, high, allowed=None):
            try:
                value = int(data.get(key, default))
            except (TypeError, ValueError, OverflowError):
                value = int(default)
            value = max(low, min(high, value))
            if allowed:
                value = min(allowed, key=lambda item: abs(item - value))
            return str(value)

        model = choice("mgba_gb_model", "Autodetect", {
            "Autodetect", "Game Boy", "Super Game Boy", "Game Boy Color",
            "Super Game Boy Color", "Game Boy Advance",
        })
        palette = str(data.get("mgba_gb_colors", "Grayscale") or "Grayscale").strip()
        if not palette or len(palette) > 160 or any(ord(ch) < 32 or ch in "|;" for ch in palette):
            palette = "Grayscale"
        desired = {
            "mgba_use_bios": "ON" if bool(data.get("bios_enabled", True)) else "OFF",
            "mgba_skip_bios": "ON" if bool(data.get("mgba_skip_bios_intro", False)) else "OFF",
            "mgba_gb_model": model,
            "mgba_sgb_borders": "ON" if bool(data.get("mgba_sgb_borders", True)) else "OFF",
            "mgba_color_correction": choice("mgba_color_correction", "OFF", {"OFF", "GBA", "GBC", "Auto"}),
            "mgba_interframe_blending": choice("mgba_interframe_blending", "OFF", {"OFF", "mix", "mix_smart", "lcd_ghosting", "lcd_ghosting_fast"}),
            "mgba_audio_low_pass_filter": "enabled" if bool(data.get("mgba_audio_low_pass_filter", False)) else "disabled",
            "mgba_audio_low_pass_range": integer("mgba_audio_low_pass_range", 60, 5, 95, tuple(range(5, 96, 5))),
            "mgba_idle_optimization": choice("mgba_idle_optimization", "Remove Known", {"Remove Known", "Detect and Remove", "Don't Remove"}),
            "mgba_frameskip": choice("mgba_frameskip", "disabled", {"disabled", "auto", "auto_threshold", "fixed_interval"}),
            "mgba_frameskip_threshold": integer("mgba_frameskip_threshold", 33, 15, 60, tuple(range(15, 61, 3))),
            "mgba_frameskip_interval": integer("mgba_frameskip_interval", 0, 0, 10),
            "mgba_gb_colors": palette,
            "mgba_gb_colors_preset": choice("mgba_gb_colors_preset", "0", {"0", "1", "2", "3"}),
            # The automatic "sensor" token is intentionally not exposed until
            # RETRO_ENVIRONMENT_GET_SENSOR_INTERFACE is implemented by the host.
            "mgba_solar_sensor_level": integer("mgba_solar_sensor_level", 0, 0, 10),
            "mgba_force_gbp": "ON" if bool(data.get("mgba_force_gbp", False)) else "OFF",
            "mgba_allow_opposing_directions": "yes" if bool(data.get("mgba_allow_opposing_directions", False)) else "no",
        }
        changed = False
        for key, value in desired.items():
            if self._core_option_values.get(key) != value:
                self._core_option_values[key] = value
                changed = True
        if changed:
            self._core_options_dirty = True

    def set_genesis_options(self, options):
        """Stage native Genesis Plus GX settings; shared audio channels stay global."""
        data = options if isinstance(options, dict) else {}

        def choice(key, default, allowed):
            value = str(data.get(key, default) if data.get(key, default) is not None else default).strip()
            return value if value in allowed else default

        def integer(key, default, low, high, step=1):
            try:
                value = int(data.get(key, default))
            except (TypeError, ValueError, OverflowError):
                value = int(default)
            value = max(low, min(high, value))
            if step > 1:
                value = low + int(round((value - low) / float(step))) * step
                value = max(low, min(high, value))
            return value

        audio_filter = choice("genesis_audio_filter", "disabled", {"disabled", "low-pass", "EQ"})
        video_filter = choice("genesis_video_filter", "disabled", {"disabled", "composite", "svideo", "rgb", "monochrome"})
        aspect_ratio = choice("genesis_aspect_ratio", "auto", {"auto", "NTSC PAR", "PAL PAR"})
        borders = choice("genesis_borders", "disabled", {"disabled", "top/bottom", "left/right", "full"})
        gun_input = choice("genesis_gun_input", "lightgun", {"lightgun", "touchscreen"})
        channels = str(data.get("audio_channels", "Стерео") or "Стерео").strip().casefold()
        sound_output = "mono" if channels in {"mono", "моно"} else "stereo"
        desired = {
            "genesis_plus_gx_psg_preamp": str(integer("genesis_psg_preamp", 150, 0, 200, 5)),
            "genesis_plus_gx_fm_preamp": str(integer("genesis_fm_preamp", 100, 0, 200, 5)),
            "genesis_plus_gx_cdda_volume": str(integer("genesis_cdda_volume", 100, 0, 100, 5)),
            "genesis_plus_gx_pcm_volume": str(integer("genesis_pcm_volume", 100, 0, 100, 5)),
            "genesis_plus_gx_audio_filter": audio_filter,
            "genesis_plus_gx_lowpass_range": str(integer("genesis_lowpass_range", 60, 5, 95, 5)),
            "genesis_plus_gx_audio_eq_low": str(integer("genesis_audio_eq_low", 100, 0, 100, 5)),
            "genesis_plus_gx_audio_eq_mid": str(integer("genesis_audio_eq_mid", 100, 0, 100, 5)),
            "genesis_plus_gx_audio_eq_high": str(integer("genesis_audio_eq_high", 100, 0, 100, 5)),
            "genesis_plus_gx_blargg_ntsc_filter": video_filter,
            "genesis_plus_gx_aspect_ratio": aspect_ratio,
            "genesis_plus_gx_overscan": borders,
            "genesis_plus_gx_gun_cursor": "enabled" if bool(data.get("genesis_gun_cursor", False)) else "disabled",
            "genesis_plus_gx_gun_input": gun_input,
            "genesis_plus_gx_invert_mouse": "enabled" if bool(data.get("genesis_invert_mouse", False)) else "disabled",
            "genesis_plus_gx_lcd_filter": "enabled" if bool(data.get("genesis_lcd_filter", False)) else "disabled",
            "genesis_plus_gx_no_sprite_limit": "enabled" if bool(data.get("bsnes_no_sprite_limit", False)) else "disabled",
            "genesis_plus_gx_render": choice("genesis_render", "single field", {"single field", "double field"}),
            "genesis_plus_gx_gg_extra": "enabled" if bool(data.get("genesis_gg_extra", False)) else "disabled",
            "genesis_plus_gx_left_border": choice("genesis_left_border", "disabled", {"disabled", "left border", "left & right borders"}),
            "genesis_plus_gx_ym2413": choice("genesis_ym2413", "auto", {"auto", "disabled", "enabled"}),
            "genesis_plus_gx_ym2413_core": choice("genesis_ym2413_core", "mame", {"mame", "nuked"}),
            "genesis_plus_gx_ym2612": choice("genesis_ym2612", "mame (ym2612)", {
                "nuked (ym2612)", "nuked (ym3438)", "mame (ym2612)",
                "mame (asic ym3438)", "mame (enhanced ym3438)"
            }),
            # The existing shared mono/stereo selector is the only UI control.
            "genesis_plus_gx_sound_output": sound_output,
            # Advanced channel values only become visible in the core when this
            # existing native gate is enabled. No duplicate top-level selector.
            "genesis_plus_gx_show_advanced_audio_settings": "enabled",
            "genesis_plus_gx_system_bram": choice("genesis_system_bram", "per game", {"per bios", "per game"}),
            "genesis_plus_gx_cart_bram": choice("genesis_cart_bram", "per game", {"per cart", "per game"}),
            "genesis_plus_gx_cart_size": choice("genesis_cart_size", "4meg", {"disabled", "128k", "256k", "512k", "1meg", "2meg", "4meg"}),
            "genesis_plus_gx_cd_precache": "enabled" if bool(data.get("genesis_cd_precache", False)) else "disabled",
            "genesis_plus_gx_frameskip": choice("genesis_frameskip", "disabled", {"disabled", "auto", "manual"}),
            "genesis_plus_gx_frameskip_threshold": str(integer("genesis_frameskip_threshold", 33, 15, 60, 3)),
            "genesis_plus_gx_lock_on": choice("genesis_lock_on", "disabled", {
                "disabled", "game genie", "action replay (pro)", "sonic & knuckles"
            }),
            "genesis_plus_gx_overclock": f"{integer('genesis_overclock', 100, 100, 500, 25)}%",
            "genesis_plus_gx_force_dtack": "enabled" if bool(data.get("genesis_force_dtack", True)) else "disabled",
            "genesis_plus_gx_addr_error": "enabled" if bool(data.get("genesis_addr_error", True)) else "disabled",
            "genesis_plus_gx_cd_latency": "enabled" if bool(data.get("genesis_cd_latency", True)) else "disabled",
            # The native core uses inverse token semantics for this legacy
            # option: `disabled` enables the enhanced per-tile scroll hack.
            "genesis_plus_gx_enhanced_vscroll": "disabled" if bool(data.get("genesis_enhanced_vscroll", False)) else "enabled",
            "genesis_plus_gx_enhanced_vscroll_limit": str(integer("genesis_enhanced_vscroll_limit", 8, 2, 16)),
        }
        for i in range(4):
            desired[f"genesis_plus_gx_psg_channel_{i}_volume"] = str(integer(f"genesis_psg_channel_{i}", 100, 0, 100, 10))
        for i in range(6):
            desired[f"genesis_plus_gx_md_channel_{i}_volume"] = str(integer(f"genesis_md_channel_{i}", 100, 0, 100, 10))
        for i in range(9):
            desired[f"genesis_plus_gx_sms_fm_channel_{i}_volume"] = str(integer(f"genesis_sms_fm_channel_{i}", 100, 0, 100, 10))
        changed = False
        for key, value in desired.items():
            if self._core_option_values.get(key) != value:
                self._core_option_values[key] = value
                changed = True
        if changed:
            self._core_options_dirty = True

    def set_bsnes_options(self, options):
        """Stage only option keys and tokens supported by this bundled bsnes DLL."""
        data = options if isinstance(options, dict) else {}

        def integer(key, default, low, high, step=1):
            try:
                value = int(data.get(key, default))
            except (TypeError, ValueError, OverflowError):
                value = int(default)
            value = max(low, min(high, value))
            if step > 1:
                value = int(round(value / float(step))) * step
                value = max(low, min(high, value))
            return value

        def percent(key, default, low, high):
            return f"{integer(key, default, low, high, 10)}%"

        gamma_raw = str(data.get("bsnes_gamma", "150")).strip().replace("%", "")
        gamma = gamma_raw if gamma_raw in {str(v) for v in range(100, 201, 10)} else "150"
        entropy = str(data.get("bsnes_entropy", "None") or "None")
        if entropy not in {"None", "Low", "High"}:
            entropy = "None"
        aspect_ratio = str(data.get("bsnes_aspect_ratio", "Auto") or "Auto")
        if aspect_ratio not in {"Auto", "1:1", "4:3", "NTSC", "PAL"}:
            aspect_ratio = "Auto"
        run_ahead_raw = str(data.get("bsnes_run_ahead", "0") or "0")
        try:
            run_ahead_int = max(0, min(4, int(run_ahead_raw)))
        except (TypeError, ValueError, OverflowError):
            run_ahead_int = 0
        # The bundled libretro option table uses OFF, then numeric frame
        # counts 1..4. The UI stores 0 as its no-run-ahead sentinel.
        run_ahead = "OFF" if run_ahead_int == 0 else str(run_ahead_int)
        sgb_bios = str(data.get("sgb_bios_preference", "SGB2.sfc") or "SGB2.sfc")
        if sgb_bios not in {"SGB1.sfc", "SGB2.sfc"}:
            sgb_bios = "SGB2.sfc"
        self._bsnes_sgb_bios_preference = sgb_bios
        desired = {
            "bsnes_sgb_bios": sgb_bios,
            "bsnes_aspect_ratio": aspect_ratio,
            "bsnes_touchscreen_lightgun": "ON" if bool(data.get("bsnes_touchscreen_lightgun", False)) else "OFF",
            "bsnes_touchscreen_lightgun_superscope_reverse": "ON" if bool(data.get("bsnes_touchscreen_lightgun_superscope_reverse", False)) else "OFF",
            "bsnes_ppu_fast": "ON",
            "bsnes_ppu_no_sprite_limit": "ON" if bool(data.get("bsnes_no_sprite_limit", False)) else "OFF",
            "bsnes_video_gamma": gamma,
            "bsnes_video_luminance": f"{integer('bsnes_video_luminance', 100, 0, 100, 5)}%",
            "bsnes_video_saturation": f"{integer('bsnes_video_saturation', 100, 0, 200, 5)}%",
            "bsnes_video_filter": (str(data.get("bsnes_video_filter", "None"))
                                   if str(data.get("bsnes_video_filter", "None")) in {
                                       "None", "NTSC (RF)", "NTSC (Composite)", "NTSC (S-Video)", "NTSC (RGB)"
                                   } else "None"),
            "bsnes_ppu_deinterlace": "ON" if bool(data.get("bsnes_ppu_deinterlace", True)) else "OFF",
            "bsnes_blur_emulation": "ON" if bool(data.get("bsnes_blur_emulation", False)) else "OFF",
            "bsnes_ppu_overscan_v": (str(data.get("bsnes_ppu_overscan_v", "0"))
                                     if str(data.get("bsnes_ppu_overscan_v", "0")) in {"0", "8", "12", "16"} else "0"),
            "bsnes_mode7_scale": f"{integer('bsnes_mode7_scale', 1, 1, 8)}x",
            "bsnes_mode7_perspective": "true" if bool(data.get("bsnes_mode7_perspective", False)) else "false",
            "bsnes_mode7_supersample": "true" if bool(data.get("bsnes_mode7_supersample", False)) else "false",
            "bsnes_mode7_mosaic": "true" if bool(data.get("bsnes_mode7_mosaic", False)) else "false",
            "bsnes_hide_sgb_border": "ON" if bool(data.get("bsnes_hide_sgb_border", False)) else "OFF",
            "bsnes_ppu_no_vram_blocking": "ON" if bool(data.get("bsnes_ppu_no_vram_blocking", False)) else "OFF",
            "bsnes_dsp_fast": "ON" if bool(data.get("bsnes_dsp_fast", False)) else "OFF",
            "bsnes_dsp_cubic": "ON" if bool(data.get("bsnes_dsp_cubic", True)) else "OFF",
            "bsnes_dsp_echo_shadow": "ON" if bool(data.get("bsnes_dsp_echo_shadow", False)) else "OFF",
            "bsnes_cpu_overclock": percent("bsnes_cpu_overclock", 100, 10, 400),
            "bsnes_cpu_sa1_overclock": percent("bsnes_sa1_overclock", 100, 10, 400),
            "bsnes_cpu_sfx_overclock": percent("bsnes_sfx_overclock", 100, 10, 800),
            "bsnes_cpu_fastmath": "ON" if bool(data.get("bsnes_cpu_fastmath", False)) else "OFF",
            "bsnes_hotfixes": "ON" if bool(data.get("bsnes_hotfixes", False)) else "OFF",
            "bsnes_entropy": entropy,
            "bsnes_coprocessor_delayed_sync": "ON" if bool(data.get("bsnes_coprocessor_delayed_sync", False)) else "OFF",
            "bsnes_coprocessor_prefer_hle": "ON" if bool(data.get("bsnes_coprocessor_prefer_hle", False)) else "OFF",
            "bsnes_run_ahead_frames": run_ahead,
        }
        changed = False
        for key, value in desired.items():
            if self._core_option_values.get(key) != value:
                self._core_option_values[key] = value
                changed = True
        if changed:
            self._core_options_dirty = True

    def get_runtime_fps(self):
        """Read the active core timing without changing the stable C video path."""
        try:
            if self._core_api and hasattr(self._core_api, "retro_get_system_av_info"):
                class Geometry(ctypes.Structure):
                    _fields_ = [
                        ("base_width", ctypes.c_uint),
                        ("base_height", ctypes.c_uint),
                        ("max_width", ctypes.c_uint),
                        ("max_height", ctypes.c_uint),
                        ("aspect_ratio", ctypes.c_float),
                    ]
                class Timing(ctypes.Structure):
                    _fields_ = [("fps", ctypes.c_double), ("sample_rate", ctypes.c_double)]
                class AVInfo(ctypes.Structure):
                    _fields_ = [("geometry", Geometry), ("timing", Timing)]
                av = AVInfo()
                self._core_api.retro_get_system_av_info(ctypes.byref(av))
                try:
                    base_width = int(av.geometry.base_width)
                    base_height = int(av.geometry.base_height)
                    if 1 <= base_width <= self.MAX_WIDTH and 1 <= base_height <= self.MAX_HEIGHT:
                        # Prefer explicit SET_GEOMETRY notifications where present;
                        # AV-info is the initial size for cores that do not send one.
                        if self._runtime_geometry is None:
                            self._runtime_base_size = (base_width, base_height)
                except (AttributeError, TypeError, ValueError, OverflowError):
                    pass
                if 1.0 < av.timing.fps < 200.0:
                    self._runtime_fps = float(av.timing.fps)
                try:
                    aspect = float(av.geometry.aspect_ratio)
                    if aspect == 0.0 and av.geometry.base_height:
                        aspect = float(av.geometry.base_width) / float(av.geometry.base_height)
                    if 0.5 <= aspect <= 3.0:
                        self._runtime_aspect_ratio = aspect
                except (AttributeError, TypeError, ValueError):
                    pass
        except Exception as exc:
            print("[Bridge] Timing read warning:", exc)
        return self._runtime_fps

    def get_runtime_base_size(self):
        """Return the core-reported base video size for early texture allocation.

        This is a prewarm hint only. The first actual video callback still owns
        the dimensions used for rendering and may trigger a resize if a core
        outputs a cropped/interlaced/hi-res frame different from its AV base.
        """
        geometry = getattr(self, "_runtime_geometry", None)
        if geometry is not None:
            try:
                width, height = int(geometry[0]), int(geometry[1])
                if 1 <= width <= self.MAX_WIDTH and 1 <= height <= self.MAX_HEIGHT:
                    return width, height
            except (IndexError, TypeError, ValueError, OverflowError):
                pass
        # Pull initial AV information from the loaded core if the notification
        # callback did not provide a live geometry yet.
        try:
            self.get_runtime_fps()
        except Exception:
            pass
        try:
            width, height = map(int, self._runtime_base_size)
        except (TypeError, ValueError):
            width, height = self.WIDTH, self.HEIGHT
        if 1 <= width <= self.MAX_WIDTH and 1 <= height <= self.MAX_HEIGHT:
            return width, height
        return self.WIDTH, self.HEIGHT

    def get_runtime_aspect_ratio(self):
        """Return display aspect (not raw NES pixel ratio) for the active core."""
        # Prefer the latest explicit SET_GEOMETRY notification. Unlike
        # retro_get_system_av_info(), it is guaranteed to represent an
        # in-game geometry change without requiring driver reinitialization.
        geometry = getattr(self, "_runtime_geometry", None)
        if geometry is not None:
            try:
                ratio = float(geometry[2])
                if math.isfinite(ratio) and 0.5 <= ratio <= 3.0:
                    if getattr(self, "_active_engine", None) != "nestopia":
                        return ratio
            except (IndexError, TypeError, ValueError, OverflowError):
                pass
        else:
            # Native bridge exports are a fallback for installations where the
            # auxiliary ctypes core handle is unavailable and the C-owned
            # environment callback remains active.
            native_getter = getattr(getattr(self, "wrapper", None), "get_runtime_aspect_ratio", None)
            if callable(native_getter):
                try:
                    native_ratio = float(native_getter())
                    if (getattr(self, "_active_engine", None) != "nestopia"
                            and math.isfinite(native_ratio)
                            and 0.5 <= native_ratio <= 3.0):
                        return native_ratio
                except (OSError, TypeError, ValueError, OverflowError):
                    pass
            # This also initializes the cached aspect from initial AV info on
            # cores that report geometry only during init/load.
            self.get_runtime_fps()

        # Nestopia shares the frontend Aspect selector: explicit 4:3 is pinned
        # to the display ratio, while Native/Auto may use guarded core geometry.
        # A raw 256:240 framebuffer ratio must not make the game window nearly
        # square. Other cores retain their existing reported-ratio behavior.
        if getattr(self, "_active_engine", None) == "nestopia":
            option_aspect = str(getattr(self, "_core_option_values", {}).get("nestopia_aspect", "4:3")).casefold()
            if option_aspect == "4:3":
                return 4.0 / 3.0
            try:
                ratio = float(getattr(self, "_runtime_aspect_ratio", 4.0 / 3.0))
                # Protect Native mode from a build reporting raw 256x240
                # framebuffer geometry instead of the core's display aspect.
                return ratio if 1.15 <= ratio <= 1.50 else (4.0 / 3.0)
            except (TypeError, ValueError):
                return 4.0 / 3.0
        try:
            ratio = float(getattr(self, "_runtime_aspect_ratio", 4.0 / 3.0))
            return ratio if 0.5 <= ratio <= 3.0 else (4.0 / 3.0)
        except (TypeError, ValueError):
            return 4.0 / 3.0

    def get_runtime_geometry_revision(self):
        """Return a collision-free token for runtime geometry updates.

        Python and native callbacks maintain independent counters. Keep them as
        separate tuple fields rather than packing them with a magic multiplier,
        which could collide if the native counter crosses that multiplier.
        """
        try:
            python_revision = int(self._runtime_geometry_revision)
        except (AttributeError, TypeError, ValueError):
            python_revision = 0
        native_revision = 0
        native_getter = getattr(getattr(self, "wrapper", None), "get_runtime_geometry_revision", None)
        if callable(native_getter):
            try:
                native_revision = int(native_getter())
            except (OSError, TypeError, ValueError, OverflowError):
                pass
        return (python_revision, native_revision)


    _SEGA_CD_BIOS_TARGETS = {
        "J": "bios_CD_J.bin",
        "E": "bios_CD_E.bin",
        "U": "bios_CD_U.bin",
    }

    _SYSTEM_BIOS_CANONICAL_NAMES = (
        "bios_MD.bin", "bios.gg", "bios_E.sms", "bios_U.sms", "bios_J.sms",
        "bios_CD_E.bin", "bios_CD_U.bin", "bios_CD_J.bin",
        "areplay.bin", "ggenie.bin", "sk.bin", "sk2chip.bin",
        "disksys.rom", "custom.pal", "SGB1.sfc", "SGB2.sfc", "BS-X.bin", "BS-X (En).bin",
        "BS-X (En) (DRM-Free).bin", "STBIOS.bin", "STBIOS.sfc", "STBIOS.smc",
        "Sufami Turbo.sfc", "Sufami Turbo.smc",
        "gba_bios.bin", "gb_bios.bin", "gbc_bios.bin", "sgb_bios.bin",
    )

    def _has_staged_fds_bios(self):
        """Return true only when the current BIOS source has a staged disksys.rom."""
        stage = os.path.abspath(getattr(self, "_bios_system_stage_dir", ""))
        staged_path = os.path.join(stage, "disksys.rom")
        return bool(getattr(self, "_fds_bios_staged", False) and os.path.isfile(staged_path))

    def _system_bios_stage_path(self):
        """Return the ASCII-compatible path cores should use for system assets."""
        path = os.path.abspath(self._bios_system_stage_dir)
        short_path = self._windows_short_path(path)
        return short_path or path

    def _refresh_system_bios_stage(self):
        """Synchronize canonical BIOS aliases without deleting a live stage directory.

        Some Windows cores may keep BIOS files open. Recreating the whole directory
        can then fail and the previous implementation silently retained old aliases.
        Update files through same-directory temporary files and remove stale canonical
        aliases individually; locked targets are reported explicitly instead of being
        mistaken for a successful refresh.
        """
        stage = os.path.abspath(getattr(
            self, "_bios_system_stage_dir",
            os.path.join(self.runtime_temp_dir, f"BlackBoxEmu_system_bios_{self._temp_pid}"),
        ))
        refresh_ok = True
        try:
            os.makedirs(self.runtime_temp_dir, exist_ok=True)
            os.makedirs(stage, exist_ok=True)
        except OSError as exc:
            refresh_ok = False
            print("[Bridge] BIOS stage directory warning:", repr(exc))

        canonical_names = {normalize_bios_name(name): name for name in self._SYSTEM_BIOS_CANONICAL_NAMES}
        desired_files = {}
        fds_source = None
        bios_dir = getattr(self, "bios_dir", "")
        if os.path.isdir(bios_dir):
            try:
                for root, dirs, names in os.walk(bios_dir):
                    dirs.sort(key=str.casefold)
                    for name in sorted(names, key=str.casefold):
                        source = os.path.join(root, name)
                        try:
                            if not os.path.isfile(source):
                                continue
                            # Identify known firmware by content first. This is
                            # independent of extension, digits, Latin/Cyrillic
                            # spelling, and nested source-folder names.
                            content_aliases = set(detect_known_bios_aliases(source))
                            for alias in content_aliases:
                                desired_files.setdefault(alias, source)
                                if (fds_source is None and
                                        normalize_bios_name(alias) == normalize_bios_name("disksys.rom")):
                                    fds_source = source

                            canonical = canonical_names.get(normalize_bios_name(name))
                            if canonical:
                                # mGBA firmware is never trusted by filename.
                                # It must match the exact size + MD5 family.
                                if canonical in MGBA_BIOS_CANONICAL.values():
                                    detected_mgba_key = detect_mgba_bios_family(source)
                                    detected_key = detected_mgba_key
                                    verified_name = MGBA_BIOS_CANONICAL.get(detected_key or "")
                                    if verified_name:
                                        desired_files.setdefault(verified_name, source)
                                    else:
                                        print("[Bridge] Ignoring invalid mGBA BIOS filename/content pair:", source)
                                    continue
                                # When the bytes are a known different BIOS,
                                # do not also stage them under a misleading name.
                                if content_aliases and canonical not in content_aliases:
                                    continue
                                # Preserve the user's actual canonical-name
                                # casing for legacy BIOS files. For renamed
                                # content-identified dumps, use the core alias.
                                staged_alias = (name if normalize_bios_name(name)
                                                == normalize_bios_name(canonical)
                                                else canonical)
                                desired_files.setdefault(staged_alias, source)
                                if (normalize_bios_name(canonical) == normalize_bios_name("disksys.rom")
                                        and fds_source is None):
                                    fds_source = source
                                continue
                        except (OSError, IOError) as exc:
                            refresh_ok = False
                            print("[Bridge] BIOS candidate scan warning:", source, repr(exc))
            except OSError as exc:
                refresh_ok = False
                print("[Bridge] BIOS source scan warning:", repr(exc))
        else:
            refresh_ok = False
            print("[Bridge] BIOS source folder does not exist:", bios_dir)

        if os.path.isdir(stage):
            for canonical, source in desired_files.items():
                destination = os.path.join(stage, canonical)
                temporary = destination + f".bbemu-tmp-{os.getpid()}"
                try:
                    if (os.path.isfile(destination) and not os.path.islink(destination)
                            and filecmp.cmp(source, destination, shallow=False)):
                        continue
                    shutil.copy2(source, temporary)
                    os.replace(temporary, destination)
                except (OSError, IOError) as exc:
                    refresh_ok = False
                    print("[Bridge] BIOS staged-file update warning:", source, "->", destination, repr(exc))
                    try:
                        if os.path.exists(temporary):
                            os.remove(temporary)
                    except OSError:
                        pass

            # Remove old aliases absent from the selected source instead of
            # silently retaining BIOS files from a previous folder selection.
            try:
                staged_names = os.listdir(stage)
            except OSError as exc:
                refresh_ok = False
                staged_names = []
                print("[Bridge] BIOS stage listing warning:", stage, repr(exc))
            desired_alias_keys = {normalize_bios_name(name) for name in desired_files}
            for staged_name in staged_names:
                canonical = canonical_names.get(normalize_bios_name(staged_name))
                if canonical is None or normalize_bios_name(canonical) in desired_alias_keys:
                    continue
                stale_path = os.path.join(stage, staged_name)
                try:
                    if os.path.isfile(stale_path) or os.path.islink(stale_path):
                        os.remove(stale_path)
                except OSError as exc:
                    refresh_ok = False
                    print("[Bridge] Stale BIOS alias could not be removed:", stale_path, repr(exc))

        fds_destination = os.path.join(stage, "disksys.rom")
        try:
            self._fds_bios_staged = bool(
                fds_source and os.path.isfile(fds_destination)
                and filecmp.cmp(fds_source, fds_destination, shallow=False)
            )
        except OSError:
            self._fds_bios_staged = False
        self._bios_stage_refresh_ok = refresh_ok
        try:
            system_path = self._system_bios_stage_path()
            self._system_dir_bytes = os.fsencode(system_path)
            if refresh_ok:
                print(f"[Bridge] BIOS system staging refreshed: source={self.bios_dir!r}, stage={stage!r}")
            else:
                print(f"[Bridge] BIOS system staging is incomplete; close any core holding BIOS files and retry: {stage!r}")
        except Exception as exc:
            self._system_dir_bytes = os.fsencode(stage)
            self._bios_stage_refresh_ok = False
            print("[Bridge] BIOS system path encode warning:", repr(exc))

        if self._bios_stage_refresh_ok:
            self._bios_stage_warning_notified = False
        elif not getattr(self, "_bios_stage_warning_notified", False):
            notified = self._notify_frontend_message(
                "BIOS staging incomplete; some firmware may be unavailable / Подготовка BIOS не завершена",
                360,
            )
            if notified:
                self._bios_stage_warning_notified = True

    def _restore_sega_cd_system_dir(self):
        """Restore the stable staged system directory after a CD-only staged load."""
        original = getattr(self, "_sega_cd_bios_original_system_dir_bytes", None)
        if original is not None:
            self._system_dir_bytes = original
        else:
            try:
                self._system_dir_bytes = os.fsencode(self._system_bios_stage_path())
            except Exception:
                self._system_dir_bytes = b"."
        self._sega_cd_bios_original_system_dir_bytes = None

    def _cleanup_sega_cd_bios_stage(self):
        stage = getattr(self, "_sega_cd_bios_stage_dir", None)
        cleanup_ok = True
        if stage:
            try:
                stage_abs = os.path.abspath(stage)
                temp_root = os.path.abspath(getattr(self, "runtime_temp_dir", os.path.join(self.base_dir, ".bb_runtime")))
                if not self._path_is_within(temp_root, stage_abs):
                    cleanup_ok = False
                    print("[Bridge] Refusing to remove Sega CD BIOS stage outside runtime root:", stage_abs)
                else:
                    cleanup_ok = self._rmtree_retry(stage_abs)
            except Exception as exc:
                cleanup_ok = False
                print("[Bridge] Sega CD BIOS stage cleanup warning:", repr(exc))
        self._sega_cd_bios_stage_dir = stage if not cleanup_ok else None
        self._restore_sega_cd_system_dir()
        return cleanup_ok

    @staticmethod
    def _classify_sega_cd_bios(md5_hex, sha1_hex, head_bytes):
        """Use the BIOS catalog's one authoritative Sega CD classifier."""
        kind = classify_sega_cd_bios_region(md5_hex, sha1_hex, head_bytes)
        return kind, {"J": "Japan", "E": "Europe", "U": "USA"}.get(kind)

    def _prepare_sega_cd_bios(self):
        """Wrap BIOS staging in a UI progress indicator when a Qt host is present."""
        self._notify_ui_busy(True, "Подготовка BIOS Sega CD…")
        try:
            return self._prepare_sega_cd_bios_impl()
        finally:
            self._notify_ui_busy(False, "")

    def _prepare_sega_cd_bios_impl(self):
        """Detect Sega/Mega CD BIOS by content, regardless of filename.

        Genesis Plus GX documents fixed BIOS filenames, so do not rename or
        copy anything into the user's BIOS directory. Instead, detect the three
        BIOS images by their contents and expose private canonical copies through
        a temporary libretro system directory for the lifetime of the CD load.
        """
        if not os.path.isdir(self.bios_dir):
            return False

        if not self._cleanup_sega_cd_bios_stage():
            print("[Bridge] Sega CD BIOS staging is still in use; close the game/core and retry")
            return False

        # A failed earlier staging attempt may have created the deterministic
        # per-process directory before `_sega_cd_bios_stage_dir` was committed.
        # Never reuse such leftovers without a successful cleanup.
        stage_dir = os.path.abspath(os.path.join(
            self.runtime_temp_dir, f"BlackBoxEmu_sega_cd_bios_{self._temp_pid}"
        ))
        if os.path.exists(stage_dir):
            if not self._path_is_within(os.path.abspath(self.runtime_temp_dir), stage_dir):
                print("[Bridge] Refusing unsafe Sega CD BIOS stage path:", stage_dir)
                return False
            if not self._rmtree_retry(stage_dir):
                self._sega_cd_bios_stage_dir = stage_dir
                print("[Bridge] Sega CD BIOS staging directory is locked; close the game/core and retry")
                return False
        found = {}
        standard_names = set(self._SEGA_CD_BIOS_TARGETS.values())
        try:
            for root, dirs, names in os.walk(self.bios_dir):
                dirs.sort(key=lambda value: (value.casefold(), value))
                names.sort(key=lambda value: (value.casefold(), value))
                self._pulse_ui_busy()
                for name in names:
                    self._pulse_ui_busy()
                    src = os.path.join(root, name)
                    try:
                        if not os.path.isfile(src):
                            continue
                        size = os.path.getsize(src)
                        # Sega CD BIOS images are small firmware files. This
                        # bound prevents hashing unrelated huge user files while
                        # still accepting known revisions and unusual extensions.
                        if size < 64 * 1024 or size > 2 * 1024 * 1024:
                            continue
                        md5 = hashlib.md5()
                        sha1 = hashlib.sha1()
                        head = bytearray()
                        with open(src, "rb") as f:
                            while True:
                                chunk = f.read(1024 * 1024)
                                if not chunk:
                                    break
                                md5.update(chunk)
                                sha1.update(chunk)
                                if len(head) < 256 * 1024:
                                    head.extend(chunk[:256 * 1024 - len(head)])
                        md5_hex = md5.hexdigest()
                        sha1_hex = sha1.hexdigest()
                        kind, label = self._classify_sega_cd_bios(md5_hex, sha1_hex, head)
                        if not kind:
                            continue
                        # Prefer a user-named source to a canonical alias, then
                        # break ties by normalized relative path. The result is
                        # stable across filesystems and os.walk enumeration order.
                        is_standard = name.casefold() in {n.casefold() for n in standard_names}
                        relative_key = os.path.relpath(src, self.bios_dir).replace("\\", "/")
                        candidate_rank = (bool(is_standard), relative_key.casefold(), relative_key)
                        current = found.get(kind)
                        current_rank = None
                        if current is not None:
                            current_relative = os.path.relpath(current[0], self.bios_dir).replace("\\", "/")
                            current_rank = (bool(current[1]), current_relative.casefold(), current_relative)
                        if current is None or candidate_rank < current_rank:
                            found[kind] = (src, is_standard, sha1_hex, label)
                    except (OSError, IOError) as exc:
                        print("[Bridge] Sega CD BIOS candidate warning:", src, repr(exc))
        except OSError as exc:
            print("[Bridge] Sega CD BIOS scan warning:", repr(exc))

        if not found:
            print("[Bridge] Sega CD BIOS directory:", self.bios_dir)
            return False

        # Source BIOS files are strictly read-only. Canonical aliases are written
        # only to the private stage directory below.

        os.makedirs(self.runtime_temp_dir, exist_ok=True)
        os.makedirs(stage_dir, exist_ok=True)
        # Record the stage before writing any alias so every error path can clean
        # it up or retain the path for a later retry if Windows keeps it locked.
        self._sega_cd_bios_stage_dir = stage_dir
        staged = 0
        stage_ok = True
        for kind, (src, _, digest, label) in found.items():
            target_name = self._SEGA_CD_BIOS_TARGETS[kind]
            dst = os.path.join(stage_dir, target_name)
            temporary = dst + f".bbemu-tmp-{os.getpid()}"
            try:
                destination_digest = None
                if os.path.isfile(dst) and not os.path.islink(dst):
                    dh = hashlib.sha1()
                    with open(dst, "rb") as f:
                        for chunk in iter(lambda: f.read(1024 * 1024), b""):
                            dh.update(chunk)
                    destination_digest = dh.hexdigest()
                if destination_digest != digest:
                    shutil.copy2(src, temporary)
                    os.replace(temporary, dst)
                print(f"[Bridge] Sega CD BIOS detected: {label} source={os.path.basename(src)} -> core alias={target_name}")
                staged += 1
            except (OSError, IOError) as exc:
                stage_ok = False
                print(f"[Bridge] Sega CD BIOS stage warning: {src}: {exc}")
                try:
                    if os.path.exists(temporary):
                        os.remove(temporary)
                except OSError:
                    pass

        if staged == 0 or not stage_ok:
            self._cleanup_sega_cd_bios_stage()
            return False

        try:
            self._sega_cd_bios_original_system_dir_bytes = self._system_dir_bytes
            system_dir = self._windows_short_path(stage_dir) or stage_dir
            self._system_dir_bytes = os.fsencode(system_dir)
        except Exception as exc:
            print("[Bridge] Sega CD BIOS system-directory setup warning:", repr(exc))
            self._cleanup_sega_cd_bios_stage()
            return False

        if staged < len(self._SEGA_CD_BIOS_TARGETS):
            missing = [target for kind, target in self._SEGA_CD_BIOS_TARGETS.items() if kind not in found]
            print(
                f"[Bridge][WARN] Partial Sega CD BIOS set ({staged}/3 detected; filenames ignored). "
                "CD loading may fail when the selected disc requires a missing regional BIOS. "
                f"Missing regional aliases: {', '.join(missing) or 'unknown'}"
            )
        print(f"[Bridge] Sega CD BIOS system directory: {stage_dir} ({staged}/3 region BIOS files staged; source filenames ignored)")
        return True

    @staticmethod
    def _windows_short_path(path):
        """Return a Windows 8.3 path when available, without creating a temp copy."""
        path = os.path.abspath(path)
        if os.name != "nt":
            return path
        try:
            path.encode("ascii")
            return path
        except UnicodeEncodeError:
            pass
        try:
            kernel32 = ctypes.windll.kernel32
            get_short = kernel32.GetShortPathNameW
            get_short.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32]
            get_short.restype = ctypes.c_uint32
            needed = get_short(path, None, 0)
            if not needed:
                return None
            size = needed + 1
            while size <= 32768:
                buf = ctypes.create_unicode_buffer(size)
                copied = get_short(path, buf, size)
                if not copied:
                    return None
                if copied < size - 1:
                    short_path = os.path.abspath(buf.value)
                    short_path.encode("ascii")
                    return short_path
                size *= 2
        except Exception as exc:
            print("[Bridge] Windows short-path lookup failed:", repr(exc))
        return None

    def _stage_unicode_core(self, core_path):
        """Use an ASCII Windows short path instead of creating a core temp copy."""
        core_path = os.path.abspath(core_path)
        try:
            core_path.encode("ascii")
            return core_path
        except UnicodeEncodeError:
            short_path = self._windows_short_path(core_path)
            if short_path:
                print("[Bridge] Unicode core path resolved without staging:", short_path)
                return short_path
            raise RuntimeError(
                "Libretro core path contains Unicode and Windows has no available 8.3 short path; "
                "refusing to create a temporary core copy"
            )

    def _ascii_path(self, path):
        try:
            os.fspath(path).encode("ascii")
            return True
        except UnicodeEncodeError:
            return False

    def _stage_path_for_source(self, filepath):
        digest = hashlib.sha1(os.path.abspath(filepath).encode("utf-8")).hexdigest()[:16]
        stage_dir = os.path.join(self._unicode_stage_root, digest)
        os.makedirs(stage_dir, exist_ok=True)
        return stage_dir

    @staticmethod
    def _file_signature(filepath):
        try:
            st = os.stat(filepath)
            return (st.st_mtime_ns, st.st_size)
        except OSError:
            return None

    @staticmethod
    def _read_text_descriptor(filepath):
        raw = Path(filepath).read_bytes()
        if raw.startswith(b"\xef\xbb\xbf"):
            return raw.decode("utf-8-sig")
        for enc in ("utf-8", "cp1251", "cp1252", "latin-1"):
            try:
                return raw.decode(enc)
            except UnicodeDecodeError:
                continue
        return raw.decode("utf-8", errors="replace")

    @staticmethod
    def _stage_media_file(src, dst):
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if os.path.exists(dst) and BlackBoxBridge._file_signature(dst) == BlackBoxBridge._file_signature(src):
            return
        try:
            if os.path.exists(dst): os.remove(dst)
            os.link(src, dst)
        except (OSError, NotImplementedError):
            shutil.copy2(src, dst)

    def _cue_needs_staging(self, filepath, seen=None):
        if seen is None:
            seen = set()
        filepath = os.path.abspath(filepath)
        key = os.path.normcase(filepath)
        if key in seen:
            return True
        seen.add(key)
        try:
            if not self._ascii_path(filepath):
                return True
            source_dir = os.path.dirname(filepath)
            lines = self._read_text_descriptor(filepath).splitlines(True)
        except OSError:
            return True
        for line in lines:
            m = re.match(r'^\s*FILE\s+(?:"([^"]+)"|([^\s]+))', line, re.IGNORECASE)
            if not m:
                continue
            target = m.group(1) if m.group(1) is not None else m.group(2)
            src = os.path.normpath(os.path.join(source_dir, target))
            if not os.path.exists(src) or not self._ascii_path(src):
                return True
            if os.path.splitext(src)[1].lower() == ".cue" and self._cue_needs_staging(src, seen):
                return True
        return False

    def _m3u_needs_staging(self, filepath, seen=None):
        if seen is None:
            seen = set()
        filepath = os.path.abspath(filepath)
        key = os.path.normcase(filepath)
        if key in seen:
            return True
        seen.add(key)
        try:
            if not self._ascii_path(filepath):
                return True
            source_dir = os.path.dirname(filepath)
            lines = self._read_text_descriptor(filepath).splitlines(True)
        except OSError:
            return True
        for line in lines:
            raw = line.strip()
            if not raw or raw.startswith("#"):
                continue
            src = os.path.normpath(os.path.join(source_dir, raw))
            if not os.path.exists(src) or not self._ascii_path(src):
                return True
            if os.path.splitext(src)[1].lower() == ".cue" and self._cue_needs_staging(src, set(seen)):
                return True
        return False

    def _stage_unique_name(self, src, kind):
        digest = hashlib.sha1(os.path.normcase(os.path.abspath(src)).encode("utf-8", errors="replace")).hexdigest()[:12]
        ext = os.path.splitext(src)[1].lower() or (".cue" if kind == "cue" else "")
        stem = re.sub(r'[^A-Za-z0-9._-]+', '_', os.path.splitext(os.path.basename(src))[0]).strip("._-") or kind
        return f"{kind}_{digest}_{stem}{ext}"

    def _stage_descriptor_file(self, filepath, stage_dir, stack=None):
        """Stage one CUE file and recursively stage nested CUE/media references.

        Every source gets a deterministic, collision-resistant filename derived
        from its absolute path. A recursion stack prevents circular CUEs from
        looping forever. The returned path is always inside the same per-process
        staging directory.
        """
        if stack is None:
            stack = set()
        filepath = os.path.abspath(filepath)
        key = os.path.normcase(filepath)
        if key in stack:
            raise RuntimeError(f"circular CUE reference: {filepath}")
        stage_dir = os.path.abspath(stage_dir)
        cache_key = (key, os.path.normcase(stage_dir))
        manifest = getattr(self, "_stage_manifest", {})
        sig = self._file_signature(filepath)
        cached = manifest.get(cache_key)
        if isinstance(cached, tuple):
            cached_sig, cached_path = cached
            if cached_sig == sig and os.path.exists(cached_path):
                return cached_path
        elif cached and os.path.exists(cached):
            return cached

        stack = set(stack)
        stack.add(key)
        source_dir = os.path.dirname(filepath)
        lines = self._read_text_descriptor(filepath).splitlines(True)
        out_lines = []
        mapping = {}
        for line in lines:
            m = re.match(r'^(\s*FILE\s+)("([^"]+)"|([^\s]+))(\s+.*?\r?\n?)$', line, re.IGNORECASE)
            if not m:
                out_lines.append(line)
                continue
            original = m.group(3) if m.group(3) is not None else m.group(4)
            src = os.path.normpath(os.path.join(source_dir, original))
            if not os.path.exists(src):
                out_lines.append(line)
                continue
            src_key = os.path.normcase(os.path.abspath(src))
            staged_name = mapping.get(src_key)
            if staged_name is None:
                ext2 = os.path.splitext(src)[1].lower()
                if ext2 == ".cue":
                    nested_path = self._stage_descriptor_file(src, stage_dir, stack)
                    staged_name = os.path.basename(nested_path)
                else:
                    staged_name = self._stage_unique_name(src, "track")
                    dst = os.path.join(stage_dir, staged_name)
                    if not os.path.exists(dst) or self._file_signature(dst) != self._file_signature(src):
                        shutil.copy2(src, dst)
                mapping[src_key] = staged_name
            out_lines.append(f'{m.group(1)}"{staged_name}"{m.group(5)}')

        out_path = os.path.join(stage_dir, self._stage_unique_name(filepath, "cue"))
        with open(out_path, "w", encoding="utf-8", newline="") as f:
            f.writelines(out_lines)
        self._stage_manifest[cache_key] = (sig, out_path)
        return out_path

    def _stage_unicode_content(self, filepath):
        """Avoid staging ASCII CUE/M3U; recursively stage Unicode media safely."""
        filepath = os.path.abspath(filepath)
        ext = os.path.splitext(filepath)[1].lower()
        if self._special_content_kind:
            self._cleanup_special_stage()
        if ext not in {".cue", ".m3u"}:
            if self._ascii_path(filepath):
                return filepath
            short_path = self._windows_short_path(filepath)
            if short_path:
                return short_path
            stage_dir = self._stage_path_for_source(filepath)
            os.makedirs(stage_dir, exist_ok=True)
            staged_path = os.path.join(stage_dir, "content" + ext)
            shutil.copy2(filepath, staged_path)
            return staged_path
        if ext == ".cue":
            needs = self._cue_needs_staging(filepath)
        else:
            needs = self._m3u_needs_staging(filepath)
        if not needs:
            return filepath
        stage_dir = self._stage_path_for_source(filepath)
        os.makedirs(stage_dir, exist_ok=True)
        self._stage_manifest = getattr(self, "_stage_manifest", {})
        key = os.path.normcase(os.path.abspath(filepath))
        cache_key = (key, os.path.normcase(os.path.abspath(stage_dir)))
        sig = self._file_signature(filepath)
        cached = self._stage_manifest.get(cache_key)
        if isinstance(cached, tuple) and cached[0] == sig and os.path.exists(cached[1]):
            return cached[1]
        if ext == ".cue":
            nested_path = self._stage_descriptor_file(filepath, stage_dir, set())
            out_path = os.path.join(stage_dir, "content.cue")
            if os.path.normcase(os.path.abspath(nested_path)) != os.path.normcase(os.path.abspath(out_path)):
                shutil.copy2(nested_path, out_path)
        else:
            source_dir = os.path.dirname(filepath)
            mapping = {}
            out_lines = []
            lines = self._read_text_descriptor(filepath).splitlines(True)
            for line in lines:
                raw = line.strip()
                if not raw or raw.startswith("#"):
                    out_lines.append(line)
                    continue
                src = os.path.normpath(os.path.join(source_dir, raw))
                if not os.path.exists(src):
                    out_lines.append(line)
                    continue
                src_key = os.path.normcase(os.path.abspath(src))
                staged_name = mapping.get(src_key)
                if staged_name is None:
                    if os.path.splitext(src)[1].lower() == ".cue":
                        nested = self._stage_descriptor_file(src, stage_dir, set())
                        staged_name = os.path.basename(nested)
                    else:
                        staged_name = self._stage_unique_name(src, "track")
                        dst = os.path.join(stage_dir, staged_name)
                        self._stage_media_file(src, dst)
                    mapping[src_key] = staged_name
                out_lines.append(staged_name + "\n")
            out_path = os.path.join(stage_dir, "content.m3u")
            with open(out_path, "w", encoding="utf-8", newline="") as f:
                f.writelines(out_lines)
        self._stage_manifest[cache_key] = (sig, out_path)
        return out_path

    def _disk_call(self, field, *args):
        """Call one function from the core-provided libretro disk interface."""
        ptr = self._disk_control_ptr
        if not ptr:
            return None
        try:
            fn_addr = getattr(ptr.contents, field)
            if not fn_addr:
                return None
            signature = _DISK_SIGS.get(field)
            if signature is None:
                return None
            return signature(fn_addr)(*args)
        except Exception as exc:
            print(f"[Bridge] Disk control {field} failed: {exc}")
            return None

    def disk_control_available(self):
        # Genesis Plus GX registers the disk callbacks once during retro_init,
        # so the native C wrapper can retain that table even after a non-CD
        # load clears the Python-side libretro interface. Availability exposed
        # to the GUI must therefore be gated by the active content type.
        if not getattr(self, "rom_loaded", False) or not getattr(self, "_is_sega_cd", False):
            return False
        if self.wrapper and hasattr(self.wrapper, "disk_control_available"):
            try:
                return bool(self.wrapper.disk_control_available())
            except Exception as exc:
                print(f"[Bridge] Disk control availability failed: {exc}")
        return bool(self._disk_control_ptr)

    def disk_get_num_images(self):
        if self.wrapper and hasattr(self.wrapper, "disk_get_num_images"):
            try:
                return int(self.wrapper.disk_get_num_images())
            except Exception as exc:
                print(f"[Bridge] Disk control count failed: {exc}")
        return self._disk_call("get_num_images") or 0

    def disk_get_image_index(self):
        if self.wrapper and hasattr(self.wrapper, "disk_get_image_index"):
            try:
                return int(self.wrapper.disk_get_image_index())
            except Exception as exc:
                print(f"[Bridge] Disk control index failed: {exc}")
        value = self._disk_call("get_image_index")
        return int(value) if value is not None else 0

    def disk_get_eject_state(self):
        if self.wrapper and hasattr(self.wrapper, "disk_get_eject_state"):
            try:
                return bool(self.wrapper.disk_get_eject_state())
            except Exception as exc:
                print(f"[Bridge] Disk control eject-state failed: {exc}")
        value = self._disk_call("get_eject_state")
        return bool(value) if value is not None else False

    def disk_set_eject_state(self, ejected):
        if self.wrapper and hasattr(self.wrapper, "disk_set_eject_state"):
            try:
                ok = bool(self.wrapper.disk_set_eject_state(bool(ejected)))
                if ok:
                    print("[Bridge] Sega CD disk tray:", "ejected" if ejected else "inserted")
                return ok
            except Exception as exc:
                print(f"[Bridge] Disk control eject failed: {exc}")
                return False
        value = self._disk_call("set_eject_state", bool(ejected))
        ok = bool(value) if value is not None else False
        if ok:
            print("[Bridge] Sega CD disk tray:", "ejected" if ejected else "inserted")
        return ok

    def disk_set_image_index(self, index):
        if self.wrapper and hasattr(self.wrapper, "disk_set_image_index"):
            try:
                ok = bool(self.wrapper.disk_set_image_index(int(index)))
                if ok:
                    print(f"[Bridge] Sega CD disk index: {int(index)}")
                return ok
            except Exception as exc:
                print(f"[Bridge] Disk control index set failed: {exc}")
                return False
        value = self._disk_call("set_image_index", int(index))
        ok = bool(value) if value is not None else False
        if ok:
            print(f"[Bridge] Sega CD disk index: {int(index)}")
        return ok

    def disk_swap_to(self, index):
        """Safe frontend sequence: eject -> select index -> insert."""
        total = self.disk_get_num_images()
        if total <= 0 or index < 0 or index >= total:
            return False
        if not self.disk_control_available():
            return False
        if not self.disk_set_eject_state(True):
            return False
        if not self.disk_set_image_index(index):
            # Best-effort recovery is required after a rejected index change.
            # Report a failed recovery instead of silently hiding the fact that
            # the core's virtual tray may have remained open.
            if not self.disk_set_eject_state(False):
                print("[Bridge] Disk-swap recovery failed: the virtual tray may remain ejected")
            return False
        if not self.disk_set_eject_state(False):
            print("[Bridge] Disk-swap insert failed: the virtual tray may remain ejected")
            return False
        return True

    def _battery_path_for_rom(self, filepath=None):
        filepath = filepath or self.current_rom_path
        if not filepath:
            return None
        stem = os.path.splitext(os.path.basename(filepath))[0]
        ext = os.path.splitext(filepath)[1].lower()
        save_ext = ".brm" if ext in {".cue", ".iso", ".chd", ".m3u"} else ".srm"
        return os.path.join(self.save_dir, stem + save_ext)

    def _read_core_save_ram(self):
        if not self._core_api or not self.rom_loaded:
            return None
        data_fn = getattr(self._core_api, "retro_get_memory_data", None)
        size_fn = getattr(self._core_api, "retro_get_memory_size", None)
        if data_fn is None or size_fn is None:
            return None
        try:
            size = int(size_fn(self.RETRO_MEMORY_SAVE_RAM))
            ptr = data_fn(self.RETRO_MEMORY_SAVE_RAM)
            if size <= 0 or not ptr:
                return None
            return ctypes.string_at(ptr, size)
        except Exception as exc:
            print("[SRAM] read warning:", repr(exc))
            return None

    def _restore_core_save_ram(self, filepath=None):
        # Sega/Mega CD BRAM (system BRAM and RAM-cart BRAM) is managed by the
        # Genesis Plus GX core through the libretro Save directory. Do not feed
        # a generic SRAM/.brm file back through RETRO_MEMORY_SAVE_RAM.
        if getattr(self, "_is_sega_cd", False):
            self._battery_save_path = None
            self._battery_save_baseline = None
            return False
        data_fn = getattr(self._core_api, "retro_get_memory_data", None) if self._core_api else None
        size_fn = getattr(self._core_api, "retro_get_memory_size", None) if self._core_api else None
        if data_fn is None or size_fn is None:
            return False
        path = self._battery_path_for_rom(filepath)
        if not path or not os.path.isfile(path):
            self._battery_save_path = path
            self._battery_save_baseline = self._read_core_save_ram()
            return False
        try:
            with open(path, "rb") as fh:
                raw = fh.read()
            size = int(size_fn(self.RETRO_MEMORY_SAVE_RAM))
            ptr = data_fn(self.RETRO_MEMORY_SAVE_RAM)
            if size <= 0 or not ptr:
                return False
            if len(raw) != size:
                print(f"[SRAM] size mismatch: file={len(raw)} core={size}; ignoring file")
                self._battery_save_path = path
                self._battery_save_baseline = ctypes.string_at(ptr, size)
                return False
            ctypes.memmove(ptr, raw, size)
            self._battery_save_path = path
            self._battery_save_baseline = bytes(raw)
            print(f"[SRAM] restored: {path} ({size} bytes)")
            return True
        except (OSError, ValueError) as exc:
            print("[SRAM] restore warning:", repr(exc))
            return False

    def save_battery_memory(self, force=False):
        # Genesis Plus GX persists Sega/Mega CD system BRAM and RAM-cart BRAM
        # itself. Do not treat CD content as generic SRAM/.brm frontend data.
        if getattr(self, "_is_sega_cd", False):
            return False
        data = self._read_core_save_ram()
        if data is None:
            return False
        path = self._battery_save_path or self._battery_path_for_rom()
        if not path:
            return False
        if not force and self._battery_save_baseline is not None and data == self._battery_save_baseline:
            return False
        if not force and data.count(0) == len(data):
            self._battery_save_baseline = data
            return False
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp = path + ".tmp"
            with open(tmp, "wb") as fh:
                fh.write(data)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, path)
            self._battery_save_baseline = data
            print(f"[SRAM] saved: {path} ({len(data)} bytes)")
            return True
        except OSError as exc:
            print("[SRAM] save warning:", repr(exc))
            try:
                if os.path.exists(tmp): os.remove(tmp)
            except OSError:
                pass
            return False

    def _cleanup_special_stage(self):
        paths = list(getattr(self, "_special_stage_paths", []) or [])
        self._special_stage_paths = []
        self._special_buffers = []
        for path in paths:
            try:
                if os.path.isfile(path) and self._path_is_within(self._unicode_stage_root, path):
                    os.remove(path)
            except OSError:
                pass
        self._special_content_kind = None

    def _find_bios_candidate(self, names):
        """Find a BIOS using caller order as priority, independent of walk order."""
        root = os.path.abspath(self.bios_dir)
        if not os.path.isdir(root):
            return None

        preferred = []
        seen = set()
        for name in names:
            key = str(name).casefold()
            if key and key not in seen:
                preferred.append(key)
                seen.add(key)
        if not preferred:
            return None

        wanted = set(preferred)
        candidates = {}
        for current, dirs, filenames in os.walk(root):
            dirs.sort(key=str.casefold)
            for filename in sorted(filenames, key=str.casefold):
                key = filename.casefold()
                if key in wanted:
                    candidates.setdefault(key, os.path.join(current, filename))

        for key in preferred:
            candidate = candidates.get(key)
            if candidate is not None:
                return candidate

        # Arbitrarily named, content-verified BIOS files are staged under the
        # canonical names expected by bsnes. Prefer the source folder above, but
        # fall back to the private staging area when only a renamed dump exists.
        stage_value = getattr(self, "_bios_system_stage_dir", None)
        stage = os.path.abspath(stage_value) if stage_value else ""
        if stage and os.path.isdir(stage):
            staged_by_name = {}
            try:
                for filename in os.listdir(stage):
                    staged_by_name.setdefault(normalize_bios_name(filename), os.path.join(stage, filename))
            except OSError:
                staged_by_name = {}
            for key in preferred:
                candidate = staged_by_name.get(key)
                if candidate and os.path.isfile(candidate):
                    return candidate
        return None

    def _stage_special_file(self, path):
        staged = self._stage_unicode_content(path)
        return os.path.abspath(staged)

    def _special_file_info(self, path, required=True):
        if not path:
            if required:
                raise FileNotFoundError("required special-content file is missing")
            return _RetroGameInfo(), None, None
        staged = self._stage_special_file(path)
        size = os.path.getsize(staged)
        path_bytes = os.fsencode(staged)

        if size > SPECIAL_ROM_MMAP_THRESHOLD:
            # Preserve the libretro contract (a valid data pointer and exact
            # size) without duplicating a large ROM in Python bytes + ctypes
            # allocations. The holder returned below keeps both mapping and
            # ctypes view alive for the entire retro_load_game_special call.
            with open(staged, "rb") as fh:
                mapped = mmap.mmap(fh.fileno(), length=0, access=mmap.ACCESS_COPY)
            holder = _MappedSpecialFileBuffer(mapped)
            info = _RetroGameInfo(
                path=path_bytes,
                data=ctypes.c_void_p(holder.address),
                size=size,
                meta=None,
            )
            return info, holder, staged

        # Keep the existing, well-tested path for normal-size ROMs.
        with open(staged, "rb") as fh:
            raw = fh.read()
        buf = ctypes.create_string_buffer(raw, len(raw))
        info = _RetroGameInfo(
            path=path_bytes,
            data=ctypes.cast(buf, ctypes.c_void_p),
            size=len(raw),
            meta=None,
        )
        return info, buf, staged

    @staticmethod
    def _find_sufami_secondary(path):
        root, ext = os.path.splitext(path)
        candidates = [
            root + "_B" + ext,
            root + "_b" + ext,
            root + ".B" + ext,
            root + ".b" + ext,
            root + " (B)" + ext,
            root + " - B" + ext,
        ]
        for candidate in candidates:
            if os.path.isfile(candidate) and os.path.normcase(os.path.abspath(candidate)) != os.path.normcase(os.path.abspath(path)):
                return candidate
        return None

    def _special_auxiliary_paths(self, kind, main_path):
        if kind == "sgb":
            preferred = str(getattr(
                self, "_bsnes_sgb_bios_preference",
                self._core_option_values.get("bsnes_sgb_bios", "SGB2.sfc"),
            ) or "SGB2.sfc")
            if preferred not in {"SGB1.sfc", "SGB2.sfc"}:
                preferred = "SGB2.sfc"
            fallback = "SGB1.sfc" if preferred == "SGB2.sfc" else "SGB2.sfc"
            bios = self._find_bios_candidate((preferred, fallback))
            selected = os.path.basename(bios) if bios else preferred
            # The selected file is the BIOS supplied as the second subsystem
            # item. Keep the core option in sync with the actual fallback file.
            if bios and selected in {"SGB1.sfc", "SGB2.sfc"}:
                if self._core_option_values.get("bsnes_sgb_bios") != selected:
                    self._core_option_values["bsnes_sgb_bios"] = selected
                    self._core_options_dirty = True
            return [main_path, bios], f"{selected} BIOS (preferred {preferred})"
        if kind == "bsx":
            bios = self._find_bios_candidate(("BS-X.bin", "BS-X (En).bin", "BS-X (En) (DRM-Free).bin"))
            return [main_path, bios], "BS-X BIOS auto-selection"
        if kind == "sufami":
            bios = self._find_bios_candidate(("STBIOS.bin", "STBIOS.sfc", "STBIOS.smc", "Sufami Turbo.sfc", "Sufami Turbo.smc"))
            secondary = self._find_sufami_secondary(main_path)
            return [main_path, secondary, bios], ("two-cart auto-pair" if secondary else "single-cart auto mode")
        raise ValueError(kind)

    def _cleanup_failed_special_subsystem(self):
        """Release the extra ctypes core handle after a failed special load."""
        try:
            if getattr(self, "wrapper", None) is not None:
                self.wrapper.shutdown_core()
        except Exception:
            pass
        # Drop pointers/callbacks into the core only after its shutdown callbacks
        # have returned, but before FreeLibrary invalidates core-owned memory.
        self._core_env_callback = None
        self._audio_buffer_status_callback = None
        self._disk_control_ptr = None
        self._disk_control_struct = None
        self._core_options_dll = None
        core_api = getattr(self, "_core_api", None)
        self._force_unload_ctypes_dll(core_api, "special failure ctypes handle")
        self.core_loaded = False
        self.rom_loaded = False
        self._active_engine = None
        self._core_api = None
        self._core_path = None
        self._staged_content_path = None
        self._cleanup_special_stage()

    def _load_special_subsystem(self, kind, main_path):
        """Load a bsnes libretro subsystem without changing bridge_wrapper.dll.

        The stable native bridge remains authoritative for callbacks, video, audio,
        input and retro_run. We use the core's existing retro_load_game_special()
        export only for bsnes subsystem content and keep the wrapper's loaded-game
        flag asserted by bootstrapping the same primary file through the existing
        load path before the subsystem hand-off.
        """
        kind = str(kind or "").strip().casefold()
        subsystem_id = _SPECIAL_SUBSYSTEM_IDS.get(kind)
        if subsystem_id is None or kind not in _SPECIAL_SUBSYSTEM_LABELS:
            self.last_load_status = "unsupported_subsystem"
            return False
        if self._active_engine != "bsnes" or not self._core_api or not self.wrapper:
            self.last_load_status = "core_load_failed"
            return False
        if not (
            callable(getattr(self.wrapper, "unload_game_for_special_subsystem", None))
            and callable(getattr(self.wrapper, "mark_special_subsystem_loaded", None))
        ):
            self.last_load_status = "native_bridge_outdated"
            print("[Bridge Error] Native bridge must be rebuilt before special-subsystem content can be loaded safely")
            return False
        special_loader = getattr(self._core_api, "retro_load_game_special", None)
        if special_loader is None:
            self.last_load_status = "subsystem_api_unavailable"
            print(f"[Bridge Error] bsnes does not expose retro_load_game_special for {_SPECIAL_SUBSYSTEM_LABELS[kind]}")
            return False

        try:
            aux_paths, aux_label = self._special_auxiliary_paths(kind, main_path)
        except Exception as exc:
            self.last_load_status = "special_content_failed"
            print("[Bridge] Special-content path resolution failed:", repr(exc))
            return False
        if any(p is None for p in aux_paths if kind != "sufami"):
            missing = "SGB1.sfc/SGB2.sfc" if kind == "sgb" else "BS-X.bin"
            self.last_load_status = "bios_missing"
            print(f"[Bridge] {_SPECIAL_SUBSYSTEM_LABELS[kind]} BIOS missing; expected {missing} in {self.bios_dir}")
            return False
        if kind == "sufami" and not aux_paths[2]:
            self.last_load_status = "bios_missing"
            print(f"[Bridge] Sufami Turbo BIOS missing; expected STBIOS.bin (or .sfc/.smc alias) in {self.bios_dir}")
            return False

        # Bootstrap through the existing native bridge so its audio/video/input
        # ownership and the C-side rom_loaded flag stay intact.
        bootstrap_path = self._stage_special_file(main_path)
        bootstrap_buf = ctypes.create_string_buffer(os.fsencode(bootstrap_path))
        self._runtime_geometry = None
        self._runtime_aspect_ratio = 4.0 / 3.0
        self._runtime_base_size = (320, 224)
        self._runtime_geometry_revision += 1
        if not bool(self.wrapper.load_rom_file(bootstrap_buf)):
            self.last_load_status = "load_failed"
            print(f"[Bridge] Special bootstrap load failed: {main_path}")
            return False

        try:
            # Remove only the bootstrap game from the core while preserving the
            # native frame/audio runtime. The C bridge tracks actual content
            # ownership separately to avoid a second unload on error cleanup.
            if not bool(self.wrapper.unload_game_for_special_subsystem()):
                raise RuntimeError("native bridge could not unload the special-subsystem bootstrap game")

            if kind == "sgb":
                info0, buf0, stage0 = self._special_file_info(aux_paths[0], True)
                info1, buf1, stage1 = self._special_file_info(aux_paths[1], True)
                infos = (_RetroGameInfo * 2)(info0, info1)
                buffers = [buf0, buf1]
                stages = [stage0, stage1]
            elif kind == "bsx":
                info0, buf0, stage0 = self._special_file_info(aux_paths[0], True)
                info1, buf1, stage1 = self._special_file_info(aux_paths[1], True)
                infos = (_RetroGameInfo * 2)(info0, info1)
                buffers = [buf0, buf1]
                stages = [stage0, stage1]
            else:
                info0, buf0, stage0 = self._special_file_info(aux_paths[0], True)
                if aux_paths[1]:
                    info1, buf1, stage1 = self._special_file_info(aux_paths[1], True)
                else:
                    info1, buf1, stage1 = _RetroGameInfo(), None, None
                info2, buf2, stage2 = self._special_file_info(aux_paths[2], True)
                infos = (_RetroGameInfo * 3)(info0, info1, info2)
                buffers = [buf0, buf1, buf2]
                stages = [stage0] + ([stage1] if stage1 else []) + [stage2]

            ok = bool(special_loader(ctypes.c_uint(subsystem_id), infos, ctypes.c_uint(len(infos))))
            print(f"[CORE] Subsystem load: engine=bsnes subsystem={kind} mode={aux_label} result={ok}")
            if not ok:
                self.last_load_status = "special_load_failed"
                self._cleanup_failed_special_subsystem()
                return False
            if not bool(self.wrapper.mark_special_subsystem_loaded()):
                # The core accepted the special content, so release that content
                # explicitly before shutdown if the native state commit fails.
                try:
                    self._core_api.retro_unload_game()
                except Exception:
                    pass
                self.last_load_status = "native_bridge_state_error"
                self._cleanup_failed_special_subsystem()
                return False

            self._special_content_kind = kind
            self._special_buffers = buffers
            self._special_stage_paths = stages
            self.rom_loaded = True
            self._is_sega_cd = False
            self.current_rom_path = os.path.abspath(main_path)
            self._battery_save_path = self._battery_path_for_rom(main_path)
            self._battery_save_baseline = self._read_core_save_ram()
            self.last_load_status = "ok"
            self.set_audio_fm_psg_balance(self._requested_audio_fm_psg_balance)
            try:
                self.get_runtime_fps()
            except Exception:
                pass
            return True
        except Exception as exc:
            print(f"[Bridge Error] {_SPECIAL_SUBSYSTEM_LABELS[kind]} load exception: {exc!r}")
            self.last_load_status = "special_load_failed"
            self._cleanup_failed_special_subsystem()
            return False

    def load_rom(self, filepath):
        self.last_load_status = "idle"
        if not self.wrapper:
            print("[Bridge] DLL not loaded")
            self.last_load_status = "load_failed"
            return False
        if not os.path.exists(filepath):
            print("[Bridge] ROM missing:", filepath)
            self.last_load_status = "rom_missing"
            return False

        filepath = os.path.abspath(filepath)
        ext = os.path.splitext(filepath)[1].lower()
        requested_engine = engine_for_path(filepath, self._selected_system, self._selected_engine)
        if requested_engine == "unsupported":
            self.last_load_status = "unsupported_format"
            print(f"[Bridge Error] Unsupported ROM format: {ext or filepath}")
            return False
        # A forced engine wins over any stale/legacy system value. In Auto mode
        # a specifically selected system may still select its owning engine.
        if self._selected_engine in ENGINE_CORE_FILES:
            requested_engine = self._selected_engine
            if not engine_supports_path(requested_engine, filepath):
                self.last_load_status = "engine_mismatch"
                print(f"[Bridge] Engine/content mismatch: engine={requested_engine}, extension={ext}")
                return False

        fds_bios_prechecked = False
        if requested_engine == "nestopia" and ext == ".fds":
            # Nestopia cannot boot Famicom Disk System content without disksys.rom.
            # Check and stage firmware before switching cores so a missing BIOS
            # produces a useful message and leaves the currently loaded game intact.
            self._refresh_system_bios_stage()
            fds_bios_prechecked = True
            if not self._has_staged_fds_bios():
                self.last_load_status = "fds_bios_missing"
                print("[Bridge] FDS BIOS missing; add disksys.rom to the configured BIOS folder")
                return False

        special_kind = {
            "super game boy": "sgb",
            "bs-x satellaview": "bsx",
            "sufami turbo": "sufami",
        }.get(str(self._selected_system or "").strip().casefold())
        if special_kind is None and self._selected_system == "auto":
            special_kind = {".gb": "sgb", ".gbc": "sgb", ".bs": "bsx", ".st": "sufami"}.get(ext)
        if special_kind and requested_engine == "bsnes":
            if not self._ensure_supported_core("bsnes"):
                self.last_load_status = "core_missing"
                return False
            if (not self.core_loaded) or self._active_engine != "bsnes":
                if self.rom_loaded:
                    try:
                        self.save_battery_memory()
                    except Exception as exc:
                        print("[Bridge] Battery save before bsnes subsystem switch warning:", repr(exc))
                if self.core_loaded:
                    try:
                        self.wrapper.shutdown_core()
                    except Exception as exc:
                        print("[Bridge] bsnes subsystem core reset warning:", repr(exc))
                    self.core_loaded = False
                    self.rom_loaded = False
                if not self._load_core("bsnes"):
                    self.last_load_status = "core_load_failed"
                    return False
            if not self._apply_pending_core_options():
                print("[CORE OPTION][bsnes] special-subsystem load proceeding with upstream defaults after callback install failure")
            self._cleanup_special_stage()
            return self._load_special_subsystem(special_kind, filepath)

        # Ensure the correct libretro engine is actually active. A ROM can be
        # loaded after changing Systems without restarting the frontend.
        if requested_engine in ENGINE_CORE_FILES and not self._ensure_supported_core(requested_engine):
            self.last_load_status = "core_missing"
            return False
        if (not self.core_loaded) or self._active_engine != requested_engine:
            if self.rom_loaded:
                try:
                    self.save_battery_memory()
                except Exception as exc:
                    print("[Bridge] Battery save before core switch warning:", repr(exc))
            if not self._load_core(requested_engine):
                self.last_load_status = "core_load_failed"
                return False
            self.rom_loaded = False
            self._is_sega_cd = False

        contract = "PATH" if (requested_engine == "genesis" and ext in {".cue", ".iso", ".chd", ".m3u"}) else "MEMORY"
        print(f"[CORE] Route: engine={requested_engine} system={self._selected_system} extension={ext or '(none)'} libretro_contract={contract}")
        print(f"[Bridge] Loading ROM: {filepath}")
        if self.rom_loaded:
            self.save_battery_memory()

        is_cd = ext in {".cue", ".iso", ".chd", ".m3u"}
        is_genesis_cd = bool(is_cd and requested_engine == "genesis")
        if not is_cd:
            self._cleanup_sega_cd_bios_stage()

        # Refresh the shared system directory before loading non-CD content.
        # This makes BIOS files copied into the selected folder while the app is
        # running immediately available to all four cores without restarting
        # BlackBoxEmu. Content fingerprints map arbitrary source names to aliases.
        if requested_engine in ("genesis", "mgba", "nestopia", "bsnes") and not fds_bios_prechecked:
            self._refresh_system_bios_stage()

        # Core options are selected by the system catalogue. Genesis CD is the
        # only route that needs the Genesis Plus GX BIOS aliases.
        if requested_engine == "genesis":
            self._core_option_values["genesis_plus_gx_add_on"] = "sega/mega cd" if is_genesis_cd else "none"
            if is_genesis_cd:
                bios_ready = self._prepare_sega_cd_bios()
                if not bios_ready:
                    self.last_load_status = "bios_missing"
                    print("[Bridge] Sega CD BIOS missing; blocking CD load")
                    self._cleanup_sega_cd_bios_stage()
                    return False
                print("[Bridge] Sega CD add-on option armed")
        else:
            self._core_option_values["genesis_plus_gx_add_on"] = "none"
            # Non-Genesis systems use the shared native core contract.

        if requested_engine in ("genesis", "bsnes", "nestopia", "mgba"):
            if not self._apply_pending_core_options():
                print(f"[CORE OPTION][{requested_engine}] continuing with core defaults after callback install failure")

        direct_cd_cwd = None
        direct_cd_restore = None
        # Only Genesis Plus GX gets the legacy direct CWD optimization for CD
        # content. bsnes uses the shared Unicode staging path.
        if is_genesis_cd and ext in {".chd", ".iso"} and os.path.basename(filepath).isascii():
            try:
                direct_cd_restore = os.getcwd()
                direct_cd_cwd = os.path.dirname(filepath)
                os.chdir(direct_cd_cwd)
                core_filepath = os.path.basename(filepath)
                print("[Bridge] Sega CD direct path without TEMP staging:", core_filepath)
            except Exception as exc:
                print("[Bridge] Direct CD cwd path unavailable; using normal path handling:", repr(exc))
                if direct_cd_restore is not None:
                    try:
                        os.chdir(direct_cd_restore)
                    except Exception:
                        pass
                direct_cd_cwd = None
                direct_cd_restore = None
        if direct_cd_cwd is None:
            core_filepath = self._stage_unicode_content(filepath)
        self._staged_content_path = core_filepath if self._path_is_within(self._unicode_stage_root, core_filepath) else None

        try:
            # One native libretro pipeline for every cartridge/disc core:
            #   C bridge owns callbacks + ROM buffer lifetime + audio_open + retro_run.
            # The bridge passes data+size for normal content and path-only for CD media.
            path_buffer = ctypes.create_string_buffer(os.fsencode(core_filepath))
            # Reset per-content geometry before retro_load_game. The core may
            # issue SET_GEOMETRY during load/run, in which case the callback
            # immediately repopulates this cache with the new mode.
            self._runtime_geometry = None
            self._runtime_aspect_ratio = 4.0 / 3.0
            self._runtime_base_size = (320, 224)
            self._runtime_geometry_revision += 1
            result = self.wrapper.load_rom_file(path_buffer)
        finally:
            if direct_cd_restore is not None:
                try:
                    os.chdir(direct_cd_restore)
                except Exception as exc:
                    print("[Bridge] Failed to restore working directory after Sega CD load:", repr(exc))

        print(f"[CORE] Native load result: engine={requested_engine} result={bool(result)}")
        print("[Bridge] ROM result:", result)
        self.rom_loaded = bool(result)
        self._is_sega_cd = bool(self.rom_loaded and is_genesis_cd)
        self.last_load_status = "ok" if self.rom_loaded else "load_failed"
        if self.rom_loaded:
            self.set_audio_volume(_AUDIO_VOLUME)
            self.set_audio_mute(_AUDIO_MUTED)
            try:
                backend_getter = getattr(self.wrapper, "get_audio_backend_name", None)
                backend_name = backend_getter() if backend_getter else None
                if backend_name:
                    if isinstance(backend_name, bytes):
                        backend_name = backend_name.decode("ascii", errors="replace")
                    print(f"[AUDIO][BACKEND] {backend_name}")
            except Exception as exc:
                print(f"[AUDIO][BACKEND] Status query unavailable: {exc!r}")
            # The requested balance is retained across core switches, but the
            # PCM approximation is strictly disabled for bsnes/SNES content.
            self.set_audio_fm_psg_balance(self._requested_audio_fm_psg_balance)
            if is_genesis_cd:
                count = self.disk_get_num_images()
                if self.disk_control_available():
                    print(f"[Bridge] Sega CD disk control ready: {count} image(s), current={self.disk_get_image_index()}")
                else:
                    print("[Bridge] Sega CD disk control interface not provided by core")
            self.current_rom_path = filepath
            if is_cd:
                self._battery_save_path = None
                self._battery_save_baseline = None
            else:
                self._battery_save_path = self._battery_path_for_rom(filepath)
                self._restore_core_save_ram(filepath)
            self.get_runtime_fps()
        return self.rom_loaded

    @staticmethod
    def _path_is_within(root, candidate):
        # Resolve symlinks/junctions before enforcing portable-project boundaries.
        root = os.path.normcase(os.path.realpath(root))
        candidate = os.path.normcase(os.path.realpath(candidate))
        try:
            return os.path.commonpath([root, candidate]) == root
        except (ValueError, OSError):
            return False

    def set_runtime_paths(self, paths):
        if not isinstance(paths, dict):
            return
        old_state_dir = getattr(self, "state_dir", None)
        project_root = os.path.abspath(self.base_dir)
        def resolve(value, default_name):
            raw = str(value or default_name).strip()
            candidate = os.path.abspath(raw if os.path.isabs(raw) else os.path.join(project_root, raw))
            fallback = os.path.abspath(os.path.join(project_root, default_name))
            try:
                if not self._path_is_within(project_root, candidate):
                    raise ValueError("paths outside the project folder are disabled in portable mode")
                os.makedirs(candidate, exist_ok=True)
                if not os.path.isdir(candidate) or not os.access(candidate, os.W_OK):
                    raise OSError("directory is not writable")
                return candidate
            except (OSError, ValueError) as exc:
                print(f"[Bridge] Runtime path rejected: {candidate!r}: {exc}; using project path {fallback!r}")
                os.makedirs(fallback, exist_ok=True)
                return fallback
        requested_bios = str(paths.get("bios", "bios") or "bios").strip()
        bios_candidate = resolve_bios_directory(requested_bios, project_root)
        # BIOS directories are read-only inputs. Allow external drives, read-only
        # folders, Unicode folder names, and both portable/non-portable launches.
        # Do not create or modify the chosen source folder.
        # IMPORTANT: apply_runtime_settings() runs after each settings save. Rebuilding
        # this stage unconditionally used to delete/recreate the temporary BIOS folder,
        # walk the entire source tree and hash/copy candidate files on every save.
        # That synchronous filesystem work blocked Qt's event loop and made the mouse
        # cursor appear to freeze for about a second even for unrelated settings.
        old_bios_dir = getattr(self, "bios_dir", None)
        old_bios_key = os.path.normcase(os.path.abspath(old_bios_dir)) if old_bios_dir else None
        new_bios_key = os.path.normcase(os.path.abspath(bios_candidate))
        stage_dir = os.path.abspath(getattr(
            self, "_bios_system_stage_dir",
            os.path.join(self.runtime_temp_dir, f"BlackBoxEmu_system_bios_{self._temp_pid}"),
        ))
        bios_source_changed = old_bios_key != new_bios_key
        stage_missing = not os.path.isdir(stage_dir)
        self.bios_dir = bios_candidate
        if bios_source_changed or stage_missing:
            self._refresh_system_bios_stage()
        self.save_dir = resolve(paths.get("saves"), "saves")
        self.state_dir = resolve(paths.get("states"), "states")
        self.config_dir = resolve(paths.get("config"), "config")
        if old_state_dir and os.path.abspath(old_state_dir) != os.path.abspath(self.state_dir):
            try:
                oldp, newp = os.path.abspath(old_state_dir), os.path.abspath(self.state_dir)
                if os.path.isdir(oldp) and os.path.isdir(newp):
                    for name in os.listdir(oldp):
                        src, dst = os.path.join(oldp, name), os.path.join(newp, name)
                        if os.path.isfile(src) and not os.path.exists(dst) and (name == 'slots.json' or re.search(r'\.state(?:[1-9]|1[0-9]|20)$', name)):
                            shutil.copy2(src, dst)
                    print(f"[Bridge] Migrated legacy state files: {oldp} -> {newp}")
            except OSError as exc:
                print("[Bridge] State migration warning:", repr(exc))
        self.state_slots_metadata_path = os.path.join(self.state_dir, "slots.json")
        self._save_dir_bytes = os.fsencode(self.save_dir)

    def _legacy_state_path(self, slot=0, rom_path=None):
        rom_path = rom_path or self.current_rom_path
        if not rom_path:
            return None
        try:
            slot = max(1, min(SAVE_SLOT_COUNT, int(slot)))
        except (TypeError, ValueError):
            slot = 1
        filename = os.path.basename(rom_path)
        safe_name = re.sub(r'[<>:"/\\|?*]', "_", filename).rstrip(" .") or "game"
        return os.path.join(self.state_dir, f"{safe_name}.state{slot}")

    def _is_safe_state_path(self, path):
        """Accept only state files contained inside the managed state directory."""
        if not path:
            return False
        try:
            base = os.path.normcase(os.path.abspath(os.path.realpath(self.state_dir)))
            candidate = os.path.normcase(os.path.abspath(os.path.realpath(str(path))))
            return os.path.commonpath((base, candidate)) == base
        except (OSError, TypeError, ValueError):
            return False

    def _state_path(self, slot=0, rom_path=None):
        """Return a collision-resistant persistent state path."""
        rom_path = rom_path or self.current_rom_path
        if not rom_path:
            return None
        try:
            slot = max(1, min(SAVE_SLOT_COUNT, int(slot)))
        except (TypeError, ValueError):
            slot = 1
        filename = os.path.basename(rom_path)
        safe_name = re.sub(r'[<>:"/\\|?*]', "_", filename).rstrip(" .") or "game"
        fingerprint = self._rom_fingerprint(rom_path)
        if fingerprint:
            token = fingerprint.rsplit(":", 1)[-1][:12]
        else:
            token = hashlib.sha256(
                os.path.normcase(os.path.abspath(rom_path)).encode("utf-8", errors="replace")
            ).hexdigest()[:12]
        return os.path.join(self.state_dir, f"{safe_name}~{token}.state{slot}")

    def _rom_fingerprint(self, rom_path):
        """Return a fast stable ROM identity, sampling large images instead of hashing all bytes.

        Files up to 8 MiB keep the original full SHA-256 for compatibility with
        existing save-state metadata. Larger images use a versioned SHA-256 over
        file size plus the first/last 64 KiB. It reads at most 128 KiB from a
        large disc image, so merely opening the save-state panel no longer reads
        hundreds of MiB on the Qt UI thread. Old full hashes remain verifiable
        through ``rom_fingerprint_matches`` when loading legacy states.
        """
        if not rom_path or not os.path.isfile(rom_path):
            return None
        try:
            st = os.stat(rom_path)
            abs_path = os.path.normcase(os.path.abspath(rom_path))
            size = int(st.st_size)
            use_sample = size > 8 * 1024 * 1024
            algorithm = "sample-v2" if use_sample else "full-v1"
            key = (abs_path, int(st.st_mtime_ns), size, algorithm)
        except OSError:
            return None

        cache = getattr(self, "_rom_fingerprint_cache", None)
        if not isinstance(cache, dict):
            cache = {}
            self._rom_fingerprint_cache = cache
        cached = cache.get(key)
        if cached is not None:
            cache.pop(key, None)
            cache[key] = cached
            return cached

        try:
            digest = hashlib.sha256()
            if not use_sample:
                with open(rom_path, "rb") as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        digest.update(chunk)
                result = digest.hexdigest()
            else:
                sample_bytes = 64 * 1024
                digest.update(b"BlackBoxEmu sampled ROM fingerprint v2\0")
                digest.update(size.to_bytes(8, "big", signed=False))
                with open(rom_path, "rb") as stream:
                    digest.update(stream.read(sample_bytes))
                    stream.seek(max(0, size - sample_bytes), os.SEEK_SET)
                    digest.update(stream.read(sample_bytes))
                result = "sample-v2:" + digest.hexdigest()
        except (OSError, IOError) as exc:
            print("[Bridge] ROM fingerprint error:", exc)
            return None

        cache[key] = result
        while len(cache) > 32:
            cache.pop(next(iter(cache)))
        return result

    def _rom_fingerprint_full_legacy(self, rom_path):
        """Compute the historical full SHA-256 only to validate old large-ROM saves."""
        if not rom_path or not os.path.isfile(rom_path):
            return None
        try:
            st = os.stat(rom_path)
            key = (os.path.normcase(os.path.abspath(rom_path)), int(st.st_mtime_ns), int(st.st_size), "legacy-full")
            cache = getattr(self, "_rom_fingerprint_cache", None)
            if not isinstance(cache, dict):
                cache = {}
                self._rom_fingerprint_cache = cache
            cached = cache.get(key)
            if cached is not None:
                cache.pop(key, None)
                cache[key] = cached
                return cached
            digest = hashlib.sha256()
            with open(rom_path, "rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
            result = digest.hexdigest()
            cache[key] = result
            while len(cache) > 32:
                cache.pop(next(iter(cache)))
            return result
        except (OSError, IOError) as exc:
            print("[Bridge] Legacy ROM fingerprint error:", exc)
            return None

    def rom_fingerprint_matches(self, saved_fingerprint, rom_path=None):
        """Compare current identities and keep compatibility with old full-hash metadata."""
        saved = str(saved_fingerprint or "")
        if not saved:
            return False
        path = rom_path or self.current_rom_path
        current = self._rom_fingerprint(path)
        if current and saved == current:
            return True
        # Old releases stored a bare full SHA-256. Only pay for that historical
        # validation if a large file uses the new sampled identity and hashes differ.
        if current and current.startswith("sample-v2:") and not saved.startswith("sample-v2:"):
            return saved == self._rom_fingerprint_full_legacy(path)
        return False

    def get_rom_fingerprint(self, rom_path=None):
        return self._rom_fingerprint(rom_path or self.current_rom_path)

    def set_state_source(self, source_path, source_kind, archive_member=None):
        """Record the persistent source policy for future Save State metadata.

        ``archive_member`` is the relative path inside a source archive when
        the current ROM came from ZIP/RAR/7Z extraction. It lets Load State
        reproduce the exact archive member instead of selecting the first ROM
        candidate on a later launch.
        """
        kind = str(source_kind or "none").strip().lower()
        if kind not in {"none", "drag_drop", "library"}:
            kind = "none"
        if source_path:
            try:
                source_path = os.path.abspath(str(source_path))
            except Exception:
                source_path = str(source_path)
        member = None
        if archive_member:
            try:
                raw_member = str(archive_member).replace("\\", "/")
                # Match _safe_archive_member_path(): preserve only relative paths
                # and reject parent traversal before storing persistent metadata.
                if (
                    not raw_member
                    or raw_member.endswith("/")
                    or raw_member.startswith("/")
                    or re.match(r"^[A-Za-z]:", raw_member)
                    or "\x00" in raw_member
                ):
                    raise ValueError("unsafe archive member path")
                parts = []
                for part in raw_member.split("/"):
                    if part in ("", "."):
                        continue
                    if part == "..":
                        raise ValueError("archive member path traversal")
                    parts.append(part)
                member = "/".join(parts) or None
            except Exception:
                member = None
        self.current_source_path = source_path or None
        self.current_source_kind = kind
        self.current_archive_member = member

    def _load_state_slots_metadata(self):
        """Read slot metadata without treating a damaged file as an empty index."""
        try:
            with open(self.state_slots_metadata_path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except FileNotFoundError:
            return {}, True
        except Exception as exc:
            print("[Bridge] State slots metadata read error:", exc)
            return {}, False
        if not isinstance(data, dict):
            print("[Bridge] State slots metadata has an invalid top-level value")
            return {}, False
        return data, True

    def _read_state_slots_metadata(self):
        data, readable = self._load_state_slots_metadata()
        return data if readable else {}

    def _write_state_slots_metadata(self, data):
        temp = self.state_slots_metadata_path + ".tmp"
        try:
            with open(temp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temp, self.state_slots_metadata_path)
            return True
        except Exception as exc:
            try:
                if os.path.exists(temp):
                    os.remove(temp)
            except Exception:
                pass
            print("[Bridge] State slots metadata write error:", exc)
            return False

    def get_state_slots(self):
        """Return twenty global save slots with persistent game metadata.

        A slot remains valid when its original ROM path no longer exists, which
        is expected for ROMs loaded from temporary archive extraction folders.
        The persistent state file itself is the source of truth for occupancy;
        game identity is checked with the stored content fingerprint at load time.
        """
        raw, metadata_readable = self._load_state_slots_metadata()
        slots = []
        metadata_changed = False
        for slot in range(1, SAVE_SLOT_COUNT + 1):
            item = raw.get(str(slot), {})
            if not isinstance(item, dict):
                item = {}
            rom_path = item.get("rom_path")
            state_path = item.get("state_path") or (self._state_path(slot, rom_path) if rom_path else None)
            if state_path and not self._is_safe_state_path(state_path):
                raw.pop(str(slot), None)
                metadata_changed = True
                slots.append({
                    "slot": slot, "rom_path": None, "game_name": None,
                    "saved_at": None, "state_path": None, "exists": False,
                })
                continue
            exists = bool(state_path and os.path.isfile(state_path))
            if not exists and rom_path:
                legacy_path = self._legacy_state_path(slot, rom_path)
                if legacy_path and os.path.isfile(legacy_path):
                    state_path = legacy_path
                    exists = True
            if not exists:
                if str(slot) in raw:
                    raw.pop(str(slot), None)
                    metadata_changed = True
                slots.append({
                    "slot": slot,
                    "rom_path": None,
                    "game_name": None,
                    "saved_at": None,
                    "state_path": None,
                    "exists": False,
                })
                continue
            slots.append({
                "slot": slot,
                "rom_path": rom_path,
                "source_path": item.get("source_path"),
                "source_kind": item.get("source_kind") or "none",
                "archive_member": item.get("archive_member"),
                "game_name": item.get("game_name") or (os.path.basename(rom_path) if rom_path else None),
                "saved_at": item.get("saved_at"),
                "state_path": state_path,
                "rom_fingerprint": item.get("rom_fingerprint"),
                "exists": True,
            })
        if metadata_changed and metadata_readable:
            self._write_state_slots_metadata(raw)
        return slots

    def _record_state_slot(self, slot, path):
        try:
            slot = max(1, min(SAVE_SLOT_COUNT, int(slot)))
        except (TypeError, ValueError):
            slot = 1
        metadata, metadata_readable = self._load_state_slots_metadata()
        if not metadata_readable:
            return False
        rom_path = os.path.abspath(self.current_rom_path) if self.current_rom_path else None
        source_path = self.current_source_path or rom_path
        source_kind = self.current_source_kind if self.current_source_kind in {"drag_drop", "library"} else "none"
        metadata[str(slot)] = {
            "rom_path": rom_path,
            "source_path": os.path.abspath(source_path) if source_path else None,
            "source_kind": source_kind,
            "archive_member": self.current_archive_member if source_kind == "library" or source_kind == "drag_drop" else None,
            "game_name": os.path.basename(rom_path) if rom_path else "game",
            "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "state_path": path,
            "rom_fingerprint": self._rom_fingerprint(rom_path),
        }
        return self._write_state_slots_metadata(metadata)

    def save_state(self, slot=0):
        """Serialize the active libretro core state into one of twenty global slots."""
        if not self.rom_loaded or not self._core_api:
            print("[Bridge] Save State: no ROM loaded")
            return False, None, "no_rom"
        required = ("retro_serialize_size", "retro_serialize")
        if not all(hasattr(self._core_api, name) for name in required):
            print("[Bridge] Save State: core serialize API unavailable")
            return False, None, "api_unavailable"
        try:
            slot = max(1, min(SAVE_SLOT_COUNT, int(slot)))
        except (TypeError, ValueError):
            slot = 1
        _, metadata_readable = self._load_state_slots_metadata()
        if not metadata_readable:
            print("[Bridge] Save State: refusing to replace slot data while the slot index is unreadable")
            return False, self._state_path(slot), "metadata_unavailable"
        try:
            size = int(self._core_api.retro_serialize_size())
            if size <= 0:
                print("[Bridge] Save State: invalid serialize size", size)
                return False, None, "invalid_size"
            path = self._state_path(slot)
            if not path:
                return False, None, "no_path"
            os.makedirs(os.path.dirname(path), exist_ok=True)
            buffer = ctypes.create_string_buffer(size)
            if not self._core_api.retro_serialize(buffer, ctypes.c_size_t(size)):
                print("[Bridge] Save State: retro_serialize failed")
                return False, path, "serialize_failed"
            temp_path = path + ".tmp"
            with open(temp_path, "wb") as f:
                f.write(buffer.raw)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temp_path, path)
            if not self._record_state_slot(slot, path):
                print("[Bridge] Save State: state bytes were written, but slot metadata was not updated")
                return False, path, "metadata_failed"
            print(f"[Bridge] Save State: slot={slot} size={size} path={path}")
            return True, path, "ok"
        except Exception as exc:
            try:
                if 'temp_path' in locals() and os.path.exists(temp_path):
                    os.remove(temp_path)
            except Exception:
                pass
            print("[Bridge] Save State error:", exc)
            return False, locals().get("path"), "exception"

    def delete_state(self, slot=0):
        """Delete one persistent state slot and its metadata entry.

        Metadata is removed even when the state file is already missing or the
        saved ROM differs from the currently loaded ROM. This prevents a slot
        from becoming visually empty while its old game name/date remains.
        """
        try:
            slot = max(1, min(SAVE_SLOT_COUNT, int(slot)))
        except (TypeError, ValueError):
            slot = 1
        try:
            metadata, metadata_readable = self._load_state_slots_metadata()
            if not metadata_readable:
                return False, "metadata_unavailable"
            item = metadata.get(str(slot), {})
            if not isinstance(item, dict):
                item = {}
            path = item.get("state_path")
            if not path:
                rom_path = item.get("rom_path")
                path = self._state_path(slot, rom_path) if rom_path else None
                if path and not os.path.isfile(path):
                    path = self._legacy_state_path(slot, rom_path) if rom_path else path
            if path and not self._is_safe_state_path(path):
                print(f"[Bridge] Delete State rejected unsafe path: {path}")
                return False, "unsafe_path"
            had_state = bool(path and os.path.isfile(path))
            had_metadata = str(slot) in metadata
            if not had_state and not had_metadata:
                return False, "no_state"
            if had_state:
                os.remove(path)
            metadata.pop(str(slot), None)
            if not self._write_state_slots_metadata(metadata):
                return False, "metadata_write_failed"
            print(f"[Bridge] Delete State: slot={slot} path={path} metadata_removed=True")
            return True, "ok"
        except Exception as exc:
            print("[Bridge] Delete State error:", exc)
            return False, "exception"

    def load_state(self, slot=0):
        """Restore the active libretro core state from a selected slot."""
        if not self.rom_loaded or not self._core_api:
            print("[Bridge] Load State: no ROM loaded")
            return False, None, "no_rom"
        if not hasattr(self._core_api, "retro_unserialize"):
            print("[Bridge] Load State: core unserialize API unavailable")
            return False, None, "api_unavailable"
        try:
            slot = max(1, min(SAVE_SLOT_COUNT, int(slot)))
        except (TypeError, ValueError):
            slot = 1
        metadata = self._read_state_slots_metadata()
        item = metadata.get(str(slot), {}) if isinstance(metadata, dict) else {}
        path = item.get("state_path") if isinstance(item, dict) else None
        if not path:
            path = self._state_path(slot)
        if not path or not os.path.isfile(path):
            legacy = self._legacy_state_path(slot)
            if legacy and os.path.isfile(legacy):
                path = legacy
            else:
                print("[Bridge] Load State: state file not found", path)
                return False, path, "not_found"
        if not self._is_safe_state_path(path):
            print("[Bridge] Load State: unsafe state path rejected", path)
            return False, path, "unsafe_path"

        saved_fingerprint = item.get("rom_fingerprint") if isinstance(item, dict) else None
        if saved_fingerprint:
            if not self.rom_fingerprint_matches(saved_fingerprint, self.current_rom_path):
                print("[Bridge] Load State: ROM fingerprint mismatch")
                return False, path, "rom_mismatch"
        try:
            with open(path, "rb") as f:
                data = f.read()
            if not data:
                print("[Bridge] Load State: empty state file", path)
                return False, path, "empty"
            buffer = ctypes.create_string_buffer(data)
            if not self._core_api.retro_unserialize(buffer, ctypes.c_size_t(len(data))):
                print("[Bridge] Load State: retro_unserialize failed")
                return False, path, "unserialize_failed"
            print(f"[Bridge] Load State: slot={slot} size={len(data)} path={path}")
            return True, path, "ok"
        except Exception as exc:
            print("[Bridge] Load State error:", exc)
            return False, path, "exception"

    def step_frame(self):
        # Every core runs through the same native bridge callback pipeline.
        # Python never calls a core's retro_run directly. The wrapper owns the
        # native frame/audio/video/input lifecycle.
        if not self.rom_loaded or not self.wrapper:
            return
        status_callback = self._audio_buffer_status_callback
        if status_callback is not None:
            try:
                capacity = max(0, int(self.get_audio_queue_capacity_frames()))
                queued = max(0, int(self.get_audio_queue_frames()))
                active = bool(self._audio_enabled and capacity > 0)
                occupancy = max(0, min(100, int(round(queued * 100.0 / capacity)))) if active else 0
                target = max(0, int(self.get_audio_sync_target_frames()))
                underrun_likely = bool(active and self._audio_sync_enabled and queued <= max(1, target // 4))
                status_callback(active, occupancy, underrun_likely)
            except Exception as exc:
                print(f"[AUDIO][CORE_STATUS] buffer callback failed: {exc!r}")
        self.wrapper.step_frame()

    def read_system_ram(self, offset, size=1):
        """Read a small slice of the core's system RAM without changing emulation state."""
        if not self._core_api or not self.rom_loaded:
            return b""
        try:
            offset = max(0, int(offset))
            size = max(0, int(size))
        except (TypeError, ValueError):
            return b""
        if size <= 0:
            return b""
        data_fn = getattr(self._core_api, "retro_get_memory_data", None)
        size_fn = getattr(self._core_api, "retro_get_memory_size", None)
        if data_fn is None or size_fn is None:
            return b""
        try:
            total = int(size_fn(self.RETRO_MEMORY_SYSTEM_RAM))
            if offset >= total:
                return b""
            size = min(size, total - offset)
            ptr = data_fn(self.RETRO_MEMORY_SYSTEM_RAM)
            if not ptr:
                return b""
            return ctypes.string_at(ctypes.addressof(ptr.contents) + offset, size)
        except Exception:
            return b""

    def test_audio(self):
        if self.wrapper and hasattr(self.wrapper, "test_audio"):
            self.wrapper.test_audio()

    def set_audio_volume(self, volume):
        global _AUDIO_VOLUME
        _AUDIO_VOLUME = max(0, min(100, int(volume)))
        if self.wrapper and hasattr(self.wrapper, "set_audio_volume"):
            self.wrapper.set_audio_volume(_AUDIO_VOLUME)

    def set_audio_mute(self, muted):
        global _AUDIO_MUTED
        _AUDIO_MUTED = bool(muted)
        self._audio_enabled = not _AUDIO_MUTED
        if self.wrapper and hasattr(self.wrapper, "set_audio_mute"):
            self.wrapper.set_audio_mute(int(_AUDIO_MUTED))

    @staticmethod
    def _audio_latency_ms_for_mode(latency_mode):
        try:
            mode = int(latency_mode)
        except (TypeError, ValueError):
            mode = 0
        return {1: 70, 2: 130, 3: 200}.get(mode, 130)

    @staticmethod
    def _audio_latency_slots_for_mode(latency_mode):
        try:
            mode = int(latency_mode)
        except (TypeError, ValueError):
            mode = 0
        # Preserve the established queue-slot policy across output backends.
        # The Python target is additionally capped below estimated callback
        # capacity, so the integrator never chases an unreachable queue level.
        return {1: 4, 2: 8, 3: 12}.get(mode, 12)

    def get_audio_sync_target_frames(self):
        if not self._audio_sync_enabled:
            return 0
        rate = max(8000, min(192000, int(self._audio_rate or 44100)))
        desired = max(1, int((rate * self._audio_latency_ms_for_mode(self._audio_latency_mode) + 999) // 1000))
        slots = self._audio_latency_slots_for_mode(self._audio_latency_mode)
        fps = max(1.0, float(self._runtime_fps or 59.92))
        callback_frames = max(1, int((rate / fps) + 0.999))
        # The bridge submits whole callback chunks to a bounded output queue.
        # Leave 15%% headroom under that estimated physical limit.
        physical_ceiling = max(1, int(slots * callback_frames * 0.85))
        return max(1, min(desired, physical_ceiling))

    def get_audio_output_devices(self):
        """Return SDL/WASAPI playback device names; empty means list APIs unavailable."""
        wrapper = self.wrapper
        if (not wrapper or not hasattr(wrapper, "get_audio_output_device_count")
                or not hasattr(wrapper, "get_audio_output_device_name")):
            return []
        result = []
        try:
            count = min(64, int(wrapper.get_audio_output_device_count()))
            for index in range(max(0, count)):
                raw = wrapper.get_audio_output_device_name(index)
                if not raw:
                    continue
                name = raw.decode("utf-8", errors="replace").strip()
                if name and name not in result:
                    result.append(name)
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            print(f"[Bridge][AUDIO] Output-device enumeration failed: {exc}")
        return result

    def set_audio_output_device(self, device_name):
        """Select an SDL playback endpoint by its enumerated name; blank is Windows default."""
        value = str(device_name or "").strip()[:500]
        if self.wrapper and hasattr(self.wrapper, "set_audio_output_device"):
            self.wrapper.set_audio_output_device(value.encode("utf-8"))

    def configure_audio(self, rate, latency_mode, buffer_mode, sync_enabled):
        self._audio_rate = max(8000, min(192000, int(rate or 44100)))
        self._audio_latency_mode = int(latency_mode)
        self._audio_sync_enabled = bool(sync_enabled)
        if self.wrapper and hasattr(self.wrapper, "configure_audio"):
            self.wrapper.configure_audio(self._audio_rate, self._audio_latency_mode, int(buffer_mode), int(self._audio_sync_enabled))
            return
        if self.wrapper and hasattr(self.wrapper, "set_audio_rate"): self.wrapper.set_audio_rate(self._audio_rate)
        if self.wrapper and hasattr(self.wrapper, "set_audio_latency"): self.wrapper.set_audio_latency(self._audio_latency_mode)
        if self.wrapper and hasattr(self.wrapper, "set_audio_buffer_sync"): self.wrapper.set_audio_buffer_sync(int(self._audio_sync_enabled))
        if self.wrapper and hasattr(self.wrapper, "set_audio_buffer_size"): self.wrapper.set_audio_buffer_size(int(buffer_mode))

    def get_audio_queue_capacity_frames(self):
        if self.wrapper and hasattr(self.wrapper, "get_audio_queue_capacity_frames"):
            return int(self.wrapper.get_audio_queue_capacity_frames())
        return 0

    def set_audio_buffer_sync(self, enabled):
        self._audio_sync_enabled = bool(enabled)
        if self.wrapper and hasattr(self.wrapper, "set_audio_buffer_sync"):
            self.wrapper.set_audio_buffer_sync(int(self._audio_sync_enabled))

    def get_audio_queue_frames(self):
        if self.wrapper and hasattr(self.wrapper, "get_audio_queue_frames"):
            return int(self.wrapper.get_audio_queue_frames())
        return 0

    def set_audio_buffer_size(self, mode):
        if self.wrapper and hasattr(self.wrapper, "set_audio_buffer_size"):
            self.wrapper.set_audio_buffer_size(int(mode))

    def set_audio_stereo_separation(self, percent):
        if self.wrapper and hasattr(self.wrapper, "set_audio_stereo_separation"):
            self.wrapper.set_audio_stereo_separation(int(percent))

    def set_audio_channels(self, mono):
        if self.wrapper and hasattr(self.wrapper, "set_audio_channels"):
            self.wrapper.set_audio_channels(1 if mono else 0)

    def set_audio_filter(self, mode):
        if self.wrapper and hasattr(self.wrapper, "set_audio_filter"):
            self.wrapper.set_audio_filter(int(mode))

    def set_audio_fm_psg_balance(self, mode):
        requested = max(0, min(2, int(mode or 0)))
        self._requested_audio_fm_psg_balance = requested
        effective = requested if self._active_engine == "genesis" else 0
        self._effective_audio_fm_psg_balance = effective
        if self.wrapper and hasattr(self.wrapper, "set_audio_fm_psg_balance"):
            self.wrapper.set_audio_fm_psg_balance(effective)

    def set_audio_rate(self, rate):
        self._audio_rate = max(8000, min(192000, int(rate or 44100)))
        if self.wrapper and hasattr(self.wrapper, "set_audio_rate"):
            self.wrapper.set_audio_rate(self._audio_rate)

    def set_audio_latency(self, mode):
        self._audio_latency_mode = int(mode)
        if self.wrapper and hasattr(self.wrapper, "set_audio_latency"):
            self.wrapper.set_audio_latency(self._audio_latency_mode)



    def get_frame_size(self):
        if self.wrapper and hasattr(self.wrapper, "get_frame_width") and hasattr(self.wrapper, "get_frame_height"):
            w = int(self.wrapper.get_frame_width())
            h = int(self.wrapper.get_frame_height())
            if 1 <= w <= self.MAX_WIDTH and 1 <= h <= self.MAX_HEIGHT:
                return w, h
        return self.WIDTH, self.HEIGHT

    def get_frame(self):
        """Return one complete RGBA frame snapshot without duplicate size calls."""
        w, h = self.get_frame_size()
        size = w * h * 4
        if not self.wrapper:
            return w, h, bytes(size)
        try:
            ptr = self.wrapper.get_frame_buffer()
        except (AttributeError, OSError, TypeError, ValueError):
            ptr = None
        if not ptr:
            return w, h, bytes(size)
        return w, h, ctypes.string_at(ptr, size)

    def get_frame_buffer(self):
        # Backward-compatible helper used by older callers.
        return self.get_frame()[2]


    def send_button_event(self, button, pressed, player=0):
        """Send a libretro JOYPAD id through the native bridge input callback."""
        if self.wrapper and hasattr(self.wrapper, "set_button_state_player"):
            player = int(player)
            if 0 <= player < 16:
                self.wrapper.set_button_state_player(player, int(button), bool(pressed))

    def send_mouse_state(self, port, dx=0, dy=0, buttons=0):
        if self.wrapper and hasattr(self.wrapper, "set_mouse_state_player"):
            self.wrapper.set_mouse_state_player(int(port), int(dx), int(dy), int(buttons))

    def send_pointer_state(self, port, x=0, y=0, pressed=False, offscreen=False):
        if self.wrapper and hasattr(self.wrapper, "set_pointer_state_player"):
            self.wrapper.set_pointer_state_player(int(port), int(x), int(y), bool(pressed), bool(offscreen))

    def send_lightgun_state(self, port, x=0, y=0, buttons=0, offscreen=False):
        if self.wrapper and hasattr(self.wrapper, "set_lightgun_state_player"):
            self.wrapper.set_lightgun_state_player(int(port), int(x), int(y), int(buttons), bool(offscreen))

    def send_analog_state(self, port, index, x=0, y=0):
        if self.wrapper and hasattr(self.wrapper, "set_analog_state_player"):
            self.wrapper.set_analog_state_player(int(port), int(index), int(x), int(y))

    def core_cheat_api_available(self):
        try:
            return bool(self.wrapper and self.wrapper.core_cheat_api_available())
        except (AttributeError, OSError, TypeError, ValueError):
            return False

    def core_cheat_reset(self):
        try:
            return bool(self.wrapper and self.wrapper.core_cheat_reset())
        except (AttributeError, OSError, TypeError, ValueError):
            return False

    def core_cheat_set(self, index, enabled, code):
        if not self.wrapper or not hasattr(self.wrapper, "core_cheat_set"):
            return False
        try:
            raw = str(code).encode("utf-8")
            return bool(self.wrapper.core_cheat_set(int(index), bool(enabled), raw))
        except (AttributeError, OSError, TypeError, ValueError, UnicodeError):
            return False

    def send_key_event(self, button, pressed, player=0):

        if not self.wrapper:
            return

        if hasattr(self.wrapper, "keyboard_event_player"):
            self.wrapper.keyboard_event_player(
                int(player), int(button), bool(pressed)
            )
        elif hasattr(self.wrapper, "keyboard_event"):
            self.wrapper.keyboard_event(int(button), bool(pressed))
        elif hasattr(self.wrapper, "set_key"):
            self.wrapper.set_key(int(button), bool(pressed))


    def press_button(self, button):

        self.send_key_event(
            button,
            True
        )



    def release_button(self, button):

        self.send_key_event(
            button,
            False
        )



    @staticmethod
    def _force_unload_ctypes_dll(dll_obj, label):
        """Release a ctypes DLL handle explicitly on Windows.

        PyInstaller --onefile cannot delete its private _MEI directory while a
        process still holds a DLL loaded from that directory.  Relying solely
        on ctypes object destruction is timing-sensitive, so release our own
        LoadLibrary reference explicitly during shutdown.
        """
        if dll_obj is None or os.name != "nt":
            return
        handle = getattr(dll_obj, "_handle", None)
        if not handle:
            return
        try:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.FreeLibrary.argtypes = [ctypes.c_void_p]
            kernel32.FreeLibrary.restype = ctypes.c_bool
            if not kernel32.FreeLibrary(ctypes.c_void_p(int(handle))):
                err = ctypes.get_last_error()
                print(f"[Bridge] FreeLibrary({label}) failed: {err}")
            else:
                # Prevent ctypes.CDLL.__del__ from attempting a second FreeLibrary.
                try:
                    dll_obj._handle = 0
                except Exception:
                    pass
                print(f"[Bridge] FreeLibrary({label}) OK")
        except Exception as exc:
            print(f"[Bridge] FreeLibrary({label}) warning:", repr(exc))

    @staticmethod
    def _pid_is_alive(pid):
        """Return whether a process ID is currently alive without using psutil."""
        try:
            pid = int(pid)
        except (TypeError, ValueError):
            return False
        if pid <= 0:
            return False
        if pid == os.getpid():
            return True
        if os.name == "nt":
            try:
                kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
                PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
                SYNCHRONIZE = 0x00100000
                WAIT_TIMEOUT = 0x00000102
                kernel32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_bool, ctypes.c_uint32]
                kernel32.OpenProcess.restype = ctypes.c_void_p
                kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
                kernel32.WaitForSingleObject.restype = ctypes.c_uint32
                kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
                kernel32.CloseHandle.restype = ctypes.c_bool
                handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE, False, pid)
                if not handle:
                    # A nonexistent PID reports ERROR_INVALID_PARAMETER. For
                    # access denied / protected processes, liveness is unknown,
                    # so be conservative and preserve their staging directories.
                    ERROR_INVALID_PARAMETER = 87
                    return ctypes.get_last_error() != ERROR_INVALID_PARAMETER
                try:
                    result = kernel32.WaitForSingleObject(handle, 0)
                    if result == WAIT_TIMEOUT:
                        return True
                    if result == 0:  # WAIT_OBJECT_0: process has exited.
                        return False
                    # WAIT_FAILED/unknown result: do not delete uncertain state.
                    return True
                finally:
                    kernel32.CloseHandle(handle)
            except Exception:
                # Never delete another PID's staging directory when liveness
                # cannot be determined reliably.
                return True
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        except OSError:
            return False

    @classmethod
    def _cleanup_orphaned_unicode_stage_roots(cls, runtime_temp_dir=None):
        """Clean only our PID-scoped staging directories inside the project."""
        if not runtime_temp_dir:
            return
        temp_root = os.path.abspath(runtime_temp_dir)
        prefixes = (
            "BlackBoxEmu_unicode_stage_",
            "BlackBoxEmu_unicode_core_",
            "BlackBoxEmu_system_bios_",
            "BlackBoxEmu_sega_cd_bios_",
            "bbemu_archive_",
        )
        try:
            names = os.listdir(temp_root)
        except OSError:
            return
        for name in names:
            prefix = next((p for p in prefixes if name.startswith(p)), None)
            if prefix is None:
                continue
            suffix = name[len(prefix):]
            pid_text = suffix.split("_", 1)[0]
            if not pid_text.isdigit():
                continue
            pid = int(pid_text)
            if pid == os.getpid() or cls._pid_is_alive(pid):
                continue
            path = os.path.join(temp_root, name)
            if os.path.isdir(path):
                cls._rmtree_retry(path, attempts=8, delay=0.10)

    @staticmethod
    def _rmtree_retry(path, attempts=4, delay=0.15):
        if not path:
            return True
        last_exc = None

        def retry_readonly_remove(func, target, exc_info):
            # Extractors can preserve the read-only attribute from an archive.
            # These paths are caller-validated app-owned staging roots, so make
            # only the failing temporary entry writable and retry its removal.
            try:
                mode = os.stat(target, follow_symlinks=False).st_mode
                os.chmod(target, mode | stat.S_IWRITE)
                func(target)
            except Exception:
                raise exc_info[1]

        for attempt in range(max(1, attempts)):
            try:
                if not os.path.exists(path):
                    return True
                shutil.rmtree(path, onerror=retry_readonly_remove)
                return True
            except Exception as exc:
                last_exc = exc
                if attempt + 1 < attempts:
                    time.sleep(delay)
        print("[Bridge] temp cleanup failed:", path, repr(last_exc))
        return False

    def _cleanup_runtime_temp_roots(self):
        """Remove only this process' generated staging roots inside the hidden project staging directory."""
        allowed_roots = (
            os.path.abspath(getattr(self, "_unicode_core_root", os.path.join(self.runtime_temp_dir, "BlackBoxEmu_unicode_core"))),
            os.path.abspath(getattr(self, "_unicode_stage_root", os.path.join(self.runtime_temp_dir, "BlackBoxEmu_unicode_stage"))),
            os.path.abspath(getattr(self, "_bios_system_stage_dir", os.path.join(self.runtime_temp_dir, "BlackBoxEmu_system_bios"))),
        )
        staged_paths = (getattr(self, "_staged_core_path", None), getattr(self, "_staged_content_path", None))
        for staged in staged_paths:
            if not staged:
                continue
            try:
                staged_abs = os.path.abspath(staged)
                for root in allowed_roots:
                    if self._path_is_within(root, staged_abs):
                        self._rmtree_retry(os.path.dirname(staged_abs), attempts=8, delay=0.10)
                        break
            except Exception as exc:
                print("[Bridge] staged temp cleanup warning:", repr(exc))
        for root in allowed_roots:
            try:
                if os.path.isdir(root):
                    self._rmtree_retry(root, attempts=8, delay=0.10)
            except Exception as exc:
                print("[Bridge] staging root cleanup warning:", repr(exc))

    @classmethod
    def _cleanup_orphaned_archive_roots(
        cls, runtime_temp_dir=None, *, include_current_pid=False, attempts=8, delay=0.10
    ):
        """Remove dead-process archive roots, or this process' roots after shutdown."""
        if not runtime_temp_dir:
            return
        temp_root = os.path.abspath(runtime_temp_dir)
        prefix = "bbemu_archive_"
        try:
            names = os.listdir(temp_root)
        except OSError:
            return
        current_pid = os.getpid()
        for name in names:
            if not name.startswith(prefix):
                continue
            tail = name[len(prefix):]
            pid_text = tail.split("_", 1)[0]
            if not pid_text.isdigit():
                continue
            pid = int(pid_text)
            if pid == current_pid:
                if not include_current_pid:
                    continue
            elif cls._pid_is_alive(pid):
                continue
            path = os.path.abspath(os.path.join(temp_root, name))
            # The directory entry must be a direct child. Never recurse through
            # a symlink, junction or other Windows reparse point.
            if os.path.dirname(path) != temp_root or cls._is_reparse_or_link(path):
                continue
            if os.path.isdir(path):
                cls._rmtree_retry(path, attempts=attempts, delay=delay)

    def _cleanup_runtime_temp_roots_at_exit(self):
        """Retry project-owned staging cleanup after the runtime has shut down."""
        try:
            self._cleanup_runtime_temp_roots()
            runtime_root = getattr(self, "runtime_temp_dir", None)
            self._cleanup_orphaned_unicode_stage_roots(runtime_root)
            resources_closed = (
                bool(getattr(self, "_closed", False))
                and not bool(getattr(self, "rom_loaded", False))
                and not bool(getattr(self, "core_loaded", False))
                and getattr(self, "wrapper", None) is None
            )
            if resources_closed:
                # Qt closeEvent has already unloaded the core and released its
                # DLL handles. Give Windows a final, bounded retry for archive
                # members whose handles were released during interpreter exit.
                self._cleanup_orphaned_archive_roots(
                    runtime_root, include_current_pid=True, attempts=40, delay=0.15
                )
            else:
                # An abnormal exit may still have live native resources. Keep
                # the current PID's extraction trees untouched in this path.
                self._cleanup_orphaned_archive_roots(runtime_root)
            self._remove_empty_runtime_temp_dir()
        except Exception as exc:
            print("[Bridge] atexit temp cleanup warning:", repr(exc))

    def close(self):
        """Close runtime resources deterministically before application shutdown."""
        if getattr(self, "_closed", False):
            return
        self._closed = True

        staged_core = getattr(self, "_staged_core_path", None)
        staged_content = getattr(self, "_staged_content_path", None)
        core_api = getattr(self, "_core_api", None)
        wrapper = getattr(self, "wrapper", None)
        dll_cookie = getattr(self, "_wrapper_dll_directory_cookie", None)

        # Cartridge SRAM must be captured before retro_unload_game destroys the
        # core memory. Sega/Mega CD BRAM is persisted by Genesis Plus GX itself
        # through the configured frontend Save directory during core shutdown.
        try:
            if self.rom_loaded:
                self.save_battery_memory()
        except Exception as exc:
            print("[SRAM] shutdown save warning:", repr(exc))

        # The native C bridge owns the active libretro game for every engine.
        # There is deliberately no second Python-side retro_run/retro_unload path.
        try:
            if wrapper is not None:
                wrapper.shutdown_core()
        except Exception as exc:
            print("[Bridge] shutdown_core warning:", repr(exc))

        self._force_unload_ctypes_dll(core_api, "active core ctypes handle")

        # Release all callback/function references before unloading the bridge.
        self._core_env_callback = None
        self._audio_buffer_status_callback = None
        self._disk_control_ptr = None
        self._disk_control_struct = None
        self._core_options_dll = None
        self._core_api = None
        self._core_path = None
        self._staged_core_path = None
        self.rom_loaded = False
        self.core_loaded = False
        self.current_rom_path = None
        self.current_source_path = None
        self.current_source_kind = "none"
        self.current_archive_member = None
        self.last_load_status = "closed"
        self._staged_content_path = None
        self._cleanup_special_stage()

        # Explicitly unload bridge_wrapper.dll. The bundled bridge_wrapper.dll lives inside the frozen resource directory.
        self._force_unload_ctypes_dll(wrapper, "bridge_wrapper.dll")
        self.wrapper = None

        # Close the DLL search-path handle if one was opened for the wrapper.
        try:
            if dll_cookie is not None:
                dll_cookie.close()
        except Exception as exc:
            print("[Bridge] DLL directory cleanup warning:", repr(exc))
        self._wrapper_dll_directory_cookie = None

        self._cleanup_sega_cd_bios_stage()

        try:
            import gc
            gc.collect()
        except Exception:
            pass

        self._cleanup_runtime_temp_roots()
        self._cleanup_orphaned_unicode_stage_roots(getattr(self, "runtime_temp_dir", None))
        self._cleanup_orphaned_archive_roots(getattr(self, "runtime_temp_dir", None))
        self._remove_empty_runtime_temp_dir()
