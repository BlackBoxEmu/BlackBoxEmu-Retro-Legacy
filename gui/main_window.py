import os
import re
from contextlib import contextmanager
import sys
import ctypes
import time
import threading

# PySDL2 must search the read-only bundled resource directory in a frozen
# PyInstaller build; in source mode this is the project root.
_RESOURCE_DIR = getattr(
    sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
os.environ["PYSDL2_DLL_PATH"] = _RESOURCE_DIR
_sdl_dll_directory_cookie = None
if hasattr(os, "add_dll_directory"):
    try:
        # Keep the handle alive until native DLLs are unloaded during shutdown.
        _sdl_dll_directory_cookie = os.add_dll_directory(_RESOURCE_DIR)
    except (OSError, FileNotFoundError):
        _sdl_dll_directory_cookie = None

import sdl2

from PyQt5.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QApplication, QFrame, QDialog, QProgressBar,
)
from PyQt5.QtCore import (
    Qt, QTimer, QRect, QThread, pyqtSignal, QEvent, QEventLoop,
)
from PyQt5.QtGui import QFontMetrics
from gui.bridge import BlackBoxBridge
from gui.styles import SETTINGS_PAGE_QSS, SYSTEM_PATHS_FOLDOUT_QSS
from gui.video_widgets import EmulatorQtWidget, EmulatorOpenGLWidget, _fit_rect_to_aspect  # compatibility re-export
from gui.main_window_archive import MainWindowArchiveMixin
from gui.main_window_diagnostics import MainWindowDiagnosticsMixin
from gui.main_window_frame_loop import MainWindowFrameLoopMixin
from gui.main_window_library_controller import MainWindowLibraryMixin
from gui.main_window_video import MainWindowVideoMixin
from gui.main_window_ui import MainWindowUIMixin
from gui.main_window_styles import MainWindowStylesMixin, build_settings_page_stylesheet
from gui.main_window_input import MainWindowInputMixin
from gui.main_window_libretro_tools import MainWindowLibretroToolsMixin
from gui.main_window_library import LibraryConfigSaveQueue
from gui.main_window_saves import MainWindowSavesMixin
from core_catalog import ALL_CONTENT_EXTENSIONS, canonical_engine, canonical_system, engine_for_system
from gui.controller_profiles import (
    CONTROLLER_RETRO_ACTION_IDS, CONTROLLER_SUPPORTED_ACTIONS,
    DEFAULT_CONTROLLER_PROFILES, normalize_controller_profiles,
    UNUSED as CONTROLLER_UNUSED,
)
from gui.controller_hardware import (
    identify_controller, normalize_face_button_token, mapping_uses_physical_labels,
    find_pathless_xbox_duplicate_ids,
)
from gui.keyboard_profiles import (
    KEYBOARD_SUPPORTED_ACTIONS, KEYBOARD_UNUSED, make_default_keyboard_profiles,
    normalize_keyboard_profiles,
)





class BusyProgressDialog(QDialog):
    """Безрамочная карточка прогресса с числовым процентом и оформлением текущей темы."""
    def __init__(self, parent, message, theme="TEAL", language="RU"):
        super().__init__(parent, Qt.Dialog | Qt.FramelessWindowHint)
        self.setObjectName("BlackBoxBusyIndicator")
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setWindowTitle("BlackBoxEmu")
        self.setWindowModality(Qt.WindowModal)
        self.setFont(parent.font() if parent is not None else QApplication.font())
        self.setFixedWidth(430)
        palettes = {
            "TEAL": ("#101B20", "#0B3037", "#00E5DC", "#F1FFFF", "#A8CBD0"),
            "GRAPHITE": ("#171B22", "#232A34", "#0A84FF", "#F5F7FA", "#AAB7C7"),
            "STEEL_AQUA": ("#13232D", "#203542", "#56C4DC", "#F1FCFF", "#AAC9D2"),
        }
        bg, card_bg, accent, foreground, muted = palettes.get(str(theme), palettes["TEAL"])
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        card = QFrame(self)
        card.setObjectName("BusyCard")
        card.setStyleSheet(
            f"QFrame#BusyCard {{ background: {bg}; border: 1px solid {accent}; border-radius: 13px; }}"
            f"QLabel {{ background: transparent; border: none; }}"
            f"QProgressBar {{ background: {card_bg}; border: 1px solid {accent}; border-radius: 4px; "
            f"min-height: 8px; max-height: 8px; text-align: center; }}"
            f"QProgressBar::chunk {{ background: {accent}; border-radius: 3px; }}"
        )
        outer.addWidget(card)
        body = QVBoxLayout(card)
        body.setContentsMargins(22, 17, 22, 17)
        body.setSpacing(11)
        header = QHBoxLayout()
        brand = QLabel("BLACKBOXEMU")
        brand.setStyleSheet(f"color: {accent}; font-size: 9px; font-weight: 800; letter-spacing: 1px;")
        phase = QLabel("ВЫПОЛНЕНИЕ" if language == "RU" else "IN PROGRESS")
        phase.setStyleSheet(f"color: {muted}; font-size: 8px; font-weight: 700; letter-spacing: 1px;")
        header.addWidget(brand)
        header.addStretch(1)
        header.addWidget(phase)
        body.addLayout(header)
        main_row = QHBoxLayout()
        self.message_label = QLabel(str(message or ("Выполняется операция…" if language == "RU" else "Working…")))
        self.message_label.setObjectName("BusyMessage")
        self.message_label.setWordWrap(True)
        self.message_label.setStyleSheet(f"color: {foreground}; font-size: 12px; font-weight: 700;")
        self.percent_label = QLabel("0%")
        self.percent_label.setObjectName("BusyPercent")
        self.percent_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.percent_label.setMinimumWidth(54)
        self.percent_label.setStyleSheet(f"color: {accent}; font-size: 15px; font-weight: 800;")
        main_row.addWidget(self.message_label, 1)
        main_row.addWidget(self.percent_label, 0)
        body.addLayout(main_row)
        self.progress_bar = QProgressBar(card)
        self.progress_bar.setObjectName("BusyProgressBar")
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(9)
        body.addWidget(self.progress_bar)
        hint = QLabel("Пожалуйста, подождите" if language == "RU" else "Please wait")
        hint.setStyleSheet(f"color: {muted}; font-size: 9px;")
        body.addWidget(hint)
        self.resize(430, 132)

    def setLabelText(self, text):
        self.message_label.setText(str(text))

    def labelText(self):
        return self.message_label.text()

    def setValue(self, value):
        number = max(0, min(100, int(value)))
        self.progress_bar.setValue(number)
        self.percent_label.setText(f"{number}%")

    def value(self):
        return int(self.progress_bar.value())


# Every libretro action that can be generated by keyboard/controller bindings.
# Focus loss must release actions independently of which input device assigned them.
_ALL_ACTIONS = (
    "UP", "DOWN", "LEFT", "RIGHT",
    "A", "B", "C", "X", "Y", "Z",
    "L", "R", "SELECT", "START", "MODE",
)





























class MainWindow(
    MainWindowUIMixin,
    MainWindowStylesMixin,
    MainWindowInputMixin,
    MainWindowLibretroToolsMixin,
    MainWindowArchiveMixin,
    MainWindowLibraryMixin,
    MainWindowDiagnosticsMixin,
    MainWindowVideoMixin,
    MainWindowFrameLoopMixin,
    MainWindowSavesMixin,
    QMainWindow,
):
    _CONTROLLER_BUTTON_TOKENS = None
    _bridge_busy_requested = pyqtSignal(bool, str)
    _bridge_pulse_requested = pyqtSignal()
    _bridge_core_message_requested = pyqtSignal(str, int)

    @classmethod
    def _controller_button_token_map(cls):
        """Build the SDL button-to-token lookup once instead of once per poll."""
        names = cls._CONTROLLER_BUTTON_TOKENS
        if names is None:
            names = {}
            for const_name, token in (
                ("SDL_CONTROLLER_BUTTON_A", "A"),
                ("SDL_CONTROLLER_BUTTON_B", "B"),
                ("SDL_CONTROLLER_BUTTON_X", "X"),
                ("SDL_CONTROLLER_BUTTON_Y", "Y"),
                ("SDL_CONTROLLER_BUTTON_LEFTSHOULDER", "LB"),
                ("SDL_CONTROLLER_BUTTON_RIGHTSHOULDER", "RB"),
                ("SDL_CONTROLLER_BUTTON_LEFTSTICK", "L3"),
                ("SDL_CONTROLLER_BUTTON_RIGHTSTICK", "R3"),
                ("SDL_CONTROLLER_BUTTON_START", "START"),
                ("SDL_CONTROLLER_BUTTON_BACK", "BACK"),
                ("SDL_CONTROLLER_BUTTON_GUIDE", "GUIDE"),
                ("SDL_CONTROLLER_BUTTON_DPAD_UP", "DPAD_UP"),
                ("SDL_CONTROLLER_BUTTON_DPAD_DOWN", "DPAD_DOWN"),
                ("SDL_CONTROLLER_BUTTON_DPAD_LEFT", "DPAD_LEFT"),
                ("SDL_CONTROLLER_BUTTON_DPAD_RIGHT", "DPAD_RIGHT"),
                ("SDL_CONTROLLER_BUTTON_MISC1", "MISC1"),
                ("SDL_CONTROLLER_BUTTON_PADDLE1", "PADDLE1"),
                ("SDL_CONTROLLER_BUTTON_PADDLE2", "PADDLE2"),
                ("SDL_CONTROLLER_BUTTON_PADDLE3", "PADDLE3"),
                ("SDL_CONTROLLER_BUTTON_PADDLE4", "PADDLE4"),
                ("SDL_CONTROLLER_BUTTON_TOUCHPAD", "TOUCHPAD"),
            ):
                if hasattr(sdl2, const_name):
                    names[getattr(sdl2, const_name)] = token
            cls._CONTROLLER_BUTTON_TOKENS = names
        return names

    def __init__(self):
        super().__init__()
        # Detailed frame-loop timings are strictly opt-in. Normal launches do
        # not collect timings or emit recurring performance messages.
        self._frame_profile_enabled = os.environ.get("BLACKBOXEMU_FRAME_PROFILE", "").strip() == "1"
        self._frame_profile_reset_stats()
        self.current_lang = "RU"
        self.current_theme = "TEAL"  # "TEAL", "GRAPHITE", "STEEL_AQUA"
        # Stabilizing the large settings QSS is CPU work; retain the result for
        # each (theme, page) pair so ordinary tab switches are dictionary lookups.
        self._settings_stylesheet_cache = {}
        self._ui_ready = False
        # Theme settings are flushed on a single background writer so disk fsync
        # cannot block the GUI-thread render timer. Rapid theme clicks coalesce.
        self._theme_persist_lock = threading.Lock()
        self._theme_persist_pending = None
        self._theme_persist_worker_active = False
        self._theme_persist_worker = None
        self._bridge_busy_requested.connect(self._apply_bridge_busy_callback)
        self._bridge_pulse_requested.connect(self._apply_bridge_busy_pulse)
        self._bridge_core_message_requested.connect(self._apply_bridge_core_message)
        self._library_game_load_worker = None
        self._pending_library_state_slot = None
        self._game_load_busy = False
        self._game_load_previous_paused = True
        self._game_load_timer_state = {}
        self._busy_dialog = None
        self._busy_display_mode = "dialog"
        self._busy_depth = 0
        self._busy_label_stack = []
        self._busy_next_pulse = 0.0
        self._toast_label = None
        self._toast_effect = None
        self._toast_animation = None
        self._toast_timer = None
        self._toast_fading_out = False
        self._controller_metadata = {}
        self._rumble_unavailable_ids = set()
        self._core_rumble_levels = {}
        self.bridge = BlackBoxBridge()
        self.bridge.set_core_rumble_handler(self._handle_libretro_rumble)
        self.bridge.core_message_callback = self._bridge_core_message_callback
        # Register optional frontend progress hooks through the bridge's public
        # adapter; no core/native callback is redirected and libretro is unchanged.
        self.bridge.set_ui_busy_hooks(
            busy_callback=self._bridge_busy_callback,
            pulse_callback=self._bridge_busy_pulse_callback,
        )
        self.is_rom_loaded = False
        self._video_aspect_token = None
        self._launch_region_override = None
        self._sram_timer = QTimer(self)
        self._sram_timer.setInterval(15000)
        self._sram_timer.timeout.connect(self._autosave_battery_memory)
        self._sram_timer.start()
        # Do not install the application-wide event filter until the complete
        # Qt UI exists. Qt may synchronously deliver startup events while the
        # constructor is still building widgets, and eventFilter() depends on
        # self.pages/self.game_menu_open. The previous ordering caused:
        # AttributeError: MainWindow has no attribute 'pages'.
        self.game_menu_open = False
        self.selected_state_slot = 1
        # Windows Explorer/OLE drag-and-drop must be released immediately.
        # Heavy archive probing/extraction and ROM loading are queued only
        # after dropEvent returns, so BlackBoxEmu never holds the shell's
        # drag session while processing a dropped game.
        self._drop_queue = []
        self._drop_processing = False
        self._drop_retry_scheduled = False
        # Archive content is extracted to short-lived temporary storage.
        # The active temp directory is retained only while the loaded game
        # may still need its extracted files (especially Sega CD multi-file
        # content), then removed on the next successful ROM load or shutdown.
        self._archive_temp_for_path = {}
        self._archive_member_for_path = {}
        self._active_archive_temp_dir = None
        self._cleanup_stale_archive_temps()

        # Семантическая раскладка Mega Drive -> libretro IDs.
        # Сохраняем существующее соответствие кнопок, чтобы текущая игра
        # не изменила поведение после включения настроек.
        self.retro_action_ids = {
            "A": 1, "B": 0, "C": 8, "X": 9, "Y": 10, "Z": 11,
            "L": 10, "R": 11, "SELECT": 2, "MODE": 2, "START": 3,
            "UP": 4, "DOWN": 5, "LEFT": 6, "RIGHT": 7,
        }
        self._standard_retro_action_ids = {
            # Standard libretro JOYPAD ids used by bsnes.
            "B": 0, "A": 1, "SELECT": 2, "START": 3,
            "UP": 4, "DOWN": 5, "LEFT": 6, "RIGHT": 7,
            "Y": 8, "X": 9, "L": 10, "R": 11,
            # Legacy Genesis-only labels remain harmless aliases for bsnes.
            "C": 8, "Z": 11, "MODE": 2,
        }
        self.keyboard_bindings = {0: {}, 1: {}}
        self.controller_bindings = {0: {}, 1: {}}
        self._libretro_last_mouse_pos = None
        self._libretro_mouse_buttons = 0
        # Track each physical keyboard source with the exact libretro ID it
        # pressed. A later key-up must release that ID even after core/profile
        # settings have changed in the meantime.
        self._keyboard_held_inputs = {0: {}, 1: {}}
        self._controller_runtime_engine = "genesis"
        # Track physical sources independently so LB/LT (and RB/RT) can safely
        # drive one libretro button without releasing it while its twin is held.
        self._controller_held_inputs = {0: {}, 1: {}}
        # Controller buttons used to operate a GUI page/menu stay consumed
        # until their physical release, even if that press closes the GUI and
        # returns to gameplay before SDL's live-state reconciliation runs.
        self._controller_ui_consumed_tokens = set()
        self.controllers = {}
        self._controller_instance_to_slot = {}
        # SDL may omit the GUIDE button edge on some Xbox One S/Windows driver
        # combinations. Track both event and polled edges so the shell menu can
        # still open without double-toggling when both delivery paths work.
        self._controller_guide_button_states = {}
        self._controller_guide_poll_last_at = 0.0
        self.stick_states = {}
        # Per-player/per-axis active controller tokens used for reliable
        # remapping and runtime bindings of triggers/right stick directions.
        self.controller_axis_states = {}
        self.AXIS_DEADZONE = 12000
        self.STICK_SENSITIVITY = 100
        self.TRIGGER_THRESHOLD = 16000
        self.controller_status_visible = True
        self.fps_visible = False
        self._fps_frames = 0
        self._fps_last_time = time.perf_counter()
        self._fps_value = 0.0
        self._fps_frame_last_at = None
        self._fps_frame_ms_sum = 0.0
        self._fps_frame_ms_count = 0
        self._fps_frame_ms_max = 0.0
        self._fps_update_timer = None
        self._target_fps = 59.92
        self.frame_pacing_mode = "Автоматически"
        self.audio_video_sync = True
        self._av_sync_integrator = 0.0
        # Runtime audio configuration is applied once at startup and only when
        # an actual audio setting changes. Shader selection/parameter changes
        # should never reopen waveOut or reset the audio device.
        self._last_audio_runtime_signature = None
        self._closing = False
        self._shutdown_requested = False
        self._library_config_writer = LibraryConfigSaveQueue()
        self._state_worker = None
        self._state_operation_pending = False
        self._state_resume_after_operation = False
        self.init_sdl2()
        self.init_ui()
        self.init_timer()
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

    def init_sdl2(self):
        """Инициализация SDL2 и первичное обнаружение геймпадов.

        Внутренние слоты self.controllers используют логические номера игроков
        (0/1), а не SDL device index. Индекс устройства может измениться после
        переподключения в другой USB-порт, поэтому хранить его как ключ
        ненадёжно.

        SDL2 disables its Xbox HIDAPI driver by default on Windows. Enable it
        before SDL_Init so Xbox One S/Bluetooth Guide input can be surfaced;
        correlate with XInput where available for better Guide-button support.
        """
        set_hint = getattr(sdl2, "SDL_SetHint", None)
        if callable(set_hint):
            for hint_name in (
                "SDL_JOYSTICK_HIDAPI_XBOX",
                "SDL_JOYSTICK_HIDAPI_XBOX_ONE",
                "SDL_JOYSTICK_RAWINPUT_CORRELATE_XINPUT",
            ):
                try:
                    # SDL hints must be set before joystick/controller init.
                    set_hint(hint_name.encode("ascii"), b"1")
                except Exception as exc:
                    print(f"[SDL2] controller hint {hint_name} could not be set: {exc!r}")
        rc = sdl2.SDL_Init(sdl2.SDL_INIT_GAMECONTROLLER | sdl2.SDL_INIT_JOYSTICK)
        if rc != 0:
            print(f"[SDL2] SDL_Init failed: {sdl2.SDL_GetError().decode(errors='replace')}")
            return
        # SDL_PollEvent pumps SDL's event loop and refreshes controller state
        # when controller events are enabled. Make that contract explicit once
        # at startup instead of manually updating controller state during every
        # adaptive timer wake-up.
        try:
            event_state = getattr(sdl2, "SDL_GameControllerEventState", None)
            if callable(event_state):
                event_state(getattr(sdl2, "SDL_ENABLE", 1))
        except Exception as exc:
            print(f"[SDL2] controller event-state setup warning: {exc!r}")
        self._reconcile_controllers()
        # Wireless controllers can become visible shortly after SDL_Init returns.
        # Keep a low-frequency reconciliation as a fallback for a missed/delayed
        # SDL device-added event; already-open instances are skipped by ID below.
        timer = getattr(self, "_controller_rescan_timer", None)
        if timer is None:
            timer = QTimer(self)
            timer.setInterval(1000)
            timer.timeout.connect(self._reconcile_controllers)
            self._controller_rescan_timer = timer
        if not timer.isActive():
            timer.start()

    def _controller_name(self, controller):
        """Return the real SDL backend/controller name without guessing a brand."""
        try:
            raw = sdl2.SDL_GameControllerName(controller)
            if raw:
                name = raw.decode('utf-8', errors='replace').strip()
                if name:
                    return " ".join(name.split())
        except Exception as exc:
            print(f"[SDL2] controller game-name error: {exc!r}")
        try:
            joy = sdl2.SDL_GameControllerGetJoystick(controller)
            if joy:
                raw = sdl2.SDL_JoystickName(joy)
                if raw:
                    name = raw.decode('utf-8', errors='replace').strip()
                    if name:
                        return name
        except Exception as exc:
            print(f"[SDL2] controller joystick-name error: {exc!r}")
        try:
            err = sdl2.SDL_GetError()
            if isinstance(err, bytes):
                err = err.decode("utf-8", errors="replace")
            err = str(err or "").strip()
            if err:
                print(f"[SDL2] controller name unresolved: SDL_GetError={err}")
        except Exception:
            pass
        return "Unknown"

    def _controller_display_name(self, controller):
        """Display the actual SDL2 name, removing only the generic word 'Controller'."""
        name = self._controller_name(controller)
        if not name:
            return "Unknown"
        display = re.sub(r"(?i)(?<![A-Za-z0-9])controller(?![A-Za-z0-9])", " ", name)
        display = " ".join(display.split()).strip(" -_:()[]")
        return display or name

    def _controller_instance_id(self, controller):
        try:
            joy = sdl2.SDL_GameControllerGetJoystick(controller)
            if joy:
                return int(sdl2.SDL_JoystickInstanceID(joy))
        except Exception:
            pass
        return None

    def _find_free_controller_slot(self):
        for slot in range(16):
            if slot not in self.controllers:
                return slot
        return None

    @staticmethod
    def _sdl_uint16(function, controller):
        if not callable(function):
            return 0
        try:
            return int(function(controller)) & 0xFFFF
        except Exception:
            return 0

    def _controller_mapping_text(self, controller):
        fn = getattr(sdl2, "SDL_GameControllerMapping", None)
        if not callable(fn):
            return ""
        raw = None
        try:
            raw = fn(controller)
            if isinstance(raw, bytes):
                return raw.decode("utf-8", errors="replace")
            if isinstance(raw, str):
                return raw
            value = getattr(raw, "value", None)
            if isinstance(value, bytes):
                return value.decode("utf-8", errors="replace")
            if raw:
                return ctypes.string_at(raw).decode("utf-8", errors="replace")
        except Exception:
            return ""
        finally:
            # PySDL2 versions returning a raw pointer require SDL_free; bindings
            # returning bytes already manage conversion and must not be freed here.
            if raw is not None and not isinstance(raw, (bytes, str)) and not isinstance(getattr(raw, "value", None), bytes):
                free = getattr(sdl2, "SDL_free", None)
                if callable(free):
                    try:
                        free(raw)
                    except Exception:
                        pass
        return ""

    def _controller_metadata_for_handle(self, controller, cache=True):
        if not controller:
            return {}
        instance_id = self._controller_instance_id(controller)
        key = instance_id if instance_id is not None else id(controller)
        existing = getattr(self, "_controller_metadata", {}).get(key)
        if existing is not None:
            return existing
        vendor = self._sdl_uint16(getattr(sdl2, "SDL_GameControllerGetVendor", None), controller)
        product = self._sdl_uint16(getattr(sdl2, "SDL_GameControllerGetProduct", None), controller)
        joy = None
        try:
            joy = sdl2.SDL_GameControllerGetJoystick(controller)
        except Exception:
            pass
        if joy is not None:
            if not vendor:
                vendor = self._sdl_uint16(getattr(sdl2, "SDL_JoystickGetVendor", None), joy)
            if not product:
                product = self._sdl_uint16(getattr(sdl2, "SDL_JoystickGetProduct", None), joy)
        mapping = self._controller_mapping_text(controller)
        metadata = identify_controller(vendor, product, self._controller_name(controller))
        metadata["mapping"] = mapping
        metadata["mapping_uses_physical_labels"] = mapping_uses_physical_labels(mapping)
        if cache:
            self._controller_metadata[key] = metadata
        return metadata

    def _rumble_controller(self, slot, duration_ms=90, intensity=0x3800):
        """Optional immediate SDL2 rumble controlled by Settings > Controls."""
        panel = getattr(self, "settings_panel", None)
        settings = getattr(panel, "data", {}) if panel is not None else {}
        enabled_widget = getattr(panel, "rumble_enabled", None)
        strength_widget = getattr(panel, "rumble_strength", None)
        duration_widget = getattr(panel, "rumble_duration", None)
        try:
            enabled = bool(enabled_widget.isChecked()) if enabled_widget is not None else bool(settings.get("rumble_enabled", False))
        except Exception:
            enabled = bool(settings.get("rumble_enabled", False))
        if not enabled:
            return False
        try:
            strength_pct = int(strength_widget.value()) if strength_widget is not None else int(settings.get("rumble_strength_pct", 80))
        except (TypeError, ValueError, OverflowError):
            strength_pct = 80
        try:
            configured_duration = int(duration_widget.value()) if duration_widget is not None else int(settings.get("rumble_duration_ms", 180))
        except (TypeError, ValueError, OverflowError):
            configured_duration = 180
        strength_pct = max(10, min(100, strength_pct))
        duration_ms = max(40, min(500, configured_duration))
        try:
            slot = int(slot)
        except (TypeError, ValueError):
            return False
        controller = getattr(self, "controllers", {}).get(slot)
        if not controller:
            return False
        rumble = getattr(sdl2, "SDL_GameControllerRumble", None)
        if callable(rumble):
            has_rumble = getattr(sdl2, "SDL_GameControllerHasRumble", None)
            if callable(has_rumble):
                try:
                    if not bool(has_rumble(controller)):
                        return False
                except Exception:
                    pass
            try:
                motor_strength = int(round(65535 * strength_pct / 100.0))
                low_strength = int(round(motor_strength * 0.72))
                rc = int(rumble(controller, motor_strength, low_strength, duration_ms))
                if rc == 0:
                    return True
                metadata = self._controller_metadata_for_handle(controller)
                key = metadata.get("key", "unknown")
                if key not in self._rumble_unavailable_ids:
                    self._rumble_unavailable_ids.add(key)
                    print(f"[SDL2] Rumble unavailable for {metadata.get('name', 'controller')} ({key})")
                return False
            except Exception as exc:
                print(f"[SDL2] Rumble request ignored: {exc!r}")
                return False
        # Compatibility fallback for PySDL2 builds without the controller API.
        try:
            joy = sdl2.SDL_GameControllerGetJoystick(controller)
            joystick_rumble = getattr(sdl2, "SDL_JoystickRumble", None)
            if joy and callable(joystick_rumble):
                motor_strength = int(round(65535 * strength_pct / 100.0))
                low_strength = int(round(motor_strength * 0.72))
                return int(joystick_rumble(joy, motor_strength, low_strength, duration_ms)) == 0
        except Exception:
            pass
        return False

    def _rumble_all_controllers(self, duration_ms=90, intensity=0x3800):
        vibrated = False
        for slot in sorted(getattr(self, "controllers", {})):
            vibrated = self._rumble_controller(slot, duration_ms=duration_ms, intensity=intensity) or vibrated
        return vibrated

    def _show_state_error(self, message):
        """Use the new toast for save-state errors, never the legacy fullscreen banner."""
        message = str(message or "").strip()
        if not message:
            return False
        self.set_status("error", message, 8000, toast=True)
        return True

    def _open_controller_device(self, device_index):
        """Open a newly visible SDL game-controller device into a logical player slot.

        SDL's device index is deliberately not stored as the controller key because
        Windows/USB replug can change it. We store by logical player slot and match
        removals by SDL instance ID.
        """
        try:
            device_index = int(device_index)
        except Exception:
            return None
        if device_index < 0 or device_index >= sdl2.SDL_NumJoysticks():
            return None
        try:
            if not sdl2.SDL_IsGameController(device_index):
                return None
        except Exception:
            return None

        slot = self._find_free_controller_slot()
        if slot is None:
            return None

        ctrl = sdl2.SDL_GameControllerOpen(device_index)
        if not ctrl:
            return None

        # Open the device first, then identify it by SDL instance ID. This avoids
        # relying on the unstable USB/SDL device index after a replug.
        instance_id = self._controller_instance_id(ctrl)
        for existing in self.controllers.values():
            if instance_id is not None and self._controller_instance_id(existing) == instance_id:
                sdl2.SDL_GameControllerClose(ctrl)
                return None

        self.controllers[slot] = ctrl
        if instance_id is not None:
            self._controller_instance_to_slot[instance_id] = slot
        self.stick_states.pop(slot, None)
        metadata = self._controller_metadata_for_handle(ctrl)
        name = self._controller_name(ctrl)
        identity = metadata.get("key", "unknown")
        layout = metadata.get("layout", "SDL-standard")
        print(f"[SDL2] Подключен геймпад игрока {slot + 1}: {name} (instance={instance_id}, VID:PID={identity}, layout={layout})")
        self._refresh_controller_display()
        return slot

    def _compact_controller_slots(self):
        """Compact active controllers into logical Libretro ports 0-15.

        SDL device indices/instance IDs stay attached to their existing handles,
        but the logical player slot must follow the currently connected order.
        This is required when player 1 is removed: the remaining physical pad
        becomes player 1 immediately and therefore keeps the primary bindings.
        """
        if not self.controllers:
            self.stick_states.clear()
            self.controller_axis_states.clear()
            return

        ordered = [ctrl for _, ctrl in sorted(self.controllers.items())]
        self.controllers = {slot: ctrl for slot, ctrl in enumerate(ordered[:16])}

        self._controller_instance_to_slot = {}
        for slot, ctrl in self.controllers.items():
            try:
                instance_id = self._controller_instance_id(ctrl)
                if instance_id is not None:
                    self._controller_instance_to_slot[instance_id] = slot
            except Exception:
                continue

        # A slot change starts with neutral stick state. SDL will provide fresh
        # axis events for the newly assigned logical player instead of carrying
        # the previous player's edge-triggered state into the new slot.
        self.stick_states.clear()
        self.controller_axis_states.clear()


    def _remove_controller_instance(self, instance_id):
        try:
            instance_id = int(instance_id)
        except Exception:
            return False
        for slot, ctrl in list(self.controllers.items()):
            if self._controller_instance_id(ctrl) == instance_id:
                # State is keyed by logical slot. When player 1 disconnects,
                # player 2 may be compacted into slot 0, so release both old
                # slots before the mapping changes.
                # Only ports at/after the removed slot are reindexed by compaction.
                # Removing the final controller must not disturb earlier ports.
                affected_players = tuple(player for player in sorted(self.controllers) if player >= slot)
                self._release_controller_inputs(affected_players)
                # UI-consumed tokens are keyed by logical player, not by the
                # physical SDL instance. On disconnect those slots may be
                # reassigned, and no BUTTONUP event is guaranteed for the
                # removed device. Drop pending UI quarantines for every slot
                # that is being reset/reindexed so they cannot eat a fresh
                # press from a replacement controller.
                pending_ui_tokens = getattr(self, "_controller_ui_consumed_tokens", None)
                if isinstance(pending_ui_tokens, set):
                    pending_ui_tokens.difference_update({
                        item for item in pending_ui_tokens
                        if isinstance(item, tuple)
                        and len(item) == 2
                        and item[0] in affected_players
                    })
                sdl2.SDL_GameControllerClose(ctrl)
                del self.controllers[slot]
                self.stick_states.pop(slot, None)
                self.controller_axis_states.pop(slot, None)
                self._controller_instance_to_slot.pop(instance_id, None)
                getattr(self, "_controller_guide_button_states", {}).pop(instance_id, None)
                getattr(self, "_controller_metadata", {}).pop(instance_id, None)
                old_player = slot + 1
                self._compact_controller_slots()
                print(f"[SDL2] Отключен геймпад игрока {old_player} (instance={instance_id})")
                self._refresh_controller_display()
                return True
        return False

    def _reconcile_controllers(self):
        """Reconcile SDL's current device inventory with our open handles.

        SDL_PumpEvents is intentionally called here as well as from the ordinary
        event-polling path. The one-second wireless fallback must refresh SDL's
        view of Windows device changes even when the render/input timer is paused.
        Device-added event indices are transient, so discovery always enumerates
        the current inventory and matches stable instance IDs instead.
        """
        # SDL only refreshes its event queue/device state when events are pumped.
        # This timer runs on the Qt/main thread, where SDL requires the pump.
        pump_events = getattr(sdl2, "SDL_PumpEvents", None)
        if callable(pump_events):
            try:
                pump_events()
            except Exception as exc:
                print(f"[SDL2] Event-pump warning during controller rescan: {exc!r}")

        try:
            count = int(sdl2.SDL_NumJoysticks())
        except Exception:
            count = None

        get_device_iid = getattr(sdl2, "SDL_JoystickGetDeviceInstanceID", None)
        current_ids = set()
        device_records = []
        # An empty inventory is a valid, fully-known state. If SDL cannot report
        # every instance ID, however, do not close otherwise healthy handles based
        # on an incomplete snapshot. Device paths/VID/PID are collected once here
        # so the discovery loop does not repeatedly query the same C API.
        inventory_complete = count == 0
        if count is not None and count > 0:
            inventory_complete = callable(get_device_iid)
            for device_index in range(count):
                device_iid = None
                if callable(get_device_iid):
                    try:
                        device_iid = int(get_device_iid(device_index))
                    except Exception:
                        inventory_complete = False
                    if device_iid is not None and device_iid < 0:
                        inventory_complete = False
                    elif device_iid is not None:
                        current_ids.add(device_iid)
                record = self._controller_device_descriptor(device_index, device_iid)
                device_records.append(record)

        pathless_duplicate_ids = (
            find_pathless_xbox_duplicate_ids(device_records)
            if inventory_complete else set()
        )
        if pathless_duplicate_ids:
            reported = getattr(self, "_reported_controller_duplicate_ids", None)
            if reported is None:
                reported = set()
                self._reported_controller_duplicate_ids = reported
            by_id = {item.get("instance_id"): item for item in device_records}
            for duplicate_id in sorted(pathless_duplicate_ids - reported):
                item = by_id.get(duplicate_id, {})
                print(
                    "[SDL2] Ignoring duplicate Xbox interface: "
                    f"instance={duplicate_id}, "
                    f"VID:PID={int(item.get('vendor_id', 0)):04X}:"
                    f"{int(item.get('product_id', 0)):04X}; "
                    "pathless SDL entry has a matching physical device path"
                )
                reported.add(duplicate_id)

        # Remove detached handles first. The inventory comparison also catches
        # stale Bluetooth/XInput handles on drivers that briefly keep reporting
        # SDL_GameControllerGetAttached=True after the OS has dropped the device.
        for _slot, ctrl in list(self.controllers.items()):
            try:
                attached = bool(sdl2.SDL_GameControllerGetAttached(ctrl))
            except Exception:
                attached = True
            iid = self._controller_instance_id(ctrl)
            if iid is not None and iid in pathless_duplicate_ids:
                self._remove_controller_instance(iid)
                continue
            stale_in_inventory = (
                inventory_complete and iid is not None and iid not in current_ids
            )
            if not attached or stale_in_inventory:
                if iid is not None:
                    self._remove_controller_instance(iid)

        # If SDL inventory could not be queried this tick, keep active controllers
        # intact and retry on the next timer tick rather than making guesses.
        if count is None:
            return

        # All sixteen Libretro input ports are represented by logical player slots.
        if self._find_free_controller_slot() is None:
            return

        # Reconcile by stable SDL instance ID, not the enumerated device index.
        # This detects devices that became visible after SDL_Init or whose add
        # event was missed while the window/input timer was paused.
        known_ids = set(self._controller_instance_to_slot)
        for record in device_records:
            device_index = int(record["device_index"])
            device_iid = record.get("instance_id")
            if device_iid in pathless_duplicate_ids:
                continue
            if self._find_free_controller_slot() is None:
                break
            if device_iid is not None and device_iid >= 0 and device_iid in known_ids:
                continue
            slot = self._open_controller_device(device_index)
            if slot is not None:
                iid = self._controller_instance_id(self.controllers[slot])
                if iid is not None:
                    known_ids.add(iid)

    def _refresh_controller_display(self):
        """Refresh controller connections in the status bar, never over game video."""
        refresh = getattr(self, "_refresh_status_context", None)
        if callable(refresh):
            refresh()

    def _set_controller_status_visible(self, visible):
        """Show or hide the persistent Player 1/Player 2 status-bar badges."""
        self.controller_status_visible = bool(visible)
        bar = getattr(self, "status_bar", None)
        if bar is not None:
            bar.set_controller_indicators_enabled(self.controller_status_visible)
        refresh = getattr(self, "_refresh_status_context", None)
        if callable(refresh):
            refresh()

    def _set_fps_visible(self, visible):
        visible = bool(visible)
        self.fps_visible = visible
        self._fps_frames = 0
        self._fps_value = 0.0
        self._fps_last_time = time.perf_counter()
        self._fps_frame_last_at = None
        self._fps_frame_ms_sum = 0.0
        self._fps_frame_ms_count = 0
        self._fps_frame_ms_max = 0.0

        timer = getattr(self, "_fps_update_timer", None)
        status_bar = getattr(self, "status_bar", None)
        if status_bar is not None:
            status_bar.set_fps_visible(visible)
        if visible:
            if timer is not None and not timer.isActive():
                timer.start(500)
        else:
            if timer is not None and timer.isActive():
                timer.stop()


    def _controller_player_index_for_event(self, instance_id):
        """Resolve SDL instance ID to the exact logical player slot.

        Do not silently route an unknown controller event to Player 1. A
        temporary SDL event/order mismatch must never make one of two connected
        pads appear to control the wrong port.
        """
        try:
            iid = int(instance_id)
        except (TypeError, ValueError):
            return None

        slot = self._controller_instance_to_slot.get(iid)
        if slot is not None and slot in self.controllers:
            return slot

        for p_idx, ctrl in self.controllers.items():
            try:
                joy = sdl2.SDL_GameControllerGetJoystick(ctrl)
                if joy and int(sdl2.SDL_JoystickInstanceID(joy)) == iid:
                    self._controller_instance_to_slot[iid] = p_idx
                    return p_idx
            except Exception:
                continue
        return None

    def _mark_controller_ui_token_consumed(self, player, token):
        """Keep a GUI-owned controller press from leaking into gameplay.

        The token is quarantined until its physical release, because a GUI
        action can change the active page to gameplay during the same SDL
        event-drain cycle.
        """
        if player is None or not token:
            return
        try:
            self._controller_ui_consumed_tokens.add((int(player), str(token)))
        except (AttributeError, TypeError, ValueError):
            pass

    def _consume_controller_ui_token_if_pending(self, player, token, is_pressed):
        """Consume a quarantined UI button through its corresponding release."""
        if player is None or not token:
            return False
        try:
            key = (int(player), str(token))
            pending = self._controller_ui_consumed_tokens
        except (AttributeError, TypeError, ValueError):
            return False
        if key not in pending:
            return False
        if not is_pressed:
            pending.discard(key)
        return True















    def _nav_button(self, text):
        b = QPushButton(text); b.setObjectName("NavBtn"); b.setFocusPolicy(Qt.NoFocus); return b

    def _open_settings_from_game(self, index):
        """Open Settings while keeping the emulation paused behind the settings UI."""
        if not self.is_rom_loaded:
            return
        self._release_all_input_states()
        # The pause state is separate from the visible pause overlay.
        # Hide the overlay, keep the frame loop paused, and let the Settings
        # page receive normal GUI/gamepad navigation events.
        self.game_paused = True
        self.settings_from_game = True
        self.game_menu_open = False
        self.game_menu.hide()
        self.switch_settings_tab(index)

    def switch_settings_tab(self, index):
        # Any entry into Settings from the live game must pause emulation first.
        # This covers both the left navigation panel and the in-game controller path.
        if self.is_rom_loaded and self.pages.currentIndex() == 0:
            self._release_all_input_states()
            self.game_paused = True
            self.settings_from_game = True
            self.game_menu_open = False
            if hasattr(self, "game_menu"):
                self._game_menu_fade.stop()
                self._game_menu_opacity.setOpacity(0.0)
                self.game_menu.hide()
        # Select the destination tab while the Settings page is still hidden.
        # Index -1 denotes the real Game settings page at tab 0; the existing
        # sidebar indexes 0..3 continue to address Video/Audio/Controls/Systems.
        self.settings_panel.tabs.setCurrentIndex(index + 1)
        self.pages.setCurrentIndex(3)
        # V1.1.6 refreshes only the active Settings tab here. If its cached
        # palette is already current this is a no-op; if the theme changed while
        # Settings was hidden, only this one page receives the new QSS.
        self._apply_active_settings_styles()
        self.gui_nav_index = 3 + index
        self._update_gui_selection()
        self.setFocus()

    def return_to_game_from_settings(self):
        """Leave Settings and resume the game deterministically."""
        if not getattr(self, "is_rom_loaded", False):
            return
        # The Game button can be activated from both the SettingsPanel tab row
        # and the main left navigation.  Do not require a Save click or another
        # round-trip through Settings before the emulation can resume.
        self._finish_return_to_game_from_settings()

    def _finish_return_to_game_from_settings(self):
        if getattr(self, "_closing", False):
            return

        # Complete the stacked-page transition before releasing the emulation pause.
        self.game_menu_open = False
        if hasattr(self, "game_menu"):
            self.game_menu.hide()
        self.pages.setCurrentIndex(0)
        self.gui_nav_index = 0
        self._update_gui_selection()

        self.game_paused = False
        self.settings_from_game = False
        self.saves_from_game = False

        # Always rebuild the frame deadline and explicitly arm the scheduler.
        # Settings changes may replace the video surface or otherwise disturb
        # the previous timer cadence; returning to the game must be sufficient
        # to resume without first saving settings.
        now = time.perf_counter()
        self._next_frame_time = now
        self._fps_frames = 0
        self._fps_last_time = now
        if hasattr(self, "render_timer"):
            self._arm_render_timer()

        if hasattr(self, "screen_label"):
            self.screen_label.setFocus(Qt.OtherFocusReason)
            self.screen_label.update()
        else:
            self.setFocus()

        # Page switches do not guarantee a resizeEvent for the video surface.
        # Re-anchor the optional FPS/controller overlays immediately after
        # returning from Settings so their positions do not wait for a later
        # fullscreen/resize event.
        self._update_video_overlays_position()

    # ---------------- Library ----------------

























    @contextmanager
    def _busy_indicator(self, message):
        self._begin_busy_indicator(message)
        try:
            yield
        finally:
            self._end_busy_indicator()

    def _begin_busy_indicator(self, message, display_mode="dialog"):
        label_text = str(message or ("Выполняется операция…" if self.current_lang == "RU" else "Working…"))
        requested_mode = "status" if str(display_mode).casefold() == "status" else "dialog"
        dialog = getattr(self, "_busy_dialog", None)
        if dialog is not None:
            self._busy_depth = int(getattr(self, "_busy_depth", 1)) + 1
            self._busy_label_stack.append(dialog.labelText())
            dialog.setLabelText(label_text)
            if getattr(self, "_busy_display_mode", "dialog") == "status":
                status_bar = getattr(self, "status_bar", None)
                if status_bar is not None:
                    status_bar.set_operation_progress_message(label_text)
            self._pump_busy_indicator(force=True)
            return
        # Keyboard and controller input must remain gated during a progress
        # operation even when its visual surface is the non-modal status bar.
        try:
            self._release_keyboard_inputs()
            self._release_controller_inputs()
        except Exception as exc:
            print(f"[Input] busy-indicator release warning: {exc!r}")
        for state in getattr(self, "stick_states", {}).values():
            if isinstance(state, dict):
                for direction in ("up", "down", "left", "right"):
                    state[direction] = False
        axis_states = getattr(self, "controller_axis_states", None)
        if hasattr(axis_states, "clear"):
            axis_states.clear()

        dialog = BusyProgressDialog(self, label_text, getattr(self, "current_theme", "TEAL"), getattr(self, "current_lang", "RU"))
        self._busy_dialog = dialog
        self._busy_display_mode = requested_mode
        self._busy_depth = 1
        self._busy_label_stack = []
        self._busy_started_at = time.monotonic()
        self._busy_show_at = self._busy_started_at + 0.14
        self._busy_next_pulse = 0.0
        self._busy_progress_value = 0
        self._busy_progress_determinate = False
        frame = self.frameGeometry()
        dialog.move(frame.center() - dialog.rect().center())
        if requested_mode == "status":
            status_bar = getattr(self, "status_bar", None)
            if status_bar is not None:
                status_bar.begin_operation_progress(label_text, 0, visible=False)
        # Defer the visual surface briefly so short operations do not flash.
        self._pump_busy_indicator(force=True)

    def _set_busy_progress(self, value, determinate=True, process_events=True):
        """Обновить прогресс в текущей поверхности, не вызывая вложенные события при завершении потока."""
        dialog = getattr(self, "_busy_dialog", None)
        if dialog is None:
            return
        try:
            number = max(0, min(99, int(value)))
        except (TypeError, ValueError, OverflowError):
            return
        if determinate:
            self._busy_progress_determinate = True
        if number == int(getattr(self, "_busy_progress_value", -1)):
            return
        self._busy_progress_value = number
        dialog.setValue(number)
        if getattr(self, "_busy_display_mode", "dialog") == "status":
            status_bar = getattr(self, "status_bar", None)
            if status_bar is not None:
                status_bar.set_operation_progress(number, determinate=determinate)
        self._pump_busy_indicator(force=True, process_events=process_events)

    def _end_busy_indicator(self, process_events=True):
        dialog = getattr(self, "_busy_dialog", None)
        if dialog is None:
            self._busy_depth = 0
            status_bar = getattr(self, "status_bar", None)
            if status_bar is not None:
                status_bar.end_operation_progress()
            self._busy_display_mode = "dialog"
            return
        self._busy_depth = max(0, int(getattr(self, "_busy_depth", 1)) - 1)
        if self._busy_depth > 0:
            if self._busy_label_stack:
                previous = self._busy_label_stack.pop()
                dialog.setLabelText(previous)
                if getattr(self, "_busy_display_mode", "dialog") == "status":
                    status_bar = getattr(self, "status_bar", None)
                    if status_bar is not None:
                        status_bar.set_operation_progress_message(previous)
            return
        try:
            dialog.setValue(100)
            if getattr(self, "_busy_display_mode", "dialog") == "status":
                status_bar = getattr(self, "status_bar", None)
                if status_bar is not None:
                    status_bar.set_operation_progress(100, determinate=True)
            if process_events:
                QApplication.processEvents(QEventLoop.ExcludeUserInputEvents, 12)
        except (RuntimeError, TypeError):
            pass
        if getattr(self, "_busy_display_mode", "dialog") == "status":
            status_bar = getattr(self, "status_bar", None)
            if status_bar is not None:
                status_bar.end_operation_progress()
        self._busy_dialog = None
        self._busy_display_mode = "dialog"
        self._busy_label_stack = []
        self._busy_progress_determinate = False
        try:
            dialog.hide()
            dialog.deleteLater()
        except RuntimeError:
            pass

    def _bridge_busy_callback(self, active, message=""):
        """Передать запрос занятости от моста в поток Qt до обращения к виджетам."""
        active = bool(active)
        message = str(message or "")
        if QThread.currentThread() != self.thread():
            self._bridge_busy_requested.emit(active, message)
            return
        self._apply_bridge_busy_callback(active, message)

    def _apply_bridge_busy_callback(self, active, message=""):
        if active:
            self._begin_busy_indicator(message or ("Подготовка BIOS Sega CD…" if self.current_lang == "RU" else "Preparing Sega CD BIOS…"))
        else:
            self._end_busy_indicator(process_events=False)

    def _bridge_busy_pulse_callback(self):
        if QThread.currentThread() != self.thread():
            self._bridge_pulse_requested.emit()
            return
        self._apply_bridge_busy_pulse()

    def _apply_bridge_busy_pulse(self):
        self._pump_busy_indicator(force=False, process_events=False)

    def _bridge_core_message_callback(self, message, frames=0):
        """Queue libretro SET_MESSAGE notifications onto the Qt GUI thread."""
        try:
            self._bridge_core_message_requested.emit(str(message or ""), max(0, int(frames)))
        except (RuntimeError, TypeError, ValueError):
            pass

    def _apply_bridge_core_message(self, message, frames=0):
        """Display a core-provided notification using its requested frame lifetime."""
        message = str(message or "").strip()
        if not message:
            return
        self._show_toast(message, duration_ms=2100 if int(frames) <= 0 else max(1200, min(8000, int(int(frames) * (1000.0 / 60.0)))))

    def _pump_busy_indicator(self, force=False, process_events=True):
        """Refresh the status-bar lane or the legacy modal card, depending on operation mode."""
        dialog = getattr(self, "_busy_dialog", None)
        if dialog is None:
            return
        now = time.monotonic()
        if not force and now < float(getattr(self, "_busy_next_pulse", 0.0)):
            return
        self._busy_next_pulse = now + 0.06
        status_mode = getattr(self, "_busy_display_mode", "dialog") == "status"
        if status_mode:
            status_bar = getattr(self, "status_bar", None)
            if status_bar is not None and now >= float(getattr(self, "_busy_show_at", now)):
                status_bar.show_operation_progress()
        elif not dialog.isVisible() and now >= float(getattr(self, "_busy_show_at", now)):
            frame = self.frameGeometry()
            dialog.move(frame.center() - dialog.rect().center())
            dialog.show()
            dialog.update()
        if not bool(getattr(self, "_busy_progress_determinate", False)):
            elapsed = max(0.0, now - float(getattr(self, "_busy_started_at", now)))
            # If the byte/file total is unknown, show a monotonic estimate below
            # completion until the worker returns. Library scanning has a distinct
            # archive-index phase (50–88%), so keep this estimate below that phase.
            ceiling = 49 if bool(getattr(self, "_library_scan_busy", False)) else 94
            estimate = min(ceiling, int((ceiling + 1.0) * (1.0 - (2.718281828 ** (-elapsed / 3.0)))))
            if estimate > int(getattr(self, "_busy_progress_value", 0)):
                self._busy_progress_value = estimate
                try:
                    dialog.setValue(estimate)
                    if status_mode:
                        status_bar = getattr(self, "status_bar", None)
                        if status_bar is not None:
                            status_bar.set_operation_progress(estimate, determinate=True)
                except RuntimeError:
                    return
        if process_events:
            try:
                QApplication.processEvents(QEventLoop.ExcludeUserInputEvents, 20)
            except TypeError:
                QApplication.processEvents(QEventLoop.ExcludeUserInputEvents)
            except RuntimeError:
                pass

    def _position_toast(self):
        """Anchor the toast to the top-right in both windowed and fullscreen modes."""
        label = getattr(self, "_toast_label", None)
        if label is None:
            return
        # Position even while hidden: _show_toast calls this before showing the label.
        label.adjustSize()
        bounds = self.contentsRect()
        right_margin = 20
        x = max(8, bounds.right() - label.width() - right_margin + 1)
        y = max(8, bounds.top() + 20)
        label.move(x, y)

    def _show_toast(self, message, duration_ms=2100):
        """Show transient action feedback without replacing the persistent status line."""
        label = getattr(self, "_toast_label", None)
        effect = getattr(self, "_toast_effect", None)
        animation = getattr(self, "_toast_animation", None)
        timer = getattr(self, "_toast_timer", None)
        message = str(message or "").strip()
        if label is None or effect is None or animation is None or timer is None or not message:
            return False
        self._hide_fullscreen_status()
        animation.stop()
        timer.stop()
        self._toast_fading_out = False
        label.setFont(self.status_label.font() if hasattr(self, "status_label") else self.font())
        label.setWordWrap(True)
        available = max(180, min(620, int(self.width() * 0.82)))
        text_width = max(140, available - 28)
        metrics = QFontMetrics(label.font())
        max_text_height = metrics.lineSpacing() * 2
        wrap_flags = Qt.TextWordWrap | Qt.TextWrapAnywhere

        # Prefer two readable lines; if the message is still too long, trim
        # only the tail and use an ellipsis instead of overflowing the toast.
        def fits_two_lines(candidate):
            rect = metrics.boundingRect(QRect(0, 0, text_width, max_text_height), wrap_flags, candidate)
            return rect.height() <= max_text_height

        text = message
        if not fits_two_lines(text):
            low, high = 0, len(message)
            while low < high:
                middle = (low + high + 1) // 2
                candidate = message[:middle].rstrip() + "…"
                if fits_two_lines(candidate):
                    low = middle
                else:
                    high = middle - 1
            text = (message[:low].rstrip() + "…") if low else metrics.elidedText(message, Qt.ElideRight, text_width)
        label.setText(text)
        label.setMinimumWidth(0)
        label.setMaximumWidth(available)
        label.adjustSize()
        theme = str(getattr(self, "current_theme", "TEAL"))
        palettes = {
            "TEAL": ("#102D30", "#2BC6B8", "#F0FFFD"),
            "GRAPHITE": ("#242A33", "#8295AC", "#F2F4F8"),
            "STEEL_AQUA": ("#15303B", "#55C6D8", "#F1FCFF"),
        }
        background, border, foreground = palettes.get(theme, palettes["TEAL"])
        label.setStyleSheet(
            f"QLabel#BlackBoxToast {{ background-color: {background}; color: {foreground}; "
            f"border: 1px solid {border}; border-radius: 7px; padding: 7px 14px; }}"
        )
        label.adjustSize()
        self._position_toast()
        effect.setOpacity(0.0)
        label.show()
        self._position_toast()
        label.raise_()
        animation.setDuration(105)
        animation.setStartValue(0.0)
        animation.setEndValue(1.0)
        animation.start()
        timer.start(max(600, int(duration_ms)))
        return True

    def _fade_toast_out(self):
        label = getattr(self, "_toast_label", None)
        effect = getattr(self, "_toast_effect", None)
        animation = getattr(self, "_toast_animation", None)
        if label is None or effect is None or animation is None or not label.isVisible():
            return
        animation.stop()
        self._toast_fading_out = True
        animation.setDuration(110)
        animation.setStartValue(float(effect.opacity()))
        animation.setEndValue(0.0)
        animation.start()

    def _finish_toast_animation(self):
        if getattr(self, "_toast_fading_out", False):
            label = getattr(self, "_toast_label", None)
            if label is not None:
                label.hide()
            self._toast_fading_out = False
















    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._apply_saves_page_presentation()
        self.position_game_menu()
        self._position_disk_control()
        self._update_video_overlays_position()
        self._refresh_save_slot_labels_layout()
        self._position_toast()
        QTimer.singleShot(0, self._position_toast)

    def position_game_menu(self):
        if not hasattr(self, "game_menu"):
            return
        # Only the in-game pause menu is compact in ordinary windowed mode.
        # The main application window stays at its original 900x550 size.
        # Both standard fullscreen and immersive game-only fullscreen keep
        # the original pause-menu geometry and typography.
        fullscreen = bool(self.isFullScreen() or getattr(self, "immersive_fullscreen", False))
        compact_windowed = not fullscreen
        previous_compact = self.game_menu.property("compactWindowed")
        if previous_compact is None or bool(previous_compact) != compact_windowed:
            self.game_menu.setProperty("compactWindowed", compact_windowed)
            layout = self.game_menu.layout()
            if layout is not None:
                # Windowed mode uses 90% of the stable V1.1.0 menu metrics.
                margin = 13 if compact_windowed else 14
                spacing = 5 if compact_windowed else 6
                layout.setContentsMargins(margin, margin, margin, margin)
                layout.setSpacing(spacing)
            for button in getattr(self, "game_menu_buttons", ()):
                if compact_windowed:
                    button.setMinimumHeight(31)
                    button.setMaximumHeight(32)
                else:
                    button.setMinimumHeight(29)
                    button.setMaximumHeight(33)
            # A dynamic-property change affects selectors on child widgets too;
            # repolish the menu subtree so all themes immediately use the right
            # metrics when crossing between windowed and fullscreen modes.
            widgets = [self.game_menu]
            title = getattr(self, "menu_title", None)
            if title is not None:
                widgets.append(title)
            widgets.extend(getattr(self, "game_menu_buttons", ()))
            for widget in widgets:
                style = widget.style()
                style.unpolish(widget)
                style.polish(widget)
                widget.update()
        # Windowed mode is scaled to 90% of the original V1.1.0 menu size.
        # Fullscreen keeps the exact original 264px width and 300px minimum height.
        w = 238 if compact_windowed else 264
        min_h = 270 if compact_windowed else 300
        h = max(min_h, self.game_menu.sizeHint().height())
        parent = self.game_menu.parentWidget()
        area = parent.rect() if parent is not None else self.pages.rect()
        x = max(0, (area.width() - w) // 2)
        y = max(0, (area.height() - h) // 2)
        self.game_menu.setGeometry(x, y, w, h)

    def _menu_move(self, delta):
        if not self.game_menu_open or not self.game_menu_buttons:
            return
        self.game_menu_index = (self.game_menu_index + delta) % len(self.game_menu_buttons)
        self._update_menu_selection()

    def _update_menu_selection(self):
        """Подсветка выбранного пункта без Qt focus-frame."""
        if not hasattr(self, "game_menu_buttons"):
            return
        for i, button in enumerate(self.game_menu_buttons):
            button.setProperty("menuSelected", i == self.game_menu_index)
            button.style().unpolish(button)
            button.style().polish(button)
            button.update()

    def _menu_activate(self):
        if not self.game_menu_open or not self.game_menu_buttons:
            return
        self.game_menu_buttons[self.game_menu_index].click()

    def _menu_back(self):
        if self.game_menu_open:
            self.close_game_menu()

    def toggle_game_menu(self):
        if self.game_menu_open:
            self.close_game_menu()
        else:
            self.open_game_menu()

    def open_game_menu(self):
        if not self.is_rom_loaded:
            return
        # The menu owns input from now on. Release any held gameplay key/button
        # before pausing so the core cannot keep a direction/action held behind it.
        self._release_all_input_states()
        self.game_menu_open = True
        self.game_paused = True
        # Keep SDL input polling alive while the modal game menu is open.
        # The core stays paused; _paced_frame polls events and returns before
        # step_frame() while game_paused is true.
        if hasattr(self, "render_timer"):
            self._arm_render_timer()
        self.position_game_menu()
        self._game_menu_fade.stop()
        self._game_menu_opacity.setOpacity(0.0)
        self.game_menu.show()
        self.game_menu.raise_()
        self._game_menu_fade.setStartValue(0.0)
        self._game_menu_fade.setEndValue(1.0)
        self._game_menu_fade.start()
        self.game_menu_index = 0
        self._update_menu_selection()
        self.update()

    def close_game_menu(self):
        self.close_disk_control()
        self.game_menu_open = False
        self.game_paused = False
        self.settings_from_game = False
        self.saves_from_game = False
        self._game_menu_fade.stop()
        self._game_menu_fade.setStartValue(self._game_menu_opacity.opacity())
        self._game_menu_fade.setEndValue(0.0)
        self._game_menu_fade.start()
        self.setFocus()
        if hasattr(self, "render_timer") and self.is_rom_loaded:
            self._next_frame_time = time.perf_counter()
            self._arm_render_timer()
        self.update()

    def _finish_game_menu_fade(self):
        # Hide only after a close animation. During an open animation the menu
        # must remain visible even though the same QPropertyAnimation is reused.
        if not self.game_menu_open:
            self.game_menu.hide()

    def set_status(self, kind: str, message: str, ttl_ms: int = 4000, *, toast: bool = False):
        """Publish typed status feedback in the bottom strip and fullscreen overlay."""
        raw = str(message or "").strip()
        if raw.casefold().startswith("статус:") or raw.casefold().startswith("status:"):
            raw = raw.split(":", 1)[1].strip()
        if not raw:
            return False
        self._refresh_status_context()
        bar = getattr(self, "status_bar", None)
        accepted = bool(bar.set_status(kind, raw, ttl_ms)) if bar is not None else True
        if accepted and not toast and getattr(self, "immersive_fullscreen", False):
            self._show_fullscreen_status(raw, duration_ms=ttl_ms or 4000, kind=kind)
        if toast:
            toast_duration = ttl_ms if ttl_ms > 0 else 4000
            if getattr(self, "immersive_fullscreen", False):
                # In immersive mode typed errors use the same full-width status
                # line as game-load/BIOS feedback, instead of appearing as a
                # separate floating card over the game. Windowed toasts retain
                # their existing position and animation.
                self._show_fullscreen_status(raw, duration_ms=toast_duration, kind=kind)
            else:
                self._show_toast(raw, duration_ms=toast_duration)
        return accepted

    def _on_bios_scan_updated(self, _result=None):
        """Refresh the compact BIOS badge whenever Settings rescans its folder."""
        self._refresh_status_context()

    def menu_action(self, text):
        self.set_status("info", str(text or ""), 4000)























    def restart_current_rom(self):
        # Используем тот же ROM, без изменений bridge/rendering.
        if not self.is_rom_loaded:
            return
        self.close_game_menu()
        rom = getattr(self.bridge, "current_rom_path", None)
        if rom and hasattr(self.bridge, "load_rom"):
            ok_system, system_msg = self._system_allows_rom(rom)
            if not ok_system:
                self.menu_action(system_msg)
                return
            archive_member = getattr(self.bridge, "current_archive_member", None)
            success = bool(self.bridge.load_rom(rom))
            self.is_rom_loaded = success or (getattr(self.bridge, "last_load_status", "") in {"bios_missing", "fds_bios_missing"} and bool(getattr(self.bridge, "rom_loaded", False)))
            if success:
                self._show_toast("Игра перезапущена" if self.current_lang == "RU" else "Game restarted")
                self._target_fps = float(self.bridge.get_runtime_fps()) if hasattr(self.bridge, "get_runtime_fps") else 59.92
                self._refresh_active_core_settings()
                self.apply_saved_cheats_for_current_game()
                self.settings_panel.refresh_libretro_tools_state(self)
                self._prewarm_first_frame_video_resources()
                if hasattr(self, "render_timer"):
                    self._next_frame_time = time.perf_counter()
                    self._arm_render_timer()
            if success and hasattr(self.bridge, "set_state_source"):
                source_path = getattr(self.bridge, "current_source_path", None) or rom
                source_kind = getattr(self.bridge, "current_source_kind", "none")
                if source_kind in {"drag_drop", "library"}:
                    self.bridge.set_state_source(source_path, source_kind, archive_member=archive_member)
            if not success and getattr(self.bridge, "last_load_status", "") == "fds_bios_missing":
                self.set_status("warn", "Для запуска FDS добавьте BIOS disksys.rom в папку bios." if self.current_lang == "RU" else "To launch FDS, add the disksys.rom BIOS to the bios folder.", 8000)
            elif not success and getattr(self.bridge, "last_load_status", "") == "bios_missing":
                self.set_status("warn", "BIOS отсутствует: добавьте BIOS Sega CD в папку bios." if self.current_lang == "RU" else "BIOS missing: add the Sega CD BIOS to the bios folder.", 8000)
            elif not success and getattr(self.bridge, "last_load_status", "") == "unsupported_format":
                self.set_status("warn", "Формат ROM не поддерживается." if self.current_lang == "RU" else "This ROM format is not supported.", 8000)
        else:
            self.menu_action("Перезапуск требует повторной загрузки текущего ROM")

    def _controller_engine_for_runtime(self, data):
        """Choose the profile for the actual loaded core, or the selected target before launch."""
        bridge = getattr(self, "bridge", None)
        active = getattr(bridge, "_active_engine", None) if bridge is not None else None
        if bool(getattr(bridge, "rom_loaded", False)) and active in ("genesis", "bsnes", "nestopia", "mgba"):
            return active
        selected_engine = canonical_engine(data.get("engine", "auto"))
        if selected_engine in ("genesis", "bsnes", "nestopia", "mgba"):
            return selected_engine
        selected_system = canonical_system(data.get("system", "auto"))
        try:
            system_engine = engine_for_system(selected_system)
        except (KeyError, ValueError, TypeError):
            system_engine = "auto"
        if system_engine in ("genesis", "bsnes", "nestopia", "mgba"):
            return system_engine
        panel_engine = getattr(getattr(self, "settings_panel", None), "_controller_profile_engine", None)
        return panel_engine if panel_engine in ("genesis", "bsnes", "nestopia", "mgba") else "genesis"

    def _apply_input_settings(self, data):
        """Load per-core keyboard and gamepad maps while preserving Genesis defaults."""
        # Flush inputs before replacing mappings so old key-downs cannot survive
        # a core/profile switch and receive their key-up under a different ID.
        self._release_keyboard_inputs()
        self._release_controller_inputs()
        self.controller_axis_states.clear()
        self.stick_states.clear()
        self.AXIS_DEADZONE = max(0, min(32768, int(data.get("stick_deadzone", 12000))))
        self.STICK_SENSITIVITY = max(50, min(200, int(data.get("stick_sensitivity", 100))))
        self.keyboard_bindings = {0: {}, 1: {}}
        self.controller_bindings = {0: {}, 1: {}}
        actions = list(_ALL_ACTIONS)
        engine = self._controller_engine_for_runtime(data)
        keyboard_fallback = make_default_keyboard_profiles({
            "player1": data.get("player1", {}), "player2": data.get("player2", {}),
        })
        keyboard_profiles = normalize_keyboard_profiles(
            data.get("keyboard_profiles"), keyboard_fallback
        )
        supported_keyboard_actions = KEYBOARD_SUPPORTED_ACTIONS[engine]
        for p in (0, 1):
            kb = keyboard_profiles[engine][f"player{p + 1}"]
            for action in actions:
                if action not in supported_keyboard_actions:
                    continue
                token = kb.get(action)
                if not isinstance(token, str) or not token.strip() or token.strip().upper() == KEYBOARD_UNUSED:
                    continue
                normalized = self._normalize_key_token(token)
                self.keyboard_bindings[p][normalized] = action
                alias = self._legacy_scan_alias(normalized)
                if alias and alias != normalized:
                    self.keyboard_bindings[p][alias] = action

        self._controller_runtime_engine = engine
        supported_controller_actions = CONTROLLER_SUPPORTED_ACTIONS[engine]
        profiles = normalize_controller_profiles(
            data.get("controller_profiles"), DEFAULT_CONTROLLER_PROFILES
        )
        for p in (0, 1):
            profile = profiles[engine][f"player{p + 1}"]
            for action in actions:
                if action not in supported_controller_actions:
                    continue
                token = profile.get(action)
                if not isinstance(token, str) or not token.strip() or token.strip().upper() == CONTROLLER_UNUSED:
                    continue
                token = token.strip()
                self.controller_bindings[p][token] = action

            # Trigger aliases are intentionally limited to the established
            # Genesis/SNES layouts. mGBA maps its L/R shoulder buttons to LB/RB
            # only; silently adding LT/RT changes the handheld layout and can
            # cause accidental shoulder presses on analog trigger movement.
            # An explicit user binding to LT/RT is still respected as saved.
            if engine in ("genesis", "bsnes"):
                for shoulder_token, trigger_token in (("LB", "LT"), ("RB", "RT")):
                    shoulder_action = self.controller_bindings[p].get(shoulder_token)
                    trigger_action = self.controller_bindings[p].get(trigger_token)
                    if shoulder_action and not trigger_action:
                        self.controller_bindings[p][trigger_token] = shoulder_action
                    elif trigger_action and not shoulder_action:
                        self.controller_bindings[p][shoulder_token] = trigger_action

    @staticmethod
    def _controller_profile_retro_id(engine, action):
        return CONTROLLER_RETRO_ACTION_IDS.get(engine, CONTROLLER_RETRO_ACTION_IDS["genesis"]).get(action)

    def _is_active_nestopia_fds(self):
        """Return True only while a .fds image is running in the Nestopia core.

        FDS transport buttons are contextual core inputs, not part of the
        user's saved NES controller/keyboard layout. Keeping this predicate
        narrow prevents the shortcuts from affecting ordinary NES games or
        any other emulator core.
        """
        try:
            bridge = getattr(self, "bridge", None)
            if bridge is None or not bool(getattr(self, "is_rom_loaded", False)):
                return False
            if str(getattr(bridge, "_active_engine", "") or "").casefold() != "nestopia":
                return False
            rom_path = str(getattr(bridge, "current_rom_path", "") or "")
            return os.path.splitext(rom_path)[1].casefold() == ".fds"
        except Exception:
            return False

    def _send_keyboard_action(self, action, pressed, player, source_token=None):
        """Send keyboard input with source tracking and exact-ID key-up handling."""
        try:
            player = int(player)
            if player not in (0, 1):
                player = 0
            held_sets = getattr(self, "_keyboard_held_inputs", None)
            if held_sets is None:
                held_sets = {0: {}, 1: {}}
                self._keyboard_held_inputs = held_sets
            held = held_sets.setdefault(player, {})
            source = str(source_token or f"ACTION:{action}")
            bridge = getattr(self, "bridge", None)
            if pressed:
                # Do not let an auto-repeat or duplicate event add a second
                # logical press for the same physical key source.
                if source in held:
                    return
                if action in ("FDS_SIDE_CHANGE", "FDS_DISK_SWITCH"):
                    if not self._is_active_nestopia_fds():
                        return
                    # Nestopia handles FDS transport via native RetroPad L/R,
                    # not through the frontend Disk Control interface.
                    retro_id = 10 if action == "FDS_SIDE_CHANGE" else 11
                else:
                    self._refresh_retro_action_profile()
                    retro_id = self.retro_action_ids.get(action)
                if retro_id is None or bridge is None or not hasattr(bridge, "send_button_event"):
                    return
                retro_id = int(retro_id)
                already_held = any(item[1] == retro_id for item in held.values())
                held[source] = (action, retro_id)
                if not already_held:
                    bridge.send_button_event(retro_id, True, player)
                return

            # Resolve release against the key-down record, never against the
            # new engine's keyboard mapping. This prevents stuck old-core IDs.
            previous = held.pop(source, None)
            if previous is None:
                return
            old_retro_id = int(previous[1])
            still_held = any(item[1] == old_retro_id for item in held.values())
            if not still_held and bridge is not None and hasattr(bridge, "send_button_event"):
                bridge.send_button_event(old_retro_id, False, player)
        except Exception as exc:
            print(f"[Input] keyboard action warning: {exc!r}")

    def _release_keyboard_inputs(self, players=None):
        """Release tracked keyboard keys using their original libretro IDs."""
        held_sets = getattr(self, "_keyboard_held_inputs", {})
        bridge = getattr(self, "bridge", None)
        if players is None:
            selected = set(held_sets.keys())
            selected.update(getattr(self, "controllers", {}).keys())
            selected.update(getattr(self, "stick_states", {}).keys())
            selected_players = sorted(int(player) for player in selected if 0 <= int(player) < 16)
        else:
            try:
                selected_players = sorted({int(player) for player in players if 0 <= int(player) < 16})
            except (TypeError, ValueError):
                selected_players = []

        for player in selected_players:
            held = held_sets.get(player, {})
            released_ids = set()
            for _source, item in list(held.items()):
                try:
                    retro_id = int(item[1])
                except (TypeError, ValueError, IndexError):
                    continue
                if retro_id in released_ids:
                    continue
                if bridge is not None and hasattr(bridge, "send_button_event"):
                    try:
                        bridge.send_button_event(retro_id, False, int(player))
                    except Exception:
                        pass
                released_ids.add(retro_id)
            held.clear()

    def _send_controller_action(self, action, pressed, player, source_token=None):
        """Send gamepad input with per-core IDs and multi-source held-state protection."""
        try:
            player = int(player)
            if player < 0 or player >= 16:
                return
            bridge = getattr(self, "bridge", None)
            if bridge is None or not hasattr(bridge, "send_button_event"):
                return
            held = self._controller_held_inputs.setdefault(player, {})
            source = str(source_token or f"ACTION:{action}")
            if pressed:
                if source in held:
                    return
                if action in ("FDS_SIDE_CHANGE", "FDS_DISK_SWITCH"):
                    if not self._is_active_nestopia_fds():
                        return
                    retro_id = 10 if action == "FDS_SIDE_CHANGE" else 11
                else:
                    engine = getattr(self, "_controller_runtime_engine", "genesis")
                    if action not in CONTROLLER_SUPPORTED_ACTIONS.get(engine, CONTROLLER_SUPPORTED_ACTIONS["genesis"]):
                        return
                    retro_id = self._controller_profile_retro_id(engine, action)
                if retro_id is None:
                    return
                retro_id = int(retro_id)
                already_held = any(item[1] == retro_id for item in held.values())
                held[source] = (action, retro_id)
                if not already_held:
                    bridge.send_button_event(retro_id, True, player)
                return

            # Releases use the exact ID recorded on key-down. This remains
            # valid even if the ROM/core context changes before the release.
            previous = held.pop(source, None)
            if previous is None:
                return
            old_retro_id = int(previous[1])
            still_held = any(item[1] == old_retro_id for item in held.values())
            if not still_held:
                bridge.send_button_event(old_retro_id, False, player)
        except Exception as exc:
            print(f"[Input] controller action warning: {exc!r}")

    def _release_controller_inputs(self, players=None):
        """Release held gamepad buttons for selected logical players, de-aliasing sources."""
        held_sets = getattr(self, "_controller_held_inputs", {})
        bridge = getattr(self, "bridge", None)
        if players is None:
            selected = set(held_sets.keys())
            selected.update(getattr(self, "controllers", {}).keys())
            selected.update(getattr(self, "stick_states", {}).keys())
            selected_players = sorted(int(player) for player in selected if 0 <= int(player) < 16)
        else:
            try:
                selected_players = sorted({int(player) for player in players if 0 <= int(player) < 16})
            except (TypeError, ValueError):
                selected_players = []

        for player in selected_players:
            held = held_sets.get(player, {})
            released_ids = set()
            for _source, item in list(held.items()):
                try:
                    retro_id = int(item[1])
                except (TypeError, ValueError, IndexError):
                    continue
                if retro_id in released_ids:
                    continue
                if bridge is not None and hasattr(bridge, "send_button_event"):
                    try:
                        bridge.send_button_event(retro_id, False, int(player))
                    except Exception:
                        pass
                released_ids.add(retro_id)
            # Clear digital and analog state for the same logical port. A pad
            # may have used only its analog sticks and therefore have no held
            # digital entries when it disconnects or the window loses focus.
            if bridge is not None and hasattr(bridge, "send_analog_state"):
                for analog_index in (0, 1):
                    try:
                        bridge.send_analog_state(int(player), analog_index, 0, 0)
                    except Exception:
                        pass
            # Clear tracking even during teardown if the bridge is already gone.
            held.clear()

    @staticmethod
    def _normalize_key_token(token):
        special = {
            "VK_UP": "VK_UP", "VK_DOWN": "VK_DOWN", "VK_LEFT": "VK_LEFT", "VK_RIGHT": "VK_RIGHT",
            "Enter": "ENTER", "ENTER": "ENTER", "Space": "SPACE", "SPACE": "SPACE",
            "Left Shift": "LSHIFT", "Right Shift": "RSHIFT",
            "Left Ctrl": "LCTRL", "Right Ctrl": "RCTRL",
            "Left Alt": "LALT", "Right Alt": "RALT",
        }
        text = str(token).upper()
        if text.startswith("SC:"):
            try:
                # Canonicalize hexadecimal case/leading zeros so a key captured
                # as SC:F matches the same physical key in the runtime event.
                return f"SC:{int(text[3:], 16):X}"
            except (TypeError, ValueError):
                return "SC:" + text[3:]
        return special.get(token, text)

    @staticmethod
    def _legacy_scan_alias(token):
        """Map legacy letter/VK bindings to the physical scan-code token.

        Older settings stored the translated key (for example ``W`` or
        ``0xBC``).  The new runtime uses physical Windows scan codes so a
        binding remains valid when the user switches RU/EN layouts.  Keep
        legacy configurations working by adding a scan-code alias at load
        time.
        """
        t = str(token).upper()
        if t.startswith('SC:'):
            try:
                scan = int(t[3:], 16)
            except (TypeError, ValueError):
                return t
            # Compatibility aliases for older remaps that stored scan codes
            # for keys emitted by _event_key_token as logical Qt names.
            logical_scans = {
                0x48: "VK_UP", 0x50: "VK_DOWN", 0x4B: "VK_LEFT", 0x4D: "VK_RIGHT",
                0x148: "VK_UP", 0x150: "VK_DOWN", 0x14B: "VK_LEFT", 0x14D: "VK_RIGHT",
                0x1C: "ENTER", 0x11C: "ENTER", 0x39: "SPACE",
            }
            return logical_scans.get(scan, f"SC:{scan:X}")
        # US/Windows set-1 scan codes for the main alphanumeric keyboard.
        scans = {
            '1':'02','2':'03','3':'04','4':'05','5':'06','6':'07','7':'08','8':'09','9':'0A','0':'0B',
            'Q':'10','W':'11','E':'12','R':'13','T':'14','Y':'15','U':'16','I':'17','O':'18','P':'19',
            'A':'1E','S':'1F','D':'20','F':'21','G':'22','H':'23','J':'24','K':'25','L':'26',
            'Z':'2C','X':'2D','C':'2E','V':'2F','B':'30','N':'31','M':'32',
            # Official Player 2 readable physical-key names.
            'NUM 5':'4C','NUM 2':'50','NUM 1':'4F','NUM 3':'51',
            ';':'27', "'":'28', '[':'1A', ']':'1B',
            # Older shipped profile names for Select/Return navigation keys.
            'TAB':'F', 'BACKSPACE':'E',
            # Windows VK_OEM_* legacy values used by the older settings file.
            '0XBA':'27','0XBB':'0D','0XBC':'33','0XBD':'0C','0XBE':'34','0XBF':'35','0XC0':'29',
            '0XDB':'1A','0XDC':'2B','0XDD':'1B','0XDE':'28','0XE2':'56',
        }
        if t.startswith('SC:'):
            return t
        scan = scans.get(t)
        return f"SC:{scan}" if scan else None

    @staticmethod
    def _event_key_token(event):
        """Translate Qt input to a physical, keyboard-layout-independent token."""
        vk = int(event.nativeVirtualKey())
        qkey = int(event.key())
        sc = int(event.nativeScanCode())

        modifier_vks = {
            0xA0: "LSHIFT", 0xA1: "RSHIFT",
            0xA2: "LCTRL", 0xA3: "RCTRL",
            0xA4: "LALT", 0xA5: "RALT",
        }
        # Right Alt / AltGr must win before generic Ctrl/Alt handling.
        # On Windows the physical RALT key is scan 0xE0 0x38. Qt's native
        # scan-code convention in this path represents the E0 prefix as 0x100,
        # matching the existing RCTRL encoding (0x11D); therefore RALT is 0x138.
        # Qt may instead expose it as AltGr or a layout-dependent modifier VK.
        if vk == 0xA5 or qkey == int(getattr(Qt, "Key_AltGr", -1)):
            return "RALT"

        right_scans = {0x36: "RSHIFT", 0x11D: "RCTRL", 0x138: "RALT"}
        if sc in right_scans:
            return right_scans[sc]
        if vk in modifier_vks:
            return modifier_vks[vk]

        qt_modifiers = {
            Qt.Key_Shift: "LSHIFT", Qt.Key_Control: "LCTRL",
            Qt.Key_Alt: "LALT", Qt.Key_Meta: "LWIN",
        }
        if qkey in qt_modifiers:
            return qt_modifiers[qkey]

        if qkey == Qt.Key_Up: return "VK_UP"
        if qkey == Qt.Key_Down: return "VK_DOWN"
        if qkey == Qt.Key_Left: return "VK_LEFT"
        if qkey == Qt.Key_Right: return "VK_RIGHT"
        if qkey == Qt.Key_Return or qkey == Qt.Key_Enter: return "ENTER"
        if qkey == Qt.Key_Space: return "SPACE"

        if sc:
            return f"SC:{sc:X}"

        if 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A:
            return chr(vk)
        text = event.text()
        if text and text.isascii() and text.isprintable():
            return text.upper()
        return f"0x{vk:02X}"

    def _refresh_retro_action_profile(self):
        try:
            # Use the core that is actually active. In Auto mode the GUI selection
            # remains "auto" while the file extension switches cores dynamically.
            active = getattr(getattr(self, "bridge", None), "_active_engine", None)
            if active in ("bsnes", "nestopia", "mgba"):
                # Keyboard now follows the same native logical actions as the
                # console-specific gamepad profiles (including NES Turbo IDs).
                self.retro_action_ids = dict(CONTROLLER_RETRO_ACTION_IDS[active])
            else:
                # Do not alter the user-locked Genesis keyboard action routing.
                self.retro_action_ids = {
                    "A": 1, "B": 0, "C": 8, "X": 9, "Y": 10, "Z": 11,
                    "L": 10, "R": 11, "SELECT": 2, "MODE": 2, "START": 3,
                    "UP": 4, "DOWN": 5, "LEFT": 6, "RIGHT": 7,
                }
        except Exception:
            pass

    def _controller_action_for_token(self, player, token):
        """Resolve physical controller tokens using the active console profile.

        During Nestopia FDS gameplay only, the shoulder buttons are reserved
        contextually for the core's native disk-side/disk-image controls. The
        stored NES profile and its immutable layout remain untouched.
        """
        player = int(player)
        # MainWindow provides this predicate; lightweight regression harnesses
        # may extract this method without the rest of the window, so treat a
        # missing predicate as the ordinary non-FDS controller context.
        is_active_fds = getattr(self, "_is_active_nestopia_fds", None)
        if callable(is_active_fds) and is_active_fds():
            if str(token).upper() == "LB":
                return "FDS_SIDE_CHANGE"
            if str(token).upper() == "RB":
                return "FDS_DISK_SWITCH"
        bindings = self.controller_bindings.get(player)
        if bindings is None and player >= 2:
            # Ports 3-16 inherit the already-configured Player 2 button profile,
            # while their native Libretro port index remains independent.
            bindings = self.controller_bindings.get(1, {})
        return (bindings or {}).get(token)

    def _send_action(self, action, pressed, player):
        self._refresh_retro_action_profile()
        retro_id = self.retro_action_ids.get(action)
        if retro_id is not None and hasattr(self.bridge, 'send_button_event'):
            self.bridge.send_button_event(retro_id, pressed, player)

    def _controller_token_for_button(self, btn, controller=None):
        """Translate SDL buttons to stable tokens, preserving locked profiles."""
        token = self._controller_button_token_map().get(btn)
        if token is not None and controller is not None and token in ("A", "B", "X", "Y"):
            metadata = self._controller_metadata_for_handle(controller)
            token = normalize_face_button_token(token, metadata, metadata.get("mapping", ""))
        if token is not None:
            return token
        try:
            value = int(btn)
        except Exception:
            return None
        return f"BUTTON_{value}" if value >= 0 else None

    def _controller_active_axis_tokens(self, axis, val, previous_tokens=None):
        """Return logical tokens active on one SDL axis, with release hysteresis.

        Besides left-stick directions used during capture, support the Xbox-style
        right stick and analog LT/RT triggers. A currently held stick direction
        uses a slightly lower release threshold to filter boundary jitter.
        Trigger capture without prior state remains stateless.
        """
        val = int(val)
        previous_tokens = previous_tokens if isinstance(previous_tokens, set) else set()
        trig = int(self.TRIGGER_THRESHOLD)
        if axis == getattr(sdl2, 'SDL_CONTROLLER_AXIS_LEFTX', -1):
            if self._stick_axis_active(val, -1, 'LSTICK_LEFT' in previous_tokens): return {'LSTICK_LEFT'}
            if self._stick_axis_active(val, 1, 'LSTICK_RIGHT' in previous_tokens): return {'LSTICK_RIGHT'}
            return set()
        if axis == getattr(sdl2, 'SDL_CONTROLLER_AXIS_LEFTY', -1):
            if self._stick_axis_active(val, -1, 'LSTICK_UP' in previous_tokens): return {'LSTICK_UP'}
            if self._stick_axis_active(val, 1, 'LSTICK_DOWN' in previous_tokens): return {'LSTICK_DOWN'}
            return set()
        if axis == getattr(sdl2, 'SDL_CONTROLLER_AXIS_RIGHTX', -1):
            if self._stick_axis_active(val, -1, 'RSTICK_LEFT' in previous_tokens): return {'RSTICK_LEFT'}
            if self._stick_axis_active(val, 1, 'RSTICK_RIGHT' in previous_tokens): return {'RSTICK_RIGHT'}
            return set()
        if axis == getattr(sdl2, 'SDL_CONTROLLER_AXIS_RIGHTY', -1):
            if self._stick_axis_active(val, -1, 'RSTICK_UP' in previous_tokens): return {'RSTICK_UP'}
            if self._stick_axis_active(val, 1, 'RSTICK_DOWN' in previous_tokens): return {'RSTICK_DOWN'}
            return set()
        if axis == getattr(sdl2, 'SDL_CONTROLLER_AXIS_TRIGGERLEFT', -1):
            return {'LT'} if abs(val) > trig else set()
        if axis == getattr(sdl2, 'SDL_CONTROLLER_AXIS_TRIGGERRIGHT', -1):
            return {'RT'} if abs(val) > trig else set()
        return set()

    def _controller_token_for_axis(self, axis, val):
        active = self._controller_active_axis_tokens(axis, val)
        return next(iter(active), None)



























    def switch_page(self, index):
        # The left-side Game item bypasses the Save page's Return-button guard.
        # Keep it from rearming frame execution while serialization is active.
        if index == 0 and self._state_operation_busy():
            self.menu_action(
                "Подождите: операция с сохранением ещё выполняется"
                if self.current_lang == "RU" else
                "Please wait: the save-state operation is still running"
            )
            return

        # Leaving in-game Settings through the main Game navigation uses the same
        # deferred return path as the Settings panel, tab, and ESC actions.
        if index == 0:
            if self.settings_from_game:
                self.return_to_game_from_settings()
                return
            elif self.saves_from_game or self.pages.currentIndex() in (1, 2, 4):
                self.game_paused = False
                self.saves_from_game = False
                self.game_menu_open = False
                if hasattr(self, "game_menu"):
                    self.game_menu.hide()
        elif index in (1, 2, 4) and self.is_rom_loaded and self.pages.currentIndex() == 0:
            # Release held gameplay inputs before the target page takes ownership.
            self._release_all_input_states()
            # Match the existing Settings behavior: opening Library or
            # Save Slots from the running game pauses emulation.
            self.game_paused = True
            self.game_menu_open = False
            if hasattr(self, "game_menu"):
                self.game_menu.hide()

        self.pages.setCurrentIndex(index)
        # Match V1.1.6: refresh only the page that has just become visible.
        # Stylesheet strings are cached per palette, so revisiting the same page
        # and theme is a no-op; hidden page trees are never repolished.
        theme_css = self._current_theme_stylesheet()
        if index == 1:
            self._apply_library_theme_styles(theme_css)
        elif index == 2:
            self._apply_saves_theme_styles(theme_css)
        elif index == 3:
            self._apply_active_settings_styles()
        elif index == 4:
            self._apply_about_widget_styles()
        mapping = {0: 0, 1: 1, 2: 2, 4: 9}
        if index in mapping:
            self.gui_nav_index = mapping[index]
            self._update_gui_selection()
        self.setFocus()
        if index == 0 and self.is_rom_loaded and not self.game_paused and hasattr(self, "render_timer"):
            self._next_frame_time = time.perf_counter()
            self._arm_render_timer()

    def _apply_about_widget_styles(self):
        """Apply About-page text/button styling directly to the widgets.

        This intentionally avoids relying on selector precedence inside the
        global stylesheet, which previously allowed the native Qt button/label
        palette to win on some Windows builds.
        """
        if not hasattr(self, "about_name"):
            return
        theme = str(getattr(self, "current_theme", "TEAL"))
        if getattr(self, "_about_style_last_theme", None) == theme:
            return

        palettes = {
            "TEAL": {
                "accent": "#00F2FE",
                "accent_dark": "#075B5E",
                "hover": "#0A737B",
                "pressed": "#06484A",
                "text": "#FFFFFF",
                "muted": "#DDFBFF",
            },
            "GRAPHITE": {
                "accent": "#0A84FF",
                "accent_dark": "#174E82",
                "hover": "#245F91",
                "pressed": "#123F6A",
                "text": "#FFFFFF",
                "muted": "#D9E8FF",
            },
            "STEEL_AQUA": {
                "accent": "#56C4DC",
                "accent_dark": "#34465B",
                "hover": "#40556C",
                "pressed": "#2A3A4E",
                "text": "#FFFFFF",
                "muted": "#E1EBF5",
            },
        }
        c = palettes.get(self.current_theme, palettes["TEAL"])

        # BlackBoxEmu's slim, rounded scrollbar: no native Windows bevels,
        # arrow buttons or raised track. Its accent follows the active theme.
        about_scroll = getattr(self, "about_text_scroll", None)
        if about_scroll is not None:
            about_scroll.setStyleSheet(
                "QScrollArea#AboutTextScroll { border: none; background: transparent; }"
                "QScrollArea#AboutTextScroll QWidget#qt_scrollarea_viewport { "
                "background: transparent; border: none; }"
                "QScrollArea#AboutTextScroll QWidget#AboutTextContent { background: transparent; }"
                "QScrollArea#AboutTextScroll QScrollBar:vertical { "
                f"background: rgba(7, 25, 34, 115); width: 7px; min-width: 7px; max-width: 7px; "
                "margin: 2px 2px 2px 0px; border: none; border-radius: 3px; }"
                "QScrollArea#AboutTextScroll QScrollBar::handle:vertical { "
                f"background: {c['accent_dark']}; border: none; border-radius: 3px; "
                "min-height: 38px; margin: 0px; }"
                "QScrollArea#AboutTextScroll QScrollBar::handle:vertical:hover { "
                f"background: {c['accent']}; }}"
                "QScrollArea#AboutTextScroll QScrollBar::handle:vertical:pressed { "
                f"background: {c['hover']}; }}"
                "QScrollArea#AboutTextScroll QScrollBar::add-line:vertical, "
                "QScrollArea#AboutTextScroll QScrollBar::sub-line:vertical, "
                "QScrollArea#AboutTextScroll QScrollBar::add-page:vertical, "
                "QScrollArea#AboutTextScroll QScrollBar::sub-page:vertical { "
                "background: transparent; border: none; height: 0px; width: 0px; }"
            )

        self.about_name.setStyleSheet(
            f"color: {c['text']}; font-size: 18px; font-weight: 800; padding: 3px 6px;"
        )
        self.about_version.setStyleSheet(
            f"color: {c['muted']}; font-size: 12px; font-weight: 700; padding: 0 6px 3px 6px;"
        )
        self.about_author.setStyleSheet(
            f"color: {c['text']}; background-color: {c['accent_dark']}; "
            f"border: 1px solid {c['accent']}; border-radius: 8px; "
            f"font-size: 12px; font-weight: 800; padding: 5px 14px;"
        )
        # Keep all About-page body copy at 12px so it remains within the panel.
        for info_label in (self.about_desc, self.about_systems, self.about_tech):
            info_label.setStyleSheet("font-size: 12px;")
        button_css = (
            f"QPushButton {{ background-color: {c['accent_dark']}; color: {c['text']}; "
            f"border: 1px solid {c['accent']}; border-radius: 7px; "
            f"min-height: 21px; max-height: 21px; padding: 1px 10px; "
            f"font-size: 10px; font-weight: 700; }}"
            f"QPushButton:hover {{ background-color: {c['hover']}; color: {c['text']}; "
            f"border: 1px solid {c['accent']}; }}"
            f"QPushButton:pressed {{ background-color: {c['pressed']}; color: {c['text']}; "
            f"border: 1px solid {c['accent']}; }}"
        )
        for button in (self.about_licenses_button, self.about_legal_button, self.about_system_info_button):
            button.setStyleSheet(button_css)
        self._about_style_last_theme = theme

    def _apply_settings_tab_styles(self, tab_index=None):
        """Apply the cached V1.1.6 palette stylesheet to the one active tab."""
        panel = getattr(self, "settings_panel", None)
        tabs = getattr(panel, "tabs", None) if panel is not None else None
        if tabs is None:
            return
        if tab_index is None:
            tab_index = tabs.currentIndex()
        try:
            tab_index = int(tab_index)
        except (TypeError, ValueError):
            return
        # Tab zero is the original navigation-only Game tab, not a settings page.
        if tab_index <= 0 or tab_index >= tabs.count():
            return
        page = tabs.widget(tab_index)
        if page is None:
            return

        if tab_index == 4:
            if page.property("bbTheme") != self.current_theme:
                page.setProperty("bbTheme", self.current_theme)
            paths_content = getattr(panel, "paths_section_content", None)
            paths_qss = SETTINGS_PAGE_QSS.get("paths", "")
            if paths_content is not None:
                theme_changed = paths_content.property("bbTheme") != self.current_theme
                if theme_changed:
                    paths_content.setProperty("bbTheme", self.current_theme)
                if theme_changed or paths_content.styleSheet() != paths_qss:
                    paths_content.setStyleSheet(paths_qss)
            paths_section = getattr(panel, "paths_section", None)
            if paths_section is not None:
                section_theme_changed = paths_section.property("bbTheme") != self.current_theme
                if section_theme_changed:
                    paths_section.setProperty("bbTheme", self.current_theme)
                if section_theme_changed or paths_section.styleSheet() != SYSTEM_PATHS_FOLDOUT_QSS:
                    paths_section.setStyleSheet(SYSTEM_PATHS_FOLDOUT_QSS)

        desired_qss = self._settings_stylesheet_for_tab(tab_index)
        if not desired_qss or page.styleSheet() == desired_qss:
            return

        # Only the active tab receives the new palette. Precached strings keep
        # theme construction off the click path; inactive tabs update on entry.
        profile_enabled = bool(getattr(self, "_frame_profile_enabled", False))
        style_started = time.perf_counter() if profile_enabled else None
        page_updates_enabled = page.updatesEnabled()
        if page_updates_enabled:
            page.setUpdatesEnabled(False)
        try:
            page.setStyleSheet(desired_qss)
        finally:
            if page_updates_enabled:
                page.setUpdatesEnabled(True)

        # The V1.1.7 card selector is an additional surface; refresh only the
        # cards belonging to this page after the page palette is current.
        panel_key_by_tab = {1: "Video", 2: "Audio", 4: "Systems"}
        selector_key = panel_key_by_tab.get(tab_index)
        selectors = getattr(panel, "_core_settings_selectors", {})
        selector = selectors.get(selector_key, {}) if selector_key else {}
        self._refresh_core_settings_card_theme(selector)

        if profile_enabled and style_started is not None:
            try:
                tab_name = str(tabs.tabText(tab_index)).replace("\\", "_").replace("'", "")
                elapsed_ms = (time.perf_counter() - style_started) * 1000.0
                print(f"[UISTYLE] tab={tab_index} name='{tab_name}' elapsed_ms={elapsed_ms:.2f}")
            except Exception:
                pass


    def _settings_stylesheet_for_tab(self, tab_index):
        """Return cached theme + page QSS; palette is part of the cache key."""
        try:
            index = int(tab_index)
        except (TypeError, ValueError):
            return ""
        theme = str(self.current_theme or "TEAL")
        cache = getattr(self, "_settings_stylesheet_cache", None)
        if cache is None:
            cache = {}
            self._settings_stylesheet_cache = cache
        cache_key = (theme, index)
        cached = cache.get(cache_key)
        if cached is not None:
            return cached
        cache[cache_key] = build_settings_page_stylesheet(index, theme)
        return cache[cache_key]


    def _queue_theme_settings_persist(self, theme):
        """Queue only the selected theme for background persistence."""
        start_worker = False
        with self._theme_persist_lock:
            self._theme_persist_pending = theme
            if not self._theme_persist_worker_active:
                self._theme_persist_worker_active = True
                start_worker = True
        if start_worker:
            # Capture the storage service on the GUI thread. The worker never
            # dereferences QWidget/QObject instances while the window is closing.
            store = self.settings_panel.store
            worker = threading.Thread(
                target=self._drain_theme_settings_persist_queue,
                args=(store,),
                name="BlackBoxThemeSettingsWriter",
                daemon=False,
            )
            self._theme_persist_worker = worker
            worker.start()

    def _flush_theme_settings_persist(self, timeout=1.5):
        """Give the coalescing theme writer a bounded chance to finish before exit."""
        worker = getattr(self, "_theme_persist_worker", None)
        if worker is None or worker is threading.current_thread():
            return
        try:
            worker.join(max(0.0, float(timeout)))
            if worker.is_alive():
                print("[Theme] Background settings writer still active during shutdown; it will finish before process exit")
        except (RuntimeError, TypeError, ValueError) as exc:
            print("[Theme] Could not join background settings writer:", repr(exc))

    def _drain_theme_settings_persist_queue(self, store):
        """Write queued theme values off-thread, preserving latest-click ordering."""
        while True:
            with self._theme_persist_lock:
                snapshot = self._theme_persist_pending
                self._theme_persist_pending = None
                if snapshot is None:
                    self._theme_persist_worker_active = False
                    return
            try:
                store.save_theme(snapshot)
                print(f"[Theme] Persisted theme: {snapshot}")
            except Exception as exc:
                # Storage errors must not leave the coalescing writer marked active
                # forever; future theme changes must still be eligible to persist.
                print(f"[Theme] Background settings save warning: {exc}")

    def toggle_theme(self):
        if self.current_theme == "TEAL":
            self.current_theme = "GRAPHITE"
        elif self.current_theme == "GRAPHITE":
            self.current_theme = "STEEL_AQUA"
        else:
            self.current_theme = "TEAL"

        # Update memory immediately, but never perform JSON/fsync disk I/O on the
        # render/UI thread. A single writer coalesces rapid theme toggles.
        try:
            self.settings_panel.data["theme"] = self.current_theme
            self._queue_theme_settings_persist(self.current_theme)
            print(f"[Theme] Live theme selected: {self.current_theme}")
        except (OSError, TypeError, ValueError) as exc:
            print(f"[Theme] Settings save queue warning: {exc}")

        ru = self.current_lang == "RU"
        names = {
            "RU": {"TEAL": "Бирюзовый", "GRAPHITE": "Графитовый", "STEEL_AQUA": "Аквамарин"},
            "EN": {"TEAL": "Teal", "GRAPHITE": "Graphite", "STEEL_AQUA": "Aquamarine"},
        }
        self.theme_btn.setText(("🎨 Тема: " if ru else "🎨 Theme: ") + names[self.current_lang][self.current_theme])
        # Theme changes must not rebuild language-dependent controls or touch
        # save-slot metadata on disk. Those operations belong to language changes.
        self._apply_styles_staged()
        # Рисуем курсор геймпада акцентом новой темы сразу, не заставляя
        # пользователя переключать вкладку или повторно входить в настройки.
        panel = getattr(self, "settings_panel", None)
        pages = getattr(self, "pages", None)
        if panel is not None and pages is not None and pages.currentIndex() == 3:
            refresh_cursor = getattr(panel, "refresh_gamepad_theme_cursor", None)
            if callable(refresh_cursor):
                refresh_cursor()
        self._update_gui_selection()
        self.setFocus()

    def _set_saves_gamepad_help(self, ru: bool):
        """Show the 12px gamepad legend in two paired action rows."""
        if ru:
            self.saves_info.setText(
                '<span style="font-family: Segoe UI; font-size: 12px; font-weight: 400;">'
                'X — сохранить состояние&nbsp;&nbsp; · &nbsp;&nbsp;A — загрузить состояние<br/>'
                'B — вернуться в игру&nbsp;&nbsp; · &nbsp;&nbsp;Y — удалить выбранный слот'
                '</span>'
            )
        else:
            self.saves_info.setText(
                '<span style="font-family: Segoe UI; font-size: 12px; font-weight: 400;">'
                'X — save state&nbsp;&nbsp; · &nbsp;&nbsp;A — load state<br/>'
                'B — return to game&nbsp;&nbsp; · &nbsp;&nbsp;Y — delete selected slot'
                '</span>'
            )

    def update_navigation_text(self):
        ru = self.current_lang == "RU"
        if ru:
            self.btn_game.setText("🎮 Игра"); self.btn_library.setText("📚 Библиотека"); self.btn_saves.setText("💾 Сохранения")
            self.btn_video.setText("🖼️ Видео"); self.btn_audio.setText("🔊 Звук"); self.btn_controls.setText("🕹️ Управление"); self.btn_systems.setText("⚙️ Системные")
            self.btn_about.setText("🚀 О программе"); self.lang_btn.setText("🌍 Язык: RU")
        else:
            self.btn_game.setText("🎮 Game"); self.btn_library.setText("📚 Library"); self.btn_saves.setText("💾 Saves")
            self.btn_video.setText("🖼️ Video"); self.btn_audio.setText("🔊 Audio"); self.btn_controls.setText("🕹️ Controls"); self.btn_systems.setText("⚙️ Systems")
            self.btn_about.setText("🚀 About"); self.lang_btn.setText("🌍 Lang: EN")
        names = {"RU": {"TEAL": "Бирюзовый", "GRAPHITE": "Графитовый", "STEEL_AQUA": "Аквамарин"}, "EN": {"TEAL": "Teal", "GRAPHITE": "Graphite", "STEEL_AQUA": "Aquamarine"}}
        self.theme_btn.setText(("🎨 Тема: " if ru else "🎨 Theme: ") + names[self.current_lang][self.current_theme])
        self.settings_panel.set_language(self.current_lang)
        self._update_game_menu_texts()
        if hasattr(self, "library_count_label"):
            self._update_library_count_label()
        if hasattr(self, "library_favorite_button"):
            self._update_library_favorite_button()
        if hasattr(self, "library_system_filter"):
            filter_labels = ("Все системы", "Genesis", "SNES", "NES") if ru else ("All systems", "Genesis", "SNES", "NES")
            for index, label in enumerate(filter_labels):
                if index < self.library_system_filter.count():
                    self.library_system_filter.setItemText(index, label)
        if hasattr(self, "library_search_edit"):
            self.library_search_edit.setPlaceholderText("🔎 Поиск по названию ROM" if ru else "🔎 Search ROM name")
            self.library_search_edit.setToolTip("Поиск по имени файла ROM без учёта регистра" if ru else "Case-insensitive search by ROM filename")
            self.library_search_clear_button.setText("✕ Очистить" if ru else "✕ Clear")
            for combo, labels in ((self.library_scope_filter, ("Все игры", "Избранное", "Недавно запускались") if ru else ("All games", "Favorites", "Recently played")),
                                  (self.library_sort_filter, ("Имя A–Я", "Платформа", "Последний запуск") if ru else ("Name A–Z", "Platform", "Last launched"))):
                for index, label in enumerate(labels):
                    if index < combo.count():
                        combo.setItemText(index, label)
        if ru:
            self.library_title.setText("📚 БИБЛИОТЕКА"); self.library_hint.setText("Игры не копируются и не перемещаются — библиотека хранит только пути к вашим ROM-файлам."); self.library_add_folder_button.setText("📁 Добавить папку"); self.library_scan_button.setText("🔄 Сканировать"); self.library_remove_folder_button.setText("✕ Удалить папку")
            self.saves_title.setText("💾 СОХРАНЕНИЯ"); self._set_saves_gamepad_help(True)
            self.save_selected_button.setText("💾 Сохранить состояние")
            self.delete_selected_button.setText("🗑 Удалить состояние")
            self.load_selected_button.setText("📂 Загрузить состояние")
            self.about_title.setText("О программе")
            self.about_name.setText("BlackBoxEmu Retro Legacy")
            self.about_version.setText("Версия 2.0.1 · выпуск 18.12.2026")
            self.about_desc.setText(
                "BlackBoxEmu Retro Legacy — Windows-фронтенд для запуска классических "
                "игр через libretro. Объединяет библиотеку ROM, настройку контроллеров, "
                "параметры изображения и звука, а также сохранение и загрузку игровых состояний."
            )
            self.about_systems.setText(
                "🎮 Поддерживаемые ядра · 4\n"
                "Genesis Plus GX — Mega Drive / Genesis, Sega CD, Master System, Game Gear\n"
                "bsnes — SNES / Super Famicom, Super Game Boy, BS-X, Sufami Turbo\n"
                "Nestopia — NES / Famicom, FDS, NSF\n"
                "mGBA — Game Boy, Game Boy Color, Game Boy Advance"
            )
            self.about_tech.setText(
                "⚙ Технологии\n"
                "Python · PyQt5 / Qt · SDL2 · libretro API\n"
                "C Native Bridge · SDL2 GameController\n"
                "Звук: WASAPI Shared (основной) · waveOut (резерв)\n"
                "Видео: QOpenGLWidget / QPainter · GLSL · адаптивный viewport"
            )
            self.about_author.setText(
                "Разработчик: XITRbIY\n"
                "© 2026 XITRbIY. Все права защищены.\n"
                "BlackBoxEmu Retro Legacy\n"
                "Оригинальные материалы: GPLv3"
            )
            self.about_copyright.setText("© 2026 XITRbIY\nBlackBoxEmu Retro Legacy\nOriginal materials: GPLv3; third-party terms apply.")
            self.about_licenses_button.setText("⚖ Лицензии и правовая информация")
            self.about_legal_button.setText("📁 Открыть LICENSES")
            self.about_system_info_button.setText("🖥 Системная информация")
        else:
            self.library_title.setText("📚 LIBRARY"); self.library_hint.setText("Games are not copied or moved — the library stores only paths to your ROM files."); self.library_add_folder_button.setText("📁 Add Folder"); self.library_scan_button.setText("🔄 Scan"); self.library_remove_folder_button.setText("✕ Remove Folder")
            self.saves_title.setText("💾 SAVES"); self._set_saves_gamepad_help(False)
            self.save_selected_button.setText("💾 Save State")
            self.delete_selected_button.setText("🗑 Delete State")
            self.load_selected_button.setText("📂 Load State")
            self.about_title.setText("About")
            self.about_name.setText("BlackBoxEmu Retro Legacy")
            self.about_version.setText("Version 2.0.1 · released 18.12.2026")
            self.about_desc.setText(
                "BlackBoxEmu Retro Legacy is a Windows frontend for classic games powered "
                "by libretro. It brings together a ROM library, controller configuration, "
                "video and audio settings, and save-state management."
            )
            self.about_systems.setText(
                "🎮 Supported cores · 4\n"
                "Genesis Plus GX — Mega Drive / Genesis, Sega CD, Master System, Game Gear\n"
                "bsnes — SNES / Super Famicom, Super Game Boy, BS-X, Sufami Turbo\n"
                "Nestopia — NES / Famicom, FDS, NSF\n"
                "mGBA — Game Boy, Game Boy Color, Game Boy Advance"
            )
            self.about_tech.setText(
                "⚙ Technologies\n"
                "Python · PyQt5 / Qt · SDL2 · libretro API\n"
                "C native bridge · SDL2 GameController\n"
                "Audio: WASAPI Shared (primary) · waveOut (fallback)\n"
                "Video: QOpenGLWidget / QPainter · GLSL · adaptive viewport"
            )
            self.about_author.setText(
                "Developed by XITRbIY\n"
                "© 2026 XITRbIY. All rights reserved.\n"
                "BlackBoxEmu Retro Legacy\n"
                "Original materials: GPLv3"
            )
            self.about_copyright.setText("© 2026 XITRbIY\nBlackBoxEmu Retro Legacy\nOriginal materials: GPLv3; third-party terms apply.")
            self.about_licenses_button.setText("⚖ Licenses & legal information")
            self.about_legal_button.setText("📁 Open LICENSES")
            self.about_system_info_button.setText("🖥 System information")
        self.return_game_from_saves_button.setText("🎮 Вернуться в игру" if ru else "🎮 Return to Game")
        self.refresh_state_slots()
        self.update_controls_text()

    def _update_game_menu_texts(self):
        ru = self.current_lang == "RU"
        self.menu_title.setText("ИГРА НА ПАУЗЕ" if ru else "GAME PAUSED")
        texts_ru = ["▶ Продолжить", "💾 Сохранения", "💿 Управление дисками", "🔄 Перезапустить игру", "⚙ Настройки", "🎮 Управление", "🏠 Выйти на рабочий стол"]
        texts_en = ["▶ Resume", "💾 Saves", "💿 Disk Control", "🔄 Restart Game", "⚙ Settings", "🎮 Controls", "🏠 Exit to Desktop"]
        for b, text in zip(self.game_menu_buttons, texts_ru if ru else texts_en): b.setText(text)

    def open_disk_control(self):
        if not self.is_rom_loaded:
            return
        bridge = getattr(self, "bridge", None)
        active_engine = getattr(bridge, "_active_engine", "genesis") if bridge else "genesis"
        if self._is_active_nestopia_fds():
            self.menu_action(
                "FDS: LB / F6 — сменить сторону A/B; RB / F7 — переключить диск (если их несколько)."
                if self.current_lang == "RU" else
                "FDS: LB / F6 changes side A/B; RB / F7 switches disk (when multiple disks are present)."
            )
            return
        if not bridge or not bridge.disk_control_available():
            self.menu_action("Управление дисками недоступно: ядро не предоставило Sega CD disk-control интерфейс." if self.current_lang == "RU" else "Disk Control is unavailable: the core did not provide a Sega CD disk-control interface.")
            return
        if self.disk_control_frame:
            self.close_disk_control(); return
        frame = QFrame(self.pages); frame.setObjectName("GameMenu"); frame.setAttribute(Qt.WA_TranslucentBackground, True); frame.setAttribute(Qt.WA_StyledBackground, True)
        layout = QVBoxLayout(frame); layout.setContentsMargins(14, 14, 14, 14); layout.setSpacing(6)
        ru = self.current_lang == "RU"
        title = QLabel("УПРАВЛЕНИЕ ДИСКАМИ" if ru else "DISK CONTROL"); title.setObjectName("GameMenuTitle"); title.setAlignment(Qt.AlignCenter); layout.addWidget(title)
        self.disk_control_status = QLabel(); self.disk_control_status.setObjectName("GameMenuStatus"); self.disk_control_status.setAlignment(Qt.AlignCenter); layout.addWidget(self.disk_control_status)
        eject = QPushButton("💿 Открыть лоток" if ru else "💿 Eject Disk")
        insert = QPushButton("💿 Закрыть лоток" if ru else "💿 Insert Disk")
        prev = QPushButton("◀ Предыдущий диск" if ru else "◀ Previous Disk")
        nxt = QPushButton("Следующий диск ▶" if ru else "Next Disk ▶")
        close = QPushButton("↩ Вернуться" if ru else "↩ Back")
        for b in (eject, insert, prev, nxt, close):
            # Match the main in-game menu: buttons are mouse-friendly, never
            # steal Qt focus, and share its compact/fullscreen height policy.
            b.setFocusPolicy(Qt.NoFocus)
            b.setCursor(Qt.PointingHandCursor)
            b.setMinimumHeight(29)
            b.setMaximumHeight(33)
            layout.addWidget(b)
        eject.clicked.connect(lambda: (bridge.disk_set_eject_state(True), self._refresh_disk_control()))
        insert.clicked.connect(lambda: (bridge.disk_set_eject_state(False), self._refresh_disk_control()))
        prev.clicked.connect(lambda: self._disk_select_relative(-1))
        nxt.clicked.connect(lambda: self._disk_select_relative(1))
        close.clicked.connect(self.close_disk_control)
        self.disk_control_frame = frame; self.disk_control_buttons = (eject, insert, prev, nxt, close)
        self.disk_control_index = 0
        # Disk Control is created after the shell's one-time stylesheet install.
        # Register its theme properties explicitly so it never falls back to the
        # platform (Windows Classic) widget style.
        self._refresh_dynamic_game_menu_theme()
        # Disk Control is a separate modal layer: hide the pause menu
        # underneath instead of drawing one GUI menu on top of another.
        self.game_menu.hide()
        frame.show(); frame.raise_(); self._refresh_disk_control(); self._position_disk_control(); self._update_disk_control_selection()
        self.setFocus()

    def _update_disk_control_selection(self):
        for i, button in enumerate(getattr(self, "disk_control_buttons", ())):
            button.setProperty("menuSelected", i == getattr(self, "disk_control_index", 0))
            button.style().unpolish(button); button.style().polish(button); button.update()

    def _disk_control_move(self, delta):
        buttons = getattr(self, "disk_control_buttons", ())
        if not getattr(self, "disk_control_frame", None) or not buttons:
            return
        self.disk_control_index = (self.disk_control_index + int(delta)) % len(buttons)
        self._update_disk_control_selection()

    def _disk_control_activate(self):
        buttons = getattr(self, "disk_control_buttons", ())
        if not getattr(self, "disk_control_frame", None) or not buttons:
            return
        index = getattr(self, "disk_control_index", 0)
        if 0 <= index < len(buttons) and buttons[index].isEnabled():
            buttons[index].click()

    def _position_disk_control(self):
        frame = getattr(self, "disk_control_frame", None)
        if not frame: return
        compact = not bool(self.isFullScreen() or getattr(self, "immersive_fullscreen", False))
        if frame.property("compactWindowed") is None or bool(frame.property("compactWindowed")) != compact:
            frame.setProperty("compactWindowed", compact)
            layout = frame.layout()
            if layout:
                margin, spacing = (13, 5) if compact else (14, 6)
                layout.setContentsMargins(margin, margin, margin, margin); layout.setSpacing(spacing)
            for button in getattr(self, "disk_control_buttons", ()):
                button.setMinimumHeight(31 if compact else 29); button.setMaximumHeight(32 if compact else 33)
            for widget in (frame, *frame.findChildren(QWidget)):
                style = widget.style(); style.unpolish(widget); style.polish(widget); widget.update()
        area = self.pages.rect(); width, min_height = (238, 270) if compact else (264, 300); height = max(min_height, frame.sizeHint().height())
        frame.setGeometry(max(0, (area.width() - width) // 2), max(0, (area.height() - height) // 2), width, height)

    def _refresh_disk_control(self):
        if not getattr(self, "disk_control_frame", None): return
        total = self.bridge.disk_get_num_images(); index = self.bridge.disk_get_image_index(); ejected = self.bridge.disk_get_eject_state()
        if self.current_lang == "RU":
            cur = "нет диска" if index >= total else f"диск {index+1} из {total}"
            tray = "лоток открыт" if ejected else "лоток закрыт"
        else:
            cur = "no disk" if index >= total else f"disk {index+1} of {total}"
            tray = "tray open" if ejected else "tray closed"
        self.disk_control_status.setText(f"{cur} • {tray}")
        multi = total > 1
        self.disk_control_buttons[0].setEnabled(not ejected)
        self.disk_control_buttons[1].setEnabled(ejected)
        self.disk_control_buttons[2].setEnabled(multi and ejected)
        self.disk_control_buttons[3].setEnabled(multi and ejected)

    def _disk_select_relative(self, delta):
        total = self.bridge.disk_get_num_images(); current = self.bridge.disk_get_image_index()
        if total <= 1 or not self.bridge.disk_get_eject_state(): return
        target = (current + int(delta)) % total
        if self.bridge.disk_set_image_index(target): self._refresh_disk_control()

    def close_disk_control(self):
        frame = getattr(self, "disk_control_frame", None)
        if frame: frame.deleteLater()
        self.disk_control_frame = None; self.disk_control_buttons = ()
        # Restore the pause menu exactly as it was before Disk Control opened.
        if getattr(self, "game_menu_open", False):
            self.position_game_menu()
            self.game_menu.show()
            self.game_menu.raise_()
            self._update_menu_selection()
        self.setFocus()
        self.update()

    def exit_to_desktop(self):
        """Close the game and the BlackBoxEmu emulator completely."""
        self.close()

    def update_controls_text(self):
        """Legacy caller retained; the static banner is replaced by live context."""
        self._refresh_status_context()

    def test_audio(self):
        if hasattr(self, "bridge"): self.bridge.test_audio()

    def set_audio_mute(self, muted):
        if hasattr(self, "bridge") and hasattr(self.bridge, "set_audio_mute"):
            self.bridge.set_audio_mute(bool(muted))

    def set_audio_volume(self, volume):
        if hasattr(self, "bridge") and hasattr(self.bridge, "set_audio_volume"):
            self.bridge.set_audio_volume(int(volume))

    def toggle_language(self):
        self.current_lang = "EN" if self.current_lang == "RU" else "RU"
        # Language is a global application preference, so persist it immediately
        # just like the theme. This keeps the selected language after restart.
        try:
            store = self.settings_panel.store
            save_language = getattr(store, "save_language", None)
            if callable(save_language):
                save_language(self.current_lang)
            else:
                data = store.load()
                data["language"] = self.current_lang
                store.save(data)
            self.settings_panel.data["language"] = self.current_lang
        except (OSError, TypeError, ValueError) as exc:
            print(f"[Language] Settings save warning: {exc}")
        self.update_navigation_text(); self.setFocus()

    def _handle_dropped_paths(self, paths):
        """Start a dropped ROM/archive through the existing background loader."""
        if not paths:
            return False
        valid_paths = [
            os.path.abspath(str(path)) for path in paths
            if path and os.path.isfile(path) and str(path).lower().endswith(ALL_CONTENT_EXTENSIONS)
        ]
        if not valid_paths:
            self.set_status(
                "warn",
                "Нет поддерживаемого файла." if self.current_lang == "RU" else "No supported file.",
                5000,
            )
            return False

        path = valid_paths[0]
        if len(valid_paths) > 1:
            suffix = (
                "Загружен первый из нескольких выбранных файлов."
                if self.current_lang == "RU" else
                "Loaded the first of multiple dropped files."
            )
            self.set_status("info", suffix, 3000)

        # LibraryGameLoadThread performs archive extraction and bridge.load_rom
        # away from the GUI thread. Keep drop handling brief so Qt can finish
        # processing the native drag/drop and continue painting/responsiveness.
        started = self._start_library_game_load(path, source_kind="drag_drop")
        if not started and not getattr(self, "_closing", False):
            message = (
                "Загрузка игры уже выполняется."
                if self.current_lang == "RU" else
                "A game load is already in progress."
            )
            self.set_status("info", message, 3000)
        return bool(started)

    def dragEnterEvent(self, event):
        # Keep the OLE hover path cheap. Resolving every QMimeData URL can block
        # Qt on Windows shell providers; supported-file validation happens once
        # the user actually drops, in the deferred drop-processing path.
        mime_data = event.mimeData()
        if mime_data is not None and mime_data.hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()



















    def _release_all_input_states(self):
        try:
            self._release_keyboard_inputs()
            self._release_controller_inputs()
            for player in (0, 1):
                for action in _ALL_ACTIONS:
                    try:
                        self._send_action(action, False, player)
                    except Exception:
                        pass
            self.stick_states.clear()
            self.controller_axis_states.clear()
            bridge = getattr(self, "bridge", None)
            if bridge is not None:
                for port in range(16):
                    try:
                        bridge.send_mouse_state(port, 0, 0, 0)
                        bridge.send_pointer_state(port, 0, 0, False, True)
                        bridge.send_lightgun_state(port, 0, 0, 0, True)
                    except Exception:
                        pass
            self._libretro_last_mouse_pos = None
            self._libretro_mouse_buttons = 0
        except Exception as exc:
            print(f"[Input] release-all warning: {exc!r}")

    def eventFilter(self, obj, event):
        # Startup/teardown events can arrive before/after the full UI exists.
        # Keep the global filter inert outside the initialized window lifetime.
        if not getattr(self, "_ui_ready", False):
            return super().eventFilter(obj, event)

        event_type = event.type()
        # A modal busy operation must not allow the hidden main window to receive
        # gameplay keys through the application-wide filter (notably Escape's
        # menu fallback). Events targeting the busy dialog itself still pass.
        if (getattr(self, "_busy_dialog", None) is not None
                and event_type in (QEvent.KeyPress, QEvent.KeyRelease)
                and isinstance(obj, QWidget) and obj.window() is self):
            return True
        profile_enabled = bool(getattr(self, "_frame_profile_enabled", False))
        if getattr(self, "_game_load_busy", False):
            if event_type in (
                QEvent.MouseButtonPress, QEvent.MouseButtonRelease, QEvent.MouseButtonDblClick,
                QEvent.MouseMove, QEvent.Wheel, QEvent.ContextMenu,
                QEvent.KeyPress, QEvent.KeyRelease, QEvent.Shortcut, QEvent.ShortcutOverride,
                QEvent.DragEnter, QEvent.DragMove, QEvent.Drop,
            ):
                return True
            if event_type in (QEvent.ApplicationDeactivate, QEvent.WindowDeactivate):
                # Inputs were already released before the worker started; do not
                # race the worker by calling native input APIs during core reload.
                return super().eventFilter(obj, event)
        # This is an application-wide filter, so it sees every mouse move,
        # paint, timer and hover event from every widget. Only keyboard routing,
        # app/window deactivation and the opt-in mouse counter need processing.
        # Return before querying the current page or inspecting widget ancestry
        # for events this filter cannot consume.
        pointer_event_types = (
            QEvent.MouseButtonPress, QEvent.MouseButtonRelease, QEvent.MouseMove,
            QEvent.Wheel, QEvent.MouseButtonDblClick,
        )
        game_surface_event = obj is getattr(self, "screen_label", None) and event_type in pointer_event_types
        if event_type not in (
            QEvent.ApplicationDeactivate,
            QEvent.WindowDeactivate,
            QEvent.KeyPress,
            QEvent.KeyRelease,
        ) and not (profile_enabled and event_type == QEvent.MouseMove) and not game_surface_event:
            return super().eventFilter(obj, event)

        if game_surface_event and not getattr(self, "game_menu_open", False):
            try:
                self._forward_game_pointer_event(event)
            except Exception as exc:
                print(f"[Input] pointer routing warning: {exc!r}")

        if profile_enabled and event_type == QEvent.MouseMove:
            self._frame_profile_mouse_moves += 1
        if event_type in (QEvent.ApplicationDeactivate, QEvent.WindowDeactivate):
            self._release_all_input_states()
            return super().eventFilter(obj, event)

        # Restore the V1.1.0 Escape-to-game-menu behavior for events delivered to
        # native-backed children (especially QOpenGLWidget), which do not always
        # propagate key presses to QMainWindow on Windows. Do not intercept Escape
        # in a QMessageBox, QFileDialog, or any other child top-level dialog.
        if (
            event.type() == QEvent.KeyPress
            and not event.isAutoRepeat()
            and event.key() == Qt.Key_Escape
            and isinstance(obj, QWidget)
            and obj.window() is self
        ):
            if getattr(self, "disk_control_frame", None):
                self.close_disk_control()
                event.accept()
                return True
            if self.settings_from_game and self.pages.currentIndex() == 3:
                self.return_to_game_from_settings()
                event.accept()
                return True
            if self.is_rom_loaded:
                self.toggle_game_menu()
                event.accept()
                return True

        # FDS hotkey releases are resolved from the held-source table even if
        # focus or pause state changed after the matching key-down.
        if event_type == QEvent.KeyRelease and not event.isAutoRepeat() and int(event.key()) in (int(getattr(Qt, "Key_F6", 0x01000035)), int(getattr(Qt, "Key_F7", 0x01000036))):
            source = f"FDS_HOTKEY:{int(event.key())}"
            if source in getattr(self, "_keyboard_held_inputs", {}).get(0, {}):
                action = "FDS_SIDE_CHANGE" if event.key() == getattr(Qt, "Key_F6", 0x01000035) else "FDS_DISK_SWITCH"
                self._send_keyboard_action(action, False, 0, source)
                event.accept()
                return True

        # Gameplay keyboard input must reach the active core even when the
        # focused child is QOpenGLWidget/QWidget. The old path relied on
        # parent keyPressEvent propagation, which is not guaranteed for
        # native-backed child widgets on every Windows/Qt combination.
        # Settings and the pause menu keep their existing key handlers.
        if (
            self.pages.currentIndex() == 0
            and self.is_rom_loaded
            and not self.game_menu_open
            and not getattr(self, "game_paused", False)
            and not getattr(self, "_state_operation_pending", False)
            and getattr(self, "_busy_dialog", None) is None
        ):
            if event.type() == QEvent.KeyPress and not event.isAutoRepeat():
                if self._is_active_nestopia_fds() and event.key() in (getattr(Qt, "Key_F6", 0x01000035), getattr(Qt, "Key_F7", 0x01000036)):
                    action = "FDS_SIDE_CHANGE" if event.key() == getattr(Qt, "Key_F6", 0x01000035) else "FDS_DISK_SWITCH"
                    source = f"FDS_HOTKEY:{int(event.key())}"
                    self._send_keyboard_action(action, True, 0, source)
                    event.accept()
                    return True
                token = self._event_key_token(event)
                sent = False
                for player in (0, 1):
                    action = self.keyboard_bindings.get(player, {}).get(token)
                    if action:
                        self._send_keyboard_action(action, True, player, token)
                        sent = True
                if sent:
                    event.accept()
                    return True
            elif event.type() == QEvent.KeyRelease and not event.isAutoRepeat():
                token = self._event_key_token(event)
                sent = False
                for player in (0, 1):
                    action = self.keyboard_bindings.get(player, {}).get(token)
                    if action:
                        self._send_keyboard_action(action, False, player, token)
                        sent = True
                if sent:
                    event.accept()
                    return True
        return super().eventFilter(obj, event)

    def focusOutEvent(self, event):
        self._release_all_input_states()
        super().focusOutEvent(event)

    def keyPressEvent(self, event):
        # GUI/menu navigation may use Qt autorepeat. Gameplay bindings must
        # never receive autorepeat events from the keyboard widget path.
        if event.isAutoRepeat():
            if self.game_menu_open and event.key() in (Qt.Key_Up, Qt.Key_Down):
                self._menu_move(-1 if event.key() == Qt.Key_Up else 1)
                return
            if (not self.game_menu_open and self.pages.currentIndex() != 0
                    and event.key() in (Qt.Key_Up, Qt.Key_Down)):
                self._gui_move(-1 if event.key() == Qt.Key_Up else 1)
                return
            return
        if event.key() == Qt.Key_F11:
            self.toggle_fullscreen()
            return

        if event.key() == Qt.Key_Escape:
            if getattr(self, "disk_control_frame", None):
                self.close_disk_control()
                return
            if self.settings_from_game and self.pages.currentIndex() == 3:
                self.return_to_game_from_settings()
                return
            if self.is_rom_loaded:
                self.toggle_game_menu()
            return

        if self.game_menu_open:
            if event.key() == Qt.Key_Up:
                self._menu_move(-1)
                return
            if event.key() == Qt.Key_Down:
                self._menu_move(1)
                return
            if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
                self._menu_activate()
                return
            if event.key() == Qt.Key_Backspace:
                self._menu_back()
                return
            return

        # Клавиатурная навигация по левому GUI вне игры.
        if self.pages.currentIndex() != 0:
            if event.key() == Qt.Key_Up:
                self._gui_move(-1); return
            if event.key() == Qt.Key_Down:
                self._gui_move(1); return
            if event.key() in (Qt.Key_Return, Qt.Key_Space):
                self._gui_activate(); return
            if event.key() == Qt.Key_Backspace:
                self.switch_page(0); self.gui_nav_index = 0; self._update_gui_selection(); return
            # Any other key belongs to the active GUI page. Never fall through
            # to the game's keyboard map (for example, the Genesis B binding).
            return

        if self._is_active_nestopia_fds() and event.key() in (getattr(Qt, "Key_F6", 0x01000035), getattr(Qt, "Key_F7", 0x01000036)):
            action = "FDS_SIDE_CHANGE" if event.key() == getattr(Qt, "Key_F6", 0x01000035) else "FDS_DISK_SWITCH"
            source = f"FDS_HOTKEY:{int(event.key())}"
            self._send_keyboard_action(action, True, 0, source)
            event.accept()
            return

        if (getattr(self, "game_paused", False)
                or getattr(self, "_state_operation_pending", False)
                or getattr(self, "_busy_dialog", None) is not None):
            return

        token = self._event_key_token(event)
        sent = False
        for player in (0, 1):
            action = self.keyboard_bindings.get(player, {}).get(token)
            if action:
                self._send_keyboard_action(action, True, player, token); sent = True
        if hasattr(self, 'key_tester_label'):
            self.key_tester_label.setText(f"🔥 {token}")
        if sent: event.accept()

    def keyReleaseEvent(self, event):
        if event.isAutoRepeat():
            return
        if int(event.key()) in (int(getattr(Qt, "Key_F6", 0x01000035)), int(getattr(Qt, "Key_F7", 0x01000036))):
            action = "FDS_SIDE_CHANGE" if event.key() == getattr(Qt, "Key_F6", 0x01000035) else "FDS_DISK_SWITCH"
            source = f"FDS_HOTKEY:{int(event.key())}"
            # The held-source table decides whether this was an FDS shortcut;
            # release is safe even if the game was paused or closed meanwhile.
            self._send_keyboard_action(action, False, 0, source)
        # GUI-page keys and paused/modal contexts never produce gameplay key-up
        # events. Any key held before entering a GUI context is released when
        # that context opens, so this early return cannot leave a stuck input.
        if (self.pages.currentIndex() != 0
                or getattr(self, "game_paused", False)
                or getattr(self, "game_menu_open", False)
                or getattr(self, "_state_operation_pending", False)
                or getattr(self, "_busy_dialog", None) is not None):
            return
        token = self._event_key_token(event)
        sent = False
        for player in (0, 1):
            action = self.keyboard_bindings.get(player, {}).get(token)
            if action:
                self._send_keyboard_action(action, False, player, token); sent = True
        if hasattr(self, 'key_tester_label'):
            default_text = "⚡ Нажмите любую клавишу для проверки..." if self.current_lang == "RU" else "⚡ Press any key to test input..."
            self.key_tester_label.setText(default_text)
        if sent: event.accept()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            if self.immersive_fullscreen:
                self.exit_immersive_fullscreen()
            else:
                self.enter_immersive_fullscreen()
            event.accept()

    def mousePressEvent(self, event):
        self.setFocus()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)














    def closeEvent(self, event):
        # Never unload the core while Save/Load State still owns it.
        if getattr(self, "_closing", False):
            event.accept()
            return
        game_load_worker = getattr(self, "_library_game_load_worker", None)
        if game_load_worker is not None and game_load_worker.isRunning():
            self._shutdown_requested = True
            self._drop_queue = []
            for timer_name in ("render_timer", "_sram_timer", "_controller_rescan_timer", "_fps_update_timer"):
                timer = getattr(self, timer_name, None)
                if timer is not None:
                    try:
                        timer.stop()
                    except RuntimeError:
                        pass
            event.ignore()
            return
        if getattr(self, "_state_worker", None) is not None and self._state_worker.isRunning():
            self._shutdown_requested = True
            self._drop_queue = []
            if hasattr(self, 'render_timer'):
                self.render_timer.stop()
            if hasattr(self, '_controller_rescan_timer'):
                self._controller_rescan_timer.stop()
            event.ignore()
            return
        library_worker = getattr(self, "_library_scan_worker", None)
        library_worker_running = library_worker is not None and library_worker.isRunning()
        if library_worker_running or getattr(self, "_library_scan_busy", False) or getattr(self, "_library_render_busy", False):
            self._shutdown_requested = True
            self._drop_queue = []
            if library_worker_running:
                try:
                    library_worker.requestInterruption()
                except RuntimeError:
                    pass
            if hasattr(self, 'render_timer'):
                self.render_timer.stop()
            if hasattr(self, '_controller_rescan_timer'):
                self._controller_rescan_timer.stop()
            if hasattr(self, '_library_scan_pulse_timer'):
                self._library_scan_pulse_timer.stop()
            event.ignore()
            return
        self._closing = True
        # Config writes are asynchronous during interaction; flush the newest
        # atomic snapshot before the process tears down its runtime resources.
        self._save_library_config()
        self._flush_library_config_saves()
        self._flush_theme_settings_persist()
        # The settings panel can enumerate WASAPI endpoints off-thread. Do not
        # tear down the native bridge while a ctypes call still uses its exports.
        settings_panel = getattr(self, "settings_panel", None)
        stop_audio_refresh = getattr(settings_panel, "_wait_for_audio_output_device_refresh", None)
        if callable(stop_audio_refresh):
            stop_audio_refresh()
        try:
            self._sram_timer.stop()
        except Exception:
            pass
        app = QApplication.instance()
        if app is not None:
            try: app.removeEventFilter(self)
            except Exception: pass
        self._release_all_input_states()
        self._drop_queue = []
        self._drop_processing = False

        if hasattr(self, 'render_timer'):
            self.render_timer.stop()
        if hasattr(self, '_ui_profile_timer'):
            self._ui_profile_timer.stop()
        if hasattr(self, '_controller_rescan_timer'):
            self._controller_rescan_timer.stop()

        try:
            if hasattr(self, 'bridge'):
                try:
                    self.bridge.close()
                except Exception as exc:
                    print("[Shutdown] Bridge warning:", repr(exc))
                finally:
                    self._cleanup_active_archive_temp()
            else:
                self._cleanup_active_archive_temp()
        except Exception as exc:
            print("[Shutdown] Bridge warning:", repr(exc))
        finally:
            for ctrl in list(self.controllers.values()):
                try:
                    sdl2.SDL_GameControllerClose(ctrl)
                except Exception:
                    pass
            self.controllers.clear()
            self._controller_metadata.clear()
            try:
                sdl2.SDL_Quit()
            except Exception:
                pass

            # PySDL2 stores the exact native SDL2 handle in sdl2.dll._dll.
            # Release THAT ctypes handle rather than calling FreeLibrary on a
            # module handle obtained with GetModuleHandleW(). The latter can
            # decrement an unrelated reference and leaves ctypes owning a
            # stale handle, which can keep the process alive or cause a second
            # unload during interpreter shutdown.
            try:
                sdl_binding = getattr(sdl2, "dll", None)
                sdl_ctypes = getattr(sdl_binding, "_dll", None)
                if hasattr(self, "bridge") and self.bridge is not None:
                    self.bridge._force_unload_ctypes_dll(sdl_ctypes, "SDL2.dll (PySDL2 handle)")
                if sdl_ctypes is not None:
                    try:
                        sdl_binding._dll = None
                    except Exception:
                        pass
            except Exception as exc:
                print("[SDL2] Shutdown unload warning:", repr(exc))

            global _sdl_dll_directory_cookie
            try:
                if _sdl_dll_directory_cookie is not None:
                    _sdl_dll_directory_cookie.close()
            except Exception as exc:
                print("[SDL2] DLL directory cookie close warning:", repr(exc))
            finally:
                _sdl_dll_directory_cookie = None

            event.accept()
            app = QApplication.instance()
            if app is not None:
                # Drop the native window and flush DeferredDelete events before
                # returning to PyInstaller's bootloader cleanup phase.
                try:
                    self.deleteLater()
                    app.processEvents()
                except Exception:
                    pass
                app.quit()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())
