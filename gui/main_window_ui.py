"""MainWindow widget tree construction, kept separate from app coordination."""

import os
from pathlib import Path

from PyQt5.QtCore import QEasingCurve, QPropertyAnimation, QTimer, Qt
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import (
    QFrame, QGraphicsOpacityEffect, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QPushButton, QScrollArea, QSizePolicy, QStackedWidget,
    QVBoxLayout, QWidget,
)

from core_catalog import ALL_CONTENT_EXTENSIONS
from gui.main_window_library import (
    LibraryFoldersDropList, LibraryGameDelegate, LibraryGamesDropList,
)
from gui.main_window_saves import SAVE_SLOT_COUNT
from gui.settings_panel import FixedPopupComboBox, SettingsPanel
from gui.status_bar import StatusBar
from gui.ui_metrics import CARD_ROW_HEIGHT_FULLSCREEN


class MainWindowUIMixin:
    def init_ui(self):
        main_layout, body_widget, body_layout, right_container, right_layout = self._build_window_chrome()

        game_page = self._build_game_page()

        library_page = self._build_library_page()

        saves_page = self._build_saves_page()

        settings_page = self._build_settings_page()

        about_page = self._build_about_page()

        for page in (game_page, library_page, saves_page, settings_page, about_page): self.pages.addWidget(page)
        self.status_bar = StatusBar()
        # Immersive fullscreen reuses the exact controller/FPS QLabel instances
        # from StatusBar. Player 1 stays pinned left; Player 2 and FPS stay right.
        self.fullscreen_badge_overlay = QWidget(self.screen_label)
        self.fullscreen_badge_overlay.setObjectName("FullscreenStatusBadges")
        self.fullscreen_badge_overlay.setAttribute(Qt.WA_TranslucentBackground, True)
        self.fullscreen_badge_overlay.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.fullscreen_badge_overlay.setFocusPolicy(Qt.NoFocus)
        self.fullscreen_badge_overlay.setStyleSheet("QWidget#FullscreenStatusBadges { background: transparent; }")
        self.fullscreen_badge_overlay_layout = QHBoxLayout(self.fullscreen_badge_overlay)
        # Pin both controller indicators to the same top row as FPS. They must
        # not be vertically centered against the three-line performance HUD.
        self.fullscreen_badge_overlay_layout.setContentsMargins(12, 5, 12, 0)
        self.fullscreen_badge_overlay_layout.setSpacing(8)
        self.fullscreen_badge_overlay.hide()
        # Compatibility handle for fullscreen show/hide; all status messages are
        # published through set_status() instead of QLabel.setText().
        self.status_label = self.status_bar
        right_layout.addWidget(self.pages, 1)
        right_layout.addWidget(self.status_bar, 0)
        self._toast_label = QLabel(self)
        self._toast_label.setObjectName("BlackBoxToast")
        self._toast_label.setAlignment(Qt.AlignCenter)
        self._toast_label.setWordWrap(True)
        self._toast_label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._toast_label.hide()
        self._toast_effect = QGraphicsOpacityEffect(self._toast_label)
        self._toast_effect.setOpacity(1.0)
        self._toast_label.setGraphicsEffect(self._toast_effect)
        self._toast_animation = QPropertyAnimation(self._toast_effect, b"opacity", self)
        self._toast_animation.setEasingCurve(QEasingCurve.OutCubic)
        self._toast_animation.finished.connect(self._finish_toast_animation)
        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(self._fade_toast_out)
        body_layout.addWidget(right_container)
        main_layout.addWidget(body_widget)

        # Apply persisted settings only after every widget touched by runtime
        # settings already exists. This preserves startup ordering and avoids
        # accessing status_label before it is created.
        self.apply_runtime_settings(self.settings_panel.data)
        self._load_library_config()
        # Reuse the persisted index only after config_dir and library.json point
        # at the active paths.config location.
        self.refresh_library(force_scan=False)
        self._apply_input_settings(self.settings_panel.data)

        self.update_navigation_text()
        self.apply_styles()
        self._apply_saves_page_presentation(force=True)
        # Cache only QSS-relevant widgets after all save-slot buttons exist.
        # Runtime theme changes then repolish this compact list without traversing
        # the complete Library/Settings widget trees.
        self._prime_theme_refresh_targets()
        self.position_game_menu()
        self._ui_ready = True
        self._update_gui_selection()
        self.setFocus()


    def _build_window_chrome(self):
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.resize(900, 550)
        self.setMinimumSize(900, 550)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAcceptDrops(True)

        central_widget = QWidget(self)
        central_widget.setObjectName("CentralWidget")
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        self.title_bar = QWidget()
        self.title_bar.setObjectName("TitleBar")
        self.title_bar.setFixedHeight(35)
        title_layout = QHBoxLayout(self.title_bar)
        title_layout.setContentsMargins(15, 0, 10, 0)
        self.title_label = QLabel("BlackBoxEmu")
        self.title_label.setObjectName("TitleLabel")

        # Dragging is scoped to the custom title bar only. Arbitrary controls
        # (including BBSelect popups) must never move the top-level window.
        title_drag_state = {"pos": None}
        def _title_press(event):
            if event.button() == Qt.LeftButton and not self.isFullScreen():
                title_drag_state["pos"] = event.globalPos() - self.frameGeometry().topLeft()
                event.accept()
        def _title_move(event):
            if title_drag_state["pos"] is not None and (event.buttons() & Qt.LeftButton) and not self.isFullScreen():
                self.move(event.globalPos() - title_drag_state["pos"])
                event.accept()
        def _title_release(event):
            title_drag_state["pos"] = None
            event.accept()
        self.title_bar.mousePressEvent = _title_press
        self.title_bar.mouseMoveEvent = _title_move
        self.title_bar.mouseReleaseEvent = _title_release
        self.title_label.mousePressEvent = _title_press
        self.title_label.mouseMoveEvent = _title_move
        self.title_label.mouseReleaseEvent = _title_release
        btn_min = QPushButton("—"); btn_min.setObjectName("TitleBtn"); btn_min.setFocusPolicy(Qt.NoFocus); btn_min.clicked.connect(self.showMinimized)
        self.btn_max = QPushButton("🗖"); self.btn_max.setObjectName("TitleBtn"); self.btn_max.setFocusPolicy(Qt.NoFocus); self.btn_max.clicked.connect(self.toggle_fullscreen)
        btn_close = QPushButton("✕"); btn_close.setObjectName("CloseBtn"); btn_close.setFocusPolicy(Qt.NoFocus); btn_close.clicked.connect(self.close)
        title_layout.addWidget(self.title_label); title_layout.addStretch(); title_layout.addWidget(btn_min); title_layout.addWidget(self.btn_max); title_layout.addWidget(btn_close)
        main_layout.addWidget(self.title_bar)

        body_widget = QWidget(); body_widget.setObjectName("BodyWidget")
        self.body_layout = QHBoxLayout(body_widget); self.body_layout.setContentsMargins(10, 10, 10, 10); self.body_layout.setSpacing(10)
        body_layout = self.body_layout

        # ЛЕВАЯ НАВИГАЦИЯ. Игровой GUI не меняем — только добавляем новую оболочку.
        self.side_bar = QWidget(); self.side_bar.setObjectName("SideBar"); self.side_bar.setFixedWidth(200)
        side_layout = QVBoxLayout(self.side_bar); side_layout.setContentsMargins(10, 15, 10, 15); side_layout.setSpacing(8)

        self.btn_game = self._nav_button("🎮 Игра")
        self.btn_library = self._nav_button("📚 Библиотека")
        self.btn_saves = self._nav_button("💾 Сохранения")
        self.btn_video = self._nav_button("🖼️ Видео")
        self.btn_audio = self._nav_button("🔊 Звук")
        self.btn_controls = self._nav_button("🕹️ Управление")
        self.btn_systems = self._nav_button("⚙️ Системные")
        self.theme_btn = self._nav_button("🎨 Тема: Бирюзовый")
        self.lang_btn = self._nav_button("🌍 Язык: RU")
        self.btn_about = self._nav_button("🚀 О программе")

        self.btn_game.clicked.connect(lambda: self.switch_page(0))
        self.btn_library.clicked.connect(lambda: self.switch_page(1))
        self.btn_saves.clicked.connect(lambda: self.switch_page(2))
        self.btn_video.clicked.connect(lambda: self.switch_settings_tab(0))
        self.btn_audio.clicked.connect(lambda: self.switch_settings_tab(1))
        self.btn_controls.clicked.connect(lambda: self.switch_settings_tab(2))
        self.btn_systems.clicked.connect(lambda: self.switch_settings_tab(3))
        self.theme_btn.clicked.connect(self.toggle_theme)
        self.lang_btn.clicked.connect(self.toggle_language)
        self.btn_about.clicked.connect(lambda: self.switch_page(4))

        self.gui_nav_buttons = [self.btn_game, self.btn_library, self.btn_saves, self.btn_video, self.btn_audio, self.btn_controls, self.btn_systems, self.theme_btn, self.lang_btn, self.btn_about]
        self.gui_nav_index = 0
        for b in self.gui_nav_buttons: side_layout.addWidget(b)
        side_layout.addStretch()
        body_layout.addWidget(self.side_bar)

        right_container = QWidget(); right_layout = QVBoxLayout(right_container); right_layout.setContentsMargins(0, 0, 0, 0); right_layout.setSpacing(5)
        self.pages = QStackedWidget()

        return main_layout, body_widget, body_layout, right_container, right_layout

    def _build_game_page(self):
        # 0: Игра — динамическая поверхность вывода; размеры кадра задаёт активное ядро.
        game_page = QWidget(); game_page_layout = QVBoxLayout(game_page); game_page_layout.setContentsMargins(0, 0, 0, 0)
        self.screen_label = self._create_video_surface(False, game_page); self.screen_label.setObjectName("ScreenLabel"); self.screen_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding); self.screen_label.setFocusPolicy(Qt.StrongFocus)
        self.screen_label.setMouseTracking(True)
        game_page_layout.addWidget(self.screen_label)

        # Small transient feedback for immersive fullscreen. The normal
        # window already exposes status_label at the bottom; immersive mode
        # hides that GUI chrome, so Save/Load confirmation needs its own
        # presentation-only overlay. IMPORTANT: this label belongs to the
        # shared pages container, not the game surface, because the Save/Load
        # page replaces the game surface while fullscreen is active.
        self.fullscreen_status_label = QLabel(self.pages)
        self.fullscreen_status_label.setObjectName("FullscreenStatusOverlay")
        self.fullscreen_status_label.setText("")
        self.fullscreen_status_label.setTextFormat(Qt.PlainText)
        self.fullscreen_status_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.fullscreen_status_label.setWordWrap(False)
        self.fullscreen_status_label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.fullscreen_status_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.fullscreen_status_label.hide()
        self._fullscreen_status_timer = QTimer(self)
        self._fullscreen_status_timer.setSingleShot(True)
        self._fullscreen_status_timer.timeout.connect(self._hide_fullscreen_status)
        # Match V1.1.5: fullscreen status is transient only. Clear any active
        # message as soon as the user leaves the Game page, so it cannot cover
        # Save/Settings buttons while navigating the fullscreen UI.
        self.pages.currentChanged.connect(self._on_fullscreen_page_changed)

        self.game_menu = QFrame(game_page); self.game_menu.setObjectName("GameMenu"); self.game_menu.setAttribute(Qt.WA_TranslucentBackground, True); self.game_menu.setFocusPolicy(Qt.NoFocus)
        self._game_menu_opacity = QGraphicsOpacityEffect(self.game_menu)
        self._game_menu_opacity.setOpacity(1.0)
        self.game_menu.setGraphicsEffect(self._game_menu_opacity)
        self._game_menu_fade = QPropertyAnimation(self._game_menu_opacity, b"opacity", self)
        self._game_menu_fade.setDuration(150)
        self._game_menu_fade.setEasingCurve(QEasingCurve.OutCubic)
        self._game_menu_fade.finished.connect(self._finish_game_menu_fade)
        menu_layout = QVBoxLayout(self.game_menu); menu_layout.setContentsMargins(14, 14, 14, 14); menu_layout.setSpacing(6)
        self.menu_title = QLabel("ИГРА НА ПАУЗЕ"); self.menu_title.setAlignment(Qt.AlignCenter); self.menu_title.setObjectName("GameMenuTitle"); menu_layout.addWidget(self.menu_title)
        self.menu_continue = QPushButton("▶ Продолжить"); self.menu_saves = QPushButton("💾 Сохранения"); self.menu_disk = QPushButton("💿 Управление дисками"); self.menu_restart = QPushButton("🔄 Перезапустить игру")
        self.menu_settings = QPushButton("⚙ Настройки"); self.menu_controls = QPushButton("🎮 Управление"); self.menu_home = QPushButton("🏠 Выйти на рабочий стол")
        # Cheats and per-port peripherals live under Settings now, not in the pause menu.
        self.game_menu_buttons = (self.menu_continue, self.menu_saves, self.menu_disk, self.menu_restart, self.menu_settings, self.menu_controls, self.menu_home)
        self.game_menu_index = 0
        self.disk_control_frame = None
        self.disk_control_buttons = ()
        self.game_paused = False
        self.settings_from_game = False
        self.saves_from_game = False
        # Immersive game mode: used by double-click and the GUI Overscan switch.
        # This is intentionally separate from the regular Fullscreen setting.
        self.immersive_fullscreen = False
        for b in self.game_menu_buttons:
            b.setFocusPolicy(Qt.NoFocus); b.setCursor(Qt.PointingHandCursor); b.setMinimumHeight(29); b.setMaximumHeight(33); menu_layout.addWidget(b)
        self.menu_continue.clicked.connect(self.toggle_game_menu)
        self.menu_settings.clicked.connect(lambda: self._open_settings_from_game(0))
        self.menu_controls.clicked.connect(lambda: self._open_settings_from_game(2))
        self.menu_home.clicked.connect(self.exit_to_desktop)
        self.menu_saves.clicked.connect(self.open_saves_from_game)
        self.menu_disk.clicked.connect(self.open_disk_control)
        self.menu_restart.clicked.connect(self.restart_current_rom)
        self.game_menu.hide()

        return game_page

    def _build_library_page(self):
        # 1: Библиотека — отдельный GUI/storage слой. ROM-файлы не копируются
        # и не перемещаются: сохраняются только пути к пользовательским папкам.
        library_page = QWidget(); library_page.setObjectName("LibraryPage")
        self.library_page = library_page
        library_layout = QVBoxLayout(library_page); library_layout.setContentsMargins(18, 18, 18, 18); library_layout.setSpacing(10)
        self.library_title = QLabel("📚 БИБЛИОТЕКА"); self.library_title.setObjectName("SettingsTitle")
        self.library_title.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Preferred)

        # Keep the changing game/favourites count away from the three fixed-width
        # toolbar buttons. Putting both in one row squeezed the label to
        # "Избр..." on narrower window sizes.
        library_title_bar = QHBoxLayout(); library_title_bar.setSpacing(8)
        library_title_bar.addWidget(self.library_title)
        library_title_bar.addStretch(1)
        self.library_count_label = QLabel("Найдено игр: 0")
        self.library_count_label.setObjectName("LibraryCountLabel")
        self.library_count_label.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Preferred)
        self.library_count_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        library_title_bar.addWidget(self.library_count_label)

        library_toolbar = QHBoxLayout(); library_toolbar.setSpacing(8)
        self.library_add_folder_button = QPushButton("📁 Добавить папку"); self.library_add_folder_button.setObjectName("LibraryTabButton")
        self.library_scan_button = QPushButton("🔄 Сканировать"); self.library_scan_button.setObjectName("LibraryTabButton")
        self.library_remove_folder_button = QPushButton("✕ Удалить папку"); self.library_remove_folder_button.setObjectName("LibraryTabButton")
        for _library_button in (self.library_add_folder_button, self.library_scan_button, self.library_remove_folder_button):
            _library_button.setMinimumHeight(23); _library_button.setMaximumHeight(26)
            _library_button.setCursor(Qt.PointingHandCursor)
        # Give all Library toolbar buttons enough horizontal room for the full labels.
        for _library_button in (self.library_add_folder_button, self.library_scan_button, self.library_remove_folder_button):
            _library_button.setMinimumWidth(160); _library_button.setMaximumWidth(160)
        library_toolbar.addWidget(self.library_add_folder_button); library_toolbar.addWidget(self.library_scan_button); library_toolbar.addWidget(self.library_remove_folder_button); library_toolbar.addStretch()
        library_layout.addLayout(library_title_bar); library_layout.addLayout(library_toolbar)

        self.library_folders = LibraryFoldersDropList(); self.library_folders.setObjectName("LibraryFoldersList"); self.library_folders.setMaximumHeight(78); self.library_folders.setSelectionMode(QListWidget.SingleSelection)
        self.library_folders.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.library_folders.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        library_layout.addWidget(self.library_folders)

        library_favorites_toolbar = QHBoxLayout(); library_favorites_toolbar.setSpacing(8)
        self.library_system_filter = FixedPopupComboBox()
        self.library_system_filter.setObjectName("LibrarySystemFilter")
        # Use the same in-window BBSelect popup as the rest of Settings; keep
        # the Library control at its existing 24px toolbar height.
        self.library_system_filter.setFixedHeight(24)
        self.library_system_filter.setMinimumWidth(150)
        self.library_system_filter.setMaximumWidth(180)
        for _token, _label in (
            ("all", "Все системы"), ("genesis", "Genesis"),
            ("bsnes", "SNES"), ("nestopia", "NES"), ("mgba", "Game Boy"),
        ):
            self.library_system_filter.addItem(_label, _token)
        self.library_favorite_button = QPushButton("☆ В избранное")
        self.library_favorite_button.setObjectName("LibraryTabButton")
        self.library_favorite_button.setMinimumHeight(23); self.library_favorite_button.setMaximumHeight(26)
        self.library_favorite_button.setMinimumWidth(170); self.library_favorite_button.setCursor(Qt.PointingHandCursor)
        self.library_favorites_filter_button = QPushButton("☆ Только избранное")
        self.library_favorites_filter_button.setObjectName("LibraryTabButton")
        self.library_favorites_filter_button.setMinimumHeight(23); self.library_favorites_filter_button.setMaximumHeight(26)
        self.library_favorites_filter_button.setMinimumWidth(170); self.library_favorites_filter_button.setCursor(Qt.PointingHandCursor)
        library_favorites_toolbar.addWidget(self.library_system_filter)
        library_favorites_toolbar.addWidget(self.library_favorite_button)
        library_favorites_toolbar.addWidget(self.library_favorites_filter_button)
        library_favorites_toolbar.addStretch()
        library_layout.addLayout(library_favorites_toolbar)

        # Search/sort/scope are separate from the existing system and favorite
        # controls so every previous Library action remains available.
        library_query_toolbar = QHBoxLayout(); library_query_toolbar.setSpacing(8)
        self.library_search_edit = QLineEdit(library_page)
        self.library_search_edit.setObjectName("LibrarySearchEdit")
        self.library_search_edit.setPlaceholderText("🔎 Поиск по названию ROM" if getattr(self, "current_lang", "RU") == "RU" else "🔎 Search ROM name")
        self.library_search_edit.setClearButtonEnabled(False)
        self.library_search_edit.setMinimumWidth(100)
        self.library_search_edit.setToolTip("Поиск по имени файла ROM без учёта регистра" if getattr(self, "current_lang", "RU") == "RU" else "Case-insensitive search by ROM filename")
        self.library_search_clear_button = QPushButton("✕ Очистить" if getattr(self, "current_lang", "RU") == "RU" else "✕ Clear", library_page)
        self.library_search_clear_button.setObjectName("LibraryTabButton")
        self.library_search_clear_button.setCursor(Qt.PointingHandCursor)
        self.library_search_clear_button.setFixedHeight(24)
        self.library_scope_filter = FixedPopupComboBox(library_page)
        self.library_scope_filter.setObjectName("LibraryScopeFilter")
        self.library_scope_filter.setFixedHeight(24)
        self.library_scope_filter.setMinimumWidth(145)
        for token, label in (("all", "Все игры"), ("favorites", "Избранное"), ("recent", "Недавно запускались")):
            self.library_scope_filter.addItem(label, token)
        self.library_sort_filter = FixedPopupComboBox(library_page)
        self.library_sort_filter.setObjectName("LibrarySortFilter")
        self.library_sort_filter.setFixedHeight(24)
        self.library_sort_filter.setMinimumWidth(145)
        for token, label in (("name", "Имя A–Я"), ("platform", "Платформа"), ("last_played", "Последний запуск")):
            self.library_sort_filter.addItem(label, token)
        library_query_toolbar.addWidget(self.library_search_edit, 1)
        library_query_toolbar.addWidget(self.library_search_clear_button, 0)
        library_query_toolbar.addWidget(self.library_scope_filter, 0)
        library_query_toolbar.addWidget(self.library_sort_filter, 0)
        library_layout.addLayout(library_query_toolbar)

        self.library_games = LibraryGamesDropList(library_page); self.library_games.setObjectName("LibraryGamesList"); self.library_games.setSelectionMode(QListWidget.SingleSelection); self.library_games.setAlternatingRowColors(False)
        self.library_games.setItemDelegate(LibraryGameDelegate(self.library_games))
        self.library_games.setSpacing(2)
        self.library_games.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.library_games.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        library_layout.addWidget(self.library_games, 1)
        # The old explanatory banner consumed vertical space without adding
        # useful runtime information. Keep the label object for localization
        # compatibility, but do not place or show it; the games list gets the
        # freed height through its existing stretch factor.
        self.library_hint = QLabel("Игры не копируются и не перемещаются — библиотека хранит только пути к вашим ROM-файлам.", library_page)
        self.library_hint.setObjectName("LibraryHintLabel")
        self.library_hint.setWordWrap(True)
        self.library_hint.setAlignment(Qt.AlignCenter)
        self.library_hint.hide()

        self._library_config_path = os.path.join(self.bridge.base_dir, "config", "library.json")
        self._library_supported_exts = ALL_CONTENT_EXTENSIONS
        self._library_folder_paths = []
        self._library_entries = []
        self._library_cached_entries = []
        self._library_cache_available = False
        self._library_scan_signature = ""
        self._library_badge_cache = {}
        self._library_favorites = set()
        self._library_platform_tags = {}
        self._library_last_played = {}
        self._library_search_query = ""
        self._library_sort_mode = "name"
        self._library_scope_filter = "all"
        self._library_favorites_only = False
        self._library_system_filter = "all"
        self._library_search_timer = QTimer(self)
        self._library_search_timer.setSingleShot(True)
        self._library_search_timer.setInterval(140)
        self._library_search_timer.timeout.connect(self._render_library_entries)
        self._library_scan_busy = False
        self._library_scan_worker = None
        self._library_render_busy = False
        self._library_render_generation = 0
        self._library_render_state = None
        self._library_scan_use_cache = False
        self._library_scan_cache_candidate = False
        self._library_scan_rescan_requested = False
        self._library_scan_pulse_timer = QTimer(self)
        self._library_scan_pulse_timer.setTimerType(Qt.CoarseTimer)
        self._library_scan_pulse_timer.setInterval(60)
        self._library_scan_pulse_timer.timeout.connect(self._pulse_library_scan)
        self.library_add_folder_button.clicked.connect(self.add_library_folder)
        self.library_scan_button.clicked.connect(lambda: self.scan_library(force_badges=True))
        self.library_remove_folder_button.clicked.connect(self.remove_selected_library_folder)
        self.library_favorite_button.clicked.connect(self.toggle_selected_library_favorite)
        self.library_favorites_filter_button.clicked.connect(self.toggle_library_favorites_filter)
        self.library_folders.itemSelectionChanged.connect(self._update_library_folder_buttons)
        self.library_folders.folders_dropped.connect(self._queue_library_folders_from_drop)
        self.library_games.roots_dropped.connect(self._queue_library_folders_from_drop)
        self.library_system_filter.currentIndexChanged.connect(self._on_library_system_filter_changed)
        self.library_search_edit.textChanged.connect(self._on_library_search_text_changed)
        self.library_search_clear_button.clicked.connect(self.library_search_edit.clear)
        self.library_scope_filter.currentIndexChanged.connect(self._on_library_scope_filter_changed)
        self.library_sort_filter.currentIndexChanged.connect(self._on_library_sort_changed)
        self.library_games.currentItemChanged.connect(self._update_library_favorite_button)
        self.library_games.itemDoubleClicked.connect(self.launch_library_item)
        self.library_games.setContextMenuPolicy(Qt.CustomContextMenu)
        self.library_games.customContextMenuRequested.connect(self.show_library_platform_menu)
        # Library persistence is loaded after apply_runtime_settings() has applied
        # the configured paths.config directory to the bridge.

        return library_page

    def _build_saves_page(self):
        # 2: Сохранения. Windowed and fullscreen layouts differ intentionally:
        # windowed mode hides the gamepad legend and uses readable two-line slots;
        # fullscreen keeps the original legend and compact one-line slot metrics.
        saves_page = QWidget(); saves_page.setObjectName("SavesPage"); saves_page.setProperty("saveLayoutMode", "windowed")
        self.saves_page = saves_page
        saves_layout = QVBoxLayout(saves_page); saves_layout.setContentsMargins(18, 18, 18, 18); saves_layout.setSpacing(8)
        self.saves_title = QLabel("💾 СОХРАНЕНИЯ"); self.saves_title.setObjectName("SettingsTitle")
        self.saves_info = QLabel()
        self.saves_info.setObjectName("SavesGamepadHelp")
        self.saves_info.setTextFormat(Qt.RichText)
        self.saves_info.setAlignment(Qt.AlignCenter)
        self.saves_info.setWordWrap(True)
        self._set_saves_gamepad_help(True)
        saves_layout.addWidget(self.saves_title); saves_layout.addWidget(self.saves_info)
        self.state_slots_grid = QGridLayout(); self.state_slots_grid.setHorizontalSpacing(8); self.state_slots_grid.setVerticalSpacing(4)
        self.state_slots_grid.setContentsMargins(3, 3, 3, 3)
        self.state_slots_grid.setColumnStretch(0, 1)
        self.state_slots_grid.setColumnStretch(1, 1)
        self.state_slot_buttons = []
        for slot in range(1, SAVE_SLOT_COUNT + 1):
            button = QPushButton(); button.setObjectName("StateSlotButton"); button.setCheckable(True); button.setMinimumHeight(CARD_ROW_HEIGHT_FULLSCREEN); button.setMaximumHeight(CARD_ROW_HEIGHT_FULLSCREEN); button.setCursor(Qt.PointingHandCursor); button.setFocusPolicy(Qt.NoFocus)
            button.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            button.clicked.connect(lambda checked=False, idx=slot: self.select_state_slot(idx))
            self.state_slot_buttons.append(button)
            row = (slot - 1) % 10
            col = 0 if slot <= 10 else 1
            self.state_slots_grid.addWidget(button, row, col)
        self.state_slots_container = QWidget()
        self.state_slots_container.setObjectName("StateSlotsContainer")
        self.state_slots_container.setLayout(self.state_slots_grid)
        self.state_slots_scroll = QScrollArea()
        self.state_slots_scroll.setObjectName("StateSlotsScrollArea")
        self.state_slots_scroll.setWidgetResizable(True)
        self.state_slots_scroll.setFrameShape(QFrame.NoFrame)
        self.state_slots_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.state_slots_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.state_slots_scroll.setWidget(self.state_slots_container)
        self.state_slots_scroll.setMinimumHeight(150)
        self.state_slots_scroll.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        saves_layout.addWidget(self.state_slots_scroll, 1)
        # Slot labels adapt to the current mode: two complete lines windowed,
        # original single-line/elided presentation fullscreen.
        QTimer.singleShot(0, self._refresh_save_slot_labels_layout)
        # The 20 slots and four actions share one logical 2-column gamepad grid.
        save_actions = QGridLayout(); save_actions.setHorizontalSpacing(8); save_actions.setVerticalSpacing(6)
        self.save_selected_button = QPushButton("💾 Сохранить состояние")
        self.save_selected_button.setObjectName("SaveSelectedStateButton")
        self.delete_selected_button = QPushButton("🗑 Удалить состояние")
        self.delete_selected_button.setObjectName("DeleteSelectedStateButton")
        self.load_selected_button = QPushButton("📂 Загрузить состояние")
        self.load_selected_button.setObjectName("LoadSelectedStateButton")
        self.return_game_from_saves_button = QPushButton("🎮 Вернуться в игру")
        self.return_game_from_saves_button.setObjectName("ReturnToGameButton")
        self._saves_action_buttons = (
            self.save_selected_button,
            self.load_selected_button,
            self.delete_selected_button,
            self.return_game_from_saves_button,
        )
        for button in self._saves_action_buttons:
            button.setMinimumHeight(34)
            # Mouse clicks must not leave Qt's native dotted focus frame on the save-page actions.
            # Controller navigation uses gamepadSelected/navSelected instead of Qt focus.
            button.setFocusPolicy(Qt.NoFocus)
        self.save_selected_button.clicked.connect(self.save_selected_state)
        self.delete_selected_button.clicked.connect(self.delete_selected_state)
        self.load_selected_button.clicked.connect(self.load_selected_state)
        self.return_game_from_saves_button.clicked.connect(self.return_to_game_from_saves)
        save_actions.addWidget(self.save_selected_button, 0, 0)
        save_actions.addWidget(self.load_selected_button, 0, 1)
        save_actions.addWidget(self.delete_selected_button, 1, 0)
        save_actions.addWidget(self.return_game_from_saves_button, 1, 1)
        saves_layout.addLayout(save_actions)
        saves_layout.addStretch()
        self._saves_nav_index = 0
        self._saves_visual_index = None
        self.refresh_state_slots()
        self._update_saves_gamepad_selection()

        return saves_page

    def _build_settings_page(self):
        # 3: Настройки — единая тематическая правая панель.
        settings_page = QWidget(); settings_layout = QVBoxLayout(settings_page); settings_layout.setContentsMargins(0, 0, 0, 0)
        self.settings_page = settings_page
        self.settings_panel = SettingsPanel(self.bridge.base_dir, settings_page, getattr(self.bridge, "bios_dir", None))
        for _engine, _profile in (self.settings_panel.data.get("libretro_input_devices_by_engine", {}) or {}).items():
            if isinstance(_profile, dict):
                self.bridge.set_controller_port_devices(_engine, _profile)
        # Refresh availability labels once the SettingsPanel belongs to MainWindow.
        self.settings_panel.refresh_libretro_tools_state(self)
        # mGBA reports its Game Boy palette list through SET_VARIABLES only after
        # core initialization. Emit into a Qt signal so the UI updates safely.
        self.bridge.set_core_option_choices_callback(self.settings_panel.set_mgba_core_option_choices)
        self.settings_panel.tabs.currentChanged.connect(self._apply_settings_tab_styles)
        saved_lang = str(self.settings_panel.data.get("language", "RU")).upper()
        if saved_lang not in ("RU", "EN"):
            saved_lang = "RU"
        self.current_lang = saved_lang
        saved_theme = str(self.settings_panel.data.get("theme", "TEAL")).upper()
        if saved_theme not in ("TEAL", "GRAPHITE", "STEEL_AQUA"):
            saved_theme = "TEAL"
        self.current_theme = saved_theme
        print(f"[Theme] Loaded persisted theme: {saved_theme}")
        # Settings page QSS is prebuilt at startup and is independent of the
        # selected palette. Never run stylesheet parsing from QTabWidget signals.
        self.settings_panel.settings_changed.connect(self.apply_runtime_settings)
        self.settings_panel.bios_scan_updated.connect(self._on_bios_scan_updated)
        self.settings_panel.stick_settings_changed.connect(self._apply_stick_settings)
        self.settings_panel.opengl_video.clicked.connect(self._opengl_setting_clicked)
        self.settings_panel.fullscreen.clicked.connect(self._fullscreen_setting_clicked)
        self.settings_panel.game_fullscreen.clicked.connect(self._game_fullscreen_setting_clicked)
        self.settings_panel.show_fps.stateChanged.connect(lambda state: self._set_fps_visible(bool(state)))
        self.settings_panel.show_controller_status.toggled.connect(self._set_controller_status_visible)
        self.settings_panel.audio_test_requested.connect(self.test_audio)
        self.settings_panel.audio_mute_changed.connect(self.set_audio_mute)
        self.settings_panel.volume.valueChanged.connect(self.set_audio_volume)
        self.settings_panel.return_to_game_requested.connect(self.return_to_game_from_settings)
        settings_layout.addWidget(self.settings_panel)
        return settings_page

    def _build_about_page(self):
        # 4: О программе — полноценная About-страница в стиле текущей темы.
        about_page = QWidget(); about_page.setObjectName("AboutPage")
        about_layout = QVBoxLayout(about_page); about_layout.setContentsMargins(18, 14, 18, 14); about_layout.setSpacing(8)
        self.about_title = QLabel("О программе"); self.about_title.setObjectName("SettingsTitle")
        about_layout.addWidget(self.about_title)

        about_top = QHBoxLayout(); about_top.setSpacing(16)
        about_left = QVBoxLayout(); about_left.setSpacing(6)
        self.about_logo = QLabel(); self.about_logo.setObjectName("AboutLogo"); self.about_logo.setAlignment(Qt.AlignCenter)
        self.about_logo.setFixedSize(265, 245)
        resource_dir = getattr(self.bridge, "resource_dir", str(Path(__file__).resolve().parent.parent))
        logo_path = Path(resource_dir) / "BLACKBOXEMU_LOGO.png"
        if logo_path.exists():
            logo_pixmap = QPixmap(str(logo_path))
            self.about_logo.setPixmap(logo_pixmap.scaled(255, 235, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        else:
            self.about_logo.setText("BLACKBOX\nEMU")
        about_left.addWidget(self.about_logo, 0, Qt.AlignCenter)

        # Автор и копирайт объединены в одну общую графу/панель.
        self.about_author = QLabel(
            "Разработчик: XITRbIY\n"
            "© 2026 XITRbIY. Все права защищены.\n"
            "BlackBoxEmu Retro Legacy\n"
            "Оригинальные материалы: GPLv3"
        )
        self.about_author.setObjectName("AboutAuthor")
        self.about_author.setAlignment(Qt.AlignCenter)
        self.about_author.setWordWrap(True)
        self.about_author.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        about_left.addWidget(self.about_author, 0, Qt.AlignCenter)

        # Оставляем объект для совместимости с существующей логикой RU/EN,
        # но отдельную визуальную графу больше не выводим.
        self.about_copyright = QLabel()
        self.about_copyright.setObjectName("AboutCopyright")
        self.about_copyright.setVisible(False)
        about_left.addStretch()
        about_top.addLayout(about_left, 0)

        # The About column contains several wrapped information cards. Keep the
        # existing card styling, but make the column scrollable so Windows DPI
        # scaling / short windows cannot silently clip the fourth core entry.
        about_text_host = QWidget()
        about_text_host.setObjectName("AboutTextContent")
        about_text_host.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        about_text = QVBoxLayout(about_text_host); about_text.setSpacing(6)
        about_scroll = QScrollArea()
        self.about_text_scroll = about_scroll
        about_scroll.setObjectName("AboutTextScroll")
        about_scroll.setWidgetResizable(True)
        about_scroll.setFrameShape(QFrame.NoFrame)
        about_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        about_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        about_scroll.setWidget(about_text_host)
        about_scroll.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        about_scroll.setMinimumWidth(0)
        # The scrollbar is themed dynamically in _apply_about_widget_styles().
        # Avoid the native Windows scrollbar bevel/arrows that clash with the
        # compact rounded BlackBoxEmu controls.
        self.about_name = QLabel("BlackBoxEmu Retro Legacy"); self.about_name.setObjectName("AboutName")
        # Do not show this parentless QLabel: on Windows Qt creates a brief top-level window.
        self.about_version = QLabel("Версия 2.0.1 · выпуск 18.12.2026")
        self.about_version.setObjectName("AboutVersion")
        self.about_desc = QLabel(
            "BlackBoxEmu Retro Legacy — Windows-фронтенд для запуска классических "
            "игр через libretro. Объединяет библиотеку ROM, настройку контроллеров, "
            "параметры изображения и звука, а также сохранение и загрузку игровых состояний."
        )
        self.about_desc.setObjectName("SettingsInfo"); self.about_desc.setWordWrap(True)
        self.about_desc.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.about_desc.setMinimumHeight(0)
        about_text.addWidget(self.about_name); about_text.addWidget(self.about_version); about_text.addWidget(self.about_desc)

        self.about_systems = QLabel(
            "🎮 Поддерживаемые ядра · 4\n"
            "Genesis Plus GX — Mega Drive / Genesis, Sega CD, Master System, Game Gear\n"
            "bsnes — SNES / Super Famicom, Super Game Boy, BS-X, Sufami Turbo\n"
            "Nestopia — NES / Famicom, FDS, NSF\n"
            "mGBA — Game Boy, Game Boy Color, Game Boy Advance"
        )
        self.about_systems.setObjectName("SettingsInfo"); self.about_systems.setWordWrap(True)
        self.about_systems.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.about_systems.setMinimumHeight(0)
        about_text.addWidget(self.about_systems)

        self.about_tech = QLabel(
            "⚙ Технологии\n"
            "Python · PyQt5 / Qt · SDL2 · libretro API\n"
            "C Native Bridge · SDL2 GameController\n"
            "Звук: WASAPI Shared (основной) · waveOut (резерв)\n"
            "Видео: QOpenGLWidget / QPainter · GLSL · адаптивный viewport"
        )
        self.about_tech.setObjectName("SettingsInfo"); self.about_tech.setWordWrap(True)
        self.about_tech.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.about_tech.setMinimumHeight(0)
        about_text.addWidget(self.about_tech)
        about_text.addStretch()
        about_top.addWidget(about_scroll, 1)
        about_layout.addLayout(about_top, 1)

        about_buttons = QHBoxLayout(); about_buttons.setSpacing(8)
        about_buttons.addStretch()
        self.about_licenses_button = QPushButton("⚖ Лицензии и правовая информация"); self.about_licenses_button.setObjectName("AboutActionButton")
        self.about_licenses_button.clicked.connect(self.show_licenses_dialog)
        about_buttons.addWidget(self.about_licenses_button)
        self.about_legal_button = QPushButton("📁 Открыть LICENSES"); self.about_legal_button.setObjectName("AboutActionButton")
        self.about_legal_button.clicked.connect(self.open_licenses_folder)
        about_buttons.addWidget(self.about_legal_button)
        self.about_system_info_button = QPushButton("🖥 Системная информация")
        self.about_system_info_button.setObjectName("AboutActionButton")
        self.about_system_info_button.clicked.connect(self.show_system_information)
        about_buttons.addWidget(self.about_system_info_button)
        about_buttons.addStretch()
        about_layout.addLayout(about_buttons)

        return about_page
