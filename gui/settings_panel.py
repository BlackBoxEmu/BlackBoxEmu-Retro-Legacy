import ctypes
import os

from core_catalog import (
    SYSTEMS, canonical_system, canonical_engine, engine_display_items, system_specs_for_engine,
    region_choices_for_engine, region_engine_for_selection, migrate_legacy_region_preferences,
    engine_for_system,
)
from gui.controller_profiles import (
    CONTROLLER_ACTION_KEYS, CONTROLLER_SUPPORTED_ACTIONS,
    UNUSED as CONTROLLER_UNUSED, make_default_controller_profiles, normalize_controller_profiles,
)
from gui.keyboard_profiles import (
    KEYBOARD_ACTION_KEYS, KEYBOARD_SUPPORTED_ACTIONS, KEYBOARD_UNUSED,
    make_default_keyboard_profiles, normalize_keyboard_profiles,
)
from gui.shader_manager import ShaderManager
from gui.video_modes import (
    RESOLUTION_CHOICES_EN, RESOLUTION_CHOICES_RU,
    normalize_resolution_mode,
)

from PyQt5.QtCore import Qt, pyqtSignal, QTimer, QPoint, QEvent, QPropertyAnimation, QEasingCurve, pyqtProperty, QSize, QThread
from PyQt5.QtGui import QPainter, QPen, QColor
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QGridLayout, QLabel, QComboBox, QApplication,
    QCheckBox, QSlider, QPushButton, QLineEdit, QFileDialog, QGroupBox,
    QTabWidget, QTabBar, QScrollArea, QMessageBox, QDialog, QFrame, QSizePolicy, QListWidget, QListWidgetItem,
    QAbstractItemView, QScrollBar, QAbstractButton
)



from gui.bios_catalog import scan_bios_folder, format_bios_summary, resolve_bios_directory
from gui.settings_constants import NESTOPIA_FDS_SAVE_CHOICES, NESTOPIA_PALETTE_CHOICES
from gui.settings_store import SettingsStore
from gui.settings_widgets import (
    CoreOptionSlider, GamepadCursorOverlay, GamepadSelectionOverlay, StickSettingsSlider, ToggleSwitch,
    FullWidthTabBar, _BBSelectPopup, FixedPopupComboBox,
)
from gui.settings_pages import SettingsPagesMixin
from gui.settings_shader_dialogs import SettingsShaderDialogsMixin






def _display_config_friendly_names():
    """Return active Windows monitor EDID names keyed by the matching GDI source.

    QueryDisplayConfig provides the active source/target mapping. The source's
    viewGdiDeviceName is the same identifier exposed by QScreen.name() (for
    example ``DISPLAY1``); the target's monitorFriendlyDeviceName is
    the human-readable monitor name reported by Windows/EDID.
    """
    if os.name != "nt":
        return {}
    try:
        from ctypes import wintypes

        class LUID(ctypes.Structure):
            _fields_ = [("LowPart", wintypes.DWORD), ("HighPart", wintypes.LONG)]

        class DEVICE_INFO_HEADER(ctypes.Structure):
            _fields_ = [
                ("type", wintypes.UINT), ("size", wintypes.UINT),
                ("adapterId", LUID), ("id", wintypes.UINT),
            ]

        class PATH_SOURCE_INFO(ctypes.Structure):
            _fields_ = [
                ("adapterId", LUID), ("id", wintypes.UINT),
                ("modeInfoIdx", wintypes.UINT), ("statusFlags", wintypes.UINT),
            ]

        class RATIONAL(ctypes.Structure):
            _fields_ = [("Numerator", wintypes.UINT), ("Denominator", wintypes.UINT)]

        class PATH_TARGET_INFO(ctypes.Structure):
            _fields_ = [
                ("adapterId", LUID), ("id", wintypes.UINT),
                ("modeInfoIdx", wintypes.UINT), ("outputTechnology", wintypes.UINT),
                ("rotation", wintypes.UINT), ("scaling", wintypes.UINT),
                ("refreshRate", RATIONAL), ("scanLineOrdering", wintypes.UINT),
                ("targetAvailable", wintypes.BOOL), ("statusFlags", wintypes.UINT),
            ]

        class PATH_INFO(ctypes.Structure):
            _fields_ = [
                ("sourceInfo", PATH_SOURCE_INFO),
                ("targetInfo", PATH_TARGET_INFO),
                ("flags", wintypes.UINT),
            ]

        class SOURCE_DEVICE_NAME(ctypes.Structure):
            _fields_ = [
                ("header", DEVICE_INFO_HEADER),
                ("viewGdiDeviceName", wintypes.WCHAR * 32),
            ]

        class TARGET_DEVICE_NAME(ctypes.Structure):
            _fields_ = [
                ("header", DEVICE_INFO_HEADER),
                ("flags", wintypes.UINT), ("outputTechnology", wintypes.UINT),
                ("edidManufactureId", wintypes.WORD),
                ("edidProductCodeId", wintypes.WORD),
                ("connectorInstance", wintypes.UINT),
                ("monitorFriendlyDeviceName", wintypes.WCHAR * 64),
                ("monitorDevicePath", wintypes.WCHAR * 128),
            ]

        # Guard the ctypes declarations against accidental ABI drift. These
        # sizes follow the Windows SDK declarations (including native padding
        # and 2-byte Windows WCHAR arrays).
        if (ctypes.sizeof(DEVICE_INFO_HEADER) != 20
                or ctypes.sizeof(PATH_SOURCE_INFO) != 20
                or ctypes.sizeof(PATH_TARGET_INFO) != 48
                or ctypes.sizeof(PATH_INFO) != 72
                or ctypes.sizeof(SOURCE_DEVICE_NAME) != 84
                or ctypes.sizeof(TARGET_DEVICE_NAME) != 420):
            raise RuntimeError("Unexpected Windows DisplayConfig structure layout")

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        get_buffer_sizes = user32.GetDisplayConfigBufferSizes
        get_buffer_sizes.argtypes = [wintypes.UINT, ctypes.POINTER(wintypes.UINT), ctypes.POINTER(wintypes.UINT)]
        get_buffer_sizes.restype = wintypes.LONG
        query_config = user32.QueryDisplayConfig
        query_config.argtypes = [
            wintypes.UINT, ctypes.POINTER(wintypes.UINT), ctypes.POINTER(PATH_INFO),
            ctypes.POINTER(wintypes.UINT), ctypes.c_void_p, ctypes.POINTER(wintypes.UINT),
        ]
        query_config.restype = wintypes.LONG
        get_device_info = user32.DisplayConfigGetDeviceInfo
        get_device_info.argtypes = [ctypes.POINTER(DEVICE_INFO_HEADER)]
        get_device_info.restype = wintypes.LONG

        qdc_only_active_paths = 0x00000002
        error_insufficient_buffer = 122
        displayconfig_path_active = 0x00000001
        displayconfig_get_source_name = 1
        displayconfig_get_target_name = 2

        def normalize_device_name(value):
            text = str(value or "").strip().replace("/", "\\").casefold()
            return text[4:] if text.startswith("\\\\.\\") else text

        # Display topology may change between GetDisplayConfigBufferSizes and
        # QueryDisplayConfig. Retry only the documented insufficient-buffer case.
        paths = None
        for _attempt in range(3):
            path_count = wintypes.UINT(0)
            mode_count = wintypes.UINT(0)
            status = get_buffer_sizes(qdc_only_active_paths, ctypes.byref(path_count), ctypes.byref(mode_count))
            if status != 0:
                raise OSError(int(status), "GetDisplayConfigBufferSizes failed")
            path_array = (PATH_INFO * max(1, int(path_count.value)))()
            # DISPLAYCONFIG_MODE_INFO is 64 bytes in the Windows SDK. We do not
            # inspect mode records here, but QueryDisplayConfig requires storage.
            mode_buffer = ctypes.create_string_buffer(max(64, int(mode_count.value) * 64))
            actual_paths = wintypes.UINT(path_count.value)
            actual_modes = wintypes.UINT(mode_count.value)
            status = query_config(
                qdc_only_active_paths, ctypes.byref(actual_paths), path_array,
                ctypes.byref(actual_modes), ctypes.cast(mode_buffer, ctypes.c_void_p), None,
            )
            if status == 0:
                paths = path_array[:int(actual_paths.value)]
                break
            if status != error_insufficient_buffer:
                raise OSError(int(status), "QueryDisplayConfig failed")
        if paths is None:
            raise OSError(error_insufficient_buffer, "Display topology kept changing during enumeration")

        result = {}
        generic_names = {"", "generic pnp monitor", "generic non-pnp monitor", "monitor", "unknown"}
        for path in paths:
            if not (int(path.flags) & displayconfig_path_active):
                continue
            if not bool(path.targetInfo.targetAvailable):
                continue

            source = SOURCE_DEVICE_NAME()
            source.header.type = displayconfig_get_source_name
            source.header.size = ctypes.sizeof(SOURCE_DEVICE_NAME)
            source.header.adapterId = path.sourceInfo.adapterId
            source.header.id = path.sourceInfo.id
            if get_device_info(ctypes.byref(source.header)) != 0:
                continue
            source_key = normalize_device_name(source.viewGdiDeviceName)
            if not source_key:
                continue

            target = TARGET_DEVICE_NAME()
            target.header.type = displayconfig_get_target_name
            target.header.size = ctypes.sizeof(TARGET_DEVICE_NAME)
            target.header.adapterId = path.targetInfo.adapterId
            target.header.id = path.targetInfo.id
            if get_device_info(ctypes.byref(target.header)) != 0:
                continue
            friendly = str(target.monitorFriendlyDeviceName or "").strip()
            if friendly.casefold() in generic_names:
                continue

            existing = result.get(source_key, [])
            if friendly.casefold() not in {name.casefold() for name in existing}:
                existing.append(friendly)
            result[source_key] = existing

        return {key: " / ".join(names) for key, names in result.items() if names}
    except Exception as exc:
        print(f"[Settings][VIDEO] DisplayConfig monitor-name enumeration unavailable: {exc!r}")
        return {}


def _display_device_friendly_names():
    """Return Windows display-device friendly names keyed by QScreen.name().

    QScreen.name() commonly exposes a technical identifier such as DISPLAY1
    on Windows, while manufacturer()/model() may be empty. EnumDisplayDevicesW
    supplies the monitor's friendly EDID name without adding a dependency.
    """
    if os.name != "nt":
        return {}
    try:
        from ctypes import wintypes

        class DISPLAY_DEVICEW(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("DeviceName", wintypes.WCHAR * 32),
                ("DeviceString", wintypes.WCHAR * 128),
                ("StateFlags", wintypes.DWORD),
                ("DeviceID", wintypes.WCHAR * 128),
                ("DeviceKey", wintypes.WCHAR * 128),
            ]

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        enum_displays = user32.EnumDisplayDevicesW
        enum_displays.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(DISPLAY_DEVICEW), wintypes.DWORD]
        enum_displays.restype = wintypes.BOOL
        attached_to_desktop = 0x00000001
        generic_monitor_names = {"generic pnp monitor", "generic non-pnp monitor", "monitor"}

        def normalize_device_name(value):
            text = str(value or "").strip().replace("/", "\\").casefold()
            if text.startswith("\\\\.\\"):
                text = text[4:]
            return text

        result = {}
        adapter_index = 0
        while adapter_index < 64:
            adapter = DISPLAY_DEVICEW()
            adapter.cb = ctypes.sizeof(DISPLAY_DEVICEW)
            if not enum_displays(None, adapter_index, ctypes.byref(adapter), 0):
                break
            adapter_index += 1
            if not (int(adapter.StateFlags) & attached_to_desktop):
                continue

            friendly = ""
            monitor_index = 0
            while monitor_index < 16:
                monitor = DISPLAY_DEVICEW()
                monitor.cb = ctypes.sizeof(DISPLAY_DEVICEW)
                if not enum_displays(adapter.DeviceName, monitor_index, ctypes.byref(monitor), 0):
                    break
                monitor_index += 1
                # When EnumDisplayDevicesW is called for a specific adapter,
                # its child entries already represent that adapter's monitor
                # targets. Some Windows drivers do not set ATTACHED_TO_DESKTOP
                # on the child record, so do not filter the friendly name by
                # the child's StateFlags.
                candidate = str(monitor.DeviceString or "").strip()
                if candidate and candidate.casefold() not in generic_monitor_names:
                    friendly = candidate
                    break
                if candidate and not friendly:
                    friendly = candidate
            if not friendly:
                friendly = str(adapter.DeviceString or "").strip()
            if friendly:
                result[normalize_device_name(adapter.DeviceName)] = friendly
        return result
    except Exception as exc:
        print(f"[Settings][VIDEO] Windows display-name enumeration unavailable: {exc!r}")
        return {}



class _AudioOutputDeviceRefreshThread(QThread):
    """Enumerate SDL/WASAPI playback endpoints without blocking Qt's GUI loop."""
    devices_ready = pyqtSignal(object)

    def __init__(self, bridge, parent=None):
        super().__init__(parent)
        self._bridge = bridge

    def run(self):
        try:
            bridge = self._bridge
            names = bridge.get_audio_output_devices() if bridge is not None and hasattr(bridge, "get_audio_output_devices") else []
        except Exception as exc:
            names = []
            print(f"[Settings][AUDIO] Background endpoint enumeration failed: {exc!r}")
        self.devices_ready.emit(list(names or []))


class SettingsPanel(QWidget, SettingsPagesMixin, SettingsShaderDialogsMixin):
    settings_changed = pyqtSignal(dict)
    stick_settings_changed = pyqtSignal(int, int)
    bios_scan_updated = pyqtSignal(object)
    audio_test_requested = pyqtSignal()
    audio_mute_changed = pyqtSignal(bool)
    return_to_game_requested = pyqtSignal()
    mgba_core_option_choices_changed = pyqtSignal(str, object)

    def __init__(self, base_dir, parent=None, default_bios_dir=None):
        super().__init__(parent)
        # Fullscreen-safe mouse routing. Keep this as an application-level
        # observer, but restrict handling to this SettingsPanel's own top-level
        # window. Installing the filter only on self.window() would miss mouse
        # events delivered directly to child controls (buttons, sliders, combos).
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)
        self.store = SettingsStore(base_dir)
        self.mgba_core_option_choices_changed.connect(self._apply_mgba_core_option_choices)
        self.default_bios_dir = os.path.abspath(str(default_bios_dir)) if default_bios_dir else os.path.join(self.store.base_dir, "bios")
        self.shader_manager = ShaderManager(base_dir)
        self.shader_manager.ensure_directory()
        self.data = self.store.load()
        self._active_core_context = None
        self._core_settings_selected = "genesis"
        self._core_settings_selectors = {}
        self._controller_profile_engine = None
        self._keyboard_profile_engine = None
        self.controller_profile_info_labels = []
        self._region_preferences = {"shared": str(self.data.get("system_region", "auto") or "auto")}
        self._region_combo_engine = "genesis"
        self._dirty_settings_tabs = set()
        self.current_lang = "RU"
        self.capture_target = None
        self._gamepad_focus_index = 0
        self._gamepad_cursor_region = "page"
        self._gamepad_widgets_cache = {}
        # The first refresh runs while the panel is still hidden, when only the
        # footer buttons may appear visible to Qt. Do not preserve that temporary
        # selection when the actual settings page is shown for the first time.
        self._gamepad_has_been_shown = False
        # Track each tab's last visible chain so dynamic core options can hide or
        # disable controls without shifting the cursor to an unrelated setting.
        self._gamepad_visible_chain_ids = {}
        # Track the one active visual cursor so normal navigation can clear it
        # directly instead of scanning every widget on all settings pages.
        self._gamepad_selected_widget = None
        # Paint the gamepad outline in a non-layout sibling overlay so changing
        # cursor state never changes a row's sizeHint or nudges nearby settings.
        self._gamepad_selection_overlay = GamepadSelectionOverlay(self)
        self._gamepad_selection_overlay_target = None
        # Coalesce rapid shader-selection changes into one runtime update.
        # Gamepad navigation moves a QComboBox with setCurrentIndex(), so
        # currentIndexChanged remains the correct signal; the debounce keeps
        # rapid left/right changes from recompiling/reopening runtime systems
        # for every intermediate shader.
        self._shader_emit_timer = QTimer(self)
        self._shader_emit_timer.setSingleShot(True)
        self._shader_emit_timer.setInterval(100)
        self._shader_emit_timer.timeout.connect(self._emit_shader_settings_changed_now)
        # Coalesce rapid stick-slider changes into one runtime update.
        # This prevents _apply_stick_settings() from repeatedly releasing
        # active stick directions while the user is dragging the slider.
        self._stick_emit_timer = QTimer(self)
        self._stick_emit_timer.setSingleShot(True)
        self._stick_emit_timer.setInterval(80)
        self._stick_emit_timer.timeout.connect(self._emit_stick_settings_changed_now)
        self._build()
        self._refresh_video_output_screens()
        app = QApplication.instance()
        if app is not None:
            try:
                app.screenAdded.connect(self._refresh_video_output_screens)
                app.screenRemoved.connect(self._refresh_video_output_screens)
            except Exception:
                pass
        self._load_widgets()
        self._refresh_gamepad_selection()
        self._connect_dirty_signals()
        self.set_active_core_context(None)
        self._audio_output_refresh_thread = None
        self._audio_output_refresh_pending = False
        QTimer.singleShot(0, self._refresh_audio_output_devices)

    def refresh_libretro_tools_state(self, host=None):
        """Refresh the Systems/Cheats and Controls/Input Devices entry points."""
        host = host or self.window()
        bridge = getattr(host, "bridge", None)
        loaded = bool(getattr(host, "is_rom_loaded", False) and bridge is not None)
        engine = str(getattr(bridge, "_active_engine", "") or "").casefold() if bridge is not None else ""
        rom_path = str(getattr(bridge, "current_rom_path", "") or "") if bridge is not None else ""
        game_name = os.path.splitext(os.path.basename(rom_path))[0] if rom_path else ""
        language_ru = getattr(self, "current_lang", "RU") == "RU"

        cheat_api = False
        if loaded and hasattr(bridge, "core_cheat_api_available"):
            try:
                cheat_api = bool(bridge.core_cheat_api_available())
            except Exception:
                cheat_api = False
        if hasattr(self, "system_cheats_button"):
            # The editor/import/export is useful for a loaded ROM even when the
            # currently built native bridge cannot apply codes yet.
            self.system_cheats_button.setEnabled(bool(loaded))
        if hasattr(self, "system_cheats_status"):
            if not loaded:
                status = "Менеджер читов доступен после загрузки игры." if language_ru else "The cheat manager is available after a game is loaded."
            elif not cheat_api:
                status = ("Профиль этой игры можно редактировать и сохранять. Применение кодов станет доступно после пересборки native bridge с Cheat API." if language_ru else
                          "This game's cheat profile can be edited and saved. Applying codes requires rebuilding the native bridge with Cheat API support.")
            else:
                core_label = {"genesis": "Genesis Plus GX", "bsnes": "bsnes", "nestopia": "Nestopia", "mgba": "mGBA"}.get(engine, engine or "Libretro")
                status = (f"Текущая игра: {game_name or 'ROM'} · Ядро: {core_label}. Профиль читов хранится отдельно для этой игры." if language_ru else
                          f"Current game: {game_name or 'ROM'} · Core: {core_label}. Cheat profiles are stored separately for this game.")
            self.system_cheats_status.setText(status)

        # Input-device profiles are core-scoped, not ROM-scoped. Allow editing
        # them before a game is launched by resolving the selected Systems core.
        configured_engine = canonical_engine(self.engine_combo.currentData() if hasattr(self, "engine_combo") else "auto")
        if configured_engine == "auto":
            try:
                configured_engine = engine_for_system(self.system_combo.currentData() if hasattr(self, "system_combo") else "")
            except (KeyError, TypeError, ValueError):
                configured_engine = ""
        input_engine = engine if loaded and engine in {"genesis", "bsnes", "nestopia", "mgba"} else configured_engine
        supported_input = input_engine in {"genesis", "bsnes", "nestopia", "mgba"}
        if hasattr(self, "libretro_input_devices_button"):
            self.libretro_input_devices_button.setEnabled(bool(bridge is not None and supported_input))
        if hasattr(self, "libretro_input_devices_status"):
            if not supported_input:
                status = "Выбери поддерживаемое ядро в разделе Системные." if language_ru else "Select a supported core in the Systems section."
            else:
                core_label = {"genesis": "Genesis Plus GX", "bsnes": "bsnes", "nestopia": "Nestopia", "mgba": "mGBA"}.get(input_engine, input_engine)
                status = (f"Ядро профиля: {core_label}. Можно настроить до запуска игры; профиль сохраняется отдельно для каждого ядра." if language_ru else
                          f"Profile core: {core_label}. Configure it before launching a game; each core has its own saved profile.")
            self.libretro_input_devices_status.setText(status)

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        self.tabs = QTabWidget()
        self.tabs.setObjectName("SettingsTabs")
        # V1.6: compact 26px tabs with an explicit 3px gap between tabs.
        self.tabs.setTabBar(FullWidthTabBar(self.tabs))
        self.tabs.tabBar().setDrawBase(False)
        self.tabs.tabBar().setFixedHeight(26)
        root.addWidget(self.tabs)

        self.video_page = self._video_page()
        self.audio_page = self._audio_page()
        self.controls_page = self._controls_page()
        self.systems_page = self._systems_page()
        # Preserve the original Game tab as a navigation control back to emulation.
        self.game_return_page = QWidget()
        self.tabs.addTab(self.game_return_page, "🎮 Игра")
        self.tabs.addTab(self.video_page, "🖼️ Видео")
        self.tabs.addTab(self.audio_page, "🔊 Звук")
        self.tabs.addTab(self.controls_page, "🕹️ Управление")
        self.tabs.addTab(self.systems_page, "⚙️ Системные")
        self.tabs.setFocusPolicy(Qt.StrongFocus)
        self.tabs.setCurrentIndex(1)
        self.tabs.currentChanged.connect(self._handle_tab_change)

        bottom = QHBoxLayout()
        self.save_btn = QPushButton("💾 Сохранить настройки")
        self.save_btn.setFocusPolicy(Qt.StrongFocus)
        self.save_btn.setObjectName("SaveSettingsButton")
        self.reset_btn = QPushButton("↺ Сбросить")
        self.reset_btn.setFocusPolicy(Qt.StrongFocus)
        self.reset_btn.setObjectName("ResetSettingsButton")
        self.return_game_btn = QPushButton("🎮 Вернуться в игру")
        self.return_game_btn.setObjectName("ReturnToGameButton")
        self.save_btn.clicked.connect(self.save)
        self.reset_btn.clicked.connect(self.reset)
        self.return_game_btn.clicked.connect(self.return_to_game_requested.emit)
        bottom.addWidget(self.save_btn)
        bottom.addWidget(self.reset_btn)
        bottom.addStretch()
        bottom.addWidget(self.return_game_btn)
        root.addLayout(bottom)

    def _handle_tab_change(self, index):
        # Preserve the V1.1.6 Settings navigation behavior for the left sidebar:
        # selecting a section immediately selects its first control and refreshes
        # the gamepad cursor on that newly visible page.
        if index == 0:
            host = self.window()
            if not getattr(host, "is_rom_loaded", False):
                # There is no game page to return to yet. Keep the settings
                # panel on the first real settings tab instead of exposing the
                # empty navigation page.
                self.tabs.blockSignals(True)
                try:
                    self.tabs.setCurrentIndex(1)
                finally:
                    self.tabs.blockSignals(False)
                self._gamepad_cursor_region = "tabs"
                self._gamepad_focus_index = 0
                self._refresh_gamepad_selection()
                return
            self.return_to_game_requested.emit()
            return
        if index in (3, 4):
            # V1.1.7-only core tools status remains refreshed on Controls/Systems.
            self.refresh_libretro_tools_state()
        self._gamepad_focus_index = 0
        self._refresh_gamepad_selection()

    def set_mgba_core_option_choices(self, key, choices):
        """Thread-safe entry point used by the bridge's SET_VARIABLES callback."""
        self.mgba_core_option_choices_changed.emit(str(key or ""), list(choices or []))

    def _apply_mgba_core_option_choices(self, key, choices):
        """Populate runtime-generated mGBA choices without dirtying the profile."""
        if key != "mgba_gb_colors" or not hasattr(self, "mgba_gb_colors"):
            return
        tokens = []
        for value in choices or []:
            token = str(value or "").strip()
            if token and len(token) <= 160 and not any(ord(ch) < 32 or ch in "|;" for ch in token):
                if token not in tokens:
                    tokens.append(token)
        if not tokens:
            return
        combo = self.mgba_gb_colors
        current = combo.currentData()
        saved = self.data.get("mgba_gb_colors", "Grayscale") if isinstance(self.data, dict) else "Grayscale"
        # Before the first core launch the combo contains only a placeholder;
        # prioritize the persisted palette when the dynamic catalogue arrives.
        # Later catalogue refreshes retain the user's live selection.
        if not hasattr(self, "_mgba_palette_choices") and saved in tokens:
            preferred = saved
        else:
            preferred = current if current in tokens else saved
        combo.blockSignals(True)
        try:
            combo.clear()
            for token in tokens:
                combo.addItem(token, token)
            index = combo.findData(preferred)
            combo.setCurrentIndex(index if index >= 0 else 0)
        finally:
            combo.blockSignals(False)
        self._mgba_palette_choices = tuple(tokens)

    def _update_mgba_controls(self, *args):
        """Apply only mGBA's own option dependencies, not the launch-core choice."""
        if not hasattr(self, "mgba_audio_low_pass_filter"):
            return
        audio_filter_enabled = self.mgba_audio_low_pass_filter.isChecked()
        self.mgba_audio_low_pass_range.setEnabled(audio_filter_enabled)
        self.mgba_audio_low_pass_range_label.setEnabled(audio_filter_enabled)
        frameskip_mode = str(self.mgba_frameskip.currentData() or "disabled")
        threshold_enabled = frameskip_mode == "auto_threshold"
        interval_enabled = frameskip_mode == "fixed_interval"
        self.mgba_frameskip_threshold.setEnabled(threshold_enabled)
        self.mgba_frameskip_threshold_label.setEnabled(threshold_enabled)
        self.mgba_frameskip_interval.setEnabled(interval_enabled)
        self.mgba_frameskip_interval_label.setEnabled(interval_enabled)

    def _refresh_video_output_screens(self, *_args):
        """Refresh the monitor selector with the same interaction model as audio endpoints."""
        combo = getattr(self, "video_output_monitor", None)
        if combo is None:
            return
        current_data = combo.currentData()
        saved = str(current_data if current_data is not None else self.data.get("video_output_screen", "") or "")
        combo.blockSignals(True)
        try:
            combo.clear()
            ru = getattr(self, "current_lang", "RU") == "RU"
            combo.addItem("Системный монитор по умолчанию" if ru else "System default display", "")
            screens = list(QApplication.screens() or [])
            primary = QApplication.primaryScreen()
            # Prefer the Windows Display Configuration API: it returns the
            # active GDI source name and its EDID friendly target name in one
            # authoritative mapping. Retain EnumDisplayDevices as a fallback
            # for older drivers/remote sessions that do not expose a target name.
            friendly_names = _display_config_friendly_names()
            # EnumDisplayDevicesW remains a compatibility fallback for legacy
            # drivers, remote sessions and virtual displays with no DisplayConfig
            # target friendly name.
            fallback_names = _display_device_friendly_names()
            for fallback_key, fallback_value in fallback_names.items():
                friendly_names.setdefault(fallback_key, fallback_value)

            def normalize_device_name(value):
                text = str(value or "").strip().replace("/", "\\").casefold()
                return text[4:] if text.startswith("\\\\.\\") else text

            found_saved = not saved
            for index, screen in enumerate(screens, 1):
                try:
                    device_key = str(screen.name() or "").strip() or f"screen-{index}"
                    manufacturer = str(screen.manufacturer() or "").strip()
                    model = str(screen.model() or "").strip()
                    identity = " ".join(part for part in (manufacturer, model) if part)
                    friendly = friendly_names.get(normalize_device_name(device_key), "")
                    if friendly and friendly.casefold() not in {"generic pnp monitor", "generic non-pnp monitor"}:
                        display_name = friendly
                    elif identity:
                        display_name = identity
                    else:
                        suffix = device_key.replace("\\\\.\\", "")
                        display_name = (("Монитор" if ru else "Display") + f" {index} ({suffix})")
                    geometry = screen.geometry()
                    dimensions = f"{geometry.width()}×{geometry.height()}"
                    is_primary = bool(primary is not None and screen == primary)
                    label = f"{index}. {display_name} · {dimensions}"
                    if is_primary:
                        label += " · основной" if ru else " · primary"
                    # Persist the Qt device identifier, not the friendly label: it
                    # remains stable if Windows language/monitor branding changes.
                    combo.addItem(label, device_key)
                    if device_key == saved:
                        found_saved = True
                except Exception as exc:
                    print(f"[Settings][VIDEO] Could not enumerate display {index}: {exc!r}")
                    continue
            if saved and not found_saved:
                prefix = "Недоступен: " if ru else "Unavailable: "
                combo.addItem(prefix + saved, saved)
            selected = combo.findData(saved)
            combo.setCurrentIndex(selected if selected >= 0 else 0)
        finally:
            combo.blockSignals(False)

    def _connect_dirty_signals(self):
        """Keep Save settings usable after every change on every settings tab."""
        widgets = (
            self.scale, self.aspect, self.resolution, self.video_output_monitor, self.frame_pacing, self.vsync_mode, self.audio_rate, self.audio_output_device, self.latency,
            self.audio_buffer_size, self.audio_channels, self.audio_filter, self.audio_fm_psg_balance,
            self.engine_combo, self.system_combo, self.region_combo, self.shader_combo, self.bsnes_gamma,
            self.nestopia_fds_savefile_format, self.nestopia_palette, self.mgba_gb_model,
            self.mgba_color_correction, self.mgba_interframe_blending, self.mgba_gb_colors,
            self.mgba_gb_colors_preset, self.mgba_audio_low_pass_range, self.mgba_idle_optimization,
            self.mgba_frameskip, self.mgba_frameskip_threshold, self.mgba_frameskip_interval,
            self.mgba_solar_sensor_level,
            self.genesis_video_filter, self.genesis_aspect_ratio, self.genesis_borders,
            self.genesis_gun_input, self.bsnes_video_filter,
            self.bsnes_aspect_ratio, self.bsnes_ppu_overscan_v,
            self.genesis_frameskip, self.genesis_frameskip_threshold, self.genesis_cart_size,
            self.genesis_audio_filter, self.genesis_render, self.genesis_left_border,
            self.genesis_ym2413, self.genesis_ym2413_core, self.genesis_ym2612,
            self.bsnes_mode7_scale, self.nestopia_blargg_filter,
            self.genesis_system_bram, self.genesis_cart_bram, self.genesis_lock_on,
            self.genesis_overclock, self.genesis_enhanced_vscroll_limit,
            self.bsnes_cpu_overclock, self.bsnes_sa1_overclock, self.bsnes_sfx_overclock,
            self.bsnes_entropy, self.bsnes_run_ahead,
            self.nestopia_adapter, self.nestopia_turbo_pulse, self.nestopia_ram_power_state,
            self.nestopia_arkanoid_device, self.nestopia_arkanoid_paddle_range, self.nestopia_zapper_device,
        )
        for widget in widgets:
            widget.currentIndexChanged.connect(self._mark_dirty)
        self.region_combo.currentIndexChanged.connect(self._region_changed)
        self.engine_combo.currentIndexChanged.connect(self.refresh_libretro_tools_state)
        self.system_combo.currentIndexChanged.connect(self.refresh_libretro_tools_state)
        for widget in (self.overscan, self.integer_scaling, self.filtering, self.opengl_video, self.fullscreen, self.game_fullscreen, self.sound,
                       self.audio_buffer_sync, self.audio_video_sync, self.show_controller_status, self.show_fps, self.bios_enabled,
                       self.bsnes_no_sprite_limit, self.bsnes_dsp_cubic, self.nestopia_fds_auto_insert,
                       self.nestopia_audio_filter, self.nestopia_dmc_pop_reducer, self.genesis_lcd_filter,
                       self.bsnes_ppu_deinterlace, self.bsnes_blur_emulation,
                       self.mgba_sgb_borders, self.mgba_skip_bios_intro,
                       self.mgba_audio_low_pass_filter, self.mgba_force_gbp,
                       self.mgba_allow_opposing_directions, self.genesis_gg_extra,
                       self.bsnes_mode7_perspective, self.bsnes_mode7_supersample,
                       self.bsnes_mode7_mosaic, self.bsnes_hide_sgb_border,
                       self.bsnes_ppu_no_vram_blocking, self.bsnes_dsp_fast,
                       self.bsnes_dsp_echo_shadow, self.bsnes_cpu_fastmath, self.bsnes_hotfixes,
                       self.bsnes_coprocessor_delayed_sync, self.bsnes_coprocessor_prefer_hle,
                       self.genesis_force_dtack, self.genesis_addr_error, self.genesis_cd_latency,
                       self.genesis_cd_precache, self.genesis_enhanced_vscroll, self.nestopia_genie_distortion,
                       self.nestopia_button_shift, self.genesis_gun_cursor, self.genesis_invert_mouse,
                       self.bsnes_touchscreen_lightgun, self.bsnes_touchscreen_lightgun_superscope_reverse,
                       self.nestopia_show_crosshair):
            widget.stateChanged.connect(self._mark_dirty)
        self.genesis_audio_filter.currentIndexChanged.connect(self._update_genesis_audio_controls)
        self.genesis_frameskip.currentIndexChanged.connect(self._update_genesis_video_controls)
        self.mgba_audio_low_pass_filter.stateChanged.connect(self._update_mgba_controls)
        self.mgba_frameskip.currentIndexChanged.connect(self._update_mgba_controls)
        for widget in ([getattr(self, key) for key in (
            "genesis_psg_preamp", "genesis_fm_preamp", "genesis_cdda_volume", "genesis_pcm_volume",
            "genesis_lowpass_range", "genesis_audio_eq_low", "genesis_audio_eq_mid", "genesis_audio_eq_high",
        )] + list(self.nestopia_audio_sliders.values()) +
                list(self.genesis_channel_sliders.values()) + [self.bsnes_luminance, self.bsnes_saturation]):
            widget.valueChanged.connect(self._mark_dirty)
        self.volume.valueChanged.connect(self._mark_dirty)
        self.audio_stereo_separation.valueChanged.connect(self._mark_dirty)
        self.stick_deadzone.valueChanged.connect(self._mark_dirty)
        self.stick_sensitivity.valueChanged.connect(self._mark_dirty)
        self.rumble_enabled.stateChanged.connect(self._mark_dirty)
        self.rumble_strength.valueChanged.connect(self._mark_dirty)
        self.rumble_duration.valueChanged.connect(self._mark_dirty)
        self.stick_deadzone.valueChanged.connect(self._emit_stick_settings_changed)
        self.stick_sensitivity.valueChanged.connect(self._emit_stick_settings_changed)
        # Path edits were already collected by _collect(); also mark the Paths tab dirty.
        for edit in getattr(self, "path_edits", {}).values():
            edit.textChanged.connect(self._mark_dirty)

    def _base_settings_tab_text(self, index):
        labels_ru = ("🎮 Игра", "🖼️ Видео", "🔊 Звук", "🕹️ Управление", "⚙️ Системные")
        labels_en = ("🎮 Game", "🖼️ Video", "🔊 Audio", "🕹️ Controls", "⚙️ Systems")
        labels = labels_ru if self.current_lang == "RU" else labels_en
        return labels[index] if 0 <= int(index) < len(labels) else ""

    def _refresh_settings_tab_labels(self):
        """Mark only tabs with unsaved edits using a compact title dot."""
        if not hasattr(self, "tabs"):
            return
        for index in range(self.tabs.count()):
            base = self._base_settings_tab_text(index)
            dirty = index in getattr(self, "_dirty_settings_tabs", set())
            tab_text = base + (" •" if dirty else "")
            tab_tooltip = (
                "Есть несохранённые изменения" if self.current_lang == "RU" else "Unsaved changes"
            ) if dirty else ""
            # QTabBar setters invalidate layout/paint even when called with the
            # same values. Do not touch clean, unrelated tabs on every edit.
            if self.tabs.tabText(index) != tab_text:
                self.tabs.setTabText(index, tab_text)
            if self.tabs.tabToolTip(index) != tab_tooltip:
                self.tabs.setTabToolTip(index, tab_tooltip)

    def _tab_index_for_widget(self, widget):
        # QObject senders (for example the SDL polling QTimer) are not valid
        # QWidget children.  isAncestorOf() raises TypeError for those objects.
        if isinstance(widget, QWidget) and hasattr(self, "tabs"):
            for index in range(self.tabs.count()):
                page = self.tabs.widget(index)
                if page is widget or (isinstance(page, QWidget) and page.isAncestorOf(widget)):
                    return index
        current = int(self.tabs.currentIndex()) if hasattr(self, "tabs") else -1
        return current if current > 0 else -1

    def _clear_dirty_settings_tabs(self):
        self._dirty_settings_tabs.clear()
        self._refresh_settings_tab_labels()

    def _mark_dirty(self, *args):
        save_text = "💾 Сохранить настройки" if self.current_lang == "RU" else "💾 Save settings"
        if not self.save_btn.isEnabled():
            self.save_btn.setEnabled(True)
        if self.save_btn.text() != save_text:
            self.save_btn.setText(save_text)
        # Prefer an explicit QWidget supplied by programmatic callers.  Signal
        # arguments are often ints/bools, and sender() can be a QTimer when
        # controller capture is completed from the SDL polling loop.
        widget = next((arg for arg in args if isinstance(arg, QWidget)), None)
        if widget is None:
            try:
                sender = self.sender()
            except Exception:
                sender = None
            widget = sender if isinstance(sender, QWidget) else None
        index = self._tab_index_for_widget(widget)
        if index > 0 and index not in self._dirty_settings_tabs:
            self._dirty_settings_tabs.add(index)
            self._refresh_settings_tab_labels()

    def _emit_stick_settings_changed(self, *args):
        """Debounce stick runtime updates while a slider is moving."""
        self._stick_emit_timer.start()

    def _emit_stick_settings_changed_now(self):
        """Apply the final stick values after the slider movement settles."""
        self.stick_settings_changed.emit(
            int(self.stick_deadzone.value()),
            int(self.stick_sensitivity.value()),
        )

    def set_active_core_context(self, active_engine=None):
        """Reflect active-core notes while keeping next-launch preferences editable."""
        # Preserve edits in the profile currently shown before the active core
        # can cause the controls page to switch to another console profile.
        self._store_current_keyboard_profile()
        self._store_current_controller_profile()
        engine = str(active_engine or "").strip().casefold()
        if engine not in ("genesis", "bsnes", "nestopia", "mgba"):
            engine = None
        self._active_core_context = engine
        ru = getattr(self, "current_lang", "RU") == "RU"
        # Availability follows the selected Engine/System mode, not whichever
        # core happens to be running at this instant. This preserves per-engine
        # preferences while restoring the original grey/unavailable behavior.
        self.audio_fm_psg_balance_label.setEnabled(True)

        if engine == "genesis":
            message = ("Работает в Genesis Plus GX; меняет тон уже смешанного звука." if ru else
                       "Genesis Plus GX only; adjusts tone after audio is mixed.")
        elif engine == "bsnes":
            message = ("На bsnes недоступно. Значение сохранено для Genesis." if ru else
                       "Unavailable on bsnes. The value is saved for Genesis.")
        elif engine == "nestopia":
            message = ("Эта настройка звука относится только к Genesis Plus GX." if ru else
                       "This audio adjustment applies only to Genesis Plus GX.")
        else:
            message = ("Auto: работает в Genesis Plus GX и обходится на bsnes/Nestopia." if ru else
                       "Auto: active on Genesis Plus GX and bypassed on bsnes/Nestopia.")
        self.fm_psg_status_label.setText(message)

        if engine == "genesis":
            video_note = ("Только bsnes; сейчас настройки не применяются." if ru else
                          "bsnes only; not applied to the current core.")
            audio_note = ("DSP Cubic действует только на bsnes." if ru else
                          "DSP Cubic applies to bsnes only.")
        elif engine == "bsnes":
            video_note = ("Лимит спрайтов требует PPU Fast Mode." if ru else
                          "No Sprite Limit requires PPU Fast Mode.")
            audio_note = ("DSP Cubic — только bsnes. ВКЛ обычно звучит яснее; ВЫКЛ ближе к штатной интерполяции SNES." if ru else
                          "DSP Cubic is bsnes-only. ON usually sounds clearer; OFF keeps the stock SNES interpolation character.")
        elif engine == "nestopia":
            video_note = ("Опции изображения этого блока относятся только к bsnes." if ru else
                          "Options in this section apply only to bsnes.")
            audio_note = ("DSP Cubic относится только к bsnes; Nestopia использует настройки своего ядра." if ru else
                          "DSP Cubic is bsnes-only; Nestopia uses its own core defaults.")
        else:
            video_note = ("Auto: параметры bsnes применятся при запуске SNES-игры." if ru else
                          "Auto: bsnes options apply when an SNES game starts.")
            audio_note = ("Auto: для bsnes по умолчанию включён DSP Cubic; Genesis и Nestopia не затрагиваются." if ru else
                          "Auto: DSP Cubic defaults to ON for bsnes; Genesis and Nestopia are unaffected.")
        self.bsnes_video_info_label.setText(video_note)
        self.bsnes_audio_info_label.setText(audio_note)
        self._update_region_info()
        self._update_nestopia_controls()
        # In Auto mode the active game chooses the profile. Refresh the visible
        # controls and description after a ROM/core switch so stale labels never
        # remain on the Controls page.
        self._refresh_keyboard_profile_display(force=True)
        self._refresh_controller_profile_display(force=True)

    def _controller_profile_engine_for_ui(self):
        """Resolve editor profile from explicit engine/system, active core, or Genesis default."""
        if hasattr(self, "engine_combo"):
            selected_engine = canonical_engine(self.engine_combo.currentData() or "auto")
            if selected_engine in ("genesis", "bsnes", "nestopia", "mgba"):
                return selected_engine
        if hasattr(self, "system_combo"):
            selected_system = canonical_system(self.system_combo.currentData() or "auto")
            try:
                selected_engine = engine_for_system(selected_system)
            except (KeyError, ValueError, TypeError):
                selected_engine = "auto"
            if selected_engine in ("genesis", "bsnes", "nestopia", "mgba"):
                return selected_engine
        active = getattr(self, "_active_core_context", None)
        return active if active in ("genesis", "bsnes", "nestopia", "mgba") else "genesis"

    def _keyboard_profile_engine_for_ui(self):
        """Use the same selected/active-core resolution as the gamepad editor."""
        return self._controller_profile_engine_for_ui()

    def _store_current_keyboard_profile(self):
        """Persist the visible keyboard map for the selected core and both players."""
        engine = getattr(self, "_keyboard_profile_engine", None)
        if engine not in ("genesis", "nestopia", "bsnes", "mgba") or not hasattr(self, "control_widgets"):
            return
        profiles = normalize_keyboard_profiles(
            self.data.get("keyboard_profiles"), self.store.defaults["keyboard_profiles"]
        )
        supported = KEYBOARD_SUPPORTED_ACTIONS[engine]
        for player in (1, 2):
            target = profiles[engine][f"player{player}"]
            for action in KEYBOARD_ACTION_KEYS:
                if action not in supported:
                    target[action] = KEYBOARD_UNUSED
                    continue
                pair = self.control_widgets.get((player, action))
                if not pair:
                    continue
                edit = pair[0]
                token = edit.property("binding_token")
                if not isinstance(token, str) or not token.strip():
                    token = self._storage_key(edit.text())
                if isinstance(token, str) and token.strip() and token.strip().upper() != KEYBOARD_UNUSED:
                    target[action] = token.strip()
        self.data["keyboard_profiles"] = profiles
        self.data["player1"] = dict(profiles["genesis"]["player1"])
        self.data["player2"] = dict(profiles["genesis"]["player2"])

    def _refresh_keyboard_profile_display(self, force=False):
        """Show remappable keys only for actions supported by the selected core."""
        if not hasattr(self, "control_widgets") or not self.control_widgets:
            return
        new_engine = self._keyboard_profile_engine_for_ui()
        previous = getattr(self, "_keyboard_profile_engine", None)
        if previous is not None and previous != new_engine and getattr(self, "capture_target", None):
            self._cancel_keyboard_capture()
        if previous == new_engine and not force:
            return
        if previous in ("genesis", "nestopia", "bsnes", "mgba") and not force:
            self._store_current_keyboard_profile()
        profiles = normalize_keyboard_profiles(
            self.data.get("keyboard_profiles"), self.store.defaults["keyboard_profiles"]
        )
        supported = KEYBOARD_SUPPORTED_ACTIONS[new_engine]
        ru = self.current_lang == "RU"
        for player in (1, 2):
            saved = profiles[new_engine][f"player{player}"]
            for action in KEYBOARD_ACTION_KEYS:
                edit, button = self.control_widgets[(player, action)]
                enabled = action in supported
                edit.setProperty("unsupported", not enabled)
                edit.setEnabled(True)  # keep the red availability marker legible
                if enabled:
                    token = saved.get(action, "")
                    edit.setProperty("binding_token", token)
                    edit.setText(self._display_key(token, player))
                    button.setEnabled(True)
                    button.setAccessibleDescription(
                        "Переназначить клавишу" if ru else "Remap keyboard key"
                    )
                else:
                    edit.setProperty("binding_token", KEYBOARD_UNUSED)
                    edit.setText("●")
                    button.setEnabled(False)
                    button.setAccessibleDescription(
                        "Кнопка не поддерживается выбранным ядром" if ru else
                        "Action not supported by the selected core"
                    )
                button.setText("Переназначить" if ru else "Remap")
                self._refresh_widget_style(edit)
                self._refresh_widget_style(button)
        self.data["keyboard_profiles"] = profiles
        self._keyboard_profile_engine = new_engine

    def _store_current_controller_profile(self):
        """Persist the currently visible gamepad bindings without touching keyboard bindings."""
        engine = getattr(self, "_controller_profile_engine", None)
        if engine not in ("genesis", "bsnes", "nestopia", "mgba") or not hasattr(self, "controller_widgets"):
            return
        profiles = normalize_controller_profiles(
            self.data.get("controller_profiles"), self.store.defaults["controller_profiles"]
        )
        supported = CONTROLLER_SUPPORTED_ACTIONS[engine]
        for player in (1, 2):
            target = profiles[engine][f"player{player}"]
            for action in CONTROLLER_ACTION_KEYS:
                # Keep legacy/locked source tokens intact for unsupported rows;
                # runtime ignores them and UI displays a non-remappable marker.
                if action not in supported:
                    continue
                pair = self.controller_widgets.get((player, action))
                if not pair:
                    continue
                edit = pair[0]
                token = edit.property("binding_token")
                if not isinstance(token, str) or not token.strip():
                    token = self._controller_storage_from_display(edit.text())
                target[action] = token.strip() if isinstance(token, str) and token.strip() else CONTROLLER_UNUSED
        self.data["controller_profiles"] = profiles
        self.data["controller1"] = dict(profiles["genesis"]["player1"])
        self.data["controller2"] = dict(profiles["genesis"]["player2"])

    def _refresh_controller_profile_display(self, force=False):
        """Load the active console profile into controller cells and explain the Xbox mapping."""
        if not hasattr(self, "controller_widgets") or not self.controller_widgets:
            return
        new_engine = self._controller_profile_engine_for_ui()
        previous = getattr(self, "_controller_profile_engine", None)
        if previous is not None and previous != new_engine and getattr(self, "controller_capture_target", None):
            self._cancel_controller_capture()
        if previous == new_engine and not force:
            self._set_controller_profile_info(new_engine)
            return
        if previous in ("genesis", "bsnes", "nestopia", "mgba") and not force:
            self._store_current_controller_profile()
        profiles = normalize_controller_profiles(
            self.data.get("controller_profiles"), self.store.defaults["controller_profiles"]
        )
        supported = CONTROLLER_SUPPORTED_ACTIONS[new_engine]
        for player in (1, 2):
            stored = profiles[new_engine][f"player{player}"]
            for action in CONTROLLER_ACTION_KEYS:
                edit, button = self.controller_widgets[(player, action)]
                enabled = action in supported
                if enabled:
                    token = stored.get(action, CONTROLLER_UNUSED)
                    if not isinstance(token, str) or not token.strip():
                        token = CONTROLLER_UNUSED
                    edit.setProperty("binding_token", token)
                    edit.setText(self._display_controller(token))
                else:
                    edit.setProperty("binding_token", CONTROLLER_UNUSED)
                    edit.setText("●")
                edit.setProperty("unsupported", not enabled)
                # Read-only enabled fields retain the red status styling;
                # the separate remap button stays disabled for unsupported rows.
                edit.setEnabled(True)
                button.setEnabled(enabled)
                button.setText("Переназначить" if self.current_lang == "RU" else "Remap")
                self._refresh_widget_style(edit)
                self._refresh_widget_style(button)
        self.data["controller_profiles"] = profiles
        self._controller_profile_engine = new_engine
        self._set_controller_profile_info(new_engine)

    def _set_controller_profile_info(self, engine):
        ru = getattr(self, "current_lang", "RU") == "RU"
        messages = {
            "genesis": (
                "Профиль Genesis Plus GX: A → Xbox X · B → A · C → B · X → LB · Y → Y · Z → RB. MODE = левая кнопка View/BACK; START = START. L/R/SELECT не используются."
                if ru else
                "Genesis Plus GX: A → Xbox X · B → A · C → B · X → LB · Y → Y · Z → RB. MODE = Xbox View/BACK; START = START. L/R/SELECT are unused."
            ),
            "nestopia": (
                "Профиль NES / Nestopia: B → Xbox A · A → B · Turbo B → X · Turbo A → Y. START = START; SELECT = BACK."
                if ru else
                "NES / Nestopia: B → Xbox A · A → B · Turbo B → X · Turbo A → Y. START = START; SELECT = BACK."
            ),
            "bsnes": (
                "Профиль Super Nintendo / bsnes: B → Xbox A · A → B · Y → X · X → Y · L → LB/LT · R → RB/RT. START = START; SELECT = BACK."
                if ru else
                "Super Nintendo / bsnes: B → Xbox A · A → B · Y → X · X → Y · L → LB/LT · R → RB/RT. START = START; SELECT = BACK."
            ),
            "mgba": (
                "Профиль Game Boy / Game Boy Color / Game Boy Advance: B → Xbox A · A → B · L/R → LB/RB. START = START; SELECT = BACK. Неподдерживаемые ядром кнопки отключены."
                if ru else
                "Game Boy / Game Boy Color / Game Boy Advance: B → Xbox A · A → B · L/R → LB/RB. START = START; SELECT = BACK. Unsupported core buttons are disabled."
            ),
        }
        for label in getattr(self, "controller_profile_info_labels", []):
            label.setText(messages.get(engine, messages["genesis"]))

    def _target_region_engine(self):
        engine = self._engine_storage_by_index(self.engine_combo.currentIndex()) if hasattr(self, "engine_combo") else "auto"
        system = self._system_storage_by_index(self.system_combo.currentIndex()) if hasattr(self, "system_combo") else "auto"
        return region_engine_for_selection(engine, system)

    def _store_current_region(self):
        """Store the single shared region/system choice, independent of core."""
        if not hasattr(self, "region_combo"):
            return
        value = self.region_combo.currentData()
        if value is not None:
            self._region_preferences["shared"] = str(value)

    def _rebuild_region_combo(self, engine=None):
        # The control is shared by all cores. Translation into supported
        # core tokens happens in BlackBoxBridge.set_system_options().
        self._region_combo_engine = self._target_region_engine()
        items = region_choices_for_engine("auto", getattr(self, "current_lang", "RU"))
        selected = self._region_preferences.get("shared", "auto")
        allowed = {key for key, _label in items}
        if selected not in allowed:
            selected = "auto"
            self._region_preferences["shared"] = selected
        self.region_combo.blockSignals(True)
        self.region_combo.clear()
        for value, label in items:
            self.region_combo.addItem(label, value)
        idx = self.region_combo.findData(selected)
        self.region_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.region_combo.blockSignals(False)
        self._update_region_info()

    def _region_changed(self, *_args):
        """Persist the shared region choice and mark settings as modified."""
        self._store_current_region()
        self._update_region_info()
        self._mark_dirty()

    def _system_changed(self, *_args):
        self._store_current_region()
        self._store_current_keyboard_profile()
        self._store_current_controller_profile()
        self._rebuild_region_combo(self._target_region_engine())
        self._update_nestopia_controls()
        self._refresh_keyboard_profile_display(force=True)
        self._refresh_controller_profile_display(force=True)
        self._mark_dirty()

    def _update_region_info(self):
        if not hasattr(self, "region_combo") or not hasattr(self, "engine_combo"):
            return
        engine = self._target_region_engine()
        configured_engine = self._engine_storage_by_index(self.engine_combo.currentIndex())
        configured_system = self._system_storage_by_index(self.system_combo.currentIndex())
        if configured_engine == "auto" and configured_system == "auto":
            engine = "auto"
        ru = getattr(self, "current_lang", "RU") == "RU"
        selected = str(self._region_preferences.get("shared", "auto")).casefold()
        self.region_combo.setEnabled(True)
        self.region_label.setEnabled(True)
        self.region_status_label.setEnabled(True)
        if engine == "genesis":
            if selected == "dendy":
                note = ("Genesis Plus GX: Dendy не является отдельным режимом Sega; используется PAL/50 Гц." if ru else
                        "Genesis Plus GX: Dendy is not a separate Sega mode; PAL/50 Hz timing is used.")
            elif selected == "famicom":
                note = ("Genesis Plus GX: Famicom соответствует ближайшему режиму региона NTSC-J." if ru else
                        "Genesis Plus GX: Famicom maps to the nearest regional mode, NTSC-J.")
            else:
                note = ("Один общий выбор региона. Genesis Plus GX поддерживает Auto, NTSC-U, PAL и NTSC-J." if ru else
                        "Shared region selector. Genesis Plus GX supports Auto, NTSC-U, PAL and NTSC-J.")
        elif engine == "nestopia":
            note = ("Nestopia: использует общий выбор напрямую; доступны NTSC-U, PAL, NTSC-J/Famicom и Dendy." if ru else
                    "Nestopia: uses the shared selection directly; NTSC-U, PAL, NTSC-J/Famicom and Dendy are supported.")
        elif engine == "bsnes":
            note = ("В этой DLL bsnes нет опции принудительного региона. Пункт сохраняется общим, но bsnes продолжает определять регион по игре." if ru else
                    "This bundled bsnes DLL has no forced-region option. The shared choice is saved, but bsnes continues to detect region from the game.")
        elif engine == "mgba":
            self.region_combo.setEnabled(False)
            note = ("mGBA не поддерживает принудительную смену региона. Выбор сохранён для остальных ядер; модель GB/GBC/GBA настраивается отдельно выше." if ru else
                    "mGBA does not support a forced region override. The shared choice is retained for other cores; GB/GBC/GBA model is configured separately above.")
        else:
            note = ("Общий список: Genesis Plus GX переводит Famicom → NTSC-J и Dendy → PAL/50 Гц; Nestopia поддерживает Famicom/Dendy напрямую; bsnes и mGBA используют определение по игре/аппаратной модели без принудительного региона." if ru else
                    "Shared list: Genesis Plus GX maps Famicom → NTSC-J and Dendy → PAL/50 Hz; Nestopia supports Famicom/Dendy directly; bsnes and mGBA use game/hardware detection without a forced region override.")
        self.region_status_label.setText(note)
        self._update_nestopia_controls()

    def _settings_target_engine(self):
        """Resolve the engine implied by the saved Engine/System selectors.

        A concrete Engine/System selection takes priority. Auto + Auto follows
        the active game's core when a game is running, and exposes all core
        preferences when no core is active. Values are never cleared.
        """
        if not hasattr(self, "engine_combo") or not hasattr(self, "system_combo"):
            return None
        pref_engine = self._engine_storage_by_index(self.engine_combo.currentIndex())
        if pref_engine in ("genesis", "bsnes", "nestopia", "mgba"):
            return pref_engine
        pref_system = self._system_storage_by_index(self.system_combo.currentIndex())
        if pref_system != "auto":
            selected_spec = next((spec for spec in SYSTEMS if spec.key == pref_system), None)
            if selected_spec is not None:
                selected_engine = canonical_engine(selected_spec.engine)
                if selected_engine in ("genesis", "bsnes", "nestopia", "mgba"):
                    return selected_engine
        # With no explicit preference, keep the old active-core dimming that
        # users rely on while a game is running. With no active game, all three
        # sets of saved core options remain editable.
        active_engine = getattr(self, "_active_core_context", None)
        return active_engine if active_engine in ("genesis", "bsnes", "nestopia", "mgba") else None

    def _on_core_settings_card_clicked(self, page_key, core_key, index):
        """Show a core's saved options without changing Engine/System selection."""
        if core_key not in ("genesis", "bsnes", "nestopia", "mgba"):
            return
        # The cards are a view selector, not a launch-core selector. Do not
        # reject a click just because Engine/System currently points at another
        # core: users must still be able to inspect every core's saved options.
        self._core_settings_selected = str(core_key)
        self._sync_core_settings_cards()

        # A card switch changes which controls are visible on all three pages.
        # Invalidate only those page chains so gamepad navigation never keeps
        # references to hidden controls from the previously selected core.
        page_names = ("video_page", "audio_page", "systems_page")
        affected_pages = []
        for name in page_names:
            page = getattr(self, name, None)
            if page is None:
                continue
            affected_pages.append(page)
            try:
                tab_index = int(self.tabs.indexOf(page))
            except (AttributeError, RuntimeError, TypeError, ValueError):
                tab_index = -1
            if tab_index >= 0:
                self._gamepad_widgets_cache.pop(tab_index, None)
                self._gamepad_visible_chain_ids.pop(tab_index, None)

        # Keep the just-clicked card as the gamepad cursor when its page is
        # active. This avoids a jump to a now-hidden child after QStackedWidget
        # changes its current page.
        if getattr(self, "tabs", None) is not None and self.tabs.currentWidget() in affected_pages:
            selector = getattr(self, "_core_settings_selectors", {}).get(page_key, {})
            card = selector.get("buttons", {}).get(core_key)
            chain = self._gamepad_widgets()
            if card is not None and card in chain:
                self._gamepad_focus_index = chain.index(card)
            self._refresh_gamepad_selection(ensure_visible=False)

    def _sync_core_settings_cards(self, target_engine=None):
        """Synchronize the visual core selector across Video, Audio and Systems.

        Engine/System compatibility is enforced on the individual controls and
        at runtime. It must not disable the cards themselves: a user can always
        open another core's panel and inspect its persisted preferences.
        target_engine remains an accepted compatibility argument for existing
        callers, but deliberately does not override the visual selection.
        """
        selected = getattr(self, "_core_settings_selected", "genesis")
        if selected not in ("genesis", "bsnes", "nestopia", "mgba"):
            selected = "genesis"
            self._core_settings_selected = selected
        for selector in tuple(getattr(self, "_core_settings_selectors", {}).values()):
            order = selector.get("order", ())
            if selected not in order:
                continue
            index = order.index(selected)
            stack = selector.get("stack")
            if stack is not None and stack.currentIndex() != index:
                # CoreSettingsStack decides from its own visibility whether a
                # full layout activation is needed; hidden tab stacks stay cheap.
                stack.setCurrentIndex(index)
            for core_key, button in selector.get("buttons", {}).items():
                button.blockSignals(True)
                button.setEnabled(True)
                button.setChecked(core_key == selected)
                button.blockSignals(False)

    def _refresh_core_settings_card_texts(self):
        """Refresh card headings and empty-state copy after language changes."""
        ru = getattr(self, "current_lang", "RU") == "RU"
        for selector in tuple(getattr(self, "_core_settings_selectors", {}).values()):
            heading = selector.get("heading")
            subtitle = selector.get("subtitle")
            if heading is not None:
                heading.setText("НАСТРОЙКИ ЯДРА" if ru else "CORE SETTINGS")
            if subtitle is not None:
                subtitle.setText(
                    "Выберите ядро — ниже появятся его параметры" if ru
                    else "Choose a core to view its options below"
                )
            for button in selector.get("buttons", {}).values():
                self._set_core_settings_card_text(button)
            for note in selector.get("empty_notes", {}).values():
                note.setText(
                    "У этого ядра нет отдельных системных параметров в текущей версии." if ru
                    else "This core has no separate system options in the current version."
                )

    def _update_nestopia_controls(self):
        """Refresh dependencies without hiding another core's saved preferences.

        The compact core cards are a profile/view selector. Engine/System chooses
        which core will launch, but it must not gray out or hide another core's
        saved controls: users can prepare Genesis, bsnes, Nestopia and mGBA
        preferences independently. RuntimeSettings/Bridge still route each
        value only to the matching core. Per-option dependencies (for example
        mGBA Frameskip threshold or Genesis audio filter sliders) remain intact.
        """
        if not hasattr(self, "nestopia_palette") or not hasattr(self, "engine_combo"):
            return

        # Core-specific settings remain editable regardless of the current
        # launch preference. Their containing QStackedWidget decides which
        # core's panel is visible; no whole panel is disabled by Engine/System.
        for name in ("bsnes_video_info_label", "bsnes_audio_info_label"):
            widget = getattr(self, name, None)
            if widget is not None:
                widget.setEnabled(True)
        if hasattr(self, "audio_fm_psg_balance_label"):
            self.audio_fm_psg_balance_label.setEnabled(True)
        if hasattr(self, "bsnes_no_sprite_limit"):
            self.bsnes_no_sprite_limit.setEnabled(True)

        # Keep genuine intra-core dependencies: Frameskip threshold/interval,
        # hardware model and other mGBA options. Genesis audio slider dependency
        # is updated directly by its own filter-change signal.
        self._update_mgba_controls()
        self._sync_core_settings_cards()

    def _update_genesis_video_controls(self, *args):
        """The manual frameskip threshold is meaningful only in Manual mode."""
        if not hasattr(self, "genesis_frameskip"):
            return
        manual = str(self.genesis_frameskip.currentData() or "disabled") == "manual"
        self.genesis_frameskip_threshold.setEnabled(manual)
        self.genesis_frameskip_threshold_label.setEnabled(manual)

    def _update_genesis_audio_controls(self, *args):
        """Only enable filter parameters that correspond to the selected native mode."""
        if not hasattr(self, "genesis_audio_filter"):
            return
        mode = str(self.genesis_audio_filter.currentData() or "disabled")
        lowpass_enabled = mode == "low-pass"
        eq_enabled = mode == "EQ"
        for key in ("genesis_lowpass_range",):
            widget = getattr(self, key, None)
            label = getattr(self, "genesis_audio_slider_labels", {}).get(key)
            if widget is not None:
                widget.setEnabled(lowpass_enabled)
            if label is not None:
                label.setEnabled(lowpass_enabled)
        for key in ("genesis_audio_eq_low", "genesis_audio_eq_mid", "genesis_audio_eq_high"):
            widget = getattr(self, key, None)
            label = getattr(self, "genesis_audio_slider_labels", {}).get(key)
            if widget is not None:
                widget.setEnabled(eq_enabled)
            if label is not None:
                label.setEnabled(eq_enabled)

    def _make_collapsible_advanced_section(self, object_name, title_ru, title_en, content_widget):
        """Build a compact, transparent foldout for advanced engine options."""
        section = QWidget()
        section.setObjectName(object_name)
        if object_name != "SystemPathsSection":
            section.setProperty("coreSettingsFoldout", True)
        section_layout = QVBoxLayout(section)
        section_layout.setContentsMargins(0, 0, 0, 0)
        section_layout.setSpacing(2)

        header = QWidget(section)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(8)

        toggle = QPushButton()
        toggle.setObjectName("AdvancedSettingsDisclosure")
        toggle.setAccessibleName(title_ru)
        toggle.setProperty("advancedTitleRu", title_ru)
        toggle.setProperty("advancedTitleEn", title_en)
        toggle.setCheckable(True)
        toggle.setChecked(False)
        toggle.setCursor(Qt.PointingHandCursor)
        toggle.setFocusPolicy(Qt.StrongFocus)
        # Keep the hover/gamepad outline tight around the title text instead of
        # stretching it across the whole settings row.
        toggle.setMinimumHeight(20)
        toggle.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)

        category = QLabel()
        category.setObjectName("AdvancedSettingsCategory")
        category.setProperty("advancedCategory", True)
        category.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        category.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        category.setText("Расширенные настройки" if getattr(self, "current_lang", "RU") == "RU" else "Advanced settings")

        header.setObjectName("AdvancedSettingsHeader")
        header_layout.addWidget(toggle, 0)
        header_layout.addStretch(1)
        header_layout.addWidget(category, 0)
        section_layout.addWidget(header)
        content_widget.setVisible(False)
        section_layout.addWidget(content_widget, 0)

        toggle.toggled.connect(
            lambda expanded, button=toggle, body=content_widget: self._set_advanced_section_expanded(button, body, expanded)
        )
        self._set_advanced_section_expanded(toggle, content_widget, False)
        controls = getattr(self, "_advanced_section_controls", None)
        if controls is None:
            controls = []
            self._advanced_section_controls = controls
        controls.append((toggle, category))
        self._refresh_advanced_section_texts()
        return section, toggle, category

    def _set_advanced_section_expanded(self, toggle, content_widget, expanded):
        title_key = "advancedTitleRu" if getattr(self, "current_lang", "RU") == "RU" else "advancedTitleEn"
        title = str(toggle.property(title_key) or "Advanced settings")
        toggle.setText(("▾  " if expanded else "▸  ") + title)

        # Expanding a foldout must not scroll the page to the current gamepad
        # focus item. Remember the owning scroll area's position before the
        # layout changes; restore it after Qt has recalculated the content size.
        scroll_area = None
        parent = content_widget.parentWidget()
        while parent is not None:
            if isinstance(parent, QScrollArea):
                scroll_area = parent
                break
            parent = parent.parentWidget()
        scroll_position = None
        if scroll_area is not None:
            scroll_position = (
                scroll_area.verticalScrollBar().value(),
                scroll_area.horizontalScrollBar().value(),
            )

        content_widget.setVisible(bool(expanded))
        # During _audio_page construction the SettingsPanel is not fully built
        # yet; defer cursor refresh until every page exists to avoid touching
        # not-yet-assigned widgets. Runtime foldout clicks still refresh now.
        if all(hasattr(self, name) for name in ("video_page", "audio_page", "controls_page", "systems_page")):
            self._refresh_gamepad_selection(ensure_visible=False)

        if scroll_area is not None and scroll_position is not None:
            def _restore_scroll_position(area=scroll_area, position=scroll_position):
                try:
                    vertical = area.verticalScrollBar()
                    horizontal = area.horizontalScrollBar()
                    vertical.setValue(min(position[0], vertical.maximum()))
                    horizontal.setValue(min(position[1], horizontal.maximum()))
                except RuntimeError:
                    # The owning page may be closing while the queued callback runs.
                    pass
            QTimer.singleShot(0, _restore_scroll_position)

    def _refresh_advanced_section_texts(self):
        ru = getattr(self, "current_lang", "RU") == "RU"
        category_text = "Расширенные настройки" if ru else "Advanced settings"
        for toggle, category in tuple(getattr(self, "_advanced_section_controls", ())):
            try:
                title_key = "advancedTitleRu" if ru else "advancedTitleEn"
                title = str(toggle.property(title_key) or "Advanced settings")
                toggle.setText(("▾  " if toggle.isChecked() else "▸  ") + title)
                toggle.setAccessibleName(title)
                if category is not None:
                    category.setText(category_text)
            except RuntimeError:
                # A foldout can be deleted with a settings-page rebuild.
                continue
        # Translation can change layout geometry and the visual navigation sort
        # order, so invalidate cached coordinates only for this structural relayout.
        if hasattr(self, "_gamepad_widgets_cache"):
            self._gamepad_widgets_cache.clear()

    def _make_nestopia_note(self, text_ru, text_en=None):
        label = QLabel(text_ru if self.current_lang == "RU" else (text_en or text_ru))
        label.setObjectName("CoreOptionInfoLabel")
        label.setWordWrap(True)
        label.setStyleSheet("font-size: 10px; color: #A7B7C2; font-weight: normal;")
        return label

    def _page(self):
        page = QWidget()
        page.setObjectName("SettingsPage")
        lay = QVBoxLayout(page)
        # V1.6: one spacing rhythm across Video/Audio/System pages.
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(6)
        return page, lay


    def _system_storage_by_index(self, index):
        try:
            value = self.system_combo.itemData(int(index))
            if value:
                return canonical_system(value)
        except Exception:
            pass
        return "auto"

    def _engine_storage_by_index(self, index):
        try:
            value = self.engine_combo.itemData(int(index))
            return canonical_engine(value)
        except Exception:
            return "auto"

    def _engine_index_from_storage(self, value):
        key = canonical_engine(value)
        for idx in range(self.engine_combo.count()):
            if canonical_engine(self.engine_combo.itemData(idx)) == key:
                return idx
        return 0

    def _system_index_from_storage(self, value):
        key = canonical_system(value)
        for idx in range(self.system_combo.count()):
            if canonical_system(self.system_combo.itemData(idx)) == key:
                return idx
        return 0

    def _rebuild_system_combo(self, selected_key=None):
        engine = canonical_engine(self.engine_combo.currentData() if hasattr(self, "engine_combo") else "auto")
        specs = system_specs_for_engine(engine)
        selected_key = canonical_system(selected_key or self._system_storage_by_index(self.system_combo.currentIndex()))
        compatible = {spec.key for spec in specs}
        if selected_key not in compatible:
            selected_key = specs[0].key if specs else "auto"
        ru = getattr(self, "current_lang", "RU") == "RU"
        self.system_combo.blockSignals(True)
        self.system_combo.clear()
        for spec in specs:
            self.system_combo.addItem(spec.ru if ru else spec.en, spec.key)
        index = self._system_index_from_storage(selected_key)
        self.system_combo.setCurrentIndex(index)
        self.system_combo.blockSignals(False)
        self._update_engine_info()

    def _engine_changed(self, index):
        self._store_current_region()
        self._store_current_keyboard_profile()
        self._store_current_controller_profile()
        key = self._engine_storage_by_index(index)
        current = self._system_storage_by_index(self.system_combo.currentIndex()) if hasattr(self, "system_combo") else "auto"
        if key in {"genesis", "bsnes", "nestopia", "mgba"}:
            current = "auto"
        self._rebuild_system_combo(current)
        self._rebuild_region_combo(self._target_region_engine())
        self._update_nestopia_controls()
        self._refresh_keyboard_profile_display(force=True)
        self._refresh_controller_profile_display(force=True)
        self._mark_dirty()


    def _current_bios_path(self):
        raw = str(self.data.get("paths", {}).get("bios", "bios") or "bios").strip()
        if raw.casefold() == "bios":
            return self.default_bios_dir
        return resolve_bios_directory(raw, self.store.base_dir)

    @staticmethod
    def _bios_directory_signature(path):
        """Return a cheap recursive metadata signature, without opening file contents.

        Directory timestamps/sizes are not a portable change detector (notably on
        Windows). Include entry names and file metadata so newly added BIOS files,
        including files in subdirectories, invalidate the cached inventory.
        """
        root = os.path.abspath(str(path or ""))
        if not os.path.isdir(root):
            return None

        def stat_key(info, *, directory=False):
            # Directory size/mtime are deliberately excluded. Windows filesystems
            # and background scanners can expose a directory timestamp changing
            # across consecutive reads even when its children are already stable.
            # The recursive entry list detects additions/removals; inode/device
            # identify the directory itself. File metadata remains fully tracked.
            return (
                0 if directory else int(info.st_size),
                0 if directory else int(getattr(info, "st_mtime_ns", int(info.st_mtime * 1_000_000_000))),
                int(getattr(info, "st_ino", 0) or 0),
                int(getattr(info, "st_dev", 0) or 0),
            )

        signature = []
        pending = [root]
        try:
            while pending:
                current = pending.pop()
                with os.scandir(current) as iterator:
                    children = sorted(iterator, key=lambda entry: (entry.name.casefold(), entry.name))
                for entry in children:
                    try:
                        info = entry.stat(follow_symlinks=False)
                        is_dir = entry.is_dir(follow_symlinks=False)
                        is_link = entry.is_symlink()
                        target_key = None
                        if is_link:
                            try:
                                target_info = entry.stat(follow_symlinks=True)
                                target_is_dir = entry.is_dir(follow_symlinks=True)
                                target_key = stat_key(target_info, directory=target_is_dir)
                            except OSError:
                                # Keep broken links represented by their own metadata.
                                target_key = None
                    except OSError:
                        # An incomplete signature must never validate a stale cache.
                        return None
                    relative = os.path.relpath(entry.path, root)
                    signature.append((
                        relative,
                        bool(is_dir),
                        bool(is_link),
                        stat_key(info, directory=is_dir),
                        target_key,
                    ))
                    if is_dir:
                        pending.append(entry.path)
        except OSError:
            return None

        signature.sort(key=lambda item: (item[0].casefold(), item[0]))
        return tuple(signature)

    def _scan_bios_folder(self, path):
        path = os.path.abspath(str(path or ""))
        self._bios_scan_path = path
        signature_before = self._bios_directory_signature(path)
        # Cache the most recent BIOS inventory for the compact status-bar badge;
        # never trigger another filesystem scan from a paint/event callback.
        self.bios_scan_result = None
        self._bios_scan_signature = None
        if not os.path.isdir(path):
            self.bios_scan_result = {}
            self._bios_scan_signature = signature_before
            self.bios_status_label.setText("🔴 Папка BIOS не найдена" if self.current_lang == "RU" else "🔴 BIOS folder not found")
            self.bios_scan_updated.emit(self.bios_scan_result)
            return
        try:
            found = scan_bios_folder(path)
        except OSError:
            self.bios_scan_result = {}
            self.bios_status_label.setText("🔴 Нет доступа к BIOS" if self.current_lang == "RU" else "🔴 BIOS folder inaccessible")
            self.bios_scan_updated.emit(self.bios_scan_result)
            return
        # Keep the pre-scan signature. If files change during/after discovery,
        # the next language change sees a different signature and refreshes the
        # inventory. This avoids walking the directory tree a second time here.
        if signature_before is not None:
            self._bios_scan_signature = signature_before
        self.bios_scan_result = {str(key): list(value or []) for key, value in found.items()}
        self.bios_status_label.setText(format_bios_summary(found, self.current_lang))
        self.bios_scan_updated.emit(self.bios_scan_result)

    def _set_bios_path_widget(self, raw_value):
        raw = str(raw_value or "bios").strip()
        path = self.default_bios_dir if raw.casefold() == "bios" else resolve_bios_directory(raw, self.store.base_dir)
        self.bios_path_edit.setText(path)
        self._scan_bios_folder(path)

    def _choose_bios_folder(self):
        """Open the BIOS picker asynchronously so its user wait is not one long UI dispatch."""
        existing = getattr(self, "_bios_folder_dialog", None)
        try:
            if existing is not None and existing.isVisible():
                existing.raise_()
                existing.activateWindow()
                return
        except RuntimeError:
            self._bios_folder_dialog = None

        current = self._current_bios_path()
        start = current if os.path.isdir(current) else self.store.base_dir
        dialog = QFileDialog(self)
        dialog.setObjectName("BiosFolderDialog")
        dialog.setWindowTitle(
            "Выберите папку BIOS" if self.current_lang == "RU" else "Choose BIOS folder"
        )
        dialog.setFileMode(QFileDialog.Directory)
        dialog.setOption(QFileDialog.ShowDirsOnly, True)
        dialog.setDirectory(start)
        dialog.setWindowModality(Qt.WindowModal)
        self._bios_folder_dialog = dialog
        dialog.accepted.connect(lambda d=dialog: self._finish_bios_folder_dialog(d, True))
        dialog.rejected.connect(lambda d=dialog: self._finish_bios_folder_dialog(d, False))
        # QFileDialog.open() returns immediately. The modal interaction continues
        # in Qt's event loop, so a slow folder browse cannot inflate MouseButtonRelease.
        dialog.open()

    def _finish_bios_folder_dialog(self, dialog, accepted):
        """Consume the selected directory after the asynchronous dialog closes."""
        try:
            selected = dialog.selectedFiles() if accepted else []
        except RuntimeError:
            selected = []
        if getattr(self, "_bios_folder_dialog", None) is dialog:
            self._bios_folder_dialog = None
        try:
            dialog.deleteLater()
        except RuntimeError:
            pass
        if not selected:
            return

        path = os.path.abspath(str(selected[0]))
        if not os.path.isdir(path):
            QMessageBox.warning(
                self, "BlackBoxEmu",
                ("Выбранная папка BIOS недоступна." if self.current_lang == "RU"
                 else "The selected BIOS folder is not accessible."),
            )
            return
        # This setting points to read-only input. Accept any folder; do not run
        # it through the portable write-path guard or rewrite it as ../... .
        self.data.setdefault("paths", {})["bios"] = path
        self._set_bios_path_widget(path)
        self._mark_dirty()

    def _reset_bios_folder(self):
        self.data.setdefault("paths", {})["bios"] = "bios"
        self._set_bios_path_widget("bios")
        self._mark_dirty()















    @staticmethod
    def _set_combo_data(combo, value, fallback):
        index = combo.findData(value)
        if index < 0:
            index = combo.findData(fallback)
        combo.setCurrentIndex(index if index >= 0 else 0)

    def _refresh_audio_output_devices(self, *_args):
        """Refresh playback endpoints in a worker; only update widgets on the GUI thread."""
        combo = getattr(self, "audio_output_device", None)
        if combo is None:
            return
        current_thread = getattr(self, "_audio_output_refresh_thread", None)
        if current_thread is not None and current_thread.isRunning():
            # Coalesce repeated Refresh clicks. If another request arrives during
            # enumeration, perform one more scan when the current worker finishes.
            self._audio_output_refresh_pending = True
            return
        host = self.window()
        bridge = getattr(host, "bridge", None)
        worker = _AudioOutputDeviceRefreshThread(bridge, self)
        worker.devices_ready.connect(self._apply_audio_output_devices)
        worker.finished.connect(self._on_audio_output_refresh_finished)
        worker.finished.connect(worker.deleteLater)
        self._audio_output_refresh_thread = worker
        self._audio_output_refresh_pending = False
        worker.start()

    def _apply_audio_output_devices(self, names):
        """Apply the worker result on the UI thread while preserving selection."""
        combo = getattr(self, "audio_output_device", None)
        if combo is None:
            return
        current = combo.currentData()
        saved = str(current if current is not None else self.data.get("audio_output_device", "") or "")
        combo.blockSignals(True)
        try:
            combo.clear()
            combo.addItem("Системное устройство по умолчанию" if self.current_lang == "RU" else "System default device", "")
            for name in names or []:
                combo.addItem(str(name), str(name))
            index = combo.findData(saved)
            if saved and index < 0:
                combo.addItem(("Недоступно: " if self.current_lang == "RU" else "Unavailable: ") + saved, saved)
                index = combo.count() - 1
            combo.setCurrentIndex(index if index >= 0 else 0)
        finally:
            combo.blockSignals(False)

    def _on_audio_output_refresh_finished(self):
        worker = self.sender()
        if getattr(self, "_audio_output_refresh_thread", None) is worker:
            self._audio_output_refresh_thread = None
        if getattr(self, "_audio_output_refresh_pending", False):
            self._audio_output_refresh_pending = False
            QTimer.singleShot(0, self._refresh_audio_output_devices)

    def _wait_for_audio_output_device_refresh(self):
        """Join endpoint discovery before its native bridge can be unloaded."""
        worker = getattr(self, "_audio_output_refresh_thread", None)
        if worker is not None and worker.isRunning():
            worker.wait()

    def _load_widgets(self):
        d = self.data
        self._region_preferences = {"shared": str(d.get("system_region", "auto") or "auto")}
        scale_value = {"Automatic": "Автоматически", "Auto": "Автоматически"}.get(str(d.get("scale", "Автоматически")), str(d.get("scale", "Автоматически")))
        self.scale.setCurrentText(scale_value)
        self.aspect.setCurrentText(d["aspect"])
        self.resolution.setCurrentText(d["resolution"])
        monitor_index = self.video_output_monitor.findData(str(d.get("video_output_screen", "") or ""))
        if monitor_index < 0 and d.get("video_output_screen"):
            self._refresh_video_output_screens()
            monitor_index = self.video_output_monitor.findData(str(d.get("video_output_screen", "") or ""))
        self.video_output_monitor.setCurrentIndex(monitor_index if monitor_index >= 0 else 0)
        self.opengl_video.setChecked(bool(d.get("opengl_video", False)))
        self.overscan.setChecked(bool(d.get("overscan", False)))
        self.integer_scaling.setChecked(bool(d["integer_scaling"]))
        self.frame_pacing.setCurrentText(d.get("frame_pacing", "Автоматически"))
        self.vsync_mode.setCurrentText(d.get("vsync_mode", "Включено" if d.get("vsync", False) else "Выключено"))
        self.filtering.setChecked(bool(d["filtering"]))
        self.fullscreen.setChecked(bool(d["fullscreen"]))
        self.game_fullscreen.setChecked(bool(d.get("game_fullscreen", False)))
        self._refresh_shader_list(d.get("shader", "__NONE__"))
        self.sound.setChecked(bool(d["sound"]))
        self.volume.setValue(int(d["volume"]))
        self.audio_rate.setCurrentText(d.get("audio_rate", "44.1 kHz"))
        self.latency.setCurrentText(d["audio_latency"])
        if self.audio_output_device.count():
            self.audio_output_device.blockSignals(True)
            saved_output = str(d.get("audio_output_device", "") or "")
            saved_index = self.audio_output_device.findData(saved_output)
            if saved_index < 0 and saved_output:
                self.audio_output_device.addItem(("Недоступно: " if self.current_lang == "RU" else "Unavailable: ") + saved_output, saved_output)
                saved_index = self.audio_output_device.count() - 1
            self.audio_output_device.setCurrentIndex(saved_index if saved_index >= 0 else 0)
            self.audio_output_device.blockSignals(False)
        self.audio_buffer_sync.setChecked(bool(d.get("audio_buffer_sync", True)))
        self.audio_video_sync.setChecked(bool(d.get("audio_video_sync", True)))
        self.audio_buffer_size.setCurrentText(d.get("audio_buffer_size", "Автоматически"))
        self.audio_channels.setCurrentText(d.get("audio_channels", "Стерео"))
        self.audio_stereo_separation.setValue(int(d.get("audio_stereo_separation", 100)))
        self.audio_filter.setCurrentText(d.get("audio_filter", "Выключен"))
        self.audio_fm_psg_balance.setCurrentText(d.get("audio_fm_psg_balance", "Нормальный"))
        self.bsnes_no_sprite_limit.setChecked(bool(d.get("bsnes_no_sprite_limit", False)))
        self._set_combo_data(self.genesis_video_filter, d.get("genesis_video_filter", "disabled"), "disabled")
        self._set_combo_data(self.genesis_aspect_ratio, d.get("genesis_aspect_ratio", "auto"), "auto")
        self._set_combo_data(self.genesis_borders, d.get("genesis_borders", "disabled"), "disabled")
        self.genesis_gun_cursor.setChecked(bool(d.get("genesis_gun_cursor", False)))
        self.genesis_lcd_filter.setChecked(bool(d.get("genesis_lcd_filter", False)))
        self._set_combo_data(self.genesis_render, d.get("genesis_render", "single field"), "single field")
        self.genesis_gg_extra.setChecked(bool(d.get("genesis_gg_extra", False)))
        self._set_combo_data(self.genesis_left_border, d.get("genesis_left_border", "disabled"), "disabled")
        self._set_combo_data(self.genesis_frameskip, d.get("genesis_frameskip", "disabled"), "disabled")
        self._set_combo_data(self.genesis_frameskip_threshold, str(d.get("genesis_frameskip_threshold", 33)), "33")
        self._update_genesis_video_controls()
        self._set_combo_data(self.bsnes_video_filter, d.get("bsnes_video_filter", "None"), "None")
        self._set_combo_data(self.bsnes_aspect_ratio, d.get("bsnes_aspect_ratio", "Auto"), "Auto")
        self.bsnes_ppu_deinterlace.setChecked(bool(d.get("bsnes_ppu_deinterlace", True)))
        self.bsnes_blur_emulation.setChecked(bool(d.get("bsnes_blur_emulation", False)))
        self._set_combo_data(self.bsnes_ppu_overscan_v, d.get("bsnes_ppu_overscan_v", "0"), "0")
        self.bsnes_luminance.setValue(d.get("bsnes_video_luminance", 100))
        self.bsnes_saturation.setValue(d.get("bsnes_video_saturation", 100))
        self._set_combo_data(self.bsnes_mode7_scale, d.get("bsnes_mode7_scale", "1"), "1")
        self.bsnes_mode7_perspective.setChecked(bool(d.get("bsnes_mode7_perspective", False)))
        self.bsnes_mode7_supersample.setChecked(bool(d.get("bsnes_mode7_supersample", False)))
        self.bsnes_mode7_mosaic.setChecked(bool(d.get("bsnes_mode7_mosaic", False)))
        self.bsnes_hide_sgb_border.setChecked(bool(d.get("bsnes_hide_sgb_border", False)))
        self.bsnes_ppu_no_vram_blocking.setChecked(bool(d.get("bsnes_ppu_no_vram_blocking", False)))
        self._set_combo_data(self.genesis_audio_filter, d.get("genesis_audio_filter", "disabled"), "disabled")
        self._set_combo_data(self.genesis_ym2413, d.get("genesis_ym2413", "auto"), "auto")
        self._set_combo_data(self.genesis_ym2413_core, d.get("genesis_ym2413_core", "mame"), "mame")
        self._set_combo_data(self.genesis_ym2612, d.get("genesis_ym2612", "mame (ym2612)"), "mame (ym2612)")
        for key in ("genesis_psg_preamp", "genesis_fm_preamp", "genesis_cdda_volume", "genesis_pcm_volume",
                    "genesis_lowpass_range", "genesis_audio_eq_low", "genesis_audio_eq_mid", "genesis_audio_eq_high"):
            getattr(self, key).setValue(d.get(key, self.store.defaults[key]))
        for key, slider in self.nestopia_audio_sliders.items():
            slider.setValue(d.get(key, 100))
        for key, slider in self.genesis_channel_sliders.items():
            slider.setValue(d.get(key, 100))
        self._update_genesis_audio_controls()
        self.nestopia_fds_auto_insert.setChecked(bool(d.get("nestopia_fds_auto_insert", True)))
        self._set_combo_data(self.nestopia_fds_savefile_format, d.get("nestopia_fds_savefile_format", "sav_ups"), "sav_ups")
        self._set_combo_data(self.nestopia_palette, d.get("nestopia_palette", "royaltea"), "royaltea")
        self.nestopia_audio_filter.setChecked(bool(d.get("nestopia_audio_filter", False)))
        self.nestopia_dmc_pop_reducer.setChecked(bool(d.get("nestopia_dmc_pop_reducer", False)))
        gamma_index = self.bsnes_gamma.findData(str(d.get("bsnes_gamma", "150")))
        self.bsnes_gamma.setCurrentIndex(gamma_index if gamma_index >= 0 else self.bsnes_gamma.findData("150"))
        self.bsnes_dsp_cubic.setChecked(bool(d.get("bsnes_dsp_cubic", True)))
        self.bsnes_dsp_fast.setChecked(bool(d.get("bsnes_dsp_fast", False)))
        self.bsnes_dsp_echo_shadow.setChecked(bool(d.get("bsnes_dsp_echo_shadow", False)))
        self._set_combo_data(self.genesis_system_bram, d.get("genesis_system_bram", "per game"), "per game")
        self._set_combo_data(self.genesis_cart_bram, d.get("genesis_cart_bram", "per game"), "per game")
        self._set_combo_data(self.genesis_cart_size, d.get("genesis_cart_size", "4meg"), "4meg")
        self.genesis_cd_precache.setChecked(bool(d.get("genesis_cd_precache", False)))
        self._set_combo_data(self.genesis_lock_on, d.get("genesis_lock_on", "disabled"), "disabled")
        self._set_combo_data(self.genesis_overclock, str(d.get("genesis_overclock", 100)), "100")
        self.genesis_force_dtack.setChecked(bool(d.get("genesis_force_dtack", True)))
        self.genesis_addr_error.setChecked(bool(d.get("genesis_addr_error", True)))
        self.genesis_cd_latency.setChecked(bool(d.get("genesis_cd_latency", True)))
        self.genesis_enhanced_vscroll.setChecked(bool(d.get("genesis_enhanced_vscroll", False)))
        self._set_combo_data(self.genesis_enhanced_vscroll_limit, d.get("genesis_enhanced_vscroll_limit", "8"), "8")
        self._set_combo_data(self.genesis_gun_input, d.get("genesis_gun_input", "lightgun"), "lightgun")
        self.genesis_invert_mouse.setChecked(bool(d.get("genesis_invert_mouse", False)))
        self.bsnes_touchscreen_lightgun.setChecked(bool(d.get("bsnes_touchscreen_lightgun", False)))
        self.bsnes_touchscreen_lightgun_superscope_reverse.setChecked(bool(d.get("bsnes_touchscreen_lightgun_superscope_reverse", False)))
        for attr, key in (("bsnes_cpu_overclock", "bsnes_cpu_overclock"), ("bsnes_sa1_overclock", "bsnes_sa1_overclock"), ("bsnes_sfx_overclock", "bsnes_sfx_overclock")):
            self._set_combo_data(getattr(self, attr), str(d.get(key, 100)), "100")
        self.bsnes_cpu_fastmath.setChecked(bool(d.get("bsnes_cpu_fastmath", False)))
        self.bsnes_hotfixes.setChecked(bool(d.get("bsnes_hotfixes", False)))
        self._set_combo_data(self.bsnes_entropy, d.get("bsnes_entropy", "None"), "None")
        self.bsnes_coprocessor_delayed_sync.setChecked(bool(d.get("bsnes_coprocessor_delayed_sync", False)))
        self.bsnes_coprocessor_prefer_hle.setChecked(bool(d.get("bsnes_coprocessor_prefer_hle", False)))
        self._set_combo_data(self.bsnes_run_ahead, d.get("bsnes_run_ahead", "0"), "0")
        self._set_combo_data(self.nestopia_blargg_filter, d.get("nestopia_blargg_filter", "disabled"), "disabled")
        self.nestopia_genie_distortion.setChecked(bool(d.get("nestopia_genie_distortion", False)))
        self._set_combo_data(self.nestopia_adapter, d.get("nestopia_adapter", "auto"), "auto")
        self.nestopia_button_shift.setChecked(bool(d.get("nestopia_button_shift", False)))
        self._set_combo_data(self.nestopia_turbo_pulse, d.get("nestopia_turbo_pulse", "2"), "2")
        self._set_combo_data(self.nestopia_ram_power_state, d.get("nestopia_ram_power_state", "0x00"), "0x00")
        self._set_combo_data(self.nestopia_arkanoid_device, d.get("nestopia_arkanoid_device", "mouse"), "mouse")
        self._set_combo_data(self.nestopia_arkanoid_paddle_range, d.get("nestopia_arkanoid_paddle_range", "combined"), "combined")
        self._set_combo_data(self.nestopia_zapper_device, d.get("nestopia_zapper_device", "lightgun"), "lightgun")
        self.nestopia_show_crosshair.setChecked(bool(d.get("nestopia_show_crosshair", True)))
        self.stick_deadzone.setValue(int(d.get("stick_deadzone", 12000)))
        self.stick_sensitivity.setValue(int(d.get("stick_sensitivity", 100)))
        self.rumble_enabled.setChecked(bool(d.get("rumble_enabled", False)))
        self.rumble_strength.setValue(int(d.get("rumble_strength_pct", 80)))
        self.rumble_duration.setValue(int(d.get("rumble_duration_ms", 180)))
        self.engine_combo.blockSignals(True)
        self.engine_combo.setCurrentIndex(self._engine_index_from_storage(d.get("engine", "auto")))
        self.engine_combo.blockSignals(False)
        self._rebuild_system_combo(d.get("system", "auto"))
        self._rebuild_region_combo(self._target_region_engine())
        self.bios_enabled.setChecked(bool(d.get("bios_enabled", True)))
        self._set_combo_data(self.mgba_gb_model, d.get("mgba_gb_model", "Autodetect"), "Autodetect")
        self.mgba_sgb_borders.setChecked(bool(d.get("mgba_sgb_borders", True)))
        self.mgba_skip_bios_intro.setChecked(bool(d.get("mgba_skip_bios_intro", False)))
        self._set_combo_data(self.mgba_color_correction, d.get("mgba_color_correction", "OFF"), "OFF")
        self._set_combo_data(self.mgba_interframe_blending, d.get("mgba_interframe_blending", "OFF"), "OFF")
        self._set_combo_data(self.mgba_gb_colors, d.get("mgba_gb_colors", "Grayscale"), "Grayscale")
        self._set_combo_data(self.mgba_gb_colors_preset, d.get("mgba_gb_colors_preset", "0"), "0")
        self.mgba_audio_low_pass_filter.setChecked(bool(d.get("mgba_audio_low_pass_filter", False)))
        self._set_combo_data(self.mgba_audio_low_pass_range, int(d.get("mgba_audio_low_pass_range", 60)), 60)
        self._set_combo_data(self.mgba_idle_optimization, d.get("mgba_idle_optimization", "Remove Known"), "Remove Known")
        self._set_combo_data(self.mgba_frameskip, d.get("mgba_frameskip", "disabled"), "disabled")
        self._set_combo_data(self.mgba_frameskip_threshold, int(d.get("mgba_frameskip_threshold", 33)), 33)
        self._set_combo_data(self.mgba_frameskip_interval, int(d.get("mgba_frameskip_interval", 0)), 0)
        self._set_combo_data(self.mgba_solar_sensor_level, int(d.get("mgba_solar_sensor_level", 0)), 0)
        self.mgba_force_gbp.setChecked(bool(d.get("mgba_force_gbp", False)))
        self.mgba_allow_opposing_directions.setChecked(bool(d.get("mgba_allow_opposing_directions", False)))
        self._update_mgba_controls()
        self._set_bios_path_widget(d.get("paths", {}).get("bios", "bios"))
        self.show_controller_status.setChecked(bool(d.get("show_controller_status", True)))
        self.show_fps.setChecked(bool(d.get("show_fps", False)))
        for player in (1, 2):
            src = d[f"player{player}"]
            for key in ["UP", "DOWN", "LEFT", "RIGHT", "A", "B", "C", "X", "Y", "Z", "L", "R", "SELECT", "START", "MODE"]:
                edit = self.control_widgets[(player, key)][0]
                raw_token = src.get(key, "")
                edit.setProperty("binding_token", raw_token)
                edit.setText(self._display_key(raw_token, player))
        self._keyboard_profile_engine = None
        self._refresh_keyboard_profile_display(force=True)
        self._controller_profile_engine = None
        self._refresh_controller_profile_display(force=True)
        for key, edit in self.path_edits.items(): edit.setText(d["paths"].get(key, ""))

    def set_language(self, lang):
        self.current_lang = lang
        ru = lang == "RU"
        self.tabs.setTabText(0, "🎮 Игра" if ru else "🎮 Game")
        self.tabs.setTabText(1, "🖼️ Видео" if ru else "🖼️ Video")
        self.tabs.setTabText(2, "🔊 Звук" if ru else "🔊 Audio")
        self.tabs.setTabText(3, "🕹️ Управление" if ru else "🕹️ Controls")
        self.tabs.setTabText(4, "⚙️ Системные" if ru else "⚙️ Systems")
        if hasattr(self, "system_cheats_box"):
            self.system_cheats_box.setTitle("🧩 Читы и база кодов" if ru else "🧩 Cheats and code library")
            self.system_cheats_info.setText(
                "Коды хранятся отдельно для каждой игры. Можно импортировать и экспортировать Libretro .cht, добавлять коды вручную и включать их для текущей игры."
                if ru else "Codes are stored separately per game. Import or export Libretro .cht files, add codes manually, and enable them for the current game."
            )
            self.system_cheats_button.setText("🧩 Открыть менеджер читов" if ru else "🧩 Open cheat manager")
        if hasattr(self, "libretro_input_devices_box"):
            self.libretro_input_devices_box.setTitle("🕹️ Дополнительные устройства ввода" if ru else "🕹️ Additional input devices")
            self.libretro_input_devices_info.setText(
                "Выбор дополнительных устройств для Игрока 1 и Игрока 2. Профиль сохраняется отдельно для каждого ядра."
                if ru else "Choose additional devices for Player 1 and Player 2. Profiles are saved separately for each core."
            )
            self.libretro_input_devices_button.setText("🕹️ Настроить устройства ввода" if ru else "🕹️ Configure input devices")
        self.refresh_libretro_tools_state()
        for key, label in getattr(self, "path_labels", {}).items():
            label.setText({
                "saves": "Внутриигровые сохранения" if ru else "Battery saves",
                "states": "Состояния игры" if ru else "Save states",
                "config": "Настройки" if ru else "Configuration",
                "shaders": "Шейдеры" if ru else "Shaders",
            }.get(key, key))
        self.bios_folder_label.setText("Папка BIOS" if ru else "BIOS folder")
        self.bios_folder_button.setText("📁 Выбрать папку" if ru else "📁 Choose folder")
        self.bios_reset_button.setText("↺ По умолчанию" if ru else "↺ Default")
        for button in getattr(self, "path_browse_buttons", {}).values():
            button.setText("📁 Выбрать папку" if ru else "📁 Choose folder")
        for button in getattr(self, "path_reset_buttons", {}).values():
            button.setText("↺ По умолчанию" if ru else "↺ Default")
        if hasattr(self, "paths_help_label"):
            self.paths_help_label.setText(
                "Здесь настраиваются BIOS, сохранения, состояния, настройки и шейдеры. Предпочтение SGB1/SGB2 используется bsnes после перезапуска ядра; если выбранного BIOS нет, используется другой найденный. Папки ROM настраиваются в разделе «Библиотека»." if ru else
                "Configure BIOS, battery saves, save states, settings and shaders here. The SGB1/SGB2 preference is used by bsnes after a core restart; if the preferred BIOS is missing, the other available one is used. ROM folders are managed in Library."
            )
        self._refresh_advanced_section_texts()
        self._refresh_core_settings_card_texts()
        self._refresh_settings_tab_labels()
        self.video_box.setTitle("🖼️ Видео" if ru else "🖼️ Video")
        self.audio_box.setTitle("🔊 Звук" if ru else "🔊 Audio")
        self.nestopia_palette_label.setText("Палитра NES" if ru else "NES Palette")
        self.nestopia_fds_format_label.setText("Формат сохранения FDS" if ru else "FDS save format")
        self.mgba_gb_model_label.setText("Модель Game Boy" if ru else "Game Boy model")
        self.mgba_sgb_borders.setText("Показывать рамку Super Game Boy" if ru else "Show Super Game Boy borders")
        self.mgba_skip_bios_intro.setText("Пропускать заставку BIOS" if ru else "Skip BIOS intro")
        self.mgba_color_correction_label.setText("Коррекция цвета" if ru else "Color correction")
        self.mgba_interframe_blending_label.setText("Межкадровое смешивание" if ru else "Interframe blending")
        self.mgba_gb_colors_label.setText("Палитра DMG / Game Boy" if ru else "DMG / Game Boy palette")
        self.mgba_gb_colors_preset_label.setText("Набор аппаратных палитр" if ru else "Hardware palette presets")
        self.mgba_audio_low_pass_filter.setText("Аудиофильтр mGBA" if ru else "mGBA audio low-pass filter")
        self.mgba_audio_low_pass_range_label.setText("Частота среза фильтра" if ru else "Filter cutoff range")
        self.mgba_idle_optimization_label.setText("Оптимизация циклов простоя" if ru else "Idle loop optimization")
        self.mgba_frameskip_label.setText("Пропуск кадров" if ru else "Frameskip")
        self.mgba_frameskip_threshold_label.setText("Порог Frameskip (%)" if ru else "Frameskip threshold (%)")
        self.mgba_frameskip_interval_label.setText("Интервал Frameskip" if ru else "Frameskip interval")
        self.mgba_solar_sensor_label.setText("Уровень солнечного датчика" if ru else "Solar Sensor level")
        self.mgba_force_gbp.setText("Эмуляция Game Boy Player Rumble" if ru else "Game Boy Player Rumble emulation")
        self.mgba_allow_opposing_directions.setText("Разрешить противоположные направления одновременно" if ru else "Allow opposing directions simultaneously")
        self.nestopia_fds_auto_insert.setText("FDS: автозагрузка первой стороны" if ru else "FDS: auto-insert first disk side")
        self.nestopia_audio_filter.setText("Фильтр аналогового аудиовыхода" if ru else "Analog audio output filter")
        self.nestopia_dmc_pop_reducer.setText("Уменьшать DMC Pop" if ru else "Reduce DMC pops")
        for combo, choices in ((self.nestopia_fds_savefile_format, NESTOPIA_FDS_SAVE_CHOICES),
                               (self.nestopia_palette, NESTOPIA_PALETTE_CHOICES)):
            current_value = combo.currentData()
            combo.blockSignals(True)
            combo.clear()
            for token, ru_label, en_label in choices:
                combo.addItem(ru_label if ru else en_label, token)
            index = combo.findData(current_value)
            combo.setCurrentIndex(index if index >= 0 else 0)
            combo.blockSignals(False)
        self.nestopia_palette_note.setText("Для ядра Nestopia" if ru else "For the Nestopia core")
        self.nestopia_audio_filter_note.setText("Для ядра Nestopia" if ru else "For the Nestopia core")
        self.nestopia_dmc_pop_note.setText("Для ядра Nestopia" if ru else "For the Nestopia core")
        self.nestopia_fds_auto_note.setText("Для ядра Nestopia · FDS и BIOS disksys.rom" if ru else "For the Nestopia core · requires FDS and disksys.rom BIOS")
        self.nestopia_fds_format_note.setText("Для ядра Nestopia" if ru else "For the Nestopia core")
        self.mgba_gb_model_note.setText("Для ядра mGBA · параметр модели GB/GBC" if ru else "For the mGBA core · GB/GBC model selection")
        self.mgba_sgb_borders_note.setText("Для ядра mGBA · при модели Super Game Boy" if ru else "For the mGBA core · when Super Game Boy model is selected")
        self.mgba_skip_bios_intro_note.setText("Для ядра mGBA · BIOS должен быть включён и найден" if ru else "For the mGBA core · requires BIOS enabled and available")
        self.mgba_video_note.setText("Для ядра mGBA · список палитр загружается из ядра после его инициализации; смена набора аппаратных палитр требует перезапуска игры." if ru else "For the mGBA core · palette choices are supplied by the core after initialization; changing the hardware preset requires a game restart.")
        self.mgba_audio_note.setText("Для ядра mGBA · низкочастотный фильтр самого ядра, не общий аудиофильтр приложения." if ru else "For the mGBA core · this is the core's low-pass filter, separate from the frontend audio filter.")
        self.mgba_system_note.setText(
            "Frameskip Auto использует обратную связь аудиобуфера. Солнечный датчик задаётся вручную (0–10). Game Boy Player Rumble применяется при следующем запуске игры и требует включённой вибрации контроллера в разделе «Управление» и совместимой игры/геймпада."
            if ru else
            "Auto frameskip uses audio-buffer feedback. Solar Sensor is set manually (0–10). Game Boy Player Rumble applies on the next game launch and requires controller rumble enabled in Controls plus a compatible game/controller."
        )
        self.mgba_color_correction.blockSignals(True)
        _cc = self.mgba_color_correction.currentData()
        self.mgba_color_correction.clear()
        for label, token in (("Выключена" if ru else "Off", "OFF"), ("GBA", "GBA"), ("GBC", "GBC"), ("Авто" if ru else "Auto", "Auto")):
            self.mgba_color_correction.addItem(label, token)
        self.mgba_color_correction.setCurrentIndex(max(0, self.mgba_color_correction.findData(_cc)))
        self.mgba_color_correction.blockSignals(False)
        self.mgba_interframe_blending.blockSignals(True)
        _blend = self.mgba_interframe_blending.currentData()
        self.mgba_interframe_blending.clear()
        for label, token in (("Выключено" if ru else "Off", "OFF"), ("Смешивание" if ru else "Mix", "mix"), ("Умное смешивание" if ru else "Mix Smart", "mix_smart"), ("LCD Ghosting", "lcd_ghosting"), ("LCD Ghosting Fast", "lcd_ghosting_fast")):
            self.mgba_interframe_blending.addItem(label, token)
        self.mgba_interframe_blending.setCurrentIndex(max(0, self.mgba_interframe_blending.findData(_blend)))
        self.mgba_interframe_blending.blockSignals(False)
        self.mgba_gb_colors_preset.blockSignals(True)
        _preset = self.mgba_gb_colors_preset.currentData()
        self.mgba_gb_colors_preset.clear()
        for label, token in (("Game Boy" if not ru else "Game Boy", "0"), ("GBC only" if not ru else "Только Game Boy Color", "1"), ("SGB only" if not ru else "Только Super Game Boy", "2"), ("All available" if not ru else "Все доступные", "3")):
            self.mgba_gb_colors_preset.addItem(label, token)
        self.mgba_gb_colors_preset.setCurrentIndex(max(0, self.mgba_gb_colors_preset.findData(_preset)))
        self.mgba_gb_colors_preset.blockSignals(False)
        self.mgba_frameskip.blockSignals(True)
        _frameskip = self.mgba_frameskip.currentData()
        self.mgba_frameskip.clear()
        for label, token in (("Выключен" if ru else "Disabled", "disabled"), ("Авто" if ru else "Auto", "auto"), ("Авто по порогу" if ru else "Auto Threshold", "auto_threshold"), ("Фиксированный интервал" if ru else "Fixed Interval", "fixed_interval")):
            self.mgba_frameskip.addItem(label, token)
        self.mgba_frameskip.setCurrentIndex(max(0, self.mgba_frameskip.findData(_frameskip)))
        self.mgba_frameskip.blockSignals(False)
        self._update_mgba_controls()

        # Localize only newly added controls in place; item data remains the exact
        # libretro token, so language switching cannot alter saved/core values.
        self.genesis_video_filter_label.setText("Встроенный NTSC-фильтр" if ru else "Native NTSC filter")
        self.genesis_aspect_ratio_label.setText("Соотношение сторон ядра" if ru else "Core aspect ratio")
        self.genesis_borders_label.setText("Границы изображения (overscan)" if ru else "Show overscan borders")
        self.genesis_gun_cursor.setText("Показывать курсор светового пистолета" if ru else "Show light-gun cursor")
        self.genesis_lcd_filter.setText("LCD ghosting — экран Game Gear/Nomad" if ru else "LCD ghosting — Game Gear/Nomad display")
        self._refresh_advanced_section_texts()
        self.genesis_video_note.setText(
            "Фильтры ядра независимы от GLSL-шейдера. Автопропуск кадров использует состояние аудиобуфера; ручной режим — заданный порог."
            if ru else
            "Core filters are independent of frontend GLSL shaders. Auto frameskip uses audio-buffer status; Manual uses the selected threshold."
        )
        self.genesis_audio_filter_label.setText("Фильтр ядра" if ru else "Core audio filter")
        self.genesis_audio_info_label.setText(
            "Параметры передаются в Genesis Plus GX; CD-DA и PCM особенно важны для Sega CD."
            if ru else
            "Settings are passed to Genesis Plus GX; CD-DA and PCM are mainly relevant to Sega CD."
        )
        genesis_label_text = {
            "genesis_psg_preamp": ("Усиление PSG", "PSG preamp"),
            "genesis_fm_preamp": ("Усиление FM", "FM preamp"),
            "genesis_cdda_volume": ("Громкость CD-DA", "CD-DA volume"),
            "genesis_pcm_volume": ("Громкость PCM", "PCM volume"),
            "genesis_lowpass_range": ("Срез низких частот", "Low-pass cutoff"),
            "genesis_audio_eq_low": ("EQ — низкие", "EQ — Low"),
            "genesis_audio_eq_mid": ("EQ — средние", "EQ — Mid"),
            "genesis_audio_eq_high": ("EQ — высокие", "EQ — High"),
        }
        for key, (ru_text, en_text) in genesis_label_text.items():
            self.genesis_audio_slider_labels[key].setText(ru_text if ru else en_text)
        nestopia_channel_label_text = {
            "nestopia_audio_vol_sq1": ("Квадрат 1", "Square 1"),
            "nestopia_audio_vol_sq2": ("Квадрат 2", "Square 2"),
            "nestopia_audio_vol_tri": ("Треугольник", "Triangle"),
            "nestopia_audio_vol_noise": ("Шум", "Noise"),
            "nestopia_audio_vol_dpcm": ("DPCM", "DPCM"),
            "nestopia_audio_vol_fds": ("FDS", "FDS"),
            "nestopia_audio_vol_mmc5": ("MMC5", "MMC5"),
            "nestopia_audio_vol_vrc6": ("VRC6", "VRC6"),
            "nestopia_audio_vol_vrc7": ("VRC7", "VRC7"),
            "nestopia_audio_vol_n163": ("Namco 163", "Namco 163"),
            "nestopia_audio_vol_s5b": ("Sunsoft 5B", "Sunsoft 5B"),
        }
        for key, (ru_text, en_text) in nestopia_channel_label_text.items():
            self.nestopia_audio_slider_labels[key].setText(ru_text if ru else en_text)
        self.bsnes_video_filter_label.setText("Нативный видеофильтр bsnes" if ru else "Native bsnes video filter")
        self.bsnes_aspect_ratio_label.setText("Соотношение сторон ядра bsnes" if ru else "bsnes core aspect ratio")
        self.bsnes_ppu_deinterlace.setText("PPU: деинтерлейс" if ru else "PPU: Deinterlace")
        self.bsnes_blur_emulation.setText("Эмуляция размытия старого ТВ" if ru else "CRT blur emulation")
        self.bsnes_ppu_overscan_label.setText("Вертикальный overscan bsnes" if ru else "bsnes vertical overscan")
        self.nestopia_audio_info_label.setText(
            "Громкость расширительных аудиочипов действует только в играх, которые их используют."
            if ru else
            "Expansion-chip volume affects only games that use the corresponding audio hardware."
        )
        self.bsnes_no_sprite_limit.setText("Отключить лимит спрайтов (если поддерживается ядром)" if ru else "Disable sprite limit (where supported by core)")

        def _localize_token_combo(combo, entries):
            token = combo.currentData()
            combo.blockSignals(True)
            combo.clear()
            for value, ru_text, en_text in entries:
                combo.addItem(ru_text if ru else en_text, value)
            idx = combo.findData(token)
            combo.setCurrentIndex(idx if idx >= 0 else 0)
            combo.blockSignals(False)

        _localize_token_combo(self.genesis_video_filter, [
            ("disabled", "Выключен", "Disabled"), ("composite", "Composite", "Composite"),
            ("svideo", "S-Video", "S-Video"), ("rgb", "RGB", "RGB"),
            ("monochrome", "Монохромный", "Monochrome"),
        ])
        _localize_token_combo(self.bsnes_video_filter, [
            ("None", "Выключен", "None"), ("NTSC (RF)", "NTSC — RF", "NTSC — RF"),
            ("NTSC (Composite)", "NTSC — Composite", "NTSC — Composite"),
            ("NTSC (S-Video)", "NTSC — S-Video", "NTSC — S-Video"), ("NTSC (RGB)", "NTSC — RGB", "NTSC — RGB"),
        ])
        _localize_token_combo(self.genesis_aspect_ratio, [
            ("auto", "Авто", "Auto"), ("NTSC PAR", "NTSC PAR", "NTSC PAR"), ("PAL PAR", "PAL PAR", "PAL PAR"),
        ])
        _localize_token_combo(self.genesis_borders, [
            ("disabled", "Выключено", "Disabled"), ("top/bottom", "Сверху/снизу", "Top/bottom"),
            ("left/right", "Слева/справа", "Left/right"), ("full", "Полностью", "Full"),
        ])
        _localize_token_combo(self.bsnes_aspect_ratio, [
            ("Auto", "Авто", "Auto"), ("1:1", "1:1", "1:1"), ("4:3", "4:3", "4:3"),
            ("NTSC", "NTSC", "NTSC"), ("PAL", "PAL", "PAL"),
        ])
        _localize_token_combo(self.genesis_gun_input, [("lightgun", "Световой пистолет", "Light gun"), ("touchscreen", "Сенсорный экран", "Touchscreen")])
        _localize_token_combo(self.nestopia_arkanoid_device, [("mouse", "Мышь", "Mouse"), ("pointer", "Указатель", "Pointer")])
        _localize_token_combo(self.nestopia_arkanoid_paddle_range, [("combined", "Объединённый", "Combined"), ("arkanoidI", "Arkanoid I", "Arkanoid I"), ("arkanoidII", "Arkanoid II", "Arkanoid II")])
        _localize_token_combo(self.nestopia_zapper_device, [("lightgun", "Световой пистолет", "Light gun"), ("mouse", "Мышь", "Mouse"), ("pointer", "Указатель", "Pointer")])
        _localize_token_combo(self.bsnes_ppu_overscan_v, [
            ("0", "0 линий", "0 lines"), ("8", "8 линий", "8 lines"),
            ("12", "12 линий", "12 lines"), ("16", "16 линий", "16 lines"),
        ])
        _localize_token_combo(self.genesis_audio_filter, [
            ("disabled", "Выключен", "Disabled"), ("low-pass", "Low-pass", "Low-pass"), ("EQ", "Встроенный EQ", "Built-in EQ"),
        ])
        genesis_slider_titles = {
            "genesis_psg_preamp": ("PSG предусиление", "PSG Preamp"),
            "genesis_fm_preamp": ("FM предусиление", "FM Preamp"),
            "genesis_cdda_volume": ("Громкость CD-DA", "CD-DA Volume"),
            "genesis_pcm_volume": ("Громкость PCM", "PCM Volume"),
            "genesis_lowpass_range": ("Частота среза Low-pass", "Low-pass cutoff"),
            "genesis_audio_eq_low": ("EQ: низкие", "EQ: Low"),
            "genesis_audio_eq_mid": ("EQ: средние", "EQ: Mid"),
            "genesis_audio_eq_high": ("EQ: высокие", "EQ: High"),
        }
        for key, label in self.genesis_audio_slider_labels.items():
            label.setText(genesis_slider_titles[key][0 if ru else 1])
        nestopia_slider_titles = {
            "nestopia_audio_vol_sq1": ("Квадратный канал 1", "Square channel 1"),
            "nestopia_audio_vol_sq2": ("Квадратный канал 2", "Square channel 2"),
            "nestopia_audio_vol_tri": ("Треугольный канал", "Triangle channel"),
            "nestopia_audio_vol_noise": ("Шум", "Noise"),
            "nestopia_audio_vol_dpcm": ("DPCM", "DPCM"),
            "nestopia_audio_vol_fds": ("FDS", "FDS"),
            "nestopia_audio_vol_mmc5": ("MMC5", "MMC5"),
            "nestopia_audio_vol_vrc6": ("VRC6", "VRC6"),
            "nestopia_audio_vol_vrc7": ("VRC7", "VRC7"),
            "nestopia_audio_vol_n163": ("Namco 163", "Namco 163"),
            "nestopia_audio_vol_s5b": ("Sunsoft 5B", "Sunsoft 5B"),
        }
        for key, label in self.nestopia_audio_slider_labels.items():
            label.setText(nestopia_slider_titles[key][0 if ru else 1])
        self.bsnes_gamma_label.setText("Гамма ядра bsnes" if ru else "bsnes Core Gamma")
        self.bsnes_dsp_cubic.setText("bsnes: Кубическая интерполяция DSP" if ru else "bsnes: DSP Cubic Interpolation")
        self.bsnes_video_info_label.setText(
            "Настройки сохраняются отдельно для bsnes. Лимит спрайтов требует PPU Fast Mode."
            if ru else
            "Options are stored separately for bsnes. No Sprite Limit requires PPU Fast Mode."
        )
        self.bsnes_audio_info_label.setText(
            "Настройка ядра bsnes. Она не меняет звук Genesis Plus GX; сравните ON/OFF на одной и той же сцене SNES."
            if ru else
            "This is a bsnes core option. It does not alter Genesis Plus GX audio; compare ON/OFF on the same SNES scene."
        )
        self.shader_box.setTitle("✨ Шейдеры" if ru else "✨ Shaders")
        # Named labels keep typography consistent while switching RU/EN.
        video_labels_ru = ["Масштаб", "Соотношение сторон", "Разрешение"]
        video_labels_en = ["Scale", "Aspect ratio", "Resolution"]
        self.frame_pacing_label.setText("Стабильность кадров" if ru else "Frame pacing")
        self.vsync_mode_label.setText("Режим VSync" if ru else "VSync mode")
        self.latency_label.setText("Аудиозадержка" if ru else "Audio latency")
        audio_labels_ru = ["Громкость", "Частота", "Аудиозадержка", "Размер буфера", "Каналы", "Разделение стерео", "Аудиофильтр"]
        audio_labels_en = ["Volume", "Rate", "Audio latency", "Buffer size", "Channels", "Stereo separation", "Audio filter"]
        self._set_form_labels(self.video_box.layout(), video_labels_ru if ru else video_labels_en)
        self._set_form_labels(self.audio_box.layout(), audio_labels_ru if ru else audio_labels_en)
        self.scale_label.setText(video_labels_ru[0] if ru else video_labels_en[0])
        self.aspect_label.setText(video_labels_ru[1] if ru else video_labels_en[1])
        self.resolution_label.setText(video_labels_ru[2] if ru else video_labels_en[2])
        self.video_output_monitor_label.setText("Монитор приложения" if ru else "Application monitor")
        self.video_output_refresh.setText("↻ Обновить список" if ru else "↻ Refresh list")
        self._refresh_video_output_screens()
        self.volume_label_text.setText(audio_labels_ru[0] if ru else audio_labels_en[0])
        self.audio_rate_label.setText(audio_labels_ru[1] if ru else audio_labels_en[1])
        self.audio_output_device_label.setText("Устройство воспроизведения" if ru else "Playback device")
        self.audio_output_refresh.setText("↻ Обновить список" if ru else "↻ Refresh list")
        default_index = self.audio_output_device.findData("") if hasattr(self, "audio_output_device") else -1
        if default_index >= 0:
            self.audio_output_device.setItemText(
                default_index,
                "Системное устройство по умолчанию" if ru else "System default device",
            )
        self.latency_label.setText(audio_labels_ru[2] if ru else audio_labels_en[2])
        self.audio_buffer_size_label.setText(audio_labels_ru[3] if ru else audio_labels_en[3])
        self.audio_channels_label.setText(audio_labels_ru[4] if ru else audio_labels_en[4])
        self.audio_stereo_separation_label_text.setText(audio_labels_ru[5] if ru else audio_labels_en[5])
        self.audio_filter_label.setText(audio_labels_ru[6] if ru else audio_labels_en[6])
        self.audio_fm_psg_balance_label.setText("Баланс FM/PSG" if ru else "FM/PSG balance")
        self.set_active_core_context(getattr(self, "_active_core_context", None))
        self.timing_box.setTitle("⏱️ Время и синхронизация" if ru else "⏱️ Timing")
        self.systems_box.setTitle("⚙️ Системные" if ru else "⚙️ Systems")
        self.system_label.setText("Система" if ru else "System")
        self.engine_label.setText("Движок" if ru else "Engine")
        self._update_engine_info()
        self.region_label.setText("Регион / система" if ru else "Region / system")
        self._rebuild_region_combo(self._target_region_engine())
        self.bios_enabled.setText("Использовать BIOS / Boot ROM" if ru else "Use BIOS / Boot ROM")
        self.bios_folder_label.setText("Папка BIOS" if ru else "BIOS folder")
        self.bios_folder_button.setText("📁 Выбрать папку" if ru else "📁 Choose folder")
        self.bios_reset_button.setText("↺ По умолчанию" if ru else "↺ Default")
        bios_path = os.path.abspath(str(self._current_bios_path() or ""))
        cached_bios = getattr(self, "bios_scan_result", None)
        current_bios_signature = self._bios_directory_signature(bios_path)
        cached_bios_signature = getattr(self, "_bios_scan_signature", None)
        if (cached_bios is not None
                and getattr(self, "_bios_scan_path", None) == bios_path
                and cached_bios_signature == current_bios_signature):
            # Reuse the content scan only while the recursive metadata signature
            # is unchanged. Missing/unreadable paths use None and are rescanned
            # automatically once their signature becomes available.
            found = {str(key): list(value or []) for key, value in cached_bios.items()}
            self.bios_status_label.setText(format_bios_summary(found, self.current_lang))
            self.bios_scan_updated.emit(cached_bios)
        else:
            self._scan_bios_folder(bios_path)
        self.show_controller_status.setText("Показывать статус подключения геймпада" if ru else "Show Controller Status")
        self.show_fps.setText("Показывать FPS" if ru else "Show FPS")
        # Переводим не только левое меню, но и сами значения настроек.
        current_engine_key = self._engine_storage_by_index(self.engine_combo.currentIndex())
        current_system_key = self._system_storage_by_index(self.system_combo.currentIndex())
        self.engine_combo.blockSignals(True)
        self.engine_combo.clear()
        for label, key in zip(engine_display_items("RU" if ru else "EN"), ("auto", "genesis", "bsnes", "nestopia", "mgba")):
            self.engine_combo.addItem(label, key)
        self.engine_combo.setCurrentIndex(self._engine_index_from_storage(current_engine_key))
        self.engine_combo.blockSignals(False)
        self._rebuild_system_combo(current_system_key)

        combo_sets = [
            (self.scale, ["Автоматически", "1x", "2x", "3x", "4x"] if ru else ["Automatic", "1x", "2x", "3x", "4x"]),
            (self.aspect, ["Исходное", "1:1 PAR", "3:2", "4:3", "10:9", "16:9 Растянуть", "16:9 Сохранить пропорции", "16:10"] if ru else ["Native", "1:1 PAR", "3:2", "4:3", "10:9", "16:9 Stretch", "16:9 Keep Aspect", "16:10"]),
            (self.frame_pacing, ["Автоматически", "Стабильный", "Ультра стабильный"] if ru else ["Automatic", "Stable", "Ultra Stable"]),
            (self.vsync_mode, ["Автоматически", "Выключено", "Включено"] if ru else ["Automatic", "Off", "On"]),
            (self.resolution, list(RESOLUTION_CHOICES_RU if ru else RESOLUTION_CHOICES_EN)),
            (self.latency, ["Автоматически", "Низкая", "Средняя", "Высокая"] if ru else ["Automatic", "Low", "Medium", "High"]),
            (self.audio_buffer_size, ["Автоматически", "512", "1024", "2048", "4096"] if ru else ["Automatic", "512", "1024", "2048", "4096"]),
            (self.audio_channels, ["Стерео", "Моно"] if ru else ["Stereo", "Mono"]),
            (self.audio_filter, ["Выключен", "Низкий", "Средний", "Высокий"] if ru else ["Off", "Low", "Medium", "High"]),
            (self.audio_fm_psg_balance, ["Нормальный", "FM +", "PSG +"] if ru else ["Normal", "FM +", "PSG +"]),
        ]
        for combo, texts in combo_sets:
            idx = combo.currentIndex()
            # Aspect options are reordered in the common list. Preserve the
            # selected semantic value across RU/EN rebuilds, not its old index.
            aspect_choice = None
            if combo is self.aspect:
                current_aspect = str(combo.currentText() or "")
                aspect_choice = {
                    "Native": "Исходное",
                    "16:9 Stretch": "16:9 Растянуть",
                    "16:9 Keep Aspect": "16:9 Сохранить пропорции",
                }.get(current_aspect, current_aspect)
            combo.blockSignals(True)
            combo.clear()
            combo.addItems(texts)
            if combo is self.aspect:
                localized_aspect_choice = {
                    "Исходное": "Исходное" if ru else "Native",
                    "16:9 Растянуть": "16:9 Растянуть" if ru else "16:9 Stretch",
                    "16:9 Сохранить пропорции": (
                        "16:9 Сохранить пропорции" if ru else "16:9 Keep Aspect"
                    ),
                }.get(aspect_choice, aspect_choice)
                selected_index = texts.index(localized_aspect_choice) if localized_aspect_choice in texts else 0
            else:
                selected_index = max(0, min(idx, combo.count() - 1))
            combo.setCurrentIndex(selected_index)
            combo.blockSignals(False)
        self.shader_folder_button.setText("📁 Открыть папку" if ru else "📁 Open folder")
        self.shader_scan_button.setText("🔄 Сканировать" if ru else "🔄 Scan")
        self.shader_settings_button.setText("☷ Настройки шейдера" if ru else "☷ Shader settings")
        shader_label = self.shader_box.layout().labelForField(self.shader_combo)
        if shader_label is not None:
            shader_label.setText("Шейдер" if ru else "Shader")
        if self.shader_combo.count() > 0:
            self.shader_combo.setItemText(0, "Без шейдера" if ru else "No shader")
        self._update_shader_info()
        self.opengl_video.setText("Видео через QOpenGLWidget" if ru else "Video via QOpenGLWidget")
        self.overscan.setText("Overscan — убрать рамки" if ru else "Overscan — crop borders")
        self.integer_scaling.setText("Integer Scaling")
        self.filtering.setText("Фильтрация" if ru else "Filtering")
        self.fullscreen.setText("Полный экран" if ru else "Fullscreen")
        self.game_fullscreen.setText("Игровой полноэкранный режим" if ru else "Game fullscreen")
        self.sound.setText("Звук включён" if ru else "Audio enabled")
        self.audio_buffer_sync.setText("Синхронизация аудиобуфера" if ru else "Audio Buffer Sync")
        self.audio_video_sync.setText("Синхронизация аудио/видео" if ru else "Audio/Video Sync")
        self.audio_buffer_size_label.setText("Размер буфера" if ru else "Buffer size")
        self.audio_channels_label.setText("Каналы" if ru else "Channels")
        self.audio_stereo_separation_label_text.setText("Разделение стерео" if ru else "Stereo separation")
        self.audio_filter_label.setText("Аудиофильтр" if ru else "Audio filter")
        self.audio_fm_psg_balance_label.setText("Баланс FM/PSG" if ru else "FM/PSG balance")
        self.audio_test.setText("🔊 Тест звука" if ru else "🔊 Test Sound")
        self.stick_box.setTitle("🎮 Настройки стиков" if ru else "🎮 Stick Settings") if hasattr(self, "stick_box") else None
        self.rumble_box.setTitle("📳 Виброотклик геймпада" if ru else "📳 Gamepad Rumble")
        self.rumble_enabled.setText("Виброотклик" if ru else "Gamepad rumble")
        self.rumble_strength_title.setText("Сила вибрации" if ru else "Vibration strength")
        self.rumble_duration_title.setText("Длительность отклика" if ru else "Feedback duration")
        self.rumble_strength_label.setText(f"{self.rumble_strength.value()}%")
        self.rumble_duration_label.setText(f"{self.rumble_duration.value()} мс" if ru else f"{self.rumble_duration.value()} ms")
        self.rumble_info_label.setText(
            "По умолчанию вибрация отключена. Сила задаёт мощность моторов, длительность — время импульса."
            if ru else
            "Rumble is disabled by default. Strength controls motor power; duration controls pulse length."
        )
        self.stick_deadzone_title.setText("Мёртвая зона" if ru else "Deadzone")
        self.stick_sensitivity_title.setText("Чувствительность" if ru else "Sensitivity")
        self.stick_info_label.setText(
            "Мёртвая зона выше — нужно сильнее отклонить стик. Чувствительность выше 100% снижает порог срабатывания; ниже 100% повышает. Применяется к обоим игрокам."
            if ru else
            "Higher deadzone requires more stick travel. Sensitivity above 100% lowers the trigger threshold; below 100% raises it. Applies to both players."
        )
        self.save_btn.setText("💾 Сохранить настройки" if ru else "💾 Save settings")
        self.reset_btn.setText("↺ Сбросить" if ru else "↺ Reset")
        self.return_game_btn.setText("🎮 Вернуться в игру" if ru else "🎮 Return to Game")
        action_names_ru = {
            "UP": "ВВЕРХ", "DOWN": "ВНИЗ", "LEFT": "ВЛЕВО", "RIGHT": "ВПРАВО",
            "A": "A", "B": "B", "C": "C", "X": "X", "Y": "Y", "Z": "Z",
            "L": "L", "R": "R", "SELECT": "SELECT", "START": "START", "MODE": "MODE",
        }
        action_names_en = {
            "UP": "UP", "DOWN": "DOWN", "LEFT": "LEFT", "RIGHT": "RIGHT",
            "A": "A", "B": "B", "C": "C", "X": "X", "Y": "Y", "Z": "Z",
            "L": "L", "R": "R", "SELECT": "SELECT", "START": "START", "MODE": "MODE",
        }
        for player, box in self.control_boxes.items():
            box.setTitle(("Игрок " if ru else "Player ") + str(player))
        for (player, key), action in self.control_action_labels.items():
            action.setText((action_names_ru if ru else action_names_en)[key])
        # Localize every remap button, including disabled controller mappings
        # (e.g. C/Z/MODE), so no Russian caption remains in English mode.
        for (player, key), (edit, btn) in self.control_widgets.items():
            btn.setText("Переназначить" if ru else "Remap")
        for (player, key), (edit, btn) in self.controller_widgets.items():
            btn.setText("Переназначить" if ru else "Remap")
        self._set_controller_profile_info(getattr(self, "_controller_profile_engine", "genesis") or "genesis")
        for action_header, keyboard_header, gamepad_header in self.unified_control_header_labels:
            action_header.setText("Действие" if ru else "Action")
            keyboard_header.setText("Клавиатура" if ru else "Keyboard")
            gamepad_header.setText("Геймпад" if ru else "Gamepad")
        # Localize the added native-core options without changing their stored
        # libretro tokens. Shared BIOS / region controls above are deliberately
        # not duplicated in any per-core surface.
        self.genesis_render_label.setText("Interlaced Mode 2 Output" if not ru else "Interlaced Mode 2")
        self.genesis_frameskip_label.setText("Frameskip" if not ru else "Пропуск кадров")
        self.genesis_frameskip_threshold_label.setText("Frameskip threshold (%)" if not ru else "Порог пропуска кадров (%)")
        self.genesis_cart_size_label.setText("Sega CD — backup RAM cartridge size" if not ru else "Sega CD — размер BRAM-картриджа")
        self.genesis_cd_precache.setText("Sega CD — CD image precache" if not ru else "Sega CD — предварительная загрузка CD")
        self.genesis_gg_extra.setText("Game Gear extended screen" if not ru else "Расширенный экран Game Gear")
        self.genesis_left_border_label.setText("Master System side borders" if not ru else "Боковые рамки Master System")
        self.genesis_ym2413_label.setText("Master System FM (YM2413)" if not ru else "Master System FM (YM2413)")
        self.genesis_ym2413_core_label.setText("YM2413 emulation core" if not ru else "Эмулятор YM2413")
        self.genesis_ym2612_label.setText("Mega Drive FM emulation (YM2612)" if not ru else "Эмулятор FM Mega Drive (YM2612)")
        genesis_channel_names = ([f"PSG — channel {i}" for i in range(4)] + [f"Mega Drive FM — channel {i}" for i in range(6)] + [f"Master System FM — channel {i}" for i in range(9)]) if not ru else ([f"PSG — канал {i}" for i in range(4)] + [f"Mega Drive FM — канал {i}" for i in range(6)] + [f"Master System FM — канал {i}" for i in range(9)])
        for label, title in zip(self.genesis_channel_slider_labels.values(), genesis_channel_names):
            label.setText(title)
        self.bsnes_luminance_label.setText("Luminance" if not ru else "Яркость (Luminance)")
        self.bsnes_saturation_label.setText("Saturation" if not ru else "Насыщенность (Saturation)")
        self.bsnes_mode7_scale_label.setText("HD Mode 7 scale" if not ru else "HD Mode 7 — масштаб")
        self.bsnes_mode7_perspective.setText("HD Mode 7 — perspective correction" if not ru else "HD Mode 7 — коррекция перспективы")
        self.bsnes_mode7_supersample.setText("HD Mode 7 — supersampling" if not ru else "HD Mode 7 — Supersampling")
        self.bsnes_mode7_mosaic.setText("HD Mode 7 — preserve mosaic size" if not ru else "HD Mode 7 — сохранить размер Mosaic")
        self.bsnes_hide_sgb_border.setText("Hide Super Game Boy border" if not ru else "Скрывать рамку Super Game Boy")
        self.bsnes_ppu_no_vram_blocking.setText("PPU: disable VRAM blocking (ROM hack compatibility)" if not ru else "PPU: отключить блокировку VRAM (совместимость с ROM-хакками)")
        self.bsnes_dsp_fast.setText("DSP: Fast Mode" if not ru else "DSP: быстрый режим")
        self.bsnes_dsp_echo_shadow.setText("DSP: Echo Shadow RAM (ROM hack compatibility)" if not ru else "DSP: Echo Shadow RAM (совместимость с ROM-хакками)")
        self.genesis_system_bram_label.setText("Sega CD — internal BRAM" if not ru else "Sega CD — внутренняя BRAM")
        self.genesis_cart_bram_label.setText("Sega CD — backup RAM cartridge" if not ru else "Sega CD — BRAM карты памяти")
        self.genesis_lock_on_label.setText("Lock-On cartridge" if not ru else "Картридж Lock-On")
        self.genesis_overclock_label.setText("CPU speed" if not ru else "Частота CPU")
        self.genesis_force_dtack.setText("Emulate hardware lock-ups" if not ru else "Эмулировать аппаратные зависания (System Lock-ups)")
        self.genesis_addr_error.setText("Emulate 68K Address Error" if not ru else "Эмулировать исключение 68K Address Error")
        self.genesis_cd_latency.setText("Emulate Sega CD read latency" if not ru else "Эмулировать задержку чтения Sega CD")
        self.genesis_enhanced_vscroll.setText("Enhanced per-tile vertical scroll" if not ru else "Улучшенная прокрутка по вертикали")
        self.genesis_vscroll_limit_label.setText("Enhanced vertical scroll limit" if not ru else "Порог улучшенной прокрутки")
        self.genesis_gun_input_label.setText("Light-gun input device" if not ru else "Устройство светового пистолета")
        self.genesis_invert_mouse.setText("Invert Mega Drive mouse Y-axis" if not ru else "Инвертировать вертикальную ось мыши Mega Drive")
        self.bsnes_touchscreen_lightgun.setText("Use touchscreen as Super Scope light gun" if not ru else "Сенсорный экран как световой пистолет Super Scope")
        self.bsnes_touchscreen_lightgun_superscope_reverse.setText("Reverse Super Scope trigger" if not ru else "Инвертировать курок Super Scope")
        self.genesis_system_note.setText(
            "Параметры оборудования и совместимости. Размер BRAM и CD Precache применяются при следующем запуске Sega CD; CD Precache поддерживает CHD."
            if ru else
            "Hardware and compatibility options. BRAM size and CD Precache apply on the next Sega CD launch; CD Precache supports CHD only."
        )
        self.bsnes_system_note.setText(
            "Сенсорный ввод Super Scope применяется только в играх с поддержкой Super Scope. Инверсия меняет направление срабатывания курка. Разгон и Run-Ahead увеличивают нагрузку; BIOS-файлы задаются в общем разделе BIOS."
            if ru else
            "Super Scope touchscreen input applies only to games with Super Scope support; trigger reversal changes the firing direction. Overclocking and Run-Ahead increase CPU load. BIOS files remain in the shared BIOS section."
        )
        self.nestopia_arkanoid_device_label.setText("Arkanoid Paddle input device" if not ru else "Устройство Arkanoid Paddle")
        self.nestopia_arkanoid_paddle_range_label.setText("Arkanoid Paddle range" if not ru else "Диапазон Arkanoid Paddle")
        self.nestopia_zapper_device_label.setText("Zapper input device" if not ru else "Устройство Zapper")
        self.nestopia_show_crosshair.setText("Show Zapper crosshair" if not ru else "Показывать прицел Zapper")
        self.bsnes_cpu_overclock_label.setText("CPU Overclock" if not ru else "CPU Overclock")
        self.bsnes_sa1_overclock_label.setText("SA-1 Overclock" if not ru else "SA-1 Overclock")
        self.bsnes_sfx_overclock_label.setText("SuperFX Overclock" if not ru else "SuperFX Overclock")
        self.bsnes_cpu_fastmath.setText("CPU Fast Math" if not ru else "CPU Fast Math")
        self.bsnes_hotfixes.setText("Game compatibility hotfixes" if not ru else "Hotfixes для совместимости игр")
        self.bsnes_entropy_label.setText("Power-on memory state (Entropy)" if not ru else "Состояние памяти при включении (Entropy)")
        self.bsnes_coprocessor_delayed_sync.setText("Coprocessors: Fast Mode" if not ru else "Сопроцессоры: быстрый режим")
        self.bsnes_coprocessor_prefer_hle.setText("Coprocessors: Prefer HLE" if not ru else "Сопроцессоры: предпочитать HLE")
        self.bsnes_run_ahead_label.setText("Internal Run-Ahead" if not ru else "Внутренний Run-Ahead")
        self.nestopia_blargg_filter_label.setText("Native NTSC video filter" if not ru else "Встроенный NTSC-видеофильтр")
        self.nestopia_genie_distortion.setText("Simulate Game Genie sound distortion" if not ru else "Имитировать искажение звука Game Genie")
        self.nestopia_adapter_label.setText("4-player adapter" if not ru else "Адаптер для 4 игроков")
        self.nestopia_button_shift.setText("Shift A/B/X/Y buttons clockwise" if not ru else "Повернуть кнопки A/B/X/Y по часовой стрелке")
        self.nestopia_turbo_pulse_label.setText("Turbo Pulse speed" if not ru else "Скорость Turbo Pulse")
        self.nestopia_ram_power_state_label.setText("RAM power-on state" if not ru else "Начальное состояние RAM")

        def _localize_core_combo(combo, items):
            token = combo.currentData()
            combo.blockSignals(True)
            combo.clear()
            for label, value in items:
                combo.addItem(label, value)
            index = combo.findData(token)
            combo.setCurrentIndex(index if index >= 0 else 0)
            combo.blockSignals(False)
        _localize_core_combo(self.genesis_render, [("Single Field", "single field"), ("Double Field", "double field")])
        _localize_core_combo(self.genesis_frameskip, [("Off", "disabled"), ("Auto", "auto"), ("Manual", "manual")])
        _localize_core_combo(self.genesis_frameskip_threshold, [(f"{value}%", str(value)) for value in range(15, 61, 3)])
        _localize_core_combo(self.genesis_cart_size, [("Disabled", "disabled"), ("128 Kbit", "128k"), ("256 Kbit", "256k"),
            ("512 Kbit", "512k"), ("1 Mbit", "1meg"), ("2 Mbit", "2meg"), ("4 Mbit", "4meg")])
        _localize_core_combo(self.genesis_left_border, [("Off", "disabled"), ("Left only", "left border"), ("Left + right", "left & right borders")])
        _localize_core_combo(self.genesis_ym2413, [("Auto", "auto"), ("Off", "disabled"), ("On", "enabled")])
        _localize_core_combo(self.genesis_ym2413_core, [("MAME", "mame"), ("Nuked", "nuked")])
        _localize_core_combo(self.genesis_ym2612, [("Nuked — YM2612", "nuked (ym2612)"), ("Nuked — YM3438", "nuked (ym3438)"), ("MAME — YM2612", "mame (ym2612)"), ("MAME — ASIC YM3438", "mame (asic ym3438)"), ("MAME — Enhanced YM3438", "mame (enhanced ym3438)")])
        _localize_core_combo(self.genesis_system_bram, [("Per-Game", "per game"), ("Per-BIOS", "per bios")])
        _localize_core_combo(self.genesis_cart_bram, [("Per-Game", "per game"), ("Per-Cart", "per cart")])
        _localize_core_combo(self.genesis_lock_on, [("Off", "disabled"), ("Game Genie", "game genie"), ("Action Replay Pro", "action replay (pro)"), ("Sonic & Knuckles", "sonic & knuckles")])
        _localize_core_combo(self.nestopia_blargg_filter, [("Disabled", "disabled"), ("Composite", "composite"), ("S-Video", "svideo"), ("RGB", "rgb"), ("Monochrome", "monochrome")])
        _localize_core_combo(self.nestopia_adapter, [("Auto", "auto"), ("NES Four Score", "ntsc"), ("Famicom 4-Player Adapter", "famicom")])
        _localize_core_combo(self.nestopia_ram_power_state, [("0x00", "0x00"), ("0xFF", "0xFF"), ("Random", "random")])
        # Keep the shared, user-selected audio-channel setting as the sole control
        # for Genesis mono/stereo. The bridge maps it to the Genesis native option.

        # Path settings retain their serialized values for backward compatibility;
        # the legacy path page is intentionally not exposed as a visible tab.

    def _update_engine_info(self):
        # Explanatory Engine/System text intentionally removed from the UI.
        return

    def _set_form_labels(self, layout, texts):
        idx = 0
        for i in range(layout.rowCount()):
            label = layout.itemAt(i, QFormLayout.LabelRole)
            if label and isinstance(label.widget(), QLabel) and idx < len(texts):
                label.widget().setText(texts[idx])
                idx += 1

    @staticmethod
    def _display_key(value, player=None):
        if isinstance(value, str) and value.upper().startswith("SC:"):
            try:
                sc = int(value.split(":", 1)[1], 16)
                # Keep friendly labels for the keys used by the official layout.
                friendly_scans = {
                    0x48: "↑", 0x50: "↓", 0x4B: "←", 0x4D: "→",
                    0x0E: "BACKSPACE", 0x0F: "TAB",
                    0x1C: "ENTER", 0x39: "SPACE",
                    0x2A: "L SHIFT", 0x36: "R SHIFT",
                    0x1D: "L CTRL", 0x11D: "R CTRL",
                    0x38: "L ALT", 0x138: "R ALT",
                }
                if player == 2:
                    p2_english_scans = {
                        0x4C: "NUM 5", 0x50: "NUM 2", 0x4F: "NUM 1", 0x51: "NUM 3",
                        0x26: "L", 0x27: ";", 0x28: "'",
                        0x19: "P", 0x1A: "[", 0x1B: "]",
                    }
                    if sc in p2_english_scans:
                        return p2_english_scans[sc]
                if sc in friendly_scans:
                    return friendly_scans[sc]

                vk = int(ctypes.windll.user32.MapVirtualKeyW(sc, 3))
                if 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A:
                    return chr(vk)

                # Ask Windows for the human-readable name of any other
                # physical key (F-keys, punctuation, numpad, etc.).
                user32 = ctypes.windll.user32
                buf = ctypes.create_unicode_buffer(64)
                scan_for_name = sc
                # GetKeyNameText uses bit 24 for an extended scan code.
                if sc > 0xFF:
                    scan_for_name = sc & 0xFF
                    scan_for_name |= 0x01000000
                else:
                    # Known extended navigation scan codes.
                    if sc in (0x45, 0x47, 0x48, 0x49, 0x4B, 0x4D, 0x4F, 0x50, 0x51, 0x52, 0x53):
                        scan_for_name |= 0x01000000
                length = user32.GetKeyNameTextW(int(scan_for_name) << 16, buf, 64)
                if length:
                    return buf.value.upper()
                return value
            except Exception:
                return value
        return {
            "VK_UP": "↑", "VK_DOWN": "↓", "VK_LEFT": "←", "VK_RIGHT": "→",
            "Enter": "ENTER", "Space": "SPACE",
            "Left Shift": "L SHIFT", "Right Shift": "R SHIFT",
            "Left Ctrl": "L CTRL", "Right Ctrl": "R CTRL",
            "Left Alt": "L ALT", "Right Alt": "R ALT",
            "Left Win": "L WIN", "Right Win": "R WIN",
        }.get(value, value)

    @staticmethod
    def _storage_key(value):
        return {
            "↑": "VK_UP", "↓": "VK_DOWN", "←": "VK_LEFT", "→": "VK_RIGHT",
            "ENTER": "Enter", "SPACE": "Space",
            "L SHIFT": "Left Shift", "R SHIFT": "Right Shift",
            "L CTRL": "Left Ctrl", "R CTRL": "Right Ctrl",
            "L ALT": "Left Alt", "R ALT": "Right Alt",
            "L WIN": "Left Win", "R WIN": "Right Win",
        }.get(value, value)

    @staticmethod
    def _display_controller(value):
        names = {
            "DPAD_UP": "D-PAD ↑", "DPAD_DOWN": "D-PAD ↓", "DPAD_LEFT": "D-PAD ←", "DPAD_RIGHT": "D-PAD →",
            "A": "A", "B": "B", "X": "X", "Y": "Y", "LB": "LB", "RB": "RB",
            "L3": "NL", "R3": "NR", "NL": "NL", "NR": "NR",
            "START": "START", "BACK": "BACK", "GUIDE": "GUIDE / PS",
            "MISC1": "MISC 1", "PADDLE1": "PADDLE 1", "PADDLE2": "PADDLE 2",
            "PADDLE3": "PADDLE 3", "PADDLE4": "PADDLE 4", "TOUCHPAD": "TOUCHPAD",
            "LSTICK_UP": "L-STICK ↑", "LSTICK_DOWN": "L-STICK ↓",
            "LSTICK_LEFT": "L-STICK ←", "LSTICK_RIGHT": "L-STICK →",
            "RSTICK_UP": "R-STICK ↑", "RSTICK_DOWN": "R-STICK ↓",
            "RSTICK_LEFT": "R-STICK ←", "RSTICK_RIGHT": "R-STICK →",
            "LT": "LT", "RT": "RT", "UNUSED": "—",
        }
        return names.get(value, value)

    def _cancel_controller_capture(self):
        target = self.controller_capture_target
        if target:
            _, _, edit, button = target
            edit.setProperty("capturing", False)
            button.setProperty("capturing", False)
            button.setText("Переназначить" if self.current_lang == "RU" else "Remap")
            self._refresh_widget_style(edit)
            self._refresh_widget_style(button)
        self.controller_capture_target = None

    def _cancel_keyboard_capture(self):
        target = self.capture_target
        if target:
            _, _, edit, button = target
            edit.setProperty("capturing", False)
            button.setProperty("capturing", False)
            button.setText("Переназначить" if self.current_lang == "RU" else "Remap")
            self._refresh_widget_style(edit)
            self._refresh_widget_style(button)
        self.capture_target = None

    def _begin_controller_capture(self, player, key, edit, button):
        supported = CONTROLLER_SUPPORTED_ACTIONS.get(
            getattr(self, "_controller_profile_engine", "genesis"),
            CONTROLLER_SUPPORTED_ACTIONS["genesis"],
        )
        if key not in supported or not button.isEnabled():
            return
        self._cancel_controller_capture()
        self._cancel_keyboard_capture()
        self.controller_capture_target = (player, key, edit, button)
        button.setProperty("capturing", True)
        edit.setProperty("capturing", True)
        button.setText("Нажмите кнопку…" if self.current_lang == "RU" else "Press a button…")
        self._refresh_widget_style(button)
        self._refresh_widget_style(edit)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setFocus()

    def controller_event(self, token):
        if not self.controller_capture_target:
            return False
        player, key, edit, button = self.controller_capture_target
        supported = CONTROLLER_SUPPORTED_ACTIONS.get(
            getattr(self, "_controller_profile_engine", "genesis"),
            CONTROLLER_SUPPORTED_ACTIONS["genesis"],
        )
        if key not in supported or not button.isEnabled():
            self._cancel_controller_capture()
            return False
        edit.setProperty("binding_token", token)
        edit.setText(self._display_controller(token))
        edit.setProperty("capturing", False)
        button.setProperty("capturing", False)
        button.setText("Переназначить" if self.current_lang == "RU" else "Remap")
        self._refresh_widget_style(edit)
        self._refresh_widget_style(button)
        self.controller_capture_target = None
        # This handler runs from the SDL polling QTimer, not a Qt widget signal;
        # pass the edited control so the correct Settings tab is marked dirty.
        self._mark_dirty(edit)
        return True

    def has_controller_capture(self):
        return self.controller_capture_target is not None

    @staticmethod
    def _refresh_widget_style(widget):
        widget.style().unpolish(widget); widget.style().polish(widget); widget.update()

    def _begin_capture(self, player, key, edit, button):
        supported = KEYBOARD_SUPPORTED_ACTIONS.get(getattr(self, "_keyboard_profile_engine", "genesis"), KEYBOARD_SUPPORTED_ACTIONS["genesis"])
        if key not in supported or not button.isEnabled():
            return
        self._cancel_keyboard_capture()
        self._cancel_controller_capture()
        self.capture_target = (player, key, edit, button)
        button.setProperty("capturing", True)
        edit.setProperty("capturing", True)
        button.setText("Нажмите клавишу…" if self.current_lang == "RU" else "Press a key…")
        self._refresh_widget_style(button); self._refresh_widget_style(edit)
        self.setFocusPolicy(Qt.StrongFocus); self.setFocus()

    @staticmethod
    def _captured_key_token(event, player=None):
        """Capture a physical keyboard key, independent of Windows RU/EN layout.

        Remapped keyboard keys are stored as SC:xxxx (Windows hardware scan
        codes). This covers ordinary letters, digits, punctuation, F-keys,
        navigation keys and numpad keys without converting through the active
        keyboard layout.
        """
        vk = int(event.nativeVirtualKey())
        qkey = int(event.key())
        sc = int(event.nativeScanCode())

        modifier_vks = {
            0xA0: "Left Shift", 0xA1: "Right Shift",
            0xA2: "Left Ctrl", 0xA3: "Right Ctrl",
            0xA4: "Left Alt", 0xA5: "Right Alt",
            0x5B: "Left Win", 0x5C: "Right Win",
        }
        # Right Alt / AltGr: on Windows this may be reported through Qt as
        # a modifier event with a layout-dependent VK. The E0 0x38 physical
        # scan code is represented here as 0x138, consistent with RCTRL 0x11D.
        # Check RALT before any generic Ctrl/Alt handling so it can never be
        # normalized to LCTRL.
        is_altgr = qkey == int(getattr(Qt, "Key_AltGr", -1))
        if vk == 0xA5 or is_altgr:
            return "RALT"

        right_scans = {
            0x36: "RSHIFT", 0x11D: "RCTRL", 0x138: "RALT"
        }
        if sc in right_scans:
            return right_scans[sc]

        # Keep the official Player 2 defaults readable in the saved config.
        # Runtime later normalizes these names to the same physical scan codes.
        if player == 2:
            p2_tokens = {
                0x4C: "NUM 5", 0x50: "NUM 2", 0x4F: "NUM 1", 0x51: "NUM 3",
                0x26: "L", 0x27: ";", 0x28: "'",
                0x19: "P", 0x1A: "[", 0x1B: "]",
            }
            if sc in p2_tokens:
                return p2_tokens[sc]

        if vk in modifier_vks:
            return modifier_vks[vk]

        qt_modifiers = {
            Qt.Key_Shift: "Left Shift",
            Qt.Key_Control: "Left Ctrl",
            Qt.Key_Alt: "Left Alt",
            Qt.Key_Meta: "Left Win",
        }
        if qkey in qt_modifiers:
            return qt_modifiers[qkey]

        # Match MainWindow._event_key_token exactly for special keys that the
        # runtime emits as logical names rather than SC:xxxx tokens.
        if qkey == Qt.Key_Up: return "VK_UP"
        if qkey == Qt.Key_Down: return "VK_DOWN"
        if qkey == Qt.Key_Left: return "VK_LEFT"
        if qkey == Qt.Key_Right: return "VK_RIGHT"
        if qkey == Qt.Key_Return or qkey == Qt.Key_Enter: return "Enter"
        if qkey == Qt.Key_Space: return "Space"

        # For every other key, prefer the physical scan code. This is the
        # critical part: the saved binding is not based on the current RU/EN
        # character or translated VK value.
        if sc:
            return f"SC:{sc:X}"

        # Rare fallback when Qt supplies no scan code.
        if qkey == Qt.Key_Up: return "VK_UP"
        if qkey == Qt.Key_Down: return "VK_DOWN"
        if qkey == Qt.Key_Left: return "VK_LEFT"
        if qkey == Qt.Key_Right: return "VK_RIGHT"
        if qkey == Qt.Key_Return or qkey == Qt.Key_Enter: return "Enter"
        if qkey == Qt.Key_Space: return "Space"
        if 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A:
            return chr(vk)
        text = event.text()
        if text and text.isascii() and text.isprintable():
            return text.upper()
        return f"0x{vk:02X}"

    @staticmethod
    def _is_altgr_fake_ctrl(event):
        """Detect Windows' synthetic Ctrl prelude for AltGr without blocking Left Ctrl."""
        try:
            qkey = int(event.key())
            sc = int(event.nativeScanCode())
            vk = int(event.nativeVirtualKey())
            if not (qkey == int(Qt.Key_Control) and vk == 0xA2 and sc == 0x1D):
                return False
            # Windows emits a synthetic Left-Ctrl prelude for AltGr.  The
            # actual Right-Alt key is already down at that point, so use the
            # native key state to distinguish it from a genuine Left Ctrl.
            if os.name != "nt":
                return False
            try:
                return bool(ctypes.windll.user32.GetAsyncKeyState(0xA5) & 0x8000)
            except Exception:
                return False
        except Exception:
            return False

    def keyPressEvent(self, event):
        if self.capture_target:
            player, key, edit, button = self.capture_target
            supported = KEYBOARD_SUPPORTED_ACTIONS.get(getattr(self, "_keyboard_profile_engine", "genesis"), KEYBOARD_SUPPORTED_ACTIONS["genesis"])
            if key not in supported:
                self._cancel_keyboard_capture()
                event.accept()
                return

            # AltGr starts with a synthetic Left-Ctrl event on Windows.
            # Ignore that prelude completely. Never store it as a binding.
            if self._is_altgr_fake_ctrl(event):
                event.accept(); return

            # Persist the physical key token captured by Qt. Right Alt is
            # represented by the extended scan 0x138 / VK_RMENU (0xA5),
            # while Left Alt uses the non-extended scan 0x38.
            text = self._captured_key_token(event, player)

            edit.setProperty("binding_token", text)
            edit.setText(self._display_key(text, player))
            edit.setProperty("capturing", False)
            button.setProperty("capturing", False)
            button.setText("Переназначить" if self.current_lang == "RU" else "Remap")
            self._refresh_widget_style(edit)
            self._refresh_widget_style(button)
            self.capture_target = None
            self._mark_dirty()
            event.accept(); return
        super().keyPressEvent(event)


    def _gamepad_content_widgets(self):
        """Selectable controls in real Qt layout order, cached per settings tab.

        Do not infer navigation groups from approximate screen coordinates. The
        old y/6 bucket sort could interleave neighbouring rows/subgroups when
        controls had different heights. Walk QFormLayout by row/role, QGridLayout
        by row/column, and box layouts by their declared item order instead.
        """
        page = self.tabs.currentWidget()
        if page is None:
            return []
        key = int(self.tabs.currentIndex())
        cached = self._gamepad_widgets_cache.get(key)
        if cached is not None:
            return self._filter_gamepad_widgets(cached)

        selectable_types = (QComboBox, QCheckBox, QSlider, QPushButton)
        excluded_ids = {id(widget) for widget in (self.save_btn, self.reset_btn, self.return_game_btn)}
        widgets = []
        visited_widget_ids = set()

        def walk_item(item):
            if item is None:
                return
            nested_layout = item.layout()
            if nested_layout is not None:
                walk_layout(nested_layout)
                return
            child_widget = item.widget()
            if child_widget is not None:
                walk_widget(child_widget)

        def walk_layout(layout):
            if layout is None:
                return
            if isinstance(layout, QFormLayout):
                # This is Qt's logical form order: complete one row before
                # moving down, with the field following its label in that row.
                for row in range(layout.rowCount()):
                    for role in (QFormLayout.LabelRole, QFormLayout.FieldRole, QFormLayout.SpanningRole):
                        walk_item(layout.itemAt(row, role))
            elif isinstance(layout, QGridLayout):
                # QGridLayout itemAt() follows insertion order, which is not
                # guaranteed to be visual row order. Sort by the grid's own
                # explicit coordinates, preserving insertion order for ties.
                entries = []
                for item_index in range(layout.count()):
                    row, column, row_span, column_span = layout.getItemPosition(item_index)
                    entries.append((row, column, item_index, layout.itemAt(item_index)))
                for _row, _column, _item_index, item in sorted(entries, key=lambda value: value[:3]):
                    walk_item(item)
            else:
                # QVBoxLayout/QHBoxLayout and other sequential layouts already
                # expose items in their declared navigation order.
                for item_index in range(layout.count()):
                    walk_item(layout.itemAt(item_index))

        def walk_widget(widget):
            if widget is None:
                return
            marker = id(widget)
            if marker in visited_widget_ids:
                return
            visited_widget_ids.add(marker)
            if isinstance(widget, selectable_types) and marker not in excluded_ids:
                widgets.append(widget)

            # QScrollArea owns its content widget outside the public layout item
            # chain. Traverse the content explicitly and do not inspect Qt's
            # private scroll-area chrome as part of settings navigation.
            if isinstance(widget, QScrollArea):
                content = widget.widget()
                if content is not None:
                    walk_widget(content)
                return
            inner_layout = widget.layout()
            if inner_layout is not None:
                walk_layout(inner_layout)

        page_layout = page.layout()
        if page_layout is not None:
            walk_layout(page_layout)

        # Defensive fallback for intentionally parented controls that are not
        # owned by a layout (for example legacy absolute-position helpers).
        # Insert only those orphans by exact top-left geometry; never re-sort the
        # layout-backed chain or its groups/subgroups.
        ordered_ids = {id(widget) for widget in widgets}
        orphans = [
            widget for widget in page.findChildren(QWidget)
            if isinstance(widget, selectable_types)
            and id(widget) not in excluded_ids
            and id(widget) not in ordered_ids
        ]
        orphan_positions = {
            id(widget): widget.mapTo(page, widget.rect().topLeft())
            for widget in orphans
        }
        for orphan in sorted(orphans, key=lambda item: (orphan_positions[id(item)].y(), orphan_positions[id(item)].x())):
            point = orphan_positions[id(orphan)]
            insert_at = len(widgets)
            for index, existing in enumerate(widgets):
                existing_point = existing.mapTo(page, existing.rect().topLeft())
                if (existing_point.y(), existing_point.x()) > (point.y(), point.x()):
                    insert_at = index
                    break
            widgets.insert(insert_at, orphan)

        # AudioOutputDeviceRow is a QHBoxLayout in the actual form row, so
        # BBSelect then Refresh are already consecutive here. No global sort or
        # post-sort splice is needed; every other control keeps layout order.
        if widgets:
            self._gamepad_widgets_cache[key] = list(widgets)
        return self._filter_gamepad_widgets(widgets)

    @staticmethod
    def _filter_gamepad_widgets(widgets):
        """Filter a cached selectable chain without traversing the widget tree."""
        visible = []
        for widget in widgets:
            try:
                if widget is not None and widget.isVisible() and widget.isEnabled():
                    visible.append(widget)
            except RuntimeError:
                # A dynamically rebuilt child can be deleted before Qt delivers
                # its ParentChange invalidation event. Ignore stale wrappers.
                continue
        return visible

    def showEvent(self, event):
        super().showEvent(event)
        # Geometry and visibility used by navigation are unreliable when the
        # first chain is queried in __init__ before Settings is shown. At that
        # point the content can be filtered out and the footer's Save button can
        # become the temporary index-0 selection. On the first real show, drop
        # that placeholder and start at the first setting on the active page.
        first_show = not getattr(self, "_gamepad_has_been_shown", False)
        self._gamepad_has_been_shown = True
        tab_index = int(self.tabs.currentIndex()) if hasattr(self, "tabs") else -1
        previous = getattr(self, "_gamepad_selected_widget", None)
        if tab_index >= 0:
            self._gamepad_widgets_cache.pop(tab_index, None)
        if first_show:
            self._clear_gamepad_selection()
            self._gamepad_focus_index = 0
        elif previous is not None:
            # Keep deliberate selection across later hide/show cycles, but only
            # after the first visible settings chain has been initialized.
            try:
                visible_chain = self._gamepad_widgets()
                if previous in visible_chain:
                    self._gamepad_focus_index = visible_chain.index(previous)
            except (RuntimeError, ValueError):
                pass
        self._refresh_gamepad_selection()


    def _gamepad_widgets(self):
        """Single cursor chain for the current settings page footer."""
        result = list(self._gamepad_content_widgets())
        result.extend([self.save_btn, self.reset_btn, self.return_game_btn])
        unique, seen = [], set()
        for widget in result:
            if id(widget) not in seen:
                seen.add(id(widget))
                unique.append(widget)

        # Visibility/enabled state changes when the selected engine/core changes
        # which advanced options are available. Preserve the selected widget's
        # identity when it remains in the chain; if it disappeared, clamp to the
        # nearest valid index rather than letting a stale index skip a subgroup.
        tab_index = int(self.tabs.currentIndex())
        chain_ids = tuple(id(widget) for widget in unique)
        previous_ids = self._gamepad_visible_chain_ids.get(tab_index)
        if previous_ids != chain_ids:
            selected = getattr(self, "_gamepad_selected_widget", None)
            selected_index = next(
                (index for index, widget in enumerate(unique) if widget is selected),
                -1,
            )
            if selected_index >= 0:
                self._gamepad_focus_index = selected_index
            elif unique:
                self._gamepad_focus_index = max(0, min(self._gamepad_focus_index, len(unique) - 1))
            else:
                self._gamepad_focus_index = 0
            self._gamepad_visible_chain_ids[tab_index] = chain_ids
        return unique

    def _gamepad_current_widget(self):
        widgets = self._gamepad_widgets()
        if not widgets:
            return None
        self._gamepad_focus_index = max(0, min(self._gamepad_focus_index, len(widgets) - 1))
        return widgets[self._gamepad_focus_index]

    def _ensure_gamepad_widget_visible(self, widget):
        """Scroll only when the selected setting is actually clipped.

        Keep the viewport stationary while the selected row is already visible.
        In particular, do not force a 4px inset or perform a second alignment pass:
        those corrections make the whole settings form appear to bob as the cursor
        moves between adjacent rows.
        """
        if widget is None:
            return
        parent = widget.parentWidget()
        while parent is not None:
            if isinstance(parent, QScrollArea):
                area = parent

                def ensure_target_visible(scroll_area=area, target=widget):
                    try:
                        if (getattr(self, "_gamepad_selected_widget", None) is not target
                                or not target.isVisible() or not scroll_area.isVisible()):
                            return
                        viewport = scroll_area.viewport()
                        viewport_height = viewport.height()
                        if viewport_height <= 0:
                            return
                        top = target.mapTo(viewport, QPoint(0, 0)).y()
                        bottom = top + target.height()
                        # No movement at all when the whole row is visible. Only
                        # correct a genuinely clipped row, using zero extra margin.
                        if top < 0 or bottom > viewport_height:
                            scroll_area.ensureWidgetVisible(target, 0, 0)
                    except RuntimeError:
                        # A tab or dynamic core option may be rebuilt while this
                        # deferred check waits in Qt's event queue.
                        return

                ensure_target_visible()
                # Recheck after Qt's layout pass, but still do nothing unless the
                # selected row is clipped. A superseded cursor is ignored.
                QTimer.singleShot(0, ensure_target_visible)
                return
            parent = parent.parentWidget()

    def _hide_gamepad_selection_overlay(self):
        overlay = getattr(self, "_gamepad_selection_overlay", None)
        self._gamepad_selection_overlay_target = None
        if overlay is not None:
            overlay.hide()

    def _show_gamepad_selection_overlay(self, widget):
        """Paint the strong cursor above ordinary controls without changing geometry."""
        overlay = getattr(self, "_gamepad_selection_overlay", None)
        if overlay is None or widget is None or isinstance(widget, QCheckBox):
            if overlay is not None:
                overlay.hide()
            return
        try:
            parent = widget.parentWidget()
            if parent is None or not widget.isVisible():
                overlay.hide()
                return
            if overlay.parentWidget() is not parent:
                overlay.setParent(parent)
            old_target = getattr(self, "_gamepad_selection_overlay_target", None)
            if old_target is not widget:
                self._gamepad_selection_overlay_target = widget
            overlay.set_accent(self._theme_accent())
            # The selection overlay is physically above the focused control.
            # Qt therefore queries its cursor shape while the pointer is over
            # the control. Mirror the real target cursor so buttons/BBSelects
            # keep their hand cursor instead of inheriting SettingsPanel's arrow.
            try:
                target_cursor = widget.cursor()
                if isinstance(widget, (QAbstractButton, QComboBox)):
                    overlay.setCursor(Qt.PointingHandCursor)
                else:
                    overlay.setCursor(target_cursor)
            except RuntimeError:
                overlay.setCursor(Qt.ArrowCursor)
            overlay.setGeometry(widget.geometry())
            overlay.raise_()
            overlay.show()
        except RuntimeError:
            overlay.hide()


    def _theme_accent(self):
        theme = None
        try:
            central = self.window().centralWidget()
            if central is not None:
                theme = central.property("bbTheme")
        except Exception:
            theme = None
        if theme == "GRAPHITE":
            return "#0A84FF"
        if theme == "STEEL_AQUA":
            return "#56C4DC"
        return "#00F2FE"

    def _show_checkbox_cursor(self, checkbox):
        overlay = getattr(self, "_gamepad_cursor_overlay", None)
        if overlay is None or checkbox is None or not isinstance(checkbox, QCheckBox):
            if overlay is not None:
                overlay.hide()
            return
        if isinstance(checkbox, ToggleSwitch):
            overlay.hide()
            checkbox.update()
            return
        overlay.set_accent(self._theme_accent())
        # Keep the overlay as a sibling of the checkbox instead of a child;
        # this lets the 21x21 glow extend around the indicator without being
        # clipped by the checkbox widget itself.
        host = checkbox.parentWidget()
        if host is None:
            overlay.hide()
            return
        if overlay.parentWidget() is not host:
            overlay.setParent(host)
        pos = checkbox.pos()
        x = pos.x() - 4
        y = pos.y() + max(0, (checkbox.height() - overlay.height()) // 2)
        overlay.move(x, y)
        overlay.raise_()
        overlay.show()

    def _hide_checkbox_cursor(self):
        overlay = getattr(self, "_gamepad_cursor_overlay", None)
        if overlay is not None:
            overlay.hide()

    def _is_audio_gamepad_focus_control(self, widget):
        """Audio controls whose stale native focus should be cleared on cursor exit."""
        return bool(
            widget is not None and (
                widget.objectName() in {"AudioOutputDeviceCombo", "AudioOutputRefreshButton", "AudioTestButton"}
                or widget is getattr(self, "audio_fm_psg_balance", None)
            )
        )

    def _needs_audio_gamepad_qt_focus(self, widget):
        """Only FM/PSG BBSelect uses native focus as its gamepad indicator."""
        return widget is getattr(self, "audio_fm_psg_balance", None)

    def _clear_gamepad_selection(self):
        """Clear the tracked settings cursor without a full widget-tree scan."""
        self._hide_checkbox_cursor()
        self._hide_gamepad_selection_overlay()
        widget = getattr(self, "_gamepad_selected_widget", None)
        self._gamepad_selected_widget = None
        if widget is None:
            return
        try:
            if widget.property("gamepadSelected"):
                widget.setProperty("gamepadSelected", False)
                self._refresh_widget_style(widget)
            # Audio controls with strong page-local QSS can mask the shared
            # gamepadSelected border. Release real Qt focus as soon as the
            # logical controller cursor leaves these specific controls.
            if self._is_audio_gamepad_focus_control(widget) and widget.hasFocus():
                widget.clearFocus()
        except RuntimeError:
            # A control may have been destroyed while rebuilding a page.
            pass


    def refresh_gamepad_theme_cursor(self):
        """Обновить цвет курсора геймпада сразу после смены темы."""
        if getattr(self, "_gamepad_cursor_region", "page") == "tabs":
            # Выделение вкладки оформляется QSS; достаточно запросить перерисовку.
            self.tabs.tabBar().update()
            self.tabs.update()
            return
        # Пересчёт текущего выбранного элемента повторно читает акцент новой темы.
        self._refresh_gamepad_selection(ensure_visible=False)

    def _refresh_gamepad_selection(self, ensure_visible=True):
        """Render exactly one visible settings cursor with minimal style churn.

        The previous implementation searched every settings page to find the
        old cursor, then re-polished its widget even when the cursor had not
        moved. Track the sole selected widget and return early for unchanged
        selections. Real gamepad navigation keeps auto-scrolling unchanged.
        """
        region_is_tabs = getattr(self, "_gamepad_cursor_region", "page") == "tabs"
        current = None if region_is_tabs else self._gamepad_current_widget()
        previous = getattr(self, "_gamepad_selected_widget", None)
        if current is not None and current is previous:
            try:
                still_selected = bool(current.property("gamepadSelected"))
            except RuntimeError:
                still_selected = False
            cursor_visible = True
            if still_selected == cursor_visible:
                if self._needs_audio_gamepad_qt_focus(current) and not current.hasFocus():
                    current.setFocus(Qt.OtherFocusReason)
                if isinstance(current, QCheckBox):
                    self._hide_gamepad_selection_overlay()
                    self._show_checkbox_cursor(current)
                else:
                    self._hide_checkbox_cursor()
                    self._show_gamepad_selection_overlay(current)
                if ensure_visible:
                    self._ensure_gamepad_widget_visible(current)
                return

        self._clear_gamepad_selection()
        if current is None:
            return
        # Playback BBSelect, Refresh and Test Sound all show the same single
        # theme-colored gamepad cursor when they are the selected navigation item.
        current.setProperty("gamepadSelected", True)
        self._gamepad_selected_widget = current
        self._refresh_widget_style(current)
        # FM/PSG retains its existing native-focus indicator. The three playback
        # controls use their themed gamepadSelected border, without forcing Qt focus.
        if self._needs_audio_gamepad_qt_focus(current):
            current.setFocus(Qt.OtherFocusReason)
        if isinstance(current, QCheckBox):
            self._hide_gamepad_selection_overlay()
            self._show_checkbox_cursor(current)
        else:
            self._hide_checkbox_cursor()
            self._show_gamepad_selection_overlay(current)
        if ensure_visible:
            self._ensure_gamepad_widget_visible(current)


    def _gamepad_open_combo_popup(self):
        """Return the current combo when either BBSelect or a native Qt popup is open."""
        widget = self._gamepad_current_widget()
        if not isinstance(widget, QComboBox):
            return None
        if bool(getattr(widget, "_custom_popup_open", False)):
            return widget
        # Most settings use the custom BBSelect popup, but keep the controller
        # path safe for any native QComboBox introduced by a later settings page.
        try:
            if widget.view().isVisible():
                return widget
        except (RuntimeError, AttributeError):
            pass
        return None

    @staticmethod
    def _gamepad_move_combo_popup(combo, delta):
        move_popup = getattr(combo, "gamepad_move_popup_selection", None)
        if callable(move_popup):
            return bool(move_popup(delta))
        if combo.count() <= 0:
            return False
        combo.setCurrentIndex(max(0, min(combo.count() - 1, combo.currentIndex() + (1 if delta > 0 else -1))))
        return True

    def gamepad_cancel_popup(self):
        """Close the active combo popup before allowing B to leave Settings."""
        combo = self._gamepad_open_combo_popup()
        if combo is None:
            return False
        cancel = getattr(combo, "gamepad_cancel_popup_selection", None)
        if callable(cancel):
            closed = bool(cancel())
        else:
            combo.hidePopup()
            closed = True
        if closed:
            self._refresh_gamepad_selection(ensure_visible=False)
        return closed

    def gamepad_navigate(self, delta):
        """Move the current popup row first; otherwise move the page cursor exactly one control."""
        popup_combo = self._gamepad_open_combo_popup()
        if popup_combo is not None:
            self._gamepad_move_combo_popup(popup_combo, delta)
            return
        region = getattr(self, "_gamepad_cursor_region", "page")
        if region == "tabs":
            if delta > 0:
                self._gamepad_cursor_region = "page"
                self._gamepad_focus_index = 0
                self._refresh_gamepad_selection()
            return

        widgets = self._gamepad_widgets()
        if not widgets:
            return

        if delta < 0 and self._gamepad_focus_index == 0:
            self._gamepad_cursor_region = "tabs"
            self._clear_gamepad_selection()
            return

        self._gamepad_focus_index = max(
            0, min(len(widgets) - 1, self._gamepad_focus_index + (1 if delta > 0 else -1))
        )
        self._refresh_gamepad_selection()


    def gamepad_adjust(self, delta):
        """Horizontal adjustment for a setting; an open BBSelect consumes D-pad changes."""
        popup_combo = self._gamepad_open_combo_popup()
        if popup_combo is not None:
            self._gamepad_move_combo_popup(popup_combo, delta)
            return
        if getattr(self, "_gamepad_cursor_region", "page") == "tabs":
            idx = self.tabs.currentIndex()
            new_idx = max(0, min(self.tabs.count() - 1, idx + (1 if delta > 0 else -1)))
            if new_idx != idx:
                self.tabs.setCurrentIndex(new_idx)
                # Keep one cursor on the tab row.
                self._gamepad_cursor_region = "tabs"
                self._gamepad_focus_index = 0
                self._refresh_gamepad_selection()
            return

        widget = self._gamepad_current_widget()
        if widget is None:
            return

        if isinstance(widget, QComboBox):
            widget.setCurrentIndex(max(0, min(widget.count() - 1, widget.currentIndex() + delta)))
        elif isinstance(widget, QSlider):
            step = max(1, widget.singleStep() or 1)
            widget.setValue(max(widget.minimum(), min(widget.maximum(), widget.value() + delta * step)))
        else:
            # Buttons/checkboxes use A; do not switch tabs accidentally.
            return

        self._refresh_gamepad_selection()

    def gamepad_tab_move(self, delta):
        """Move across the top tabs using the same single logical cursor."""
        self._gamepad_cursor_region = "tabs"
        self._clear_gamepad_selection()
        idx = self.tabs.currentIndex()
        new_idx = max(0, min(self.tabs.count() - 1, idx + (1 if delta > 0 else -1)))
        if new_idx != idx:
            self.tabs.setCurrentIndex(new_idx)
        self._gamepad_focus_index = 0
        self._refresh_gamepad_selection()


    def gamepad_activate(self):
        region = getattr(self, "_gamepad_cursor_region", "page")
        if region == "tabs":
            if self.tabs.currentIndex() == 0:
                # Settings can also be opened from the main GUI before any ROM
                # is loaded. In that state the "Game" tab is a no-op.
                host = self.window()
                if not getattr(host, "is_rom_loaded", False):
                    return
                self.return_to_game_requested.emit()
                return
            self._gamepad_cursor_region = "page"
            self._gamepad_focus_index = 0
            self._refresh_gamepad_selection()
            return

        widget = self._gamepad_current_widget()
        if widget is None:
            return
        if isinstance(widget, QComboBox):
            if bool(getattr(widget, "_custom_popup_open", False)):
                activate_popup = getattr(widget, "gamepad_activate_popup_selection", None)
                if callable(activate_popup) and activate_popup():
                    self._refresh_gamepad_selection()
                    return
            else:
                try:
                    native_popup_open = bool(widget.view().isVisible())
                except (RuntimeError, AttributeError):
                    native_popup_open = False
                if native_popup_open:
                    widget.hidePopup()
                    self._refresh_gamepad_selection()
                    return
        if isinstance(widget, QCheckBox):
            # Always use the native click path.  This is important for
            # ToggleSwitch controls whose runtime behavior is connected to
            # clicked(bool) (notably QOpenGL and fullscreen).  setChecked()
            # would change the visual state but skip that clicked path when
            # the user activates a toggle with the gamepad.
            widget.click()
        elif isinstance(widget, QPushButton):
            widget.click()
        elif isinstance(widget, QComboBox):
            # Open the popup on A; selection can be changed with left/right.
            widget.showPopup()
        self._ensure_gamepad_widget_visible(widget)
        self._refresh_gamepad_selection()

    def _browse_path(self, key):
        """Открыть немодальный выбор каталога для необязательного пути приложения."""
        path_edit = self.path_edits.get(key)
        if path_edit is None:
            return
        dialogs = getattr(self, "_path_browse_dialogs", None)
        if dialogs is None:
            dialogs = {}
            self._path_browse_dialogs = dialogs
        existing = dialogs.get(key)
        try:
            if existing is not None and existing.isVisible():
                existing.raise_()
                existing.activateWindow()
                return
        except RuntimeError:
            dialogs.pop(key, None)

        dialog = QFileDialog(self)
        dialog.setObjectName("PathBrowseDialog")
        dialog.setWindowTitle("Выберите каталог" if self.current_lang == "RU" else "Choose folder")
        dialog.setFileMode(QFileDialog.Directory)
        dialog.setOption(QFileDialog.ShowDirsOnly, True)
        current = str(path_edit.text() or "").strip()
        if current and os.path.isdir(current):
            dialog.setDirectory(current)
        else:
            dialog.setDirectory(self.store.base_dir)
        dialog.setWindowModality(Qt.WindowModal)
        dialogs[key] = dialog
        dialog.accepted.connect(lambda k=key, d=dialog: self._finish_browse_path(k, d, True))
        dialog.rejected.connect(lambda k=key, d=dialog: self._finish_browse_path(k, d, False))
        dialog.open()

    def _finish_browse_path(self, key, dialog, accepted):
        try:
            selected = dialog.selectedFiles() if accepted else []
        except RuntimeError:
            selected = []
        dialogs = getattr(self, "_path_browse_dialogs", {})
        if dialogs.get(key) is dialog:
            dialogs.pop(key, None)
        try:
            dialog.deleteLater()
        except RuntimeError:
            pass
        path_edit = self.path_edits.get(key)
        if selected and path_edit is not None:
            path_edit.setText(os.path.abspath(str(selected[0])))
            self._mark_dirty()

    def _reset_path(self, key):
        """Вернуть изменяемый путь к заданному относительному пути проекта."""
        path_edit = self.path_edits.get(key)
        if path_edit is None:
            return
        default_paths = self.store.defaults.get("paths", {})
        default_value = default_paths.get(key, key)
        path_edit.setText(str(default_value or ""))
        self._mark_dirty()

    def eventFilter(self, obj, event):
        # Keep the non-layout cursor overlay exactly over the current target when
        # a settings page is resized, toggled fullscreen, or relaid out.
        if obj is getattr(self, "_gamepad_selection_overlay_target", None) and event.type() in (
            QEvent.Move, QEvent.Resize, QEvent.Show,
        ):
            overlay = getattr(self, "_gamepad_selection_overlay", None)
            try:
                if overlay is not None and overlay.parentWidget() is obj.parentWidget():
                    overlay.setGeometry(obj.geometry())
                    overlay.raise_()
            except RuntimeError:
                pass

        # This filter is installed on QApplication and sees the high-volume
        # MouseMove/Paint/Timer stream for the entire application. Only the
        # following event types affect focus/cache/key handling. Skip the rest
        # before calling QWidget.window() on every event.
        event_type = event.type()
        if event_type not in (
            QEvent.Show, QEvent.Hide, QEvent.EnabledChange, QEvent.ParentChange,
            QEvent.KeyPress, QEvent.MouseButtonPress,
        ):
            return super().eventFilter(obj, event)

        # The filter is installed on QApplication so child widgets receive the
        # observation too. Scope all handling to this SettingsPanel's own
        # top-level window; modal dialogs and other top-level windows must pass
        # through untouched.
        try:
            panel_window = self.window()
            obj_window = obj.window() if isinstance(obj, QWidget) else None
            in_panel_window = (panel_window is not None and obj_window is panel_window)
        except RuntimeError:
            in_panel_window = False

        if in_panel_window and isinstance(obj, QWidget) and event_type == QEvent.ParentChange:
            # The cache contains all selectable descendants (including hidden and
            # disabled controls), so ordinary tab Show/Hide and EnabledChange
            # events do not invalidate every page. Only tree-structure changes
            # require rebuilding the cached chains.
            try:
                belongs_to_settings = obj is self or self.isAncestorOf(obj)
            except RuntimeError:
                belongs_to_settings = False
            cached_child = any(
                obj is widget
                for chain in self._gamepad_widgets_cache.values()
                for widget in chain
            )
            if belongs_to_settings or cached_child:
                self._gamepad_widgets_cache.clear()

        if (in_panel_window and event.type() == QEvent.KeyPress
                and getattr(self, "capture_target", None)
                and event.key() in (Qt.Key_Tab, Qt.Key_Backtab)):
            # Qt normally consumes Tab for focus traversal before keyPressEvent.
            # During remapping it is a real selectable key, so route it through
            # the existing capture path and prevent the focus change.
            self.keyPressEvent(event)
            return True

        if in_panel_window and event.type() == QEvent.MouseButtonPress:
            # Re-focus the actual child without swallowing the event.
            try:
                is_child = (obj is self) or (isinstance(obj, QWidget) and self.isAncestorOf(obj))
            except RuntimeError:
                is_child = False
            if is_child:
                # Keep the hand cursor on actual actions even though the panel
                # clears its own cursor overlay when mouse navigation takes over.
                try:
                    if isinstance(obj, (QAbstractButton, QComboBox)):
                        obj.setCursor(Qt.PointingHandCursor)
                    else:
                        self.setCursor(Qt.ArrowCursor)
                except RuntimeError:
                    self.setCursor(Qt.ArrowCursor)
                if isinstance(obj, QWidget):
                    obj.setFocus(Qt.MouseFocusReason)
                # Do not call QComboBox.showPopup() here. Qt's native mouse
                # handler opens the popup exactly once; a deferred second call
                # can close/reopen it and break fullscreen rendering.
        return super().eventFilter(obj, event)

    def _collect(self):
        self._store_current_region()
        self._store_current_keyboard_profile()
        self._store_current_controller_profile()
        d = self.store._deep_copy(self.data)
        mgba_palette_value = self.mgba_gb_colors.currentData()
        if not getattr(self, "_mgba_palette_choices", None) and mgba_palette_value == "Grayscale":
            mgba_palette_value = self.data.get("mgba_gb_colors", "Grayscale")
        scale_value = {"Automatic": "Автоматически", "Auto": "Автоматически"}.get(self.scale.currentText(), self.scale.currentText())
        aspect_value = {"Native": "Исходное", "16:9 Stretch": "16:9 Растянуть", "16:9 Keep Aspect": "16:9 Сохранить пропорции"}.get(self.aspect.currentText(), self.aspect.currentText())
        resolution_value = normalize_resolution_mode(self.resolution.currentText())
        latency_value = {"Automatic": "Автоматически", "Low": "Низкая", "Medium": "Средняя", "High": "Высокая"}.get(self.latency.currentText(), self.latency.currentText())
        frame_pacing_value = {"Automatic": "Автоматически", "Stable": "Стабильный", "Ultra Stable": "Ультра стабильный"}.get(self.frame_pacing.currentText(), self.frame_pacing.currentText())
        vsync_mode_value = {"Automatic": "Автоматически", "Off": "Выключено", "On": "Включено"}.get(self.vsync_mode.currentText(), self.vsync_mode.currentText())
        legacy_vsync = vsync_mode_value == "Включено"
        d.update({
            "scale": scale_value, "aspect": aspect_value, "resolution": resolution_value,
            "video_output_screen": str(self.video_output_monitor.currentData() or ""),
            "frame_pacing": frame_pacing_value, "vsync_mode": vsync_mode_value, "vsync": legacy_vsync,
            "opengl_video": self.opengl_video.isChecked(),
            "overscan": self.overscan.isChecked(), "integer_scaling": self.integer_scaling.isChecked(),
            "filtering": self.filtering.isChecked(), "fullscreen": self.fullscreen.isChecked(),
            "game_fullscreen": self.game_fullscreen.isChecked(),
            "sound": self.sound.isChecked(), "volume": self.volume.value(), "audio_rate": self.audio_rate.currentText(), "audio_latency": latency_value,
            "audio_output_device": str(self.audio_output_device.currentData() or ""),
            "audio_buffer_sync": self.audio_buffer_sync.isChecked(),
            "audio_video_sync": self.audio_video_sync.isChecked(),
            "audio_buffer_size": self.audio_buffer_size.currentText(),
            "audio_channels": self.audio_channels.currentText(),
            "audio_stereo_separation": self.audio_stereo_separation.value(),
            "audio_filter": self.audio_filter.currentText(),
            "audio_fm_psg_balance": self.audio_fm_psg_balance.currentText(),
            "bsnes_no_sprite_limit": self.bsnes_no_sprite_limit.isChecked(),
            "bsnes_gamma": str(self.bsnes_gamma.currentData() or "150"),
            "genesis_video_filter": str(self.genesis_video_filter.currentData() or "disabled"),
            "genesis_aspect_ratio": str(self.genesis_aspect_ratio.currentData() or "auto"),
            "genesis_borders": str(self.genesis_borders.currentData() or "disabled"),
            "genesis_gun_cursor": self.genesis_gun_cursor.isChecked(),
            "genesis_lcd_filter": self.genesis_lcd_filter.isChecked(),
            "genesis_render": str(self.genesis_render.currentData() or "single field"),
            "genesis_gg_extra": self.genesis_gg_extra.isChecked(),
            "genesis_left_border": str(self.genesis_left_border.currentData() or "disabled"),
            "genesis_frameskip": str(self.genesis_frameskip.currentData() or "disabled"),
            "genesis_frameskip_threshold": int(self.genesis_frameskip_threshold.currentData() or 33),
            "bsnes_video_filter": str(self.bsnes_video_filter.currentData() or "None"),
            "bsnes_aspect_ratio": str(self.bsnes_aspect_ratio.currentData() or "Auto"),
            "bsnes_ppu_deinterlace": self.bsnes_ppu_deinterlace.isChecked(),
            "bsnes_blur_emulation": self.bsnes_blur_emulation.isChecked(),
            "bsnes_ppu_overscan_v": str(self.bsnes_ppu_overscan_v.currentData() or "0"),
            "bsnes_video_luminance": self.bsnes_luminance.value(),
            "bsnes_video_saturation": self.bsnes_saturation.value(),
            "bsnes_mode7_scale": str(self.bsnes_mode7_scale.currentData() or "1"),
            "bsnes_mode7_perspective": self.bsnes_mode7_perspective.isChecked(),
            "bsnes_mode7_supersample": self.bsnes_mode7_supersample.isChecked(),
            "bsnes_mode7_mosaic": self.bsnes_mode7_mosaic.isChecked(),
            "bsnes_hide_sgb_border": self.bsnes_hide_sgb_border.isChecked(),
            "bsnes_ppu_no_vram_blocking": self.bsnes_ppu_no_vram_blocking.isChecked(),
            "genesis_audio_filter": str(self.genesis_audio_filter.currentData() or "disabled"),
            "genesis_ym2413": str(self.genesis_ym2413.currentData() or "auto"),
            "genesis_ym2413_core": str(self.genesis_ym2413_core.currentData() or "mame"),
            "genesis_ym2612": str(self.genesis_ym2612.currentData() or "mame (ym2612)"),
            "genesis_psg_preamp": self.genesis_psg_preamp.value(),
            "genesis_fm_preamp": self.genesis_fm_preamp.value(),
            "genesis_cdda_volume": self.genesis_cdda_volume.value(),
            "genesis_pcm_volume": self.genesis_pcm_volume.value(),
            "genesis_lowpass_range": self.genesis_lowpass_range.value(),
            "genesis_audio_eq_low": self.genesis_audio_eq_low.value(),
            "genesis_audio_eq_mid": self.genesis_audio_eq_mid.value(),
            "genesis_audio_eq_high": self.genesis_audio_eq_high.value(),
            **{key: slider.value() for key, slider in self.genesis_channel_sliders.items()},
            "genesis_system_bram": str(self.genesis_system_bram.currentData() or "per game"),
            "genesis_cart_bram": str(self.genesis_cart_bram.currentData() or "per game"),
            "genesis_cart_size": str(self.genesis_cart_size.currentData() or "4meg"),
            "genesis_cd_precache": self.genesis_cd_precache.isChecked(),
            "genesis_lock_on": str(self.genesis_lock_on.currentData() or "disabled"),
            "genesis_overclock": int(self.genesis_overclock.currentData() or 100),
            "genesis_force_dtack": self.genesis_force_dtack.isChecked(),
            "genesis_addr_error": self.genesis_addr_error.isChecked(),
            "genesis_cd_latency": self.genesis_cd_latency.isChecked(),
            "genesis_enhanced_vscroll": self.genesis_enhanced_vscroll.isChecked(),
            "genesis_enhanced_vscroll_limit": str(self.genesis_enhanced_vscroll_limit.currentData() or "8"),
            "genesis_gun_input": str(self.genesis_gun_input.currentData() or "lightgun"),
            "genesis_invert_mouse": self.genesis_invert_mouse.isChecked(),
            "bsnes_touchscreen_lightgun": self.bsnes_touchscreen_lightgun.isChecked(),
            "bsnes_touchscreen_lightgun_superscope_reverse": self.bsnes_touchscreen_lightgun_superscope_reverse.isChecked(),
            "bsnes_cpu_overclock": int(self.bsnes_cpu_overclock.currentData() or 100),
            "bsnes_sa1_overclock": int(self.bsnes_sa1_overclock.currentData() or 100),
            "bsnes_sfx_overclock": int(self.bsnes_sfx_overclock.currentData() or 100),
            "bsnes_cpu_fastmath": self.bsnes_cpu_fastmath.isChecked(),
            "bsnes_hotfixes": self.bsnes_hotfixes.isChecked(),
            "bsnes_entropy": str(self.bsnes_entropy.currentData() or "None"),
            "bsnes_coprocessor_delayed_sync": self.bsnes_coprocessor_delayed_sync.isChecked(),
            "bsnes_coprocessor_prefer_hle": self.bsnes_coprocessor_prefer_hle.isChecked(),
            "bsnes_run_ahead": str(self.bsnes_run_ahead.currentData() or "0"),
            "nestopia_blargg_filter": str(self.nestopia_blargg_filter.currentData() or "disabled"),
            "nestopia_genie_distortion": self.nestopia_genie_distortion.isChecked(),
            "nestopia_adapter": str(self.nestopia_adapter.currentData() or "auto"),
            "nestopia_button_shift": self.nestopia_button_shift.isChecked(),
            "nestopia_turbo_pulse": str(self.nestopia_turbo_pulse.currentData() or "2"),
            "nestopia_ram_power_state": str(self.nestopia_ram_power_state.currentData() or "0x00"),
            "nestopia_arkanoid_device": str(self.nestopia_arkanoid_device.currentData() or "mouse"),
            "nestopia_arkanoid_paddle_range": str(self.nestopia_arkanoid_paddle_range.currentData() or "combined"),
            "nestopia_zapper_device": str(self.nestopia_zapper_device.currentData() or "lightgun"),
            "nestopia_show_crosshair": self.nestopia_show_crosshair.isChecked(),
            "nestopia_fds_auto_insert": self.nestopia_fds_auto_insert.isChecked(),
            "nestopia_fds_savefile_format": str(self.nestopia_fds_savefile_format.currentData() or "sav_ups"),
            "nestopia_palette": str(self.nestopia_palette.currentData() or "royaltea"),
            "nestopia_audio_filter": self.nestopia_audio_filter.isChecked(),
            "nestopia_dmc_pop_reducer": self.nestopia_dmc_pop_reducer.isChecked(),
            **{key: slider.value() for key, slider in self.nestopia_audio_sliders.items()},
            "bsnes_dsp_cubic": self.bsnes_dsp_cubic.isChecked(),
            "bsnes_dsp_fast": self.bsnes_dsp_fast.isChecked(),
            "bsnes_dsp_echo_shadow": self.bsnes_dsp_echo_shadow.isChecked(),
            "stick_deadzone": self.stick_deadzone.value(),
            "stick_sensitivity": self.stick_sensitivity.value(),
            "rumble_enabled": self.rumble_enabled.isChecked(),
            "rumble_strength_pct": self.rumble_strength.value(),
            "rumble_duration_ms": self.rumble_duration.value(),
            "engine": self._engine_storage_by_index(self.engine_combo.currentIndex()),
            "system": self._system_storage_by_index(self.system_combo.currentIndex()),
            "system_region": self._region_preferences.get("shared", "auto"),
            "bios_enabled": self.bios_enabled.isChecked(),
            # Keep the legacy preference for compatibility without exposing a
            # separate chooser; all Game Boy BIOS files are managed by the shared BIOS folder.
            "sgb_bios_preference": str(d.get("sgb_bios_preference", "SGB2.sfc") or "SGB2.sfc"),
            "mgba_gb_model": str(self.mgba_gb_model.currentData() or "Autodetect"),
            "mgba_sgb_borders": self.mgba_sgb_borders.isChecked(),
            "mgba_skip_bios_intro": self.mgba_skip_bios_intro.isChecked(),
            "mgba_color_correction": str(self.mgba_color_correction.currentData() or "OFF"),
            "mgba_interframe_blending": str(self.mgba_interframe_blending.currentData() or "OFF"),
            "mgba_gb_colors": str(mgba_palette_value or "Grayscale"),
            "mgba_gb_colors_preset": str(self.mgba_gb_colors_preset.currentData() or "0"),
            "mgba_audio_low_pass_filter": self.mgba_audio_low_pass_filter.isChecked(),
            "mgba_audio_low_pass_range": int(self.mgba_audio_low_pass_range.currentData() or 60),
            "mgba_idle_optimization": str(self.mgba_idle_optimization.currentData() or "Remove Known"),
            "mgba_frameskip": str(self.mgba_frameskip.currentData() or "disabled"),
            "mgba_frameskip_threshold": int(self.mgba_frameskip_threshold.currentData() or 33),
            "mgba_frameskip_interval": int(self.mgba_frameskip_interval.currentData() or 0),
            "mgba_solar_sensor_level": int(self.mgba_solar_sensor_level.currentData() or 0),
            "mgba_force_gbp": self.mgba_force_gbp.isChecked(),
            "mgba_allow_opposing_directions": self.mgba_allow_opposing_directions.isChecked(),
            "show_controller_status": self.show_controller_status.isChecked(),
            "show_fps": self.show_fps.isChecked(),
            "shader": self.shader_combo.currentData() or "__NONE__",
            "shader_params": self.data.get("shader_params", {}),
        })
        d["keyboard_profiles"] = normalize_keyboard_profiles(
            self.data.get("keyboard_profiles"), self.store.defaults["keyboard_profiles"]
        )
        # Legacy flat keyboard entries remain a Genesis-only compatibility mirror.
        d["player1"] = dict(d["keyboard_profiles"]["genesis"]["player1"])
        d["player2"] = dict(d["keyboard_profiles"]["genesis"]["player2"])
        d["controller_profiles"] = normalize_controller_profiles(
            self.data.get("controller_profiles"), self.store.defaults["controller_profiles"]
        )
        d["controller1"] = dict(d["controller_profiles"]["genesis"]["player1"])
        d["controller2"] = dict(d["controller_profiles"]["genesis"]["player2"])
        # Drop obsolete split settings after migrating them into system_region.
        d.pop("nestopia_system_region", None)
        d.pop("nestopia_favored_system", None)
        # Keep the legacy/internal ROM path intact even though ROM folders are
        # managed exclusively by Library and no longer duplicated on this page.
        # Hidden path keys must survive a regular Save Settings action.
        paths = dict(self.data.get("paths", {}) or {})
        for key, edit in self.path_edits.items():
            paths[key] = edit.text()
        paths["bios"] = str(self.data.get("paths", {}).get("bios", "bios") or "bios")
        d["paths"] = paths
        return d

    @staticmethod
    def _controller_storage_from_display(value):
        reverse = {
            "D-PAD ↑": "DPAD_UP", "D-PAD ↓": "DPAD_DOWN", "D-PAD ←": "DPAD_LEFT", "D-PAD →": "DPAD_RIGHT",
            "L-STICK ↑": "LSTICK_UP", "L-STICK ↓": "LSTICK_DOWN", "L-STICK ←": "LSTICK_LEFT", "L-STICK →": "LSTICK_RIGHT",
            "R-STICK ↑": "RSTICK_UP", "R-STICK ↓": "RSTICK_DOWN", "R-STICK ←": "RSTICK_LEFT", "R-STICK →": "RSTICK_RIGHT",
            "NL": "L3", "NR": "R3",
            "GUIDE / PS": "GUIDE", "—": CONTROLLER_UNUSED,
        }
        return reverse.get(value, value)

    def save(self):
        if self._shader_emit_timer.isActive():
            self._shader_emit_timer.stop()
        self.data = self._collect()
        try:
            # Persist first. Runtime application is a separate step and must
            # never make the Save button appear dead on the next tab/change.
            self.store.save(self.data)
            self.save_btn.setEnabled(True)
            self.save_btn.setText("✓ Сохранено" if self.current_lang == "RU" else "✓ Saved")
            self._clear_dirty_settings_tabs()
            self.settings_changed.emit(self.data)
        except OSError as e:
            QMessageBox.warning(self, "BlackBoxEmu", str(e))

    def reset(self):
        # Reset from the immutable defaults snapshot.  Integer Scaling is
        # explicitly forced OFF after widget reload so a stale toggle/animation
        # state can never re-enable it during a reset.  Keep this reset local:
        # no other working settings or runtime paths are reconstructed here.
        candidate = self.store._deep_copy(self.store.defaults)
        # Resetting video/audio/system preferences must not erase game cheats or
        # saved per-core peripheral assignments; those are user data, not UI defaults.
        for key in ("cheat_profiles_by_game", "libretro_input_devices_by_engine"):
            if isinstance(self.data.get(key), dict):
                candidate[key] = self.store._deep_copy(self.data[key])
        candidate["integer_scaling"] = False
        try:
            self.store.save(candidate)
        except OSError as exc:
            QMessageBox.warning(self, "BlackBoxEmu", str(exc))
            return

        if self._shader_emit_timer.isActive():
            self._shader_emit_timer.stop()
        self.data = candidate
        self._load_widgets()
        self.integer_scaling.blockSignals(True)
        self.integer_scaling.setChecked(False)
        self.integer_scaling.blockSignals(False)
        self.data["integer_scaling"] = False
        self.settings_changed.emit(self.data)
        self._clear_dirty_settings_tabs()
        self.save_btn.setEnabled(True)
        self.save_btn.setText("✓ Сохранено" if self.current_lang == "RU" else "✓ Saved")


