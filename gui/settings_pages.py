"""Settings page factories separated from the stateful SettingsPanel facade.

The mixin only builds widgets. State transitions, persistence, language changes,
BIOS scanning and runtime signals remain owned by SettingsPanel.
"""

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
    KEYBOARD_ACTION_KEYS, KEYBOARD_SUPPORTED_ACTIONS, KEYBOARD_UNUSED,
    make_default_keyboard_profiles, normalize_keyboard_profiles,
)
from gui.shader_manager import ShaderManager
from gui.video_modes import (
    RESOLUTION_CHOICES_EN, RESOLUTION_CHOICES_RU, normalize_resolution_mode,
)
from PyQt5.QtCore import (
    Qt, pyqtSignal, QTimer, QPoint, QEvent, QPropertyAnimation, QEasingCurve,
    pyqtProperty, QSize,
)
from PyQt5.QtGui import QPainter, QPen, QColor
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QGridLayout, QLabel, QComboBox, QApplication,
    QCheckBox, QSlider, QPushButton, QLineEdit, QFileDialog, QGroupBox,
    QTabWidget, QTabBar, QScrollArea, QMessageBox, QDialog, QFrame, QSizePolicy,
    QListWidget, QListWidgetItem, QAbstractItemView, QScrollBar, QButtonGroup,
)
from gui.bios_catalog import scan_bios_folder, format_bios_summary, resolve_bios_directory
from gui.settings_constants import NESTOPIA_FDS_SAVE_CHOICES, NESTOPIA_PALETTE_CHOICES
from gui.style_settings import BSNES_COMPACT_SLIDERS_QSS
from gui.settings_widgets import (
    CoreOptionSlider, FixedPopupComboBox, GamepadCursorOverlay, StickSettingsSlider, ToggleSwitch,
)


# Общие размеры кнопок выбора/сброса для BIOS и остальных путей.
PATH_BROWSE_BUTTON_WIDTH = 130
PATH_DEFAULT_BUTTON_WIDTH = 126


class CoreSettingsStack(QWidget):
    """Visible-page host whose natural height follows only the selected core.

    A stacked layout retains the size requirement of its largest child page.
    That means the long mGBA panel reserves vertical space even when a short
    Genesis/bsnes page is selected. This host uses a normal QVBoxLayout with
    inactive pages explicitly hidden, so they are excluded from layout sizing.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pages = []
        self._current_index = -1
        self._pages_layout = QVBoxLayout(self)
        self._pages_layout.setContentsMargins(0, 0, 0, 0)
        self._pages_layout.setSpacing(0)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        self.setMinimumHeight(0)

    def addWidget(self, page):
        index = len(self._pages)
        self._pages.append(page)
        page.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        self._pages_layout.addWidget(page, 0, Qt.AlignTop)
        page.hide()
        self._pages_layout.invalidate()
        return index

    def count(self):
        return len(self._pages)

    def widget(self, index):
        try:
            index = int(index)
        except (TypeError, ValueError):
            return None
        return self._pages[index] if 0 <= index < len(self._pages) else None

    def currentIndex(self):
        return self._current_index

    def currentWidget(self):
        return self.widget(self._current_index)

    def setCurrentIndex(self, index, activate_layout=None):
        try:
            index = int(index)
        except (TypeError, ValueError):
            return
        if index < 0 or index >= len(self._pages) or index == self._current_index:
            return

        if activate_layout is None:
            activate_layout = self.isVisible()

        previous = self.currentWidget()
        if previous is not None:
            previous.hide()

        self._current_index = index
        current = self.currentWidget()
        if current is not None:
            # The new page is already parented by this host. Show it only now,
            # after the final parent/layout is in place.
            current.show()
            if activate_layout:
                page_layout = current.layout()
                if page_layout is not None:
                    page_layout.activate()

        # Hidden Video/Audio/Systems pages are synchronized for consistency,
        # but recalculating their complete 19-channel/mGBA layouts on every
        # card click is wasted GUI-thread work. Their owning tab activates the
        # invalidated layout naturally when it becomes visible.
        self._pages_layout.invalidate()
        if not activate_layout:
            return
        self._pages_layout.activate()
        self.updateGeometry()
        parent = self.parentWidget()
        if parent is not None:
            parent.updateGeometry()

    def _active_hint(self, method_name):
        page = self.currentWidget()
        if page is None:
            return QSize(0, 0)
        page_layout = page.layout()
        if page_layout is not None:
            page_layout.activate()
        hint_method = getattr(page, method_name, None)
        hint = hint_method() if callable(hint_method) else QSize(0, 0)
        margins = self.contentsMargins()
        return QSize(
            max(0, hint.width() + margins.left() + margins.right()),
            max(0, hint.height() + margins.top() + margins.bottom()),
        )

    def sizeHint(self):
        return self._active_hint("sizeHint")

    def minimumSizeHint(self):
        return self._active_hint("minimumSizeHint")


class SettingsPagesMixin:
    """Build page widgets for the SettingsPanel facade."""

    def _make_core_settings_cards(self, page_key, entries):
        """Build a shared four-card core picker with a stacked settings surface.

        Each entry is (core_key, options_surface_or_none). The selected card only
        changes which existing core settings surface is presented; it does not
        change the launch Engine/System preference or stored options.
        """
        panel = QWidget()
        panel.setObjectName(f"{page_key}CoreSettingsCardsPanel")
        panel.setProperty("coreSettingsCardPanel", True)
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(0, 2, 0, 0)
        panel_layout.setSpacing(6)

        header_row = QHBoxLayout()
        header_row.setContentsMargins(2, 0, 2, 0)
        header_row.setSpacing(8)
        heading = QLabel("НАСТРОЙКИ ЯДРА" if self.current_lang == "RU" else "CORE SETTINGS")
        heading.setObjectName("CoreSettingsCardsHeading")
        subtitle = QLabel(
            "Выберите ядро — ниже появятся его параметры" if self.current_lang == "RU"
            else "Choose a core to view its options below"
        )
        subtitle.setObjectName("CoreSettingsCardsSubtitle")
        header_row.addWidget(heading, 0)
        header_row.addStretch(1)
        header_row.addWidget(subtitle, 0)
        panel_layout.addLayout(header_row)

        cards_row = QHBoxLayout()
        cards_row.setContentsMargins(0, 0, 0, 0)
        cards_row.setSpacing(7)
        group = QButtonGroup(panel)
        group.setExclusive(True)
        buttons = {}
        empty_notes = {}
        stack = CoreSettingsStack(panel)
        stack.setObjectName(f"{page_key}CoreSettingsStack")
        stack.setContentsMargins(0, 0, 0, 0)
        stack.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        stack.setMinimumHeight(0)
        surfaces = []

        specs = {
            "genesis": ("🎮", "Genesis Plus GX", "Mega Drive · Sega CD", "Mega Drive · Sega CD"),
            "bsnes": ("🕹️", "bsnes", "Super Nintendo", "Super Nintendo"),
            "nestopia": ("👾", "Nestopia", "NES · Famicom", "NES · Famicom"),
            "mgba": ("🟦", "mGBA", "Game Boy · Color · Advance", "Game Boy · Color · Advance"),
        }
        for index, (core_key, section_widget) in enumerate(entries):
            icon, title, subtitle_ru, subtitle_en = specs[core_key]
            button = QPushButton()
            button.setObjectName("CoreSettingsCard")
            button.setProperty("coreSettingsCard", True)
            button.setProperty("coreKey", core_key)
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            button.setFocusPolicy(Qt.StrongFocus)
            button.setMinimumHeight(34)
            button.setMaximumHeight(38)
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            button.setAccessibleName(title)
            button.setProperty("coreCardIcon", icon)
            button.setProperty("coreCardTitle", title)
            button.setProperty("coreCardSubtitleRu", subtitle_ru)
            button.setProperty("coreCardSubtitleEn", subtitle_en)
            self._set_core_settings_card_text(button)
            group.addButton(button, index)
            buttons[core_key] = button
            cards_row.addWidget(button, 1)

            page = QWidget()
            page.setObjectName(f"{page_key}CoreSettingsPage_{core_key}")
            page.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
            page_layout = QVBoxLayout(page)
            page_layout.setContentsMargins(0, 2, 0, 0)
            page_layout.setSpacing(4)
            if section_widget is not None:
                page_layout.addWidget(section_widget, 0, Qt.AlignTop)
                # addWidget reparents this existing surface into the selector
                # page. Qt hides a widget on reparent, so explicitly make it
                # visible after the final parent has been assigned; the page
                # itself remains hidden until selected.
                section_widget.setVisible(True)
                surfaces.append(section_widget)
            else:
                note = QLabel(
                    "У этого ядра нет отдельных системных параметров в текущей версии."
                    if self.current_lang == "RU" else
                    "This core has no separate system options in the current version."
                )
                note.setObjectName("CoreSettingsEmptyState")
                note.setWordWrap(True)
                empty_notes[core_key] = note
                empty_surface, _empty_title, _empty_category = self._make_core_settings_surface(
                    f"{page_key}CoreSettingsEmptySurface_{core_key}", "", "", note
                )
                page_layout.addWidget(empty_surface, 0, Qt.AlignTop)
                empty_surface.setVisible(True)
                surfaces.append(empty_surface)
            stack.addWidget(page)
            button.clicked.connect(
                lambda checked=False, p=page_key, c=core_key, i=index:
                self._on_core_settings_card_clicked(p, c, i)
            )

        cards_row.addStretch(0)
        panel_layout.addLayout(cards_row)
        panel_layout.addWidget(stack, 0)
        if not hasattr(self, "_core_settings_selectors"):
            self._core_settings_selectors = {}
        self._core_settings_selectors[page_key] = {
            "panel": panel, "buttons": buttons, "stack": stack, "surfaces": surfaces,
            "order": [key for key, _widget in entries],
            "heading": heading, "subtitle": subtitle, "empty_notes": empty_notes,
        }
        initial = getattr(self, "_core_settings_selected", "genesis")
        initial_index = [key for key, _widget in entries].index(initial) if initial in [key for key, _widget in entries] else 0
        stack.setCurrentIndex(initial_index)
        buttons[entries[initial_index][0]].setChecked(True)
        return panel

    def _make_core_settings_surface(self, object_name, title_ru, title_en, content_widget):
        """Build a non-collapsible, theme-filled surface for selected core options.

        The surrounding core card is the only selector. Once a core is chosen,
        its controls appear directly below the cards; there is no second
        disclosure row or hidden/collapsed state.
        The three-value return shape is retained for compatibility with the
        existing SettingsPanel availability facade (title/category are None).
        """
        surface = QFrame()
        surface.setObjectName(object_name)
        surface.setProperty("coreSettingsOptionsSurface", True)
        surface.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        surface_layout = QVBoxLayout(surface)
        surface_layout.setContentsMargins(8, 7, 8, 7)
        surface_layout.setSpacing(4)
        # Reparent the content first, then show it. QWidget.setParent() (which
        # happens inside QLayout.addWidget) hides a widget when it is moved to a
        # new parent. Showing it before addWidget leaves it explicitly hidden;
        # the core settings host then displays only the empty surface frame. This
        # was the cause of the blank panel under every selected core card.
        surface_layout.addWidget(content_widget, 0, Qt.AlignTop)
        content_widget.setVisible(True)
        surface.updateGeometry()
        return surface, None, None

    def _set_core_settings_card_text(self, button):
        """Localize a core card without changing its stable core key."""
        icon = str(button.property("coreCardIcon") or "")
        title = str(button.property("coreCardTitle") or "")
        subtitle_key = "coreCardSubtitleRu" if self.current_lang == "RU" else "coreCardSubtitleEn"
        subtitle = str(button.property(subtitle_key) or "")
        button.setText(f"{icon}  {title}\n{subtitle}")

    def _video_page(self):
        from gui.settings_panel import FixedPopupComboBox
        page, lay = self._page()
        page.setObjectName("VideoSettingsPage")

        # V1.7: the proven shader UI is integrated into the existing V1.6
        # Video page. The scroll container is purely UI/layout; it does not
        # change the established OpenGL renderer, frame path, VSync or aspect logic.
        scroll = QScrollArea()
        scroll.setObjectName("VideoSettingsScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setFocusPolicy(Qt.NoFocus)
        scroll.verticalScrollBar().setFocusPolicy(Qt.NoFocus)
        scroll.horizontalScrollBar().setFocusPolicy(Qt.NoFocus)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)

        content = QWidget()
        content.setObjectName("VideoSettingsContent")
        content_lay = QVBoxLayout(content)
        # Keep the filled settings card 7px inside the viewport so the page scrollbar
        # sits visually centered in the gutter rather than hugging the content edge.
        content_lay.setContentsMargins(0, 0, 7, 2)
        content_lay.setSpacing(6)

        self.video_box = QGroupBox("🖼️ Видео")
        self.video_box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        form = QFormLayout(self.video_box)
        form.setContentsMargins(4, 4, 4, 4)
        form.setVerticalSpacing(5)
        form.setHorizontalSpacing(8)

        self.scale = FixedPopupComboBox(); self.scale.addItems(["Автоматически", "1x", "2x", "3x", "4x"])
        self.aspect = FixedPopupComboBox(); self.aspect.addItems(["Исходное", "1:1 PAR", "3:2", "4:3", "10:9", "16:9 Растянуть", "16:9 Сохранить пропорции", "16:10"])
        self.resolution = FixedPopupComboBox(); self.resolution.addItems(RESOLUTION_CHOICES_RU)
        self.video_output_monitor_label = QLabel("Монитор приложения")
        self.video_output_monitor_label.setObjectName("SettingFieldLabel")
        self.video_output_monitor = FixedPopupComboBox()
        self.video_output_monitor.setObjectName("VideoOutputMonitorCombo")
        # Match AudioOutputDeviceCombo exactly: the same BBSelect geometry,
        # hand cursor and explicit keyboard/gamepad focus behavior.
        self.video_output_monitor.setFocusPolicy(Qt.StrongFocus)
        self.video_output_monitor.setCursor(Qt.PointingHandCursor)
        self.video_output_refresh = QPushButton("↻ Обновить список")
        self.video_output_refresh.setObjectName("VideoOutputRefreshButton")
        self.video_output_refresh.setFocusPolicy(Qt.StrongFocus)
        self.video_output_refresh.setCursor(Qt.PointingHandCursor)
        self.video_output_refresh.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.video_output_refresh.setFixedHeight(18)
        self.video_output_refresh.clicked.connect(self._refresh_video_output_screens)
        video_output_row_widget = QWidget()
        video_output_row_widget.setObjectName("VideoOutputMonitorRow")
        video_output_row_widget.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        video_output_row_widget.setMinimumWidth(0)
        video_output_row = QHBoxLayout(video_output_row_widget)
        video_output_row.setContentsMargins(0, 0, 0, 0)
        video_output_row.setSpacing(6)
        video_output_row.addWidget(self.video_output_monitor, 0)
        video_output_row.addWidget(self.video_output_refresh, 0)
        video_output_row.addStretch(1)
        self.opengl_video = ToggleSwitch("Видео через QOpenGLWidget")
        self.overscan = ToggleSwitch("Overscan — убрать рамки")
        self.integer_scaling = ToggleSwitch("Integer Scaling")
        self.frame_pacing = FixedPopupComboBox(); self.frame_pacing.addItems(["Автоматически", "Стабильный", "Ультра стабильный"])
        self.vsync_mode = FixedPopupComboBox(); self.vsync_mode.addItems(["Автоматически", "Выключено", "Включено"])
        self.filtering = ToggleSwitch("Фильтрация")
        self.fullscreen = ToggleSwitch("Полный экран")
        self.game_fullscreen = ToggleSwitch("Игровой полноэкранный режим")
        self.bsnes_no_sprite_limit = ToggleSwitch("Отключить лимит спрайтов (если поддерживается ядром)")
        self.bsnes_no_sprite_limit.setObjectName("NoSpriteLimitToggle")

        # Genesis Plus GX settings map to the exact core-option tokens embedded
        # in the bundled DLL. These are native core filters, not frontend shaders.
        self.genesis_video_box = QWidget()
        self.genesis_video_box.setObjectName("GenesisVideoOptionsBox")
        self.genesis_video_box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        genesis_video_form = QFormLayout(self.genesis_video_box)
        genesis_video_form.setContentsMargins(4, 4, 4, 4)
        genesis_video_form.setVerticalSpacing(4)
        genesis_video_form.setHorizontalSpacing(8)
        self.genesis_video_filter_label = QLabel("Встроенный NTSC-фильтр")
        self.genesis_video_filter_label.setObjectName("SettingFieldLabel")
        self.genesis_video_filter = FixedPopupComboBox()
        for label, token in (
            ("Выключен", "disabled"), ("Composite", "composite"),
            ("S-Video", "svideo"), ("RGB", "rgb"), ("Монохромный", "monochrome"),
        ):
            self.genesis_video_filter.addItem(label, token)
        self.genesis_aspect_ratio_label = QLabel("Соотношение сторон ядра")
        self.genesis_aspect_ratio_label.setObjectName("SettingFieldLabel")
        self.genesis_aspect_ratio = FixedPopupComboBox()
        for label, token in (("Авто", "auto"), ("NTSC PAR", "NTSC PAR"), ("PAL PAR", "PAL PAR")):
            self.genesis_aspect_ratio.addItem(label, token)
        self.genesis_borders_label = QLabel("Показывать границы overscan")
        self.genesis_borders_label.setObjectName("SettingFieldLabel")
        self.genesis_borders = FixedPopupComboBox()
        for label, token in (("Выключено", "disabled"), ("Сверху/снизу", "top/bottom"), ("Слева/справа", "left/right"), ("Полностью", "full")):
            self.genesis_borders.addItem(label, token)
        self.genesis_gun_cursor = ToggleSwitch("Показывать курсор светового пистолета")
        self.genesis_lcd_filter = ToggleSwitch("LCD ghosting — экран Game Gear/Nomad")
        self.genesis_render_label = QLabel("Interlaced Mode 2")
        self.genesis_render_label.setObjectName("SettingFieldLabel")
        self.genesis_render = FixedPopupComboBox()
        self.genesis_render.addItem("Single Field", "single field")
        self.genesis_render.addItem("Double Field", "double field")
        self.genesis_gg_extra = ToggleSwitch("Расширенный экран Game Gear")
        self.genesis_left_border_label = QLabel("Боковые рамки Master System")
        self.genesis_left_border_label.setObjectName("SettingFieldLabel")
        self.genesis_left_border = FixedPopupComboBox()
        for label, token in (("Не обрезать", "disabled"), ("Только слева", "left border"), ("Слева и справа", "left & right borders")):
            self.genesis_left_border.addItem(label, token)
        genesis_video_form.addRow(self.genesis_render_label, self.genesis_render)
        genesis_video_form.addRow(self.genesis_gg_extra)
        genesis_video_form.addRow(self.genesis_left_border_label, self.genesis_left_border)
        self.genesis_frameskip_label = QLabel("Пропуск кадров")
        self.genesis_frameskip_label.setObjectName("SettingFieldLabel")
        self.genesis_frameskip = FixedPopupComboBox()
        for label, token in (("Выключен", "disabled"), ("Автоматически", "auto"), ("Вручную", "manual")):
            self.genesis_frameskip.addItem(label, token)
        self.genesis_frameskip_threshold_label = QLabel("Порог пропуска кадров (%)")
        self.genesis_frameskip_threshold_label.setObjectName("SettingFieldLabel")
        self.genesis_frameskip_threshold = FixedPopupComboBox()
        for value in range(15, 61, 3):
            self.genesis_frameskip_threshold.addItem(f"{value}%", str(value))
        genesis_video_form.addRow(self.genesis_frameskip_label, self.genesis_frameskip)
        genesis_video_form.addRow(self.genesis_frameskip_threshold_label, self.genesis_frameskip_threshold)
        self.genesis_video_note = self._make_nestopia_note(
            "Фильтры ядра независимы от GLSL-шейдера. Автопропуск кадров использует состояние аудиобуфера; ручной режим — заданный порог.",
            "Core filters are independent of frontend GLSL shaders. Auto frameskip uses audio-buffer status; Manual uses the selected threshold.",
        )
        genesis_video_form.addRow(self.genesis_video_filter_label, self.genesis_video_filter)
        genesis_video_form.addRow(self.genesis_aspect_ratio_label, self.genesis_aspect_ratio)
        genesis_video_form.addRow(self.genesis_borders_label, self.genesis_borders)
        genesis_video_form.addRow(self.genesis_gun_cursor)
        genesis_video_form.addRow(self.genesis_lcd_filter)
        genesis_video_form.addRow(self.genesis_video_note)
        self.genesis_video_section, self.genesis_video_title, self.genesis_video_category = self._make_core_settings_surface(
            "GenesisAdvancedVideoSection", "🎮 Видео · Genesis Plus GX", "🎮 Video · Genesis Plus GX", self.genesis_video_box
        )

        # These controls map only to options actually provided by the bundled bsnes DLL.
        self.bsnes_video_box = QWidget()
        self.bsnes_video_box.setObjectName("BsnesVideoOptionsBox")
        self.bsnes_video_box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        bsnes_video_form = QFormLayout(self.bsnes_video_box)
        bsnes_video_form.setContentsMargins(4, 4, 4, 4)
        bsnes_video_form.setVerticalSpacing(4)
        bsnes_video_form.setHorizontalSpacing(8)
        self.bsnes_gamma = FixedPopupComboBox()
        for gamma_value in range(100, 201, 10):
            self.bsnes_gamma.addItem(f"{gamma_value}%", str(gamma_value))
        self.bsnes_aspect_ratio_label = QLabel("Соотношение сторон ядра bsnes")
        self.bsnes_aspect_ratio_label.setObjectName("SettingFieldLabel")
        self.bsnes_aspect_ratio = FixedPopupComboBox()
        for label, token in (("Авто", "Auto"), ("1:1", "1:1"), ("4:3", "4:3"), ("NTSC", "NTSC"), ("PAL", "PAL")):
            self.bsnes_aspect_ratio.addItem(label, token)
        self.bsnes_video_info_label = QLabel()
        self.bsnes_video_info_label.setObjectName("CoreOptionInfoLabel")
        self.bsnes_video_info_label.setWordWrap(True)
        self.bsnes_video_info_label.setMinimumHeight(18)
        self.bsnes_gamma_label = QLabel("Гамма ядра bsnes")
        self.bsnes_gamma_label.setObjectName("SettingFieldLabel")
        bsnes_video_form.addRow(self.bsnes_gamma_label, self.bsnes_gamma)
        bsnes_video_form.addRow(self.bsnes_aspect_ratio_label, self.bsnes_aspect_ratio)
        self.bsnes_video_filter_label = QLabel("Нативный видеофильтр bsnes")
        self.bsnes_video_filter_label.setObjectName("SettingFieldLabel")
        self.bsnes_video_filter = FixedPopupComboBox()
        for label, token in (
            ("Выключен", "None"), ("NTSC — RF", "NTSC (RF)"),
            ("NTSC — Composite", "NTSC (Composite)"),
            ("NTSC — S-Video", "NTSC (S-Video)"), ("NTSC — RGB", "NTSC (RGB)"),
        ):
            self.bsnes_video_filter.addItem(label, token)
        self.bsnes_ppu_deinterlace = ToggleSwitch("PPU: деинтерлейс")
        self.bsnes_blur_emulation = ToggleSwitch("Эмуляция размытия старого ТВ")
        self.bsnes_ppu_overscan_label = QLabel("Вертикальный overscan bsnes")
        self.bsnes_ppu_overscan_label.setObjectName("SettingFieldLabel")
        self.bsnes_ppu_overscan_v = FixedPopupComboBox()
        for label, token in (("0 линий", "0"), ("8 линий", "8"),
                             ("12 линий", "12"), ("16 линий", "16")):
            self.bsnes_ppu_overscan_v.addItem(label, token)
        bsnes_video_form.addRow(self.bsnes_video_filter_label, self.bsnes_video_filter)
        bsnes_video_form.addRow(self.bsnes_ppu_deinterlace)
        bsnes_video_form.addRow(self.bsnes_blur_emulation)
        bsnes_video_form.addRow(self.bsnes_ppu_overscan_label, self.bsnes_ppu_overscan_v)
        self.bsnes_luminance_label = QLabel("Яркость (Luminance)")
        self.bsnes_luminance_label.setObjectName("SettingFieldLabel")
        self.bsnes_luminance = CoreOptionSlider(list(range(0, 101, 5)), 100)
        self.bsnes_luminance._slider.setObjectName("BsnesLuminanceSlider")
        self.bsnes_luminance._slider.setFixedHeight(12)
        self.bsnes_luminance._slider.setProperty("bbTheme", getattr(self, "current_theme", "TEAL"))
        self.bsnes_luminance._slider.setStyleSheet(BSNES_COMPACT_SLIDERS_QSS)
        self.bsnes_saturation_label = QLabel("Насыщенность (Saturation)")
        self.bsnes_saturation_label.setObjectName("SettingFieldLabel")
        self.bsnes_saturation = CoreOptionSlider(list(range(0, 201, 5)), 100)
        self.bsnes_saturation._slider.setObjectName("BsnesSaturationSlider")
        self.bsnes_saturation._slider.setFixedHeight(12)
        self.bsnes_saturation._slider.setProperty("bbTheme", getattr(self, "current_theme", "TEAL"))
        self.bsnes_saturation._slider.setStyleSheet(BSNES_COMPACT_SLIDERS_QSS)
        self.bsnes_mode7_scale_label = QLabel("HD Mode 7 — масштаб")
        self.bsnes_mode7_scale_label.setObjectName("SettingFieldLabel")
        self.bsnes_mode7_scale = FixedPopupComboBox()
        for value in range(1, 9): self.bsnes_mode7_scale.addItem(f"{value}x", str(value))
        self.bsnes_mode7_perspective = ToggleSwitch("HD Mode 7 — коррекция перспективы")
        self.bsnes_mode7_supersample = ToggleSwitch("HD Mode 7 — Supersampling")
        self.bsnes_mode7_mosaic = ToggleSwitch("HD Mode 7 — сохранить размер Mosaic")
        self.bsnes_hide_sgb_border = ToggleSwitch("Скрывать рамку Super Game Boy")
        self.bsnes_ppu_no_vram_blocking = ToggleSwitch("PPU: отключить блокировку VRAM (совместимость с ROM-хакками)")
        bsnes_video_form.addRow(self.bsnes_luminance_label, self.bsnes_luminance)
        bsnes_video_form.addRow(self.bsnes_saturation_label, self.bsnes_saturation)
        bsnes_video_form.addRow(self.bsnes_mode7_scale_label, self.bsnes_mode7_scale)
        bsnes_video_form.addRow(self.bsnes_mode7_perspective)
        bsnes_video_form.addRow(self.bsnes_mode7_supersample)
        bsnes_video_form.addRow(self.bsnes_mode7_mosaic)
        bsnes_video_form.addRow(self.bsnes_hide_sgb_border)
        bsnes_video_form.addRow(self.bsnes_ppu_no_vram_blocking)
        bsnes_video_form.addRow(self.bsnes_video_info_label)
        self.bsnes_video_section, self.bsnes_video_title, self.bsnes_video_category = self._make_core_settings_surface(
            "BsnesAdvancedVideoSection", "🎮 Видео · bsnes", "🎮 Video · bsnes", self.bsnes_video_box
        )

        self.scale_label = QLabel("Масштаб"); self.scale_label.setObjectName("SettingFieldLabel")
        self.aspect_label = QLabel("Соотношение сторон"); self.aspect_label.setObjectName("SettingFieldLabel")
        self.resolution_label = QLabel("Разрешение"); self.resolution_label.setObjectName("SettingFieldLabel")
        self.frame_pacing_label = QLabel("Стабильность кадров"); self.frame_pacing_label.setObjectName("SettingFieldLabel")
        self.vsync_mode_label = QLabel("Режим VSync"); self.vsync_mode_label.setObjectName("SettingFieldLabel")
        form.addRow(self.scale_label, self.scale)
        form.addRow(self.aspect_label, self.aspect)
        form.addRow(self.resolution_label, self.resolution)
        form.addRow(self.video_output_monitor_label, video_output_row_widget)
        form.addRow(self.opengl_video)
        form.addRow(self.overscan)
        form.addRow(self.bsnes_no_sprite_limit)
        form.addRow(self.integer_scaling)
        form.addRow(self.filtering)
        form.addRow(self.fullscreen)
        form.addRow(self.game_fullscreen)

        self.timing_box = QGroupBox("⏱️ Timing")
        self.timing_box.setObjectName("TimingSettingsBox")
        self.timing_box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        timing_form = QFormLayout(self.timing_box)
        timing_form.setContentsMargins(4, 4, 4, 4)
        timing_form.setVerticalSpacing(5)
        timing_form.setHorizontalSpacing(8)
        timing_form.addRow(self.frame_pacing_label, self.frame_pacing)
        timing_form.addRow(self.vsync_mode_label, self.vsync_mode)

        # Exact visual concept from the old shader test: one compact card,
        # one selector row, three equal action buttons, and a readable info area.
        self.shader_box = QGroupBox("✨ Шейдеры")
        self.shader_box.setObjectName("ShaderGroupBox")
        shader_layout = QFormLayout(self.shader_box)
        shader_layout.setContentsMargins(8, 8, 8, 8)
        shader_layout.setHorizontalSpacing(10)
        shader_layout.setVerticalSpacing(4)
        self.shader_combo = FixedPopupComboBox()
        self.shader_combo.setObjectName("ShaderComboBox")
        self.shader_folder_button = QPushButton("📁 Открыть папку")
        self.shader_folder_button.setObjectName("ShaderFolderButton")
        self.shader_scan_button = QPushButton("🔄 Сканировать")
        self.shader_scan_button.setObjectName("ShaderScanButton")
        self.shader_settings_button = QPushButton("☷ Настройки шейдера")
        self.shader_settings_button.setObjectName("ShaderSettingsButton")

        shader_buttons = QHBoxLayout()
        shader_buttons.setContentsMargins(0, 0, 0, 0)
        shader_buttons.setSpacing(10)
        shader_buttons.addWidget(self.shader_folder_button, 1)
        shader_buttons.addWidget(self.shader_scan_button, 1)
        shader_buttons.addWidget(self.shader_settings_button, 1)
        self.shader_info = QLabel("")
        self.shader_info.setObjectName("ShaderInfoLabel")
        self.shader_info.setWordWrap(True)
        self.shader_info.setMinimumHeight(48)
        # Force the compact shader description size locally so the final
        # rendered size is deterministic even when the global theme QSS
        # applies a different font rule.
        self.shader_info.setStyleSheet("font-size: 11px; font-weight: normal;")
        shader_layout.addRow("Шейдер", self.shader_combo)
        shader_label = shader_layout.labelForField(self.shader_combo)
        if shader_label is not None:
            shader_label.setObjectName("ShaderFieldLabel")
        shader_layout.addRow(shader_buttons)
        shader_layout.addRow(self.shader_info)

        self.shader_combo.currentIndexChanged.connect(self._shader_selection_changed)
        self.shader_scan_button.clicked.connect(self._rescan_shaders)
        self.shader_folder_button.clicked.connect(self._open_shader_folder)
        self.shader_settings_button.clicked.connect(self._open_shader_settings_info)

        content_lay.addWidget(self.video_box)

        # Nestopia palette controls use the same closed-by-default core foldout
        # as Genesis Plus GX, bsnes and mGBA.
        self.nestopia_palette_label = QLabel("Палитра NES")
        self.nestopia_palette_label.setObjectName("SettingFieldLabel")
        self.nestopia_palette = FixedPopupComboBox()
        for token, ru_label, en_label in NESTOPIA_PALETTE_CHOICES:
            self.nestopia_palette.addItem(ru_label if self.current_lang == "RU" else en_label, token)
        self.nestopia_palette_note = self._make_nestopia_note("Для ядра Nestopia", "For the Nestopia core")
        palette_field = QWidget()
        palette_field_layout = QVBoxLayout(palette_field)
        palette_field_layout.setContentsMargins(0, 0, 0, 0)
        palette_field_layout.setSpacing(2)
        palette_field_layout.addWidget(self.nestopia_palette)
        palette_field_layout.addWidget(self.nestopia_palette_note)
        self.nestopia_video_box = QWidget()
        self.nestopia_video_box.setObjectName("NestopiaVideoOptionsInline")
        self.nestopia_video_box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        nestopia_video_form = QFormLayout(self.nestopia_video_box)
        nestopia_video_form.setContentsMargins(0, 0, 0, 0)
        nestopia_video_form.setVerticalSpacing(4)
        nestopia_video_form.setHorizontalSpacing(8)
        nestopia_video_form.addRow(self.nestopia_palette_label, palette_field)
        self.nestopia_blargg_filter_label = QLabel("Встроенный NTSC-видеофильтр")
        self.nestopia_blargg_filter_label.setObjectName("SettingFieldLabel")
        self.nestopia_blargg_filter = FixedPopupComboBox()
        for label, token in (("Выключен", "disabled"), ("Composite", "composite"), ("S-Video", "svideo"), ("RGB", "rgb"), ("Монохромный", "monochrome")):
            self.nestopia_blargg_filter.addItem(label, token)
        nestopia_video_form.addRow(self.nestopia_blargg_filter_label, self.nestopia_blargg_filter)
        self.nestopia_video_section, self.nestopia_video_title, self.nestopia_video_category = self._make_core_settings_surface(
            "NestopiaAdvancedVideoSection", "🎮 Видео · Nestopia", "🎮 Video · Nestopia", self.nestopia_video_box
        )

        # mGBA native display and Game Boy palette options. The palette list is
        # filled by RETRO_ENVIRONMENT_SET_VARIABLES from the bundled core at runtime.
        self.mgba_video_box = QWidget()
        self.mgba_video_box.setObjectName("MgbaVideoOptionsInline")
        self.mgba_video_box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        mgba_video_form = QFormLayout(self.mgba_video_box)
        mgba_video_form.setContentsMargins(0, 0, 0, 0)
        mgba_video_form.setVerticalSpacing(4)
        mgba_video_form.setHorizontalSpacing(8)
        self.mgba_color_correction_label = QLabel("Коррекция цвета")
        self.mgba_color_correction_label.setObjectName("SettingFieldLabel")
        self.mgba_color_correction = FixedPopupComboBox()
        for label, token in (("Выключена", "OFF"), ("GBA", "GBA"), ("GBC", "GBC"), ("Авто", "Auto")):
            self.mgba_color_correction.addItem(label, token)
        mgba_video_form.addRow(self.mgba_color_correction_label, self.mgba_color_correction)
        self.mgba_interframe_blending_label = QLabel("Межкадровое смешивание")
        self.mgba_interframe_blending_label.setObjectName("SettingFieldLabel")
        self.mgba_interframe_blending = FixedPopupComboBox()
        for label, token in (
            ("Выключено", "OFF"), ("Mix", "mix"), ("Mix Smart", "mix_smart"),
            ("LCD Ghosting", "lcd_ghosting"), ("LCD Ghosting Fast", "lcd_ghosting_fast"),
        ):
            self.mgba_interframe_blending.addItem(label, token)
        mgba_video_form.addRow(self.mgba_interframe_blending_label, self.mgba_interframe_blending)
        self.mgba_gb_colors_label = QLabel("Палитра DMG / Game Boy")
        self.mgba_gb_colors_label.setObjectName("SettingFieldLabel")
        self.mgba_gb_colors = FixedPopupComboBox()
        self.mgba_gb_colors.addItem("Grayscale", "Grayscale")
        mgba_video_form.addRow(self.mgba_gb_colors_label, self.mgba_gb_colors)
        self.mgba_gb_colors_preset_label = QLabel("Набор аппаратных палитр")
        self.mgba_gb_colors_preset_label.setObjectName("SettingFieldLabel")
        self.mgba_gb_colors_preset = FixedPopupComboBox()
        for label, token in (
            ("Game Boy", "0"), ("Только Game Boy Color", "1"),
            ("Только Super Game Boy", "2"), ("Все доступные", "3"),
        ):
            self.mgba_gb_colors_preset.addItem(label, token)
        mgba_video_form.addRow(self.mgba_gb_colors_preset_label, self.mgba_gb_colors_preset)
        self.mgba_video_note = self._make_nestopia_note(
            "Для ядра mGBA · список палитр загружается из ядра после его инициализации; смена набора аппаратных палитр требует перезапуска игры.",
            "For the mGBA core · palette choices are supplied by the core after initialization; changing the hardware preset requires a game restart.",
        )
        mgba_video_form.addRow(self.mgba_video_note)
        self.mgba_video_section, self.mgba_video_title, self.mgba_video_category = self._make_core_settings_surface(
            "MgbaAdvancedVideoSection", "🎮 Видео · mGBA", "🎮 Video · mGBA", self.mgba_video_box
        )
        # Keep the common Video controls first, then Timing and Shaders.
        # Core-specific foldouts are grouped at the bottom so every engine uses
        # one predictable place and never interrupts the shared video workflow.
        content_lay.addWidget(self.timing_box, 0, Qt.AlignTop)
        content_lay.addWidget(self.shader_box, 0, Qt.AlignTop)
        self.video_core_cards_panel = self._make_core_settings_cards(
            "Video", [("genesis", self.genesis_video_section), ("bsnes", self.bsnes_video_section),
                      ("nestopia", self.nestopia_video_section), ("mgba", self.mgba_video_section)]
        )
        content_lay.addWidget(self.video_core_cards_panel, 0, Qt.AlignTop)
        content_lay.addStretch(1)
        scroll.setWidget(content)
        lay.addWidget(scroll, 1)
        return page

    def _audio_page(self):
        from gui.settings_panel import FixedPopupComboBox
        page, lay = self._page()
        page.setObjectName("AudioSettingsPage")

        # Keep the established single audio group, with a slim scroll surface for short windows.
        scroll = QScrollArea()
        scroll.setObjectName("AudioSettingsScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setFocusPolicy(Qt.NoFocus)
        scroll.verticalScrollBar().setFocusPolicy(Qt.NoFocus)
        scroll.horizontalScrollBar().setFocusPolicy(Qt.NoFocus)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)

        content = QWidget()
        content.setObjectName("AudioSettingsContent")
        content_lay = QVBoxLayout(content)
        # Keep the filled settings card 7px inside the viewport so the page scrollbar
        # sits visually centered in the gutter rather than hugging the content edge.
        content_lay.setContentsMargins(0, 0, 7, 2)
        content_lay.setSpacing(6)

        self.audio_box = QGroupBox("🔊 Звук")
        self.audio_box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        form = QFormLayout(self.audio_box)
        form.setContentsMargins(4, 4, 4, 4)
        form.setVerticalSpacing(4)
        form.setHorizontalSpacing(8)

        self.sound = ToggleSwitch("Звук включён")
        self.sound.stateChanged.connect(lambda v: self.audio_mute_changed.emit(v == 0))
        self.volume = QSlider(Qt.Horizontal)
        self.volume.setRange(0, 100)
        self.volume.setFixedHeight(12)
        self.volume_label = QLabel("100%")
        self.volume_label.setObjectName("AudioVolumeValue")
        self.volume_label.setMinimumWidth(48)
        self.volume_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.volume_label.setStyleSheet("color: #FFFFFF; font-weight: 500;")
        self.volume.valueChanged.connect(lambda v: self.volume_label.setText(f"{v}%"))

        vol = QHBoxLayout()
        vol.setContentsMargins(0, 0, 0, 0)
        vol.setSpacing(8)
        vol.addWidget(self.volume, 1)
        vol.addWidget(self.volume_label, 0)

        self.audio_rate = FixedPopupComboBox()
        self.audio_rate.addItems(["22.05 kHz", "44.1 kHz", "48 kHz"])

        self.audio_output_device_label = QLabel("Устройство воспроизведения")
        self.audio_output_device_label.setObjectName("SettingFieldLabel")
        self.audio_output_device = FixedPopupComboBox()
        self.audio_output_device.setObjectName("AudioOutputDeviceCombo")
        self.audio_output_device.setFocusPolicy(Qt.StrongFocus)
        self.audio_output_refresh = QPushButton("↻ Обновить список")
        self.audio_output_refresh.setObjectName("AudioOutputRefreshButton")
        self.audio_output_refresh.setFocusPolicy(Qt.StrongFocus)
        self.audio_output_refresh.setCursor(Qt.PointingHandCursor)
        self.audio_output_refresh.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.audio_output_refresh.setFixedHeight(18)
        self.audio_output_refresh.clicked.connect(self._refresh_audio_output_devices)
        # Keep the selector at its native BBSelect width and place the refresh
        # action directly after it. The ignored-width wrapper prevents the
        # combined row size hint from widening the card and shifting its left edge.
        output_device_row_widget = QWidget()
        output_device_row_widget.setObjectName("AudioOutputDeviceRow")
        output_device_row_widget.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        output_device_row_widget.setMinimumWidth(0)
        # Do not hard-cap the wrapper at the refresh button's 18px height:
        # its layout sizeHint must accommodate the taller native BBSelect.
        output_device_row = QHBoxLayout(output_device_row_widget)
        output_device_row.setContentsMargins(0, 0, 0, 0)
        output_device_row.setSpacing(6)
        output_device_row.addWidget(self.audio_output_device, 0)
        output_device_row.addWidget(self.audio_output_refresh, 0)
        output_device_row.addStretch(1)

        self.audio_buffer_sync = ToggleSwitch("Синхронизация аудиобуфера")
        self.audio_video_sync = ToggleSwitch("Синхронизация аудио/видео")

        self.audio_buffer_size = FixedPopupComboBox()
        self.audio_buffer_size.addItems(["Автоматически", "512", "1024", "2048", "4096"] )

        self.audio_channels = FixedPopupComboBox()
        self.audio_channels.addItems(["Стерео", "Моно"])

        self.audio_stereo_separation = QSlider(Qt.Horizontal)
        self.audio_stereo_separation.setRange(0, 100)
        self.audio_stereo_separation.setFixedHeight(12)
        self.audio_stereo_separation_label = QLabel("100%")
        self.audio_stereo_separation_label.setMinimumWidth(48)
        self.audio_stereo_separation_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.audio_stereo_separation_label.setStyleSheet("color: #FFFFFF; font-weight: 500;")
        self.audio_stereo_separation.valueChanged.connect(lambda v: self.audio_stereo_separation_label.setText(f"{v}%"))
        sep = QHBoxLayout(); sep.setContentsMargins(0,0,0,0); sep.setSpacing(8)
        sep.addWidget(self.audio_stereo_separation, 1); sep.addWidget(self.audio_stereo_separation_label, 0)

        self.audio_filter = FixedPopupComboBox()
        self.audio_filter.addItems(["Выключен", "Низкий", "Средний", "Высокий"])
        self.audio_fm_psg_balance = FixedPopupComboBox()
        self.audio_fm_psg_balance.addItems(["Нормальный", "FM +", "PSG +"])
        self.audio_fm_psg_balance_label = QLabel("Баланс FM/PSG")
        self.audio_fm_psg_balance_label.setObjectName("SettingFieldLabel")
        self.fm_psg_status_label = QLabel()
        self.fm_psg_status_label.setObjectName("CoreOptionInfoLabel")
        self.fm_psg_status_label.setWordWrap(True)
        self.fm_psg_status_label.setMinimumHeight(16)

        self.bsnes_dsp_cubic = ToggleSwitch("bsnes: Кубическая интерполяция DSP")
        self.bsnes_audio_info_label = QLabel()
        self.bsnes_audio_info_label.setObjectName("CoreOptionInfoLabel")
        self.bsnes_audio_info_label.setWordWrap(True)
        self.bsnes_audio_info_label.setMinimumHeight(16)

        self.audio_test = QPushButton("🔊 Тест звука")
        self.audio_test.setObjectName("AudioTestButton")
        # The Russian label was clipped by the old 102px fixed width.
        self.audio_test.setFixedWidth(100)
        self.audio_test.setFixedHeight(18)
        self.audio_test.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        # The gamepad cursor must be able to give Test Sound the same visible
        # focus indication as mouse hover; activation still uses clicked().
        self.audio_test.setFocusPolicy(Qt.StrongFocus)
        self.audio_test.clicked.connect(self.audio_test_requested.emit)

        form.addRow(self.sound)
        self.volume_label_text = QLabel("Громкость")
        self.volume_label_text.setObjectName("SettingFieldLabel")
        form.addRow(self.volume_label_text, vol)
        self.audio_rate_label = QLabel("Частота")
        self.audio_rate_label.setObjectName("SettingFieldLabel")
        form.addRow(self.audio_rate_label, self.audio_rate)
        form.addRow(self.audio_output_device_label, output_device_row_widget)
        self.latency = FixedPopupComboBox()
        self.latency.addItems(["Автоматически", "Низкая", "Средняя", "Высокая"])
        self.latency_label = QLabel("Аудиозадержка")
        self.latency_label.setObjectName("SettingFieldLabel")
        form.addRow(self.latency_label, self.latency)
        form.addRow(self.audio_buffer_sync)
        form.addRow(self.audio_video_sync)
        self.audio_buffer_size_label = QLabel("Размер буфера")
        self.audio_buffer_size_label.setObjectName("SettingFieldLabel")
        form.addRow(self.audio_buffer_size_label, self.audio_buffer_size)
        self.audio_channels_label = QLabel("Каналы")
        self.audio_channels_label.setObjectName("SettingFieldLabel")
        form.addRow(self.audio_channels_label, self.audio_channels)
        self.audio_stereo_separation_label_text = QLabel("Разделение стерео")
        self.audio_stereo_separation_label_text.setObjectName("SettingFieldLabel")
        form.addRow(self.audio_stereo_separation_label_text, sep)
        self.audio_filter_label = QLabel("Аудиофильтр")
        self.audio_filter_label.setObjectName("SettingFieldLabel")
        form.addRow(self.audio_filter_label, self.audio_filter)
        test_row = QHBoxLayout()
        test_row.setContentsMargins(0, 4, 0, 0)
        test_row.setSpacing(0)
        test_row.addWidget(self.audio_test, 0, Qt.AlignLeft)
        test_row.addStretch(1)
        form.addRow(test_row)

        content_lay.addWidget(self.audio_box, 0, Qt.AlignTop)

        # Native Genesis Plus GX mixer. Use the same transparent inline layout
        # as Nestopia so the section adds no extra card/fill to the Audio page.
        self.genesis_audio_box = QWidget()
        self.genesis_audio_box.setObjectName("GenesisCoreAudioInline")
        self.genesis_audio_box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        genesis_audio_form = QFormLayout(self.genesis_audio_box)
        genesis_audio_form.setContentsMargins(0, 0, 0, 0)
        genesis_audio_form.setVerticalSpacing(4)
        genesis_audio_form.setHorizontalSpacing(8)
        self.genesis_audio_filter_label = QLabel("Фильтр ядра")
        self.genesis_audio_filter_label.setObjectName("SettingFieldLabel")
        self.genesis_audio_filter = FixedPopupComboBox()
        self.genesis_audio_filter.addItem("Выключен", "disabled")
        self.genesis_audio_filter.addItem("Low-pass", "low-pass")
        self.genesis_audio_filter.addItem("Встроенный EQ", "EQ")
        genesis_audio_form.addRow(self.genesis_audio_filter_label, self.genesis_audio_filter)
        genesis_audio_form.addRow(self.audio_fm_psg_balance_label, self.audio_fm_psg_balance)
        self.genesis_ym2413_label = QLabel("Master System FM (YM2413)")
        self.genesis_ym2413_label.setObjectName("SettingFieldLabel")
        self.genesis_ym2413 = FixedPopupComboBox()
        for label, token in (("Авто", "auto"), ("Выключен", "disabled"), ("Включён", "enabled")):
            self.genesis_ym2413.addItem(label, token)
        self.genesis_ym2413_core_label = QLabel("Эмулятор YM2413")
        self.genesis_ym2413_core_label.setObjectName("SettingFieldLabel")
        self.genesis_ym2413_core = FixedPopupComboBox()
        self.genesis_ym2413_core.addItem("MAME", "mame")
        self.genesis_ym2413_core.addItem("Nuked", "nuked")
        self.genesis_ym2612_label = QLabel("Эмулятор FM Mega Drive (YM2612)")
        self.genesis_ym2612_label.setObjectName("SettingFieldLabel")
        self.genesis_ym2612 = FixedPopupComboBox()
        for label, token in (("Nuked — YM2612", "nuked (ym2612)"), ("Nuked — YM3438", "nuked (ym3438)"),
                             ("MAME — YM2612", "mame (ym2612)"), ("MAME — ASIC YM3438", "mame (asic ym3438)"),
                             ("MAME — Enhanced YM3438", "mame (enhanced ym3438)")):
            self.genesis_ym2612.addItem(label, token)
        genesis_audio_form.addRow(self.genesis_ym2413_label, self.genesis_ym2413)
        genesis_audio_form.addRow(self.genesis_ym2413_core_label, self.genesis_ym2413_core)
        genesis_audio_form.addRow(self.genesis_ym2612_label, self.genesis_ym2612)

        genesis_slider_specs = (
            ("genesis_psg_preamp", "PSG Preamp", range(0, 201, 5), 150),
            ("genesis_fm_preamp", "FM Preamp", range(0, 201, 5), 100),
            ("genesis_cdda_volume", "CD-DA Volume", range(0, 101, 5), 100),
            ("genesis_pcm_volume", "PCM Volume", range(0, 101, 5), 100),
            ("genesis_lowpass_range", "Low-pass cutoff", range(5, 96, 5), 60),
            ("genesis_audio_eq_low", "EQ Low", range(0, 101, 5), 100),
            ("genesis_audio_eq_mid", "EQ Mid", range(0, 101, 5), 100),
            ("genesis_audio_eq_high", "EQ High", range(0, 101, 5), 100),
        )
        self.genesis_audio_slider_labels = {}
        for attr, title, values, default in genesis_slider_specs:
            label = QLabel(title)
            label.setObjectName("SettingFieldLabel")
            slider = CoreOptionSlider(list(values), default)
            slider.setObjectName(attr)
            setattr(self, attr, slider)
            self.genesis_audio_slider_labels[attr] = label
            genesis_audio_form.addRow(label, slider)
        self.genesis_channel_box = QWidget()
        self.genesis_channel_box.setObjectName("GenesisChannelMixerBox")
        genesis_channel_grid = QGridLayout(self.genesis_channel_box)
        genesis_channel_grid.setContentsMargins(2, 2, 2, 2)
        genesis_channel_grid.setHorizontalSpacing(8)
        genesis_channel_grid.setVerticalSpacing(4)
        self.genesis_channel_sliders = {}
        self.genesis_channel_slider_labels = {}
        genesis_channel_specs = (
            [(f"genesis_psg_channel_{i}", f"PSG — канал {i}") for i in range(4)] +
            [(f"genesis_md_channel_{i}", f"Mega Drive FM — канал {i}") for i in range(6)] +
            [(f"genesis_sms_fm_channel_{i}", f"Master System FM — канал {i}") for i in range(9)]
        )
        for index, (key, title) in enumerate(genesis_channel_specs):
            cell = QWidget()
            cell_layout = QVBoxLayout(cell)
            cell_layout.setContentsMargins(2, 1, 2, 1)
            cell_layout.setSpacing(1)
            label = QLabel(title)
            label.setObjectName("SettingFieldLabel")
            label.setWordWrap(True)
            slider = CoreOptionSlider(list(range(0, 101, 10)), 100)
            slider.setObjectName(key)
            slider.setMinimumWidth(88)
            slider.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            self.genesis_channel_sliders[key] = slider
            self.genesis_channel_slider_labels[key] = label
            cell_layout.addWidget(label)
            cell_layout.addWidget(slider)
            genesis_channel_grid.addWidget(cell, index // 5, index % 5)
        for column in range(5):
            genesis_channel_grid.setColumnStretch(column, 1)
        (
            self.genesis_channel_foldout,
            self.genesis_channel_toggle,
            self.genesis_channel_category,
        ) = self._make_collapsible_advanced_section(
            "GenesisChannelMixerFoldout",
            "Расширенный поканальный микшер",
            "Advanced channel mixer",
            self.genesis_channel_box,
        )
        genesis_audio_form.addRow(self.genesis_channel_foldout)
        self.genesis_audio_info_label = self._make_nestopia_note(
            "Значения передаются в Genesis Plus GX как реальные Core Options; CD-DA и PCM важны для Sega CD.",
            "Values are sent as native Genesis Plus GX Core Options; CD-DA and PCM mainly affect Sega CD.",
        )
        genesis_audio_form.addRow(self.fm_psg_status_label)
        genesis_audio_form.addRow(self.genesis_audio_info_label)
        self.genesis_audio_section, self.genesis_audio_title, self.genesis_audio_category = self._make_core_settings_surface(
            "GenesisAdvancedMixerSection", "🔊 Аудио · Genesis Plus GX", "🔊 Audio · Genesis Plus GX", self.genesis_audio_box
        )

        # bsnes owns a separate DSP audio option; keep it out of the global frontend mixer.
        self.bsnes_audio_box = QWidget()
        self.bsnes_audio_box.setObjectName("BsnesCoreAudioInline")
        self.bsnes_audio_box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        bsnes_audio_form = QFormLayout(self.bsnes_audio_box)
        bsnes_audio_form.setContentsMargins(0, 0, 0, 0)
        bsnes_audio_form.setVerticalSpacing(4)
        bsnes_audio_form.setHorizontalSpacing(8)
        self.bsnes_dsp_fast = ToggleSwitch("DSP: быстрый режим")
        self.bsnes_dsp_echo_shadow = ToggleSwitch("DSP: Echo Shadow RAM (совместимость с ROM-хакками)")
        bsnes_audio_form.addRow(self.bsnes_dsp_fast)
        bsnes_audio_form.addRow(self.bsnes_dsp_cubic)
        bsnes_audio_form.addRow(self.bsnes_dsp_echo_shadow)
        bsnes_audio_form.addRow(self.bsnes_audio_info_label)
        self.bsnes_audio_section, self.bsnes_audio_title, self.bsnes_audio_category = self._make_core_settings_surface(
            "BsnesAdvancedAudioSection", "🔊 Аудио · bsnes", "🔊 Audio · bsnes", self.bsnes_audio_box
        )

        # Nestopia audio options use its documented discrete volume tokens
        # (0..100, including 85 and 95). The bridge explicitly enables the
        # advanced-option flag so these fields are recognized by this DLL.
        # Keep these controls inline with the existing Audio page; do not create
        # another titled QGroupBox/card, which would change the established UI.
        self.nestopia_audio_box = QWidget()
        self.nestopia_audio_box.setObjectName("NestopiaCoreAudioInline")
        self.nestopia_audio_box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        nestopia_audio_form = QFormLayout(self.nestopia_audio_box)
        nestopia_audio_form.setContentsMargins(0, 0, 0, 0)
        nestopia_audio_form.setVerticalSpacing(4)
        nestopia_audio_form.setHorizontalSpacing(8)
        self.nestopia_audio_filter = ToggleSwitch("Фильтр аналогового аудиовыхода")
        self.nestopia_audio_filter_note = self._make_nestopia_note("Для ядра Nestopia", "For the Nestopia core")
        self.nestopia_dmc_pop_reducer = ToggleSwitch("Уменьшать DMC Pop")
        self.nestopia_dmc_pop_note = self._make_nestopia_note("Для ядра Nestopia", "For the Nestopia core")
        nestopia_audio_form.addRow(self.nestopia_audio_filter)
        nestopia_audio_form.addRow(self.nestopia_audio_filter_note)
        nestopia_audio_form.addRow(self.nestopia_dmc_pop_reducer)
        nestopia_audio_form.addRow(self.nestopia_dmc_pop_note)
        self.nestopia_genie_distortion = ToggleSwitch("Имитировать искажение звука Game Genie")
        nestopia_audio_form.addRow(self.nestopia_genie_distortion)
        nestopia_channel_values = [0, 10, 20, 30, 40, 50, 60, 70, 80, 85, 90, 95, 100]
        self.nestopia_audio_slider_labels = {}
        self.nestopia_audio_sliders = {}
        nestopia_channel_specs = (
            ("nestopia_audio_vol_sq1", "Square 1"),
            ("nestopia_audio_vol_sq2", "Square 2"),
            ("nestopia_audio_vol_tri", "Triangle"),
            ("nestopia_audio_vol_noise", "Noise"),
            ("nestopia_audio_vol_dpcm", "DPCM"),
            ("nestopia_audio_vol_fds", "FDS"),
            ("nestopia_audio_vol_mmc5", "MMC5"),
            ("nestopia_audio_vol_vrc6", "VRC6"),
            ("nestopia_audio_vol_vrc7", "VRC7"),
            ("nestopia_audio_vol_n163", "Namco 163"),
            ("nestopia_audio_vol_s5b", "Sunsoft 5B"),
        )
        for setting_key, title in nestopia_channel_specs:
            label = QLabel(title)
            label.setObjectName("SettingFieldLabel")
            slider = CoreOptionSlider(nestopia_channel_values, 100)
            slider.setObjectName(setting_key)
            self.nestopia_audio_sliders[setting_key] = slider
            self.nestopia_audio_slider_labels[setting_key] = label
            nestopia_audio_form.addRow(label, slider)
        self.nestopia_audio_info_label = self._make_nestopia_note(
            "Громкость расширительных аудиочипов действует только в играх, которые их используют.",
            "Expansion-chip volumes only affect games that use the corresponding audio hardware.",
        )
        nestopia_audio_form.addRow(self.nestopia_audio_info_label)
        self.nestopia_audio_section, self.nestopia_audio_title, self.nestopia_audio_category = self._make_core_settings_surface(
            "NestopiaAdvancedAudioSection", "🔊 Аудио · Nestopia", "🔊 Audio · Nestopia", self.nestopia_audio_box
        )
        # mGBA's native low-pass filter is independent of the frontend audio filter.
        self.mgba_audio_box = QWidget()
        self.mgba_audio_box.setObjectName("MgbaAudioOptionsInline")
        self.mgba_audio_box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        mgba_audio_form = QFormLayout(self.mgba_audio_box)
        mgba_audio_form.setContentsMargins(0, 0, 0, 0)
        mgba_audio_form.setVerticalSpacing(4)
        mgba_audio_form.setHorizontalSpacing(8)
        self.mgba_audio_low_pass_filter = ToggleSwitch("Аудиофильтр mGBA")
        mgba_audio_form.addRow(self.mgba_audio_low_pass_filter)
        self.mgba_audio_low_pass_range_label = QLabel("Частота среза фильтра")
        self.mgba_audio_low_pass_range_label.setObjectName("SettingFieldLabel")
        self.mgba_audio_low_pass_range = FixedPopupComboBox()
        for value in range(5, 96, 5):
            self.mgba_audio_low_pass_range.addItem(str(value), value)
        mgba_audio_form.addRow(self.mgba_audio_low_pass_range_label, self.mgba_audio_low_pass_range)
        self.mgba_audio_note = self._make_nestopia_note(
            "Для ядра mGBA · низкочастотный фильтр самого ядра, не общий аудиофильтр приложения.",
            "For the mGBA core · this is the core's low-pass filter, separate from the frontend audio filter.",
        )
        mgba_audio_form.addRow(self.mgba_audio_note)
        self.mgba_audio_section, self.mgba_audio_title, self.mgba_audio_category = self._make_core_settings_surface(
            "MgbaAdvancedAudioSection", "🔊 Аудио · mGBA", "🔊 Audio · mGBA", self.mgba_audio_box
        )
        self.audio_core_cards_panel = self._make_core_settings_cards(
            "Audio", [("genesis", self.genesis_audio_section), ("bsnes", self.bsnes_audio_section),
                      ("nestopia", self.nestopia_audio_section), ("mgba", self.mgba_audio_section)]
        )
        content_lay.addWidget(self.audio_core_cards_panel, 0, Qt.AlignTop)
        content_lay.addStretch(1)
        scroll.setWidget(content)
        lay.addWidget(scroll, 1)
        return page

    def _systems_page(self):
        from gui.settings_panel import FixedPopupComboBox
        page, lay = self._page()
        page.setObjectName("SystemsSettingsPage")
        # Keep the added core-only controls usable on shorter windows without
        # changing the system form itself or the established navigation flow.
        scroll = QScrollArea()
        scroll.setObjectName("SystemsSettingsScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setFocusPolicy(Qt.NoFocus)
        scroll.verticalScrollBar().setFocusPolicy(Qt.NoFocus)
        scroll.horizontalScrollBar().setFocusPolicy(Qt.NoFocus)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        content = QWidget()
        content.setObjectName("SystemsSettingsContent")
        content_lay = QVBoxLayout(content)
        # Keep the filled settings card 7px inside the viewport so the page scrollbar
        # sits visually centered in the gutter rather than hugging the content edge.
        content_lay.setContentsMargins(0, 0, 7, 2)
        content_lay.setSpacing(6)
        self.systems_box = QGroupBox("⚙️ Системные")
        box = self.systems_box
        box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        form = QFormLayout(box)
        form.setContentsMargins(4, 4, 4, 4)
        form.setVerticalSpacing(5)
        form.setHorizontalSpacing(8)

        self.engine_label = QLabel("Движок")
        self.engine_label.setObjectName("SettingFieldLabel")
        self.engine_combo = FixedPopupComboBox()
        for label, key in zip(engine_display_items("RU"), ("auto", "genesis", "bsnes", "nestopia", "mgba")):
            self.engine_combo.addItem(label, key)
        form.addRow(self.engine_label, self.engine_combo)
        self.system_label = QLabel("Система")
        self.system_label.setObjectName("SettingFieldLabel")
        self.system_combo = FixedPopupComboBox()
        for spec in SYSTEMS:
            self.system_combo.addItem(spec.ru, spec.key)
        form.addRow(self.system_label, self.system_combo)
        self.engine_combo.currentIndexChanged.connect(self._engine_changed)
        self.system_combo.currentIndexChanged.connect(self._system_changed)

        self.region_label = QLabel("Регион / система")
        self.region_label.setObjectName("SettingFieldLabel")
        self.region_combo = FixedPopupComboBox()
        for value, label in region_choices_for_engine("genesis", "RU"):
            self.region_combo.addItem(label, value)
        form.addRow(self.region_label, self.region_combo)
        self.region_status_label = QLabel()
        self.region_status_label.setObjectName("CoreOptionInfoLabel")
        self.region_status_label.setWordWrap(True)
        form.addRow(self.region_status_label)

        self.bios_enabled = ToggleSwitch("Использовать BIOS / Boot ROM")
        self.bios_enabled.setObjectName("BiosToggleSwitch")
        self.bios_enabled.setFixedHeight(23)

        self.bios_folder_label = QLabel("Папка BIOS")
        self.bios_folder_label.setObjectName("SettingFieldLabel")
        self.bios_path_edit = QLineEdit()
        self.bios_path_edit.setObjectName("BiosPathEdit")
        self.bios_path_edit.setReadOnly(True)
        self.bios_path_edit.setFocusPolicy(Qt.NoFocus)
        self.bios_path_edit.setMinimumWidth(100)
        self.bios_path_edit.setPlaceholderText("bios")
        self.bios_folder_button = QPushButton("📁 Выбрать папку")
        self.bios_folder_button.setObjectName("BiosFolderButton")
        self.bios_folder_button.setFixedSize(PATH_BROWSE_BUTTON_WIDTH, 21)
        self.bios_reset_button = QPushButton("↺ По умолчанию")
        self.bios_reset_button.setObjectName("BiosResetButton")
        self.bios_reset_button.setFixedSize(PATH_DEFAULT_BUTTON_WIDTH, 21)
        self.bios_path_edit.setFixedHeight(21)
        bios_row = QHBoxLayout()
        bios_row.setContentsMargins(0, 0, 0, 0)
        bios_row.setSpacing(6)
        bios_row.addWidget(self.bios_path_edit, 1)
        bios_row.addWidget(self.bios_folder_button, 0)
        bios_row.addWidget(self.bios_reset_button, 0)
        self.bios_path_row = bios_row

        self.bios_status_label = QLabel("")
        self.bios_status_label.setObjectName("BiosStatusLabel")
        self.bios_status_label.setWordWrap(True)
        self.bios_folder_button.clicked.connect(self._choose_bios_folder)
        self.bios_reset_button.clicked.connect(self._reset_bios_folder)

        self.show_controller_status = ToggleSwitch("Показывать статус подключения геймпада")
        self.show_controller_status.setObjectName("SystemCheckBox")
        form.addRow(self.show_controller_status)

        self.show_fps = ToggleSwitch("Показывать FPS" if self.current_lang == "RU" else "Show FPS")
        self.show_fps.setObjectName("SystemCheckBox")
        form.addRow(self.show_fps)

        # Genesis Plus GX system / compatibility controls. The shared System,
        # Region and BIOS controls above remain the only source of truth.
        self.genesis_system_box = QWidget()
        self.genesis_system_box.setObjectName("GenesisSystemOptionsInline")
        self.genesis_system_box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        genesis_system_form = QFormLayout(self.genesis_system_box)
        genesis_system_form.setContentsMargins(0, 0, 0, 0)
        genesis_system_form.setVerticalSpacing(4)
        genesis_system_form.setHorizontalSpacing(8)
        self.genesis_system_bram_label = QLabel("Sega CD — внутренняя BRAM")
        self.genesis_system_bram_label.setObjectName("SettingFieldLabel")
        self.genesis_system_bram = FixedPopupComboBox()
        self.genesis_system_bram.addItem("Отдельно для каждой игры", "per game")
        self.genesis_system_bram.addItem("Общая для BIOS / региона", "per bios")
        self.genesis_cart_bram_label = QLabel("Sega CD — BRAM карты памяти")
        self.genesis_cart_bram_label.setObjectName("SettingFieldLabel")
        self.genesis_cart_bram = FixedPopupComboBox()
        self.genesis_cart_bram.addItem("Отдельно для каждой игры", "per game")
        self.genesis_cart_bram.addItem("Общая для карты", "per cart")
        self.genesis_cart_size_label = QLabel("Sega CD — размер BRAM-картриджа")
        self.genesis_cart_size_label.setObjectName("SettingFieldLabel")
        self.genesis_cart_size = FixedPopupComboBox()
        for label, token in (("Отключён", "disabled"), ("128 Кбит", "128k"), ("256 Кбит", "256k"),
                             ("512 Кбит", "512k"), ("1 Мбит", "1meg"), ("2 Мбит", "2meg"), ("4 Мбит", "4meg")):
            self.genesis_cart_size.addItem(label, token)
        self.genesis_cd_precache = ToggleSwitch("Sega CD — предварительная загрузка CD")
        self.genesis_lock_on_label = QLabel("Картридж Lock-On")
        self.genesis_lock_on_label.setObjectName("SettingFieldLabel")
        self.genesis_lock_on = FixedPopupComboBox()
        for label, token in (("Выключен", "disabled"), ("Game Genie", "game genie"),
                             ("Action Replay Pro", "action replay (pro)"), ("Sonic & Knuckles", "sonic & knuckles")):
            self.genesis_lock_on.addItem(label, token)
        self.genesis_overclock_label = QLabel("Частота CPU")
        self.genesis_overclock_label.setObjectName("SettingFieldLabel")
        self.genesis_overclock = FixedPopupComboBox()
        for value in range(100, 501, 25): self.genesis_overclock.addItem(f"{value}%", str(value))
        self.genesis_force_dtack = ToggleSwitch("Эмулировать аппаратные зависания (System Lock-ups)")
        self.genesis_addr_error = ToggleSwitch("Эмулировать исключение 68K Address Error")
        self.genesis_cd_latency = ToggleSwitch("Эмулировать задержку чтения Sega CD")
        self.genesis_enhanced_vscroll = ToggleSwitch("Улучшенная прокрутка по вертикали")
        self.genesis_vscroll_limit_label = QLabel("Порог улучшенной прокрутки")
        self.genesis_vscroll_limit_label.setObjectName("SettingFieldLabel")
        self.genesis_enhanced_vscroll_limit = FixedPopupComboBox()
        for value in range(2, 17): self.genesis_enhanced_vscroll_limit.addItem(str(value), str(value))
        self.genesis_gun_input_label = QLabel("Устройство светового пистолета")
        self.genesis_gun_input_label.setObjectName("SettingFieldLabel")
        self.genesis_gun_input = FixedPopupComboBox()
        self.genesis_gun_input.addItem("Световой пистолет", "lightgun")
        self.genesis_gun_input.addItem("Сенсорный экран", "touchscreen")
        self.genesis_invert_mouse = ToggleSwitch("Инвертировать вертикальную ось мыши Mega Drive")
        genesis_system_form.addRow(self.genesis_system_bram_label, self.genesis_system_bram)
        genesis_system_form.addRow(self.genesis_cart_bram_label, self.genesis_cart_bram)
        genesis_system_form.addRow(self.genesis_cart_size_label, self.genesis_cart_size)
        genesis_system_form.addRow(self.genesis_cd_precache)
        genesis_system_form.addRow(self.genesis_lock_on_label, self.genesis_lock_on)
        genesis_system_form.addRow(self.genesis_overclock_label, self.genesis_overclock)
        genesis_system_form.addRow(self.genesis_force_dtack)
        genesis_system_form.addRow(self.genesis_addr_error)
        genesis_system_form.addRow(self.genesis_cd_latency)
        genesis_system_form.addRow(self.genesis_enhanced_vscroll)
        genesis_system_form.addRow(self.genesis_vscroll_limit_label, self.genesis_enhanced_vscroll_limit)
        genesis_system_form.addRow(self.genesis_gun_input_label, self.genesis_gun_input)
        genesis_system_form.addRow(self.genesis_invert_mouse)
        self.genesis_system_note = self._make_nestopia_note(
            "Параметры оборудования и совместимости. Размер BRAM и CD Precache применяются при следующем запуске Sega CD; CD Precache поддерживает CHD.",
            "Hardware and compatibility options. BRAM size and CD Precache apply on the next Sega CD launch; CD Precache supports CHD only.",
        )
        genesis_system_form.addRow(self.genesis_system_note)
        self.genesis_system_section, self.genesis_system_title, self.genesis_system_category = self._make_core_settings_surface(
            "GenesisAdvancedSystemSection", "⚙️ Система · Genesis Plus GX", "⚙️ System · Genesis Plus GX", self.genesis_system_box
        )

        # bsnes system/performance controls; no per-core region or BIOS selector.
        self.bsnes_system_box = QWidget()
        self.bsnes_system_box.setObjectName("BsnesSystemOptionsInline")
        self.bsnes_system_box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        bsnes_system_form = QFormLayout(self.bsnes_system_box)
        bsnes_system_form.setContentsMargins(0, 0, 0, 0)
        bsnes_system_form.setVerticalSpacing(4)
        bsnes_system_form.setHorizontalSpacing(8)
        def _bsnes_percent_combo(attr, title, maximum):
            label = QLabel(title); label.setObjectName("SettingFieldLabel")
            combo = FixedPopupComboBox()
            for value in range(10, maximum + 1, 10): combo.addItem(f"{value}%", str(value))
            setattr(self, attr, combo)
            bsnes_system_form.addRow(label, combo)
            setattr(self, attr + "_label", label)
        _bsnes_percent_combo("bsnes_cpu_overclock", "CPU Overclock", 400)
        _bsnes_percent_combo("bsnes_sa1_overclock", "SA-1 Overclock", 400)
        _bsnes_percent_combo("bsnes_sfx_overclock", "SuperFX Overclock", 800)
        self.bsnes_cpu_fastmath = ToggleSwitch("CPU Fast Math")
        self.bsnes_hotfixes = ToggleSwitch("Hotfixes для совместимости игр")
        self.bsnes_entropy_label = QLabel("Состояние памяти при включении (Entropy)")
        self.bsnes_entropy_label.setObjectName("SettingFieldLabel")
        self.bsnes_entropy = FixedPopupComboBox()
        for label, token in (("Нет", "None"), ("Низкая", "Low"), ("Высокая", "High")):
            self.bsnes_entropy.addItem(label, token)
        self.bsnes_coprocessor_delayed_sync = ToggleSwitch("Сопроцессоры: быстрый режим")
        self.bsnes_coprocessor_prefer_hle = ToggleSwitch("Сопроцессоры: предпочитать HLE")
        self.bsnes_run_ahead_label = QLabel("Внутренний Run-Ahead")
        self.bsnes_run_ahead_label.setObjectName("SettingFieldLabel")
        self.bsnes_run_ahead = FixedPopupComboBox()
        self.bsnes_run_ahead.addItem("Выключен", "0")
        for value in range(1, 5): self.bsnes_run_ahead.addItem(f"{value} кадр(а)", str(value))
        bsnes_system_form.addRow(self.bsnes_cpu_fastmath)
        bsnes_system_form.addRow(self.bsnes_hotfixes)
        bsnes_system_form.addRow(self.bsnes_entropy_label, self.bsnes_entropy)
        bsnes_system_form.addRow(self.bsnes_coprocessor_delayed_sync)
        bsnes_system_form.addRow(self.bsnes_coprocessor_prefer_hle)
        bsnes_system_form.addRow(self.bsnes_run_ahead_label, self.bsnes_run_ahead)
        self.bsnes_touchscreen_lightgun = ToggleSwitch("Сенсорный экран как световой пистолет Super Scope")
        self.bsnes_touchscreen_lightgun_superscope_reverse = ToggleSwitch("Инвертировать курок Super Scope")
        bsnes_system_form.addRow(self.bsnes_touchscreen_lightgun)
        bsnes_system_form.addRow(self.bsnes_touchscreen_lightgun_superscope_reverse)
        self.bsnes_system_note = self._make_nestopia_note(
            "Сенсорный ввод Super Scope применяется только в играх с поддержкой Super Scope. Инверсия меняет направление срабатывания курка. Разгон и Run-Ahead увеличивают нагрузку; BIOS-файлы задаются в общем разделе BIOS.",
            "Super Scope touchscreen input applies only to games with Super Scope support; trigger reversal changes the firing direction. Overclocking and Run-Ahead increase CPU load. BIOS files remain in the shared BIOS section.",
        )
        bsnes_system_form.addRow(self.bsnes_system_note)
        self.bsnes_system_section, self.bsnes_system_title, self.bsnes_system_category = self._make_core_settings_surface(
            "BsnesAdvancedSystemSection", "⚙️ Система · bsnes", "⚙️ System · bsnes", self.bsnes_system_box
        )

        # Nestopia FDS controls are inline with the existing Systems list. Each
        # gets a small provenance note rather than a second titled section.
        self.nestopia_fds_auto_insert = ToggleSwitch("FDS: автозагрузка первой стороны")
        self.nestopia_fds_auto_note = self._make_nestopia_note("Для ядра Nestopia · FDS и BIOS disksys.rom", "For the Nestopia core · requires FDS and disksys.rom BIOS")
        self.nestopia_fds_format_label = QLabel("Формат сохранения FDS")
        self.nestopia_fds_format_label.setObjectName("SettingFieldLabel")
        self.nestopia_fds_savefile_format = FixedPopupComboBox()
        for token, ru_label, en_label in NESTOPIA_FDS_SAVE_CHOICES:
            self.nestopia_fds_savefile_format.addItem(ru_label if self.current_lang == "RU" else en_label, token)
        self.nestopia_fds_format_note = self._make_nestopia_note("Для ядра Nestopia", "For the Nestopia core")
        self.nestopia_system_box = QWidget()
        self.nestopia_system_box.setObjectName("NestopiaSystemOptionsInline")
        self.nestopia_system_box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        nestopia_system_form = QFormLayout(self.nestopia_system_box)
        nestopia_system_form.setContentsMargins(0, 0, 0, 0)
        nestopia_system_form.setVerticalSpacing(4)
        nestopia_system_form.setHorizontalSpacing(8)
        nestopia_system_form.addRow(self.nestopia_fds_auto_insert)
        nestopia_system_form.addRow(self.nestopia_fds_auto_note)
        nestopia_system_form.addRow(self.nestopia_fds_format_label, self.nestopia_fds_savefile_format)
        nestopia_system_form.addRow(self.nestopia_fds_format_note)
        self.nestopia_adapter_label = QLabel("Адаптер для 4 игроков")
        self.nestopia_adapter_label.setObjectName("SettingFieldLabel")
        self.nestopia_adapter = FixedPopupComboBox()
        self.nestopia_adapter.addItem("Автоопределение", "auto")
        self.nestopia_adapter.addItem("NES Four Score", "ntsc")
        self.nestopia_adapter.addItem("Famicom 4-Player Adapter", "famicom")
        self.nestopia_button_shift = ToggleSwitch("Повернуть кнопки A/B/X/Y по часовой стрелке")
        self.nestopia_turbo_pulse_label = QLabel("Скорость Turbo Pulse")
        self.nestopia_turbo_pulse_label.setObjectName("SettingFieldLabel")
        self.nestopia_turbo_pulse = FixedPopupComboBox()
        for value in range(1, 10): self.nestopia_turbo_pulse.addItem(str(value), str(value))
        self.nestopia_ram_power_state_label = QLabel("Начальное состояние RAM")
        self.nestopia_ram_power_state_label.setObjectName("SettingFieldLabel")
        self.nestopia_ram_power_state = FixedPopupComboBox()
        for label, token in (("Нули (0x00)", "0x00"), ("Единицы (0xFF)", "0xFF"), ("Случайное", "random")):
            self.nestopia_ram_power_state.addItem(label, token)
        nestopia_system_form.addRow(self.nestopia_adapter_label, self.nestopia_adapter)
        nestopia_system_form.addRow(self.nestopia_button_shift)
        nestopia_system_form.addRow(self.nestopia_turbo_pulse_label, self.nestopia_turbo_pulse)
        nestopia_system_form.addRow(self.nestopia_ram_power_state_label, self.nestopia_ram_power_state)
        self.nestopia_arkanoid_device_label = QLabel("Устройство Arkanoid Paddle")
        self.nestopia_arkanoid_device_label.setObjectName("SettingFieldLabel")
        self.nestopia_arkanoid_device = FixedPopupComboBox()
        self.nestopia_arkanoid_device.addItem("Мышь", "mouse")
        self.nestopia_arkanoid_device.addItem("Указатель", "pointer")
        self.nestopia_arkanoid_paddle_range_label = QLabel("Диапазон Arkanoid Paddle")
        self.nestopia_arkanoid_paddle_range_label.setObjectName("SettingFieldLabel")
        self.nestopia_arkanoid_paddle_range = FixedPopupComboBox()
        self.nestopia_arkanoid_paddle_range.addItem("Объединённый", "combined")
        self.nestopia_arkanoid_paddle_range.addItem("Arkanoid I", "arkanoidI")
        self.nestopia_arkanoid_paddle_range.addItem("Arkanoid II", "arkanoidII")
        self.nestopia_zapper_device_label = QLabel("Устройство Zapper")
        self.nestopia_zapper_device_label.setObjectName("SettingFieldLabel")
        self.nestopia_zapper_device = FixedPopupComboBox()
        self.nestopia_zapper_device.addItem("Световой пистолет", "lightgun")
        self.nestopia_zapper_device.addItem("Мышь", "mouse")
        self.nestopia_zapper_device.addItem("Указатель", "pointer")
        self.nestopia_show_crosshair = ToggleSwitch("Показывать прицел Zapper")
        nestopia_system_form.addRow(self.nestopia_arkanoid_device_label, self.nestopia_arkanoid_device)
        nestopia_system_form.addRow(self.nestopia_arkanoid_paddle_range_label, self.nestopia_arkanoid_paddle_range)
        nestopia_system_form.addRow(self.nestopia_zapper_device_label, self.nestopia_zapper_device)
        nestopia_system_form.addRow(self.nestopia_show_crosshair)
        self.nestopia_system_section, self.nestopia_system_title, self.nestopia_system_category = self._make_core_settings_surface(
            "NestopiaAdvancedSystemSection", "⚙️ Система · Nestopia", "⚙️ System · Nestopia", self.nestopia_system_box
        )

        # mGBA hardware/BIOS options: all tokens are passed through the existing
        # frontend core-options callback; no alternate launch path is introduced.
        self.mgba_gb_model_label = QLabel("Модель Game Boy")
        self.mgba_gb_model_label.setObjectName("SettingFieldLabel")
        self.mgba_gb_model = FixedPopupComboBox()
        for token, ru_label, en_label in (
            ("Autodetect", "Автоопределение", "Autodetect"),
            ("Game Boy", "Game Boy", "Game Boy"),
            ("Super Game Boy", "Super Game Boy", "Super Game Boy"),
            ("Game Boy Color", "Game Boy Color", "Game Boy Color"),
            ("Super Game Boy Color", "Super Game Boy Color", "Super Game Boy Color"),
            ("Game Boy Advance", "Game Boy Advance", "Game Boy Advance"),
        ):
            self.mgba_gb_model.addItem(ru_label if self.current_lang == "RU" else en_label, token)
        self.mgba_gb_model_note = self._make_nestopia_note("Для ядра mGBA · параметр модели GB/GBC", "For the mGBA core · GB/GBC model selection")
        self.mgba_hardware_box = QWidget()
        self.mgba_hardware_box.setObjectName("MgbaHardwareOptionsInline")
        self.mgba_hardware_box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        mgba_hardware_form = QFormLayout(self.mgba_hardware_box)
        mgba_hardware_form.setContentsMargins(0, 0, 0, 0)
        mgba_hardware_form.setVerticalSpacing(4)
        mgba_hardware_form.setHorizontalSpacing(8)
        mgba_hardware_form.addRow(self.mgba_gb_model_label, self.mgba_gb_model)
        mgba_hardware_form.addRow(self.mgba_gb_model_note)
        self.mgba_sgb_borders = ToggleSwitch("Показывать рамку Super Game Boy")
        self.mgba_sgb_borders_note = self._make_nestopia_note("Для ядра mGBA · при модели Super Game Boy", "For the mGBA core · when Super Game Boy model is selected")
        self.mgba_skip_bios_intro = ToggleSwitch("Пропускать заставку BIOS")
        self.mgba_skip_bios_intro_note = self._make_nestopia_note("Для ядра mGBA · BIOS должен быть включён и найден", "For the mGBA core · requires BIOS enabled and available")
        mgba_hardware_form.addRow(self.mgba_sgb_borders)
        mgba_hardware_form.addRow(self.mgba_sgb_borders_note)
        mgba_hardware_form.addRow(self.mgba_skip_bios_intro)
        mgba_hardware_form.addRow(self.mgba_skip_bios_intro_note)

        # Performance, cartridge sensors and controller features are native mGBA
        # options. Values are stored in the app profile and staged before game load.
        self.mgba_system_box = QWidget()
        self.mgba_system_box.setObjectName("MgbaSystemOptionsInline")
        self.mgba_system_box.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        mgba_system_form = QFormLayout(self.mgba_system_box)
        mgba_system_form.setContentsMargins(0, 0, 0, 0)
        mgba_system_form.setVerticalSpacing(4)
        mgba_system_form.setHorizontalSpacing(8)
        self.mgba_idle_optimization_label = QLabel("Оптимизация циклов простоя")
        self.mgba_idle_optimization_label.setObjectName("SettingFieldLabel")
        self.mgba_idle_optimization = FixedPopupComboBox()
        for token in ("Remove Known", "Detect and Remove", "Don't Remove"):
            self.mgba_idle_optimization.addItem(token, token)
        mgba_system_form.addRow(self.mgba_idle_optimization_label, self.mgba_idle_optimization)
        self.mgba_frameskip_label = QLabel("Пропуск кадров")
        self.mgba_frameskip_label.setObjectName("SettingFieldLabel")
        self.mgba_frameskip = FixedPopupComboBox()
        for label, token in (
            ("Выключен", "disabled"), ("Авто", "auto"),
            ("Авто по порогу", "auto_threshold"), ("Фиксированный интервал", "fixed_interval"),
        ):
            self.mgba_frameskip.addItem(label, token)
        mgba_system_form.addRow(self.mgba_frameskip_label, self.mgba_frameskip)
        self.mgba_frameskip_threshold_label = QLabel("Порог Frameskip (%)")
        self.mgba_frameskip_threshold_label.setObjectName("SettingFieldLabel")
        self.mgba_frameskip_threshold = FixedPopupComboBox()
        for value in range(15, 61, 3):
            self.mgba_frameskip_threshold.addItem(f"{value}%", value)
        mgba_system_form.addRow(self.mgba_frameskip_threshold_label, self.mgba_frameskip_threshold)
        self.mgba_frameskip_interval_label = QLabel("Интервал Frameskip")
        self.mgba_frameskip_interval_label.setObjectName("SettingFieldLabel")
        self.mgba_frameskip_interval = FixedPopupComboBox()
        for value in range(0, 11):
            self.mgba_frameskip_interval.addItem(str(value), value)
        mgba_system_form.addRow(self.mgba_frameskip_interval_label, self.mgba_frameskip_interval)
        self.mgba_solar_sensor_label = QLabel("Уровень солнечного датчика")
        self.mgba_solar_sensor_label.setObjectName("SettingFieldLabel")
        self.mgba_solar_sensor_level = FixedPopupComboBox()
        for value in range(0, 11):
            self.mgba_solar_sensor_level.addItem(str(value), value)
        mgba_system_form.addRow(self.mgba_solar_sensor_label, self.mgba_solar_sensor_level)
        self.mgba_force_gbp = ToggleSwitch("Эмуляция Game Boy Player Rumble")
        mgba_system_form.addRow(self.mgba_force_gbp)
        self.mgba_allow_opposing_directions = ToggleSwitch("Разрешить противоположные направления одновременно")
        mgba_system_form.addRow(self.mgba_allow_opposing_directions)
        self.mgba_system_note = self._make_nestopia_note(
            "Frameskip Auto использует обратную связь аудиобуфера. Солнечный датчик задаётся вручную (0–10). Game Boy Player Rumble применяется при следующем запуске игры и требует включённой вибрации контроллера в разделе «Управление» и совместимой игры/геймпада.",
            "Auto frameskip uses audio-buffer feedback. Solar Sensor is set manually (0–10). Game Boy Player Rumble applies on the next game launch and requires controller rumble enabled in Controls plus a compatible game/controller.",
        )
        mgba_system_form.addRow(self.mgba_system_note)
        self.mgba_system_content = QWidget()
        self.mgba_system_content.setObjectName("MgbaSystemFoldoutContent")
        mgba_system_content_layout = QVBoxLayout(self.mgba_system_content)
        mgba_system_content_layout.setContentsMargins(0, 0, 0, 0)
        mgba_system_content_layout.setSpacing(6)
        mgba_system_content_layout.addWidget(self.mgba_hardware_box, 0, Qt.AlignTop)
        mgba_system_content_layout.addWidget(self.mgba_system_box, 0, Qt.AlignTop)
        self.mgba_system_section, self.mgba_system_title, self.mgba_system_category = self._make_core_settings_surface(
            "MgbaAdvancedSystemSection", "⚙️ Система · mGBA", "⚙️ System · mGBA", self.mgba_system_content
        )
        content_lay.addWidget(box, 0, Qt.AlignTop)
        self.systems_core_cards_panel = self._make_core_settings_cards(
            "Systems", [("genesis", self.genesis_system_section), ("bsnes", self.bsnes_system_section),
                         ("nestopia", self.nestopia_system_section), ("mgba", self.mgba_system_section)]
        )
        content_lay.addWidget(self.systems_core_cards_panel, 0, Qt.AlignTop)
        # Cheat profiles are system-managed data (per ROM) and therefore live
        # in Systems settings, not on or in place of the existing Game tab.
        self.system_cheats_box = QGroupBox(
            "🧩 Читы и база кодов" if self.current_lang == "RU" else "🧩 Cheats and code library"
        )
        self.system_cheats_box.setObjectName("SystemCheatsSettingsGroup")
        system_cheats_layout = QVBoxLayout(self.system_cheats_box)
        system_cheats_layout.setContentsMargins(10, 12, 10, 10)
        system_cheats_layout.setSpacing(6)
        self.system_cheats_status = QLabel()
        self.system_cheats_status.setObjectName("SystemCheatsStatusLabel")
        self.system_cheats_status.setWordWrap(True)
        system_cheats_layout.addWidget(self.system_cheats_status)
        self.system_cheats_info = QLabel(
            "Коды хранятся отдельно для каждой игры. Можно импортировать и экспортировать Libretro .cht, добавлять коды вручную и включать их для текущей игры."
            if self.current_lang == "RU" else
            "Codes are stored separately per game. Import or export Libretro .cht files, add codes manually, and enable them for the current game."
        )
        self.system_cheats_info.setObjectName("SystemCheatsInfoLabel")
        self.system_cheats_info.setWordWrap(True)
        system_cheats_layout.addWidget(self.system_cheats_info)
        self.system_cheats_button = QPushButton(
            "🧩 Открыть менеджер читов" if self.current_lang == "RU" else "🧩 Open cheat manager"
        )
        self.system_cheats_button.setObjectName("SystemCheatsSettingsButton")
        self.system_cheats_button.setFixedHeight(19)
        self.system_cheats_button.setCursor(Qt.PointingHandCursor)
        self.system_cheats_button.clicked.connect(self._open_system_cheats)
        system_cheats_layout.addWidget(self.system_cheats_button, 0, Qt.AlignLeft)
        content_lay.addWidget(self.system_cheats_box, 0, Qt.AlignTop)

        # Keep Paths and Storage as the final Systems subsection, below the
        # system-managed cheat library and all per-core settings.
        content_lay.addWidget(self._paths_section(), 0, Qt.AlignTop)

        content_lay.addStretch(1)
        scroll.setWidget(content)
        lay.addWidget(scroll, 1)
        return page

    def _controls_page(self):
        from gui.settings_panel import FixedPopupComboBox
        page, lay = self._page()
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setFocusPolicy(Qt.NoFocus)
        scroll.verticalScrollBar().setFocusPolicy(Qt.NoFocus)
        scroll.horizontalScrollBar().setFocusPolicy(Qt.NoFocus)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        content = QWidget(); content.setObjectName("ControlsContent")
        content_lay = QVBoxLayout(content); content_lay.setContentsMargins(2, 2, 7, 2); content_lay.setSpacing(6)
        self.control_boxes = {}
        self.control_widgets = {}
        self.control_action_labels = {}
        self.controller_widgets = {}
        self.controller_boxes = {}
        self.controller_action_labels = {}
        self.controller_profile_info_labels = []
        self.unified_control_header_labels = []
        self.controller_capture_target = None
        self._gamepad_cursor_overlay = GamepadCursorOverlay(self)

        # Общие настройки аналоговых стиков. Оба параметра применяются к P1/P2.
        self.stick_box = QGroupBox("🎮 Настройки стиков")
        stick_box = self.stick_box
        stick_box.setObjectName("StickSettingsGroup")
        stick_form = QFormLayout(stick_box)
        stick_form.setContentsMargins(10, 10, 10, 8)
        stick_form.setHorizontalSpacing(10)
        stick_form.setVerticalSpacing(6)

        self.stick_deadzone = StickSettingsSlider(Qt.Horizontal)
        self.stick_deadzone.setObjectName("StickDeadzoneSlider")
        self.stick_deadzone.setRange(0, 32768)
        self.stick_deadzone.setSingleStep(1024)
        self.stick_deadzone.setPageStep(2048)
        self.stick_deadzone.setFixedHeight(12)
        self.stick_deadzone_label = QLabel(); self.stick_deadzone_label.setObjectName("StickSettingValue")
        self.stick_deadzone_label.setMinimumWidth(92); self.stick_deadzone_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.stick_deadzone.valueChanged.connect(lambda v: self.stick_deadzone_label.setText(f"{int(v)} · {(int(v) * 100 + 16384) // 32768}%"))
        dead_row = QHBoxLayout(); dead_row.setContentsMargins(0, 0, 0, 0); dead_row.setSpacing(8)
        dead_row.addWidget(self.stick_deadzone, 1); dead_row.addWidget(self.stick_deadzone_label, 0)
        self.stick_deadzone_label.setText(f"{self.stick_deadzone.value()} · {(self.stick_deadzone.value() * 100 + 16384) // 32768}%")
        self.stick_deadzone_title = QLabel("Мёртвая зона"); self.stick_deadzone_title.setObjectName("SettingFieldLabel")
        stick_form.addRow(self.stick_deadzone_title, dead_row)

        self.stick_sensitivity = StickSettingsSlider(Qt.Horizontal)
        self.stick_sensitivity.setObjectName("StickSensitivitySlider")
        self.stick_sensitivity.setRange(50, 200); self.stick_sensitivity.setSingleStep(5); self.stick_sensitivity.setPageStep(25); self.stick_sensitivity.setFixedHeight(12)
        self.stick_sensitivity_label = QLabel(); self.stick_sensitivity_label.setObjectName("StickSettingValue")
        self.stick_sensitivity_label.setMinimumWidth(92); self.stick_sensitivity_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.stick_sensitivity.valueChanged.connect(lambda v: self.stick_sensitivity_label.setText(f"{int(v)}%"))
        sens_row = QHBoxLayout(); sens_row.setContentsMargins(0, 0, 0, 0); sens_row.setSpacing(8)
        sens_row.addWidget(self.stick_sensitivity, 1); sens_row.addWidget(self.stick_sensitivity_label, 0)
        self.stick_sensitivity_label.setText(f"{self.stick_sensitivity.value()}%")
        self.stick_sensitivity_title = QLabel("Чувствительность"); self.stick_sensitivity_title.setObjectName("SettingFieldLabel")
        stick_form.addRow(self.stick_sensitivity_title, sens_row)

        self.stick_info_label = QLabel("Мёртвая зона выше — нужно сильнее отклонить стик. Чувствительность выше 100% снижает порог срабатывания; ниже 100% повышает. Применяется к обоим игрокам.")
        self.stick_info_label.setObjectName("StickSettingInfo"); self.stick_info_label.setWordWrap(True)
        stick_form.addRow(self.stick_info_label)
        content_lay.addWidget(stick_box)

        # Haptics use the project's custom toggle and the same compact slider
        # geometry as the stick controls. New installs keep rumble disabled.
        self.rumble_box = QGroupBox("📳 Виброотклик геймпада")
        self.rumble_box.setObjectName("RumbleSettingsGroup")
        rumble_form = QFormLayout(self.rumble_box)
        rumble_form.setContentsMargins(10, 10, 10, 8)
        rumble_form.setHorizontalSpacing(10)
        rumble_form.setVerticalSpacing(6)
        self.rumble_enabled = ToggleSwitch("Виброотклик")
        self.rumble_enabled.setObjectName("ToggleSwitch")
        self.rumble_enabled.setChecked(False)
        rumble_form.addRow(self.rumble_enabled)

        def add_rumble_slider(attr, object_name, title_ru, title_en, low, high, value, step, page_step, value_kind):
            slider = StickSettingsSlider(Qt.Horizontal)
            slider.setObjectName(object_name)
            slider.setRange(low, high)
            slider.setSingleStep(step)
            slider.setPageStep(page_step)
            slider.setFixedHeight(12)
            value_label = QLabel()
            value_label.setObjectName("StickSettingValue")
            value_label.setMinimumWidth(92)
            value_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            def display(number):
                number = int(number)
                if value_kind == "percent":
                    return f"{number}%"
                if self.current_lang == "RU":
                    return f"{number} мс"
                return f"{number} ms"
            slider.setValue(value)
            value_label.setText(display(value))
            slider.valueChanged.connect(lambda number, label=value_label, fmt=display: label.setText(fmt(number)))
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(8)
            row.addWidget(slider, 1)
            row.addWidget(value_label, 0)
            title = QLabel(title_ru if self.current_lang == "RU" else title_en)
            title.setObjectName("SettingFieldLabel")
            rumble_form.addRow(title, row)
            setattr(self, attr, slider)
            setattr(self, attr + "_label", value_label)
            setattr(self, attr + "_title", title)

        add_rumble_slider("rumble_strength", "RumbleStrengthSlider", "Сила вибрации", "Vibration strength", 10, 100, 80, 5, 10, "percent")
        add_rumble_slider("rumble_duration", "RumbleDurationSlider", "Длительность отклика", "Feedback duration", 40, 500, 180, 10, 50, "ms")

        self.rumble_info_label = QLabel(
            "По умолчанию вибрация отключена. Сила задаёт мощность моторов, длительность — время импульса."
            if self.current_lang == "RU" else
            "Rumble is disabled by default. Strength controls motor power; duration controls pulse length."
        )
        self.rumble_info_label.setObjectName("StickSettingInfo")
        self.rumble_info_label.setWordWrap(True)
        rumble_form.addRow(self.rumble_info_label)
        content_lay.addWidget(self.rumble_box)

        # Libretro peripheral selection belongs with the other control/input
        # settings, not in the pause menu. Device assignments are persisted per
        # core by MainWindowLibretroToolsMixin.
        self.libretro_input_devices_box = QGroupBox(
            "🕹️ Дополнительные устройства ввода" if self.current_lang == "RU" else "🕹️ Additional input devices"
        )
        self.libretro_input_devices_box.setObjectName("LibretroInputDevicesSettingsGroup")
        input_devices_layout = QVBoxLayout(self.libretro_input_devices_box)
        input_devices_layout.setContentsMargins(10, 12, 10, 8)
        input_devices_layout.setSpacing(6)
        self.libretro_input_devices_status = QLabel()
        self.libretro_input_devices_status.setObjectName("LibretroInputDevicesStatusLabel")
        self.libretro_input_devices_status.setWordWrap(True)
        input_devices_layout.addWidget(self.libretro_input_devices_status)
        self.libretro_input_devices_info = QLabel(
            "Выбор дополнительных устройств для Игрока 1 и Игрока 2. Профиль сохраняется отдельно для каждого ядра."
            if self.current_lang == "RU" else
            "Choose additional devices for Player 1 and Player 2. Profiles are saved separately for each core."
        )
        self.libretro_input_devices_info.setObjectName("LibretroInputDevicesInfoLabel")
        self.libretro_input_devices_info.setWordWrap(True)
        input_devices_layout.addWidget(self.libretro_input_devices_info)
        self.libretro_input_devices_button = QPushButton(
            "🕹️ Настроить устройства ввода" if self.current_lang == "RU" else "🕹️ Configure input devices"
        )
        self.libretro_input_devices_button.setObjectName("LibretroInputDevicesSettingsButton")
        self.libretro_input_devices_button.setFixedHeight(19)
        self.libretro_input_devices_button.setCursor(Qt.PointingHandCursor)
        self.libretro_input_devices_button.clicked.connect(self._open_libretro_input_devices)
        input_devices_layout.addWidget(self.libretro_input_devices_button, 0, Qt.AlignLeft)
        keyboard_keys = ["UP", "DOWN", "LEFT", "RIGHT", "A", "B", "C", "X", "Y", "Z", "L", "R", "SELECT", "START", "MODE"]
        # Keyboard bindings remain unchanged. Gamepad cells load the
        # independently persisted Genesis, NES, or SNES profile.
        controller_keys = {"UP", "DOWN", "LEFT", "RIGHT", "A", "B", "C", "X", "Y", "Z", "L", "R", "SELECT", "START", "MODE"}
        all_keys = keyboard_keys
        for player in (1, 2):
            box = QGroupBox(f"Игрок {player}")
            box.setObjectName("ControllerGroup")
            form = QFormLayout(box); form.setContentsMargins(8, 12, 8, 8); form.setHorizontalSpacing(10); form.setVerticalSpacing(4)
            self.control_boxes[player] = box
            self.controller_boxes[player] = box

            action_header = QLabel("Действие"); keyboard_header = QLabel("Клавиатура"); gamepad_header = QLabel("Геймпад")
            for header in (action_header, keyboard_header, gamepad_header): header.setObjectName("ControlHeader")
            self.unified_control_header_labels.append((action_header, keyboard_header, gamepad_header))
            form.setWidget(0, QFormLayout.LabelRole, action_header)
            # Mirror the three horizontal tracks used by each binding row:
            # keyboard column, gamepad column, then the trailing spacer.
            # Each heading remains a fixed-width label anchored to its
            # column start, so fullscreen expansion cannot leave "Gamepad"
            # stranded beside "Keyboard" while the actual controls spread out.
            keyboard_header.setFixedWidth(206); keyboard_header.setAlignment(Qt.AlignCenter)
            gamepad_header.setFixedWidth(206); gamepad_header.setAlignment(Qt.AlignCenter)
            header_row = QWidget(); header_lay = QHBoxLayout(header_row)
            header_lay.setContentsMargins(0, 0, 0, 0); header_lay.setSpacing(10)

            keyboard_header_column = QWidget()
            keyboard_header_column_lay = QHBoxLayout(keyboard_header_column)
            keyboard_header_column_lay.setContentsMargins(0, 0, 0, 0)
            keyboard_header_column_lay.setSpacing(0)
            keyboard_header_column_lay.addWidget(keyboard_header, 0, Qt.AlignLeft | Qt.AlignVCenter)
            keyboard_header_column_lay.addStretch(1)

            gamepad_header_column = QWidget()
            gamepad_header_column_lay = QHBoxLayout(gamepad_header_column)
            gamepad_header_column_lay.setContentsMargins(0, 0, 0, 0)
            gamepad_header_column_lay.setSpacing(0)
            gamepad_header_column_lay.addWidget(gamepad_header, 0, Qt.AlignLeft | Qt.AlignVCenter)
            gamepad_header_column_lay.addStretch(1)

            header_lay.addWidget(keyboard_header_column, 1)
            header_lay.addWidget(gamepad_header_column, 1)
            header_lay.addStretch(1)
            form.setWidget(0, QFormLayout.FieldRole, header_row)

            profile_info = QLabel("")
            profile_info.setObjectName("SettingHint"); profile_info.setWordWrap(True)
            self.controller_profile_info_labels.append(profile_info)
            form.setWidget(1, QFormLayout.LabelRole, QLabel("")); form.setWidget(1, QFormLayout.FieldRole, profile_info)

            for row_index, key in enumerate(all_keys, start=2):
                action = QLabel(key); action.setObjectName("ControlAction"); action.setMinimumWidth(74)
                self.control_action_labels[(player, key)] = action
                self.controller_action_labels[(player, key)] = action

                key_edit = QLineEdit(); key_edit.setReadOnly(True); key_edit.setObjectName("KeyCap"); key_edit.setAlignment(Qt.AlignCenter)
                key_edit.setMinimumWidth(96); key_edit.setFixedWidth(96); key_edit.setFocusPolicy(Qt.NoFocus)
                key_btn = QPushButton("Переназначить"); key_btn.setObjectName("RemapButton"); key_btn.setMinimumWidth(104); key_btn.setFixedWidth(104); key_btn.setCursor(Qt.PointingHandCursor)
                key_btn.clicked.connect(lambda _, p=player, k=key, e=key_edit, b=key_btn: self._begin_capture(p, k, e, b))
                key_row = QWidget(); key_lay = QHBoxLayout(key_row); key_lay.setContentsMargins(0, 0, 0, 0); key_lay.setSpacing(6)
                key_lay.addWidget(key_edit, 0, Qt.AlignLeft | Qt.AlignVCenter); key_lay.addWidget(key_btn, 0, Qt.AlignLeft | Qt.AlignVCenter)

                pad_edit = QLineEdit(); pad_edit.setReadOnly(True); pad_edit.setObjectName("ControllerCap"); pad_edit.setAlignment(Qt.AlignCenter)
                pad_edit.setMinimumWidth(96); pad_edit.setFixedWidth(96); pad_edit.setFocusPolicy(Qt.NoFocus)
                pad_btn = QPushButton("Переназначить"); pad_btn.setObjectName("RemapButton"); pad_btn.setMinimumWidth(104); pad_btn.setFixedWidth(104); pad_btn.setCursor(Qt.PointingHandCursor)
                pad_btn.clicked.connect(lambda _, p=player, k=key, e=pad_edit, b=pad_btn: self._begin_controller_capture(p, k, e, b))
                if key not in controller_keys:
                    pad_edit.setText("—"); pad_edit.setEnabled(False); pad_btn.setEnabled(False)
                pad_row = QWidget(); pad_lay = QHBoxLayout(pad_row); pad_lay.setContentsMargins(0, 0, 0, 0); pad_lay.setSpacing(6)
                pad_lay.addWidget(pad_edit, 0, Qt.AlignLeft | Qt.AlignVCenter); pad_lay.addWidget(pad_btn, 0, Qt.AlignLeft | Qt.AlignVCenter)

                row = QWidget(); row_lay = QHBoxLayout(row); row_lay.setContentsMargins(0, 0, 0, 0); row_lay.setSpacing(10)
                row_lay.addWidget(key_row, 1); row_lay.addWidget(pad_row, 1); row_lay.addStretch(1)
                form.setWidget(row_index, QFormLayout.LabelRole, action)
                form.setWidget(row_index, QFormLayout.FieldRole, row)
                self.control_widgets[(player, key)] = (key_edit, key_btn)
                self.controller_widgets[(player, key)] = (pad_edit, pad_btn)

            content_lay.addWidget(box)
        # Keep advanced peripheral assignment at the very end of Controls.
        content_lay.addWidget(self.libretro_input_devices_box)
        content_lay.addStretch()
        scroll.setWidget(content); lay.addWidget(scroll)
        return page

    def _open_libretro_input_devices(self):
        host = self.window()
        opener = getattr(host, "open_libretro_input_devices", None)
        if callable(opener):
            opener()

    def _open_system_cheats(self):
        host = self.window()
        opener = getattr(host, "open_libretro_cheats", None)
        if callable(opener):
            opener()

    def _paths_section(self):
        """Создать раскрываемый подраздел системных путей проекта."""
        content = QWidget()
        content.setObjectName("PathsSettingsSectionContent")
        content.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        content_lay = QVBoxLayout(content)
        content_lay.setContentsMargins(0, 3, 0, 0)
        content_lay.setSpacing(4)
        # Геометрия формы и размеры строк восстановлены по V1.1.6.
        # Все BIOS (включая Game Boy / Game Boy Color / Super Game Boy)
        # используют одну общую папку и общий сканер BIOS.
        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setVerticalSpacing(4)
        form.setHorizontalSpacing(8)

        form.addRow(self.bios_enabled)
        form.addRow(self.bios_folder_label, self.bios_path_row)
        form.addRow("", self.bios_status_label)

        self.path_edits = {}
        self.path_labels = {}
        self.path_browse_buttons = {}
        self.path_reset_buttons = {}
        # Каталоги ROM по-прежнему настраиваются в разделе «Библиотека».
        labels = [
            ("saves", "Внутриигровые сохранения"),
            ("states", "Состояния игры"),
            ("config", "Настройки"),
            ("shaders", "Шейдеры"),
        ]
        for key, title in labels:
            edit = QLineEdit()
            edit.setObjectName("PathEdit_" + key)
            edit.setFixedHeight(21)
            edit.setMinimumWidth(100)
            browse = QPushButton("📁 Выбрать папку")
            browse.setObjectName("PathBrowse_" + key)
            browse.setFixedSize(PATH_BROWSE_BUTTON_WIDTH, 21)
            browse.setCursor(Qt.PointingHandCursor)
            browse.clicked.connect(lambda _, k=key: self._browse_path(k))
            reset = QPushButton("↺ По умолчанию")
            reset.setObjectName("PathReset_" + key)
            reset.setFixedSize(PATH_DEFAULT_BUTTON_WIDTH, 21)
            reset.setCursor(Qt.PointingHandCursor)
            reset.clicked.connect(lambda _, k=key: self._reset_path(k))
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(6)
            row.addWidget(edit, 1)
            row.addWidget(browse, 0)
            row.addWidget(reset, 0)
            label = QLabel(title)
            label.setObjectName("SettingFieldLabel")
            self.path_labels[key] = label
            self.path_edits[key] = edit
            self.path_browse_buttons[key] = browse
            self.path_reset_buttons[key] = reset
            form.addRow(label, row)
        content_lay.addLayout(form)

        self.paths_help_label = QLabel(
            "В общей папке BIOS размещаются прошивки Sega, NES/FDS, Game Boy, Game Boy Color, Super Game Boy и Game Boy Advance. Их наличие определяется автоматически. Папки ROM настраиваются в разделе «Библиотека»."
        )
        self.paths_help_label.setWordWrap(True)
        self.paths_help_label.setObjectName("PathsHelpLabel")
        content_lay.addWidget(self.paths_help_label, 0, Qt.AlignTop)
        section, title, category = self._make_collapsible_advanced_section(
            "SystemPathsSection", "📁 Пути и хранилище", "📁 Paths and storage", content
        )
        self.paths_section = section
        self.paths_section_content = content
        self.paths_section_title = title
        self.paths_section_category = category
        return section

