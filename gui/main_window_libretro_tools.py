"""Focused UI for Libretro peripheral selection and per-game cheat codes.

This module deliberately owns only the six general Libretro capabilities added
in the 1.1.7 input/API integration. It does not modify per-core option pages.
"""
from __future__ import annotations

import os
import traceback
from core_catalog import canonical_engine, engine_for_system
from PyQt5.QtCore import Qt, QEvent, QObject
from gui.cht_cheats import read_libretro_cht, write_libretro_cht
from gui.style_themes import build_libretro_tools_dialog_stylesheet
from gui.dialog_drag import enable_dialog_drag

from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QComboBox, QFrame,
    QScrollArea, QWidget, QListWidget, QListWidgetItem, QLineEdit,
    QMessageBox, QDialogButtonBox, QFileDialog, QAbstractButton,
)


# Values are official Libretro device IDs / subclass encodings. Nestopia
# advertises a deliberately smaller controller list: Auto + Gamepad on each
# port, with Arkanoid and Zapper subclasses available only on port 2.
COMMON_DEVICE_CHOICES = (
    ("Стандартный геймпад / RetroPad", "Standard Joypad / RetroPad", 1),
    ("Мышь (Mouse)", "Mouse", 2),
    ("Световой пистолет (Lightgun)", "Lightgun", 4),
    ("Указатель (Pointer / сенсор)", "Pointer / touchscreen", 6),
    ("Аналоговый геймпад (Analog RetroPad)", "Analog RetroPad", 5),
)
GENESIS_DEVICE_CHOICES = COMMON_DEVICE_CHOICES + (
    ("Genesis 6-кнопочный геймпад", "Genesis 6-button Pad", 513),
)
NESTOPIA_BASE_CHOICES = (
    ("Авто / стандартный Joypad", "Auto / Standard Joypad", 1),
    ("Nestopia Gamepad", "Nestopia Gamepad", 257),
)
NESTOPIA_PORT2_CHOICES = NESTOPIA_BASE_CHOICES + (
    ("Arkanoid Paddle (Mouse / Pointer)", "Arkanoid Paddle (Mouse / Pointer)", 258),
    ("Zapper (Lightgun / Mouse / Pointer)", "Zapper (Lightgun / Mouse / Pointer)", 262),
)
DEVICE_CHOICES = COMMON_DEVICE_CHOICES + (
    ("Genesis 6-кнопочный геймпад", "Genesis 6-button Pad", 513),
    ("Nestopia Gamepad", "Nestopia Gamepad", 257),
    ("Arkanoid Paddle (Mouse / Pointer)", "Arkanoid Paddle (Mouse / Pointer)", 258),
    ("Zapper (Lightgun / Mouse / Pointer)", "Zapper (Lightgun / Mouse / Pointer)", 262),
)
DEVICE_LABEL_BY_ID = {entry[2]: (entry[0], entry[1]) for entry in DEVICE_CHOICES}


class _ToolPointerCursorFilter(QObject):
    """Reassert the intended cursor when Qt re-enters themed tool controls."""
    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Enter, QEvent.HoverEnter, QEvent.MouseMove):
            if isinstance(watched, (QAbstractButton, QComboBox)):
                watched.setCursor(Qt.PointingHandCursor)
        return False


class _LibretroDialogTitleBar(QFrame):
    """Compact draggable BlackBoxEmu title bar for the two tool dialogs."""
    def __init__(self, dialog, parent=None):
        super().__init__(parent)
        self._dialog = dialog
        self._drag_offset = None
        self.setObjectName("LibretroToolsTitleBar")
        self.setFixedHeight(35)
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 0, 6, 0)
        row.setSpacing(8)
        label = QLabel("BlackBoxEmu")
        label.setObjectName("LibretroToolsTitle")
        label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        row.addWidget(label, 1)
        close = QPushButton("×")
        close.setObjectName("LibretroToolsClose")
        close.setFixedSize(30, 26)
        close.setFocusPolicy(Qt.NoFocus)
        close.setCursor(Qt.PointingHandCursor)
        close.clicked.connect(dialog.reject)
        row.addWidget(close)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_offset = event.globalPos() - self._dialog.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            self._dialog.move(event.globalPos() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_offset = None
            event.accept()
            return
        super().mouseReleaseEvent(event)


class _ThemedLibretroToolDialog(QDialog):
    """Shared frameless BlackBoxEmu shell for transient Libretro tools."""
    def __init__(self, parent, object_name, title, theme):
        super().__init__(parent, Qt.Dialog | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setObjectName(object_name)
        self.setWindowTitle(title)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(build_libretro_tools_dialog_stylesheet(theme))

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        surface = QFrame(self)
        surface.setObjectName("LibretroToolsSurface")
        outer.addWidget(surface)
        surface_layout = QVBoxLayout(surface)
        surface_layout.setContentsMargins(1, 1, 1, 1)
        surface_layout.setSpacing(0)
        surface_layout.addWidget(_LibretroDialogTitleBar(self, surface))

        content = QWidget(surface)
        content.setObjectName("LibretroToolsContent")
        self.content_layout = QVBoxLayout(content)
        self.content_layout.setContentsMargins(12, 10, 12, 12)
        self.content_layout.setSpacing(8)
        surface_layout.addWidget(content, 1)

    def _apply_pointer_cursors(self):
        # The tools are modal, frameless dialogs. Set a real widget cursor and
        # reinforce it on Enter/HoverEnter so parent-window cursor routing or a
        # theme/style refresh cannot silently turn action controls back to Arrow.
        self._tool_pointer_filter = _ToolPointerCursorFilter(self)
        for widget in self.findChildren(QWidget):
            if isinstance(widget, (QAbstractButton, QComboBox)):
                widget.setCursor(Qt.PointingHandCursor)
                widget.setMouseTracking(True)
                widget.setAttribute(Qt.WA_Hover, True)
                widget.installEventFilter(self._tool_pointer_filter)


class LibretroInputDevicesDialog(_ThemedLibretroToolDialog):
    def __init__(self, parent, engine, devices, language="RU", theme="TEAL"):
        language = "RU" if str(language).upper() == "RU" else "EN"
        title = "Устройства ввода Libretro" if language == "RU" else "Libretro Input Devices"
        super().__init__(parent, "LibretroInputDevicesDialog", title, theme)
        self.engine = str(engine or "genesis")
        self.language = language
        self.setMinimumSize(470, 320)
        self.resize(520, 380)
        self.device_boxes = {}
        self._devices = dict(devices or {})
        root = self.content_layout
        title = QLabel("УСТРОЙСТВА ИГРОКОВ 1 И 2" if self.language == "RU" else "PLAYER 1 AND 2 DEVICES")
        title.setObjectName("GameMenuTitle")
        title.setAlignment(Qt.AlignCenter)
        root.addWidget(title)
        note_text = (
            "Настрой устройства двух игроков. Для Nestopia специальные устройства Arkanoid Paddle и Zapper доступны игроку 2."
            if self.language == "RU" else
            "Configure the two player devices. Nestopia Arkanoid Paddle and Zapper are available for Player 2."
        )
        note = QLabel(note_text)
        note.setWordWrap(True)
        note.setObjectName("LibretroToolsInfo")
        root.addWidget(note)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        body = QWidget(scroll)
        body.setObjectName("LibretroInputDevicesBody")
        rows = QVBoxLayout(body)
        rows.setContentsMargins(6, 6, 6, 6)
        rows.setSpacing(6)
        for port in range(2):
            row = QHBoxLayout()
            label = QLabel((f"Игрок {port + 1} · Порт {port + 1}" if self.language == "RU" else f"Player {port + 1} · Port {port + 1}"))
            label.setMinimumWidth(80)
            combo = QComboBox(body)
            if self.engine == "nestopia":
                # Nestopia's SET_CONTROLLER_INFO exposes Auto/Gamepad on all
                # four NES ports, and Arkanoid/Zapper only on its second port.
                choices = list(NESTOPIA_PORT2_CHOICES if port == 1 else NESTOPIA_BASE_CHOICES)
            elif self.engine == "genesis":
                choices = list(GENESIS_DEVICE_CHOICES)
            else:
                # MD 6-button and Nestopia subclasses are not generic devices.
                choices = list(COMMON_DEVICE_CHOICES)
            for ru, en, device_id in choices:
                combo.addItem(ru if self.language == "RU" else en, int(device_id))
            current = int(self._devices.get(port, 513 if self.engine == "genesis" else 1))
            index = combo.findData(current)
            combo.setCurrentIndex(index if index >= 0 else 0)
            row.addWidget(label)
            row.addWidget(combo, 1)
            rows.addLayout(row)
            self.device_boxes[port] = combo
        rows.addStretch(1)
        scroll.setWidget(body)
        root.addWidget(scroll, 1)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText("Применить" if self.language == "RU" else "Apply")
        buttons.button(QDialogButtonBox.Cancel).setText("Отмена" if self.language == "RU" else "Cancel")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)
        self._apply_pointer_cursors()

    def selected_devices(self):
        # The app exposes two player bindings. Libretro's remaining ports stay
        # available internally and retain any prior values in the bridge profile.
        return {port: int(combo.currentData()) for port, combo in self.device_boxes.items()}


class CheatManagerDialog(_ThemedLibretroToolDialog):
    """Per-ROM cheat editor with Libretro .cht import/export."""
    def __init__(self, parent, entries, language="RU", theme="TEAL"):
        language = "RU" if str(language).upper() == "RU" else "EN"
        title_text = "Читы текущей игры" if language == "RU" else "Current Game Cheats"
        super().__init__(parent, "CheatManagerDialog", title_text, theme)
        self.language = language
        self._tool_theme = str(theme or "TEAL").upper()
        self.setMinimumSize(520, 430)
        self.resize(620, 510)
        root = self.content_layout
        title = QLabel("КОДЫ ТЕКУЩЕЙ ИГРЫ" if self.language == "RU" else "CURRENT GAME CODES")
        title.setObjectName("GameMenuTitle")
        title.setAlignment(Qt.AlignCenter)
        root.addWidget(title)
        note = QLabel(
            "Коды должны соответствовать текущей игре, её региону и формату активного ядра. Можно импортировать или экспортировать файл .cht."
            if self.language == "RU" else
            "Codes must match the current game, region and active core format. You can import or export a .cht file."
        )
        note.setWordWrap(True)
        note.setObjectName("LibretroToolsInfo")
        root.addWidget(note)

        self.items = QListWidget(self)
        root.addWidget(self.items, 1)
        for entry in entries or []:
            self._append_entry(entry)

        editor = QVBoxLayout()
        self.description_edit = QLineEdit(self)
        self.description_edit.setPlaceholderText("Название чита" if self.language == "RU" else "Cheat description")
        self.code_edit = QLineEdit(self)
        self.code_edit.setPlaceholderText("Код Game Genie / PAR / ядра" if self.language == "RU" else "Game Genie / PAR / core code")
        self.items.currentItemChanged.connect(self._load_selected)
        editor.addWidget(self.description_edit)
        editor.addWidget(self.code_edit)
        root.addLayout(editor)

        actions = QHBoxLayout()
        self.add_button = QPushButton("Добавить" if self.language == "RU" else "Add")
        self.add_button.clicked.connect(self._add_code)
        # _new_code updates add_button; initialize only after that button exists.
        self._new_code()
        new_button = QPushButton("Новый" if self.language == "RU" else "New")
        new_button.clicked.connect(self._new_code)
        remove_button = QPushButton("Удалить" if self.language == "RU" else "Remove")
        remove_button.clicked.connect(self._remove_selected)
        import_button = QPushButton("Импорт .cht" if self.language == "RU" else "Import .cht")
        import_button.clicked.connect(self._import_cht)
        export_button = QPushButton("Экспорт .cht" if self.language == "RU" else "Export .cht")
        export_button.clicked.connect(self._export_cht)
        actions.addWidget(self.add_button)
        actions.addWidget(new_button)
        actions.addWidget(remove_button)
        actions.addStretch(1)
        root.addLayout(actions)
        file_actions = QHBoxLayout()
        file_actions.addWidget(import_button)
        file_actions.addWidget(export_button)
        file_actions.addStretch(1)
        root.addLayout(file_actions)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText("Применить" if self.language == "RU" else "Apply")
        buttons.button(QDialogButtonBox.Cancel).setText("Отмена" if self.language == "RU" else "Cancel")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)
        self._apply_pointer_cursors()

    @staticmethod
    def parse_cht_file(path):
        return read_libretro_cht(path)

    def _append_entry(self, entry):
        description = str(entry.get("description", "") or "").strip()
        code = str(entry.get("code", "") or "").strip()
        if not code:
            return None
        if not description:
            description = f"Cheat {self.items.count() + 1}"
        item = QListWidgetItem(f"{description}  —  {code}")
        item.setData(Qt.UserRole, {"description": description, "code": code})
        item.setFlags(item.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsSelectable | Qt.ItemIsEnabled)
        item.setCheckState(Qt.Checked if bool(entry.get("enabled", True)) else Qt.Unchecked)
        self.items.addItem(item)
        return item

    def _load_selected(self, current, _previous=None):
        data = current.data(Qt.UserRole) if current is not None else {}
        data = data if isinstance(data, dict) else {}
        self.description_edit.setText(str(data.get("description", "")))
        self.code_edit.setText(str(data.get("code", "")))
        self.add_button.setText(("Обновить выбранный" if current is not None else "Добавить") if self.language == "RU"
                                else ("Update selected" if current is not None else "Add"))

    def _new_code(self):
        self.items.clearSelection()
        self.items.setCurrentRow(-1)
        self.description_edit.clear()
        self.code_edit.clear()
        self.add_button.setText("Добавить" if self.language == "RU" else "Add")

    def _add_code(self):
        code = self.code_edit.text().strip()
        if not code:
            self._show_cheat_notice(
                "Введи код чита." if self.language == "RU" else "Enter a cheat code.",
                title="Пустой код" if self.language == "RU" else "Empty code",
            )
            return
        description = self.description_edit.text().strip() or f"Cheat {self.items.count() + 1}"
        row = self.items.currentRow()
        if row >= 0:
            item = self.items.item(row)
            item.setData(Qt.UserRole, {"description": description, "code": code})
            item.setText(f"{description}  —  {code}")
        else:
            item = self._append_entry({"description": description, "code": code, "enabled": True})
            if item is not None:
                self.items.setCurrentItem(item)
        self.code_edit.clear()

    def _remove_selected(self):
        row = self.items.currentRow()
        if row >= 0:
            self.items.takeItem(row)
            if self.items.count():
                self.items.setCurrentRow(min(row, self.items.count() - 1))
            else:
                self._new_code()

    def _import_cht(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Импорт читов" if self.language == "RU" else "Import cheats", "",
            "Libretro cheat files (*.cht);;All files (*.*)",
        )
        if not path:
            return
        try:
            imported = self.parse_cht_file(path)
        except (OSError, UnicodeError, ValueError) as exc:
            QMessageBox.warning(self, "BlackBoxEmu", f"Не удалось прочитать файл .cht: {exc}" if self.language == "RU" else f"Unable to read .cht file: {exc}")
            return
        existing_codes = {
            str((self.items.item(i).data(Qt.UserRole) or {}).get("code", "")).strip()
            for i in range(self.items.count())
        }
        count = 0
        for entry in imported:
            if entry["code"] not in existing_codes:
                self._append_entry(entry)
                existing_codes.add(entry["code"])
                count += 1
        self._show_import_success(count)

    def _show_import_success(self, count):
        """Show import feedback using the framed BlackBoxEmu notice style."""
        is_ru = self.language == "RU"
        message = (
            f"Добавлено читов: {int(count)}"
            if is_ru else f"Cheats added: {int(count)}"
        )
        self._show_cheat_notice(
            message,
            title="Импорт читов" if is_ru else "Cheat import",
        )

    def _show_cheat_notice(self, message, title=None):
        """Show concise cheat feedback in the active BlackBoxEmu theme."""
        is_ru = self.language == "RU"
        # Keep this compact notice visually consistent with MainWindowDiagnosticsMixin
        # -> show_system_information(): same three theme palettes, title strip,
        # bordered content surface, bright foreground text and button treatment.
        palettes = {
            "TEAL": {
                "window": "#111827", "panel": "#0E3540", "panel2": "#0B5960",
                "border": "#159AA5", "accent": "#00F2FE", "hover": "#087A7E",
                "pressed": "#06494E", "text": "#F4FFFF",
            },
            "GRAPHITE": {
                "window": "#1C1C1E", "panel": "#242426", "panel2": "#2C2C2E",
                "border": "#0A84FF", "accent": "#0A84FF", "hover": "#245F91",
                "pressed": "#123F6A", "text": "#F2F2F7",
            },
            "STEEL_AQUA": {
                "window": "#1A2433", "panel": "#233245", "panel2": "#2A3A4E",
                "border": "#56C4DC", "accent": "#56C4DC", "hover": "#40556C",
                "pressed": "#2A3A4E", "text": "#F3F7FB",
            },
        }
        c = palettes.get(self._tool_theme, palettes["TEAL"])

        dialog = QDialog(self, Qt.Dialog | Qt.FramelessWindowHint)
        dialog.setObjectName("CheatImportNoticeDialog")
        dialog.setWindowTitle(
            str(title or ("Уведомление" if is_ru else "Notice"))
        )
        dialog.setAttribute(Qt.WA_TranslucentBackground, True)
        dialog.resize(410, 158)

        outer = QVBoxLayout(dialog)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        surface = QFrame(dialog)
        surface.setObjectName("CheatImportNoticeSurface")
        surface.setStyleSheet(
            f"QFrame#CheatImportNoticeSurface {{ background: {c['window']}; border: 1px solid {c['border']}; border-radius: 12px; }}"
            f"QLabel {{ color: {c['text']}; background: transparent; border: none; }}"
            f"QFrame#CheatImportMessagePanel {{ background: {c['panel']}; border: 1px solid {c['border']}; border-radius: 7px; }}"
            f"QPushButton {{ background: {c['panel2']}; color: {c['text']}; border: 1px solid {c['accent']}; border-radius: 7px; padding: 3px 10px; font-size: 10px; font-weight: 700; min-height: 22px; }}"
            f"QPushButton:hover {{ background: {c['hover']}; }} QPushButton:pressed {{ background: {c['pressed']}; }}"
        )
        outer.addWidget(surface)

        root_layout = QVBoxLayout(surface)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        title_bar = QFrame(surface)
        title_bar.setObjectName("CheatImportNoticeTitleBar")
        title_bar.setStyleSheet(
            f"QFrame#CheatImportNoticeTitleBar {{ background: {c['panel2']}; border: none; border-top-left-radius: 11px; border-top-right-radius: 11px; }}"
        )
        title_layout = QHBoxLayout(title_bar)
        title_layout.setContentsMargins(12, 5, 5, 5)
        title_layout.setSpacing(6)
        title_label = QLabel("BlackBoxEmu")
        title_label.setStyleSheet(f"font-size: 12px; font-weight: 800; color: {c['text']};")
        title_layout.addWidget(title_label, 1)
        close_title = QPushButton("✕")
        close_title.setFixedSize(28, 28)
        close_title.setFocusPolicy(Qt.NoFocus)
        close_title.setCursor(Qt.PointingHandCursor)
        close_title.setToolTip("Закрыть" if is_ru else "Close")
        close_title.setStyleSheet(
            f"QPushButton {{ color: {c['text']}; background: transparent; border: none; border-radius: 5px; padding: 0px; margin: 0px; min-width: 28px; max-width: 28px; min-height: 28px; max-height: 28px; font-family: 'Segoe UI Symbol'; font-size: 15px; font-weight: 600; }}"
            f"QPushButton:hover {{ background: {c['hover']}; }} QPushButton:pressed {{ background: {c['pressed']}; }}"
        )
        close_title.clicked.connect(dialog.reject)
        title_layout.addWidget(close_title, 0, Qt.AlignRight | Qt.AlignVCenter)
        root_layout.addWidget(title_bar)
        enable_dialog_drag(dialog, title_bar, title_label)

        body = QVBoxLayout()
        body.setContentsMargins(10, 9, 10, 9)
        body.setSpacing(8)
        root_layout.addLayout(body, 1)
        message_panel = QFrame(surface)
        message_panel.setObjectName("CheatImportMessagePanel")
        message_layout = QVBoxLayout(message_panel)
        message_layout.setContentsMargins(10, 9, 10, 9)
        message_label = QLabel(message, message_panel)
        message_label.setAlignment(Qt.AlignCenter)
        message_label.setWordWrap(True)
        # Explicitly bright white/high-contrast foreground in every theme.
        message_label.setStyleSheet(
            f"color: {c['text']}; background: transparent; font-size: 13px; font-weight: 700;"
        )
        message_layout.addWidget(message_label)
        body.addWidget(message_panel, 1)

        actions = QHBoxLayout()
        actions.addStretch(1)
        ok_button = QPushButton("ОК" if is_ru else "OK")
        ok_button.setFixedSize(82, 28)
        ok_button.setCursor(Qt.PointingHandCursor)
        ok_button.clicked.connect(dialog.accept)
        actions.addWidget(ok_button)
        actions.addStretch(1)
        body.addLayout(actions)
        dialog.exec_()

    def _export_cht(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Экспорт читов" if self.language == "RU" else "Export cheats", "cheats.cht",
            "Libretro cheat files (*.cht)",
        )
        if not path:
            return
        if not path.casefold().endswith(".cht"):
            path += ".cht"
        try:
            write_libretro_cht(path, self.entries())
        except OSError as exc:
            QMessageBox.warning(self, "BlackBoxEmu", str(exc))

    def entries(self):
        result = []
        for index in range(self.items.count()):
            item = self.items.item(index)
            data = item.data(Qt.UserRole)
            data = data if isinstance(data, dict) else {}
            code = str(data.get("code", "")).strip()
            if code:
                result.append({
                    "description": str(data.get("description", "") or f"Cheat {index + 1}"),
                    "code": code,
                    "enabled": item.checkState() == Qt.Checked,
                })
        return result


class MainWindowLibretroToolsMixin:
    def _active_cheat_profile_key(self):
        path = getattr(getattr(self, "bridge", None), "current_rom_path", None)
        if not path:
            return None
        try:
            return os.path.normcase(os.path.abspath(path))
        except (OSError, TypeError, ValueError):
            return str(path)

    def _persist_auxiliary_preferences(self, *, cheat_profiles_by_game=None,
                                       libretro_input_devices_by_engine=None):
        panel = getattr(self, "settings_panel", None)
        store = getattr(panel, "store", None) if panel is not None else None
        if store is None or not hasattr(store, "save_auxiliary_preferences"):
            return False
        try:
            saved = store.save_auxiliary_preferences(
                cheat_profiles_by_game=cheat_profiles_by_game,
                libretro_input_devices_by_engine=libretro_input_devices_by_engine,
            )
        except (OSError, ValueError, TypeError) as exc:
            print("[Settings] Could not persist game/input profiles:", repr(exc))
            return False
        panel.data.update(saved)
        return True

    def _configured_peripheral_engine(self):
        """Resolve the engine for input profiles even before a ROM is loaded."""
        bridge = getattr(self, "bridge", None)
        active = str(getattr(bridge, "_active_engine", "") or "").casefold() if bridge is not None else ""
        if bool(getattr(self, "is_rom_loaded", False)) and active in {"genesis", "bsnes", "nestopia", "mgba"}:
            return active
        panel = getattr(self, "settings_panel", None)
        if panel is None:
            return active if active in {"genesis", "bsnes", "nestopia", "mgba"} else ""
        configured = canonical_engine(panel.engine_combo.currentData() if hasattr(panel, "engine_combo") else "auto")
        if configured == "auto":
            system = panel.system_combo.currentData() if hasattr(panel, "system_combo") else ""
            try:
                configured = engine_for_system(system)
            except (KeyError, TypeError, ValueError):
                configured = ""
        return configured if configured in {"genesis", "bsnes", "nestopia", "mgba"} else ""

    def _report_libretro_tool_open_error(self, tool_name, exc):
        detail = traceback.format_exc()
        print(f"[UI][LIBRETRO_TOOLS] {tool_name} failed to open: {exc!r}\n{detail}")
        QMessageBox.critical(
            self, "BlackBoxEmu",
            (f"Не удалось открыть окно {tool_name}. Подробности записаны в runtime log.\n\n{exc}"
             if self.current_lang == "RU" else
             f"Unable to open {tool_name}. Details were written to the runtime log.\n\n{exc}"),
        )

    def open_libretro_input_devices(self):
        """Open the selected core's two-player device profile, even before ROM launch."""
        bridge = getattr(self, "bridge", None)
        engine = self._configured_peripheral_engine()
        if bridge is None or not engine:
            self.menu_action(
                "Выбери поддерживаемое ядро в Настройки → Системные." if self.current_lang == "RU"
                else "Select a supported core in Settings → Systems."
            )
            return
        try:
            getter = getattr(bridge, "get_controller_port_devices", None)
            setter = getattr(bridge, "set_controller_port_devices", None)
            if not callable(getter) or not callable(setter):
                raise RuntimeError("Native bridge does not expose controller-port profile methods")
            panel = getattr(self, "settings_panel", None)
            saved_profiles = getattr(panel, "data", {}).get("libretro_input_devices_by_engine", {}) if panel is not None else {}
            devices = getter(engine)
            dialog = LibretroInputDevicesDialog(
                self, engine, devices, self.current_lang,
                getattr(self, "current_theme", "TEAL"),
            )
            if dialog.exec_() != QDialog.Accepted:
                return
            # Expose two player ports in the UI, while preserving any advanced
            # port values already stored in the internal Libretro profile.
            updated_devices = dict(devices or {})
            updated_devices.update(dialog.selected_devices())
            applied = bool(setter(engine, updated_devices))
            profiles = dict(saved_profiles) if isinstance(saved_profiles, dict) else {}
            profiles[engine] = {str(port): int(device) for port, device in updated_devices.items()}
            if not self._persist_auxiliary_preferences(libretro_input_devices_by_engine=profiles):
                raise RuntimeError("Unable to persist the input device profile")
            if bool(getattr(self, "is_rom_loaded", False)) and not applied:
                message = (
                    "Профиль сохранён, но активный native bridge не применил устройства. Пересобери bridge из bridge.c."
                    if self.current_lang == "RU" else
                    "The profile was saved, but the active native bridge did not apply the devices. Rebuild the bridge from bridge.c."
                )
            else:
                message = (
                    "Профиль устройств сохранён для выбранного ядра и будет применён при запуске игры."
                    if self.current_lang == "RU" else
                    "The device profile was saved for the selected core and will be applied when a game starts."
                ) if not bool(getattr(self, "is_rom_loaded", False)) else (
                    "Типы устройств применены и сохранены для текущего ядра."
                    if self.current_lang == "RU" else
                    "Device types applied and saved for the active core."
                )
            self.menu_action(message)
        except Exception as exc:
            self._report_libretro_tool_open_error("Устройства ввода" if self.current_lang == "RU" else "Input Devices", exc)

    def _apply_cheat_profile(self, entries):
        bridge = getattr(self, "bridge", None)
        if bridge is None or not bridge.core_cheat_api_available():
            return False
        if not bridge.core_cheat_reset():
            return False
        ok = True
        for index, entry in enumerate(entries or []):
            code = str(entry.get("code", "")).strip()
            if not code:
                continue
            if not bridge.core_cheat_set(index, bool(entry.get("enabled", True)), code):
                ok = False
                break
        if not ok:
            # Avoid leaving a partially applied profile when one code is rejected.
            bridge.core_cheat_reset()
        return ok

    def apply_saved_cheats_for_current_game(self):
        """Apply a ROM's saved cheat list immediately after its core is loaded."""
        bridge = getattr(self, "bridge", None)
        if not self.is_rom_loaded or bridge is None:
            return False
        try:
            if not bridge.core_cheat_api_available():
                return False
            key = self._active_cheat_profile_key()
            profiles = getattr(getattr(self, "settings_panel", None), "data", {}).get("cheat_profiles_by_game", {})
            entries = profiles.get(key, []) if key and isinstance(profiles, dict) else []
            if entries:
                return self._apply_cheat_profile(entries)
            return bool(bridge.core_cheat_reset())
        except Exception as exc:
            print("[Cheats] Saved profile could not be applied:", repr(exc))
            return False

    def open_libretro_cheats(self):
        bridge = getattr(self, "bridge", None)
        if not bool(getattr(self, "is_rom_loaded", False)) or bridge is None:
            self.menu_action("Сначала загрузи игру." if self.current_lang == "RU" else "Load a game first.")
            return
        try:
            api_check = getattr(bridge, "core_cheat_api_available", None)
            api_available = bool(callable(api_check) and api_check())
            key = self._active_cheat_profile_key()
            if not key:
                self.menu_action("Не удалось определить текущую игру." if self.current_lang == "RU" else "Unable to identify the current game.")
                return
            panel = getattr(self, "settings_panel", None)
            profiles = getattr(panel, "data", {}).get("cheat_profiles_by_game", {}) if panel is not None else {}
            profiles = dict(profiles) if isinstance(profiles, dict) else {}
            entries = [dict(item) for item in profiles.get(key, []) if isinstance(item, dict)]
            dialog = CheatManagerDialog(self, entries, self.current_lang, getattr(self, "current_theme", "TEAL"))
            if dialog.exec_() != QDialog.Accepted:
                return
            updated = dialog.entries()
            if api_available and not self._apply_cheat_profile(updated):
                self.menu_action("Ядро не приняло один или несколько кодов. Проверь формат кодов для этого ядра." if self.current_lang == "RU" else "The core rejected one or more codes. Check the code format for this core.")
                return
            profiles[key] = updated
            if not self._persist_auxiliary_preferences(cheat_profiles_by_game=profiles):
                raise RuntimeError("Unable to persist this game's cheat profile")
            message = (
                "Читы применены и сохранены для текущей игры." if api_available else
                "Список читов сохранён для игры, но native bridge пока не применяет коды. Пересобери bridge с Cheat API."
            ) if self.current_lang == "RU" else (
                "Cheats applied and saved for the current game." if api_available else
                "The game's cheat list was saved, but the native bridge cannot apply codes yet. Rebuild the bridge with Cheat API support."
            )
            self.menu_action(message)
        except Exception as exc:
            self._report_libretro_tool_open_error("Менеджер читов" if self.current_lang == "RU" else "Cheat Manager", exc)

