# -*- coding: utf-8 -*-
"""Save-slot UI and asynchronous save-state operations for MainWindow.

The mixin owns save-slot navigation and state-operation orchestration. Core
serialization remains in StateOperationThread, while slow Library source
resolution is delegated to the existing asynchronous library-load worker.
"""
from __future__ import annotations

import os
import time

from PyQt5.QtCore import Qt, QTimer, QThread, pyqtSignal
from PyQt5.QtGui import QFontMetrics

from gui.ui_metrics import CARD_ROW_HEIGHT_FULLSCREEN, CARD_ROW_HEIGHT_WINDOWED

SAVE_SLOT_COUNT = 20

class StateOperationThread(QThread):
    """Run a libretro save/load operation without blocking the Qt UI thread.

    The frame timer is stopped before the worker starts, so the core is not
    running concurrently with retro_serialize/retro_unserialize.
    """
    operation_finished = pyqtSignal(str, bool, object, object, str)

    def __init__(self, bridge, operation, slot, parent=None):
        super().__init__(parent)
        self.bridge = bridge
        self.operation = str(operation)
        self.slot = int(slot)

    def run(self):
        try:
            if self.operation == "save":
                ok, path, reason = self.bridge.save_state(self.slot)
            else:
                ok, path, reason = self.bridge.load_state(self.slot)
            self.operation_finished.emit(self.operation, bool(ok), path, self.slot, str(reason or ""))
        except Exception as exc:
            self.operation_finished.emit(self.operation, False, None, self.slot, f"exception:{exc}")


class MainWindowSavesMixin:
    """Save page navigation and asynchronous save/load operations."""

    def _saves_page_is_fullscreen(self):
        """Return whether the Saves page should retain the fullscreen presentation."""
        return bool(self.isFullScreen() or getattr(self, "immersive_fullscreen", False))
    def _apply_saves_page_presentation(self, force=False):
        """Keep save-page layout mode-specific without changing save behaviour.

        Fullscreen intentionally preserves the legacy controller legend and 25px
        single-line slots. Windowed mode drops the legend and uses compact
        two-line 28px rows. Its scrollbar is hidden because all ten rows per
        column fit in the standard window; fullscreen keeps its legacy policy.
        """
        if not hasattr(self, "saves_page") or not hasattr(self, "saves_info"):
            return
        fullscreen = self._saves_page_is_fullscreen()
        previous = getattr(self, "_saves_fullscreen_layout", None)
        if not force and previous is fullscreen:
            return
        self._saves_fullscreen_layout = fullscreen
        mode = "fullscreen" if fullscreen else "windowed"
        self.saves_page.setProperty("saveLayoutMode", mode)
        self.saves_info.setVisible(fullscreen)
        saves_layout = self.saves_page.layout()
        if saves_layout is not None:
            if fullscreen:
                saves_layout.setContentsMargins(18, 18, 18, 18)
                saves_layout.setSpacing(8)
                if hasattr(self, "state_slots_grid"):
                    self.state_slots_grid.setVerticalSpacing(4)
                    self.state_slots_grid.setContentsMargins(3, 3, 3, 3)
            else:
                # Small page/grid margins and 28px rows fit all ten slots per
                # column in the standard 900x550 window, without changing any
                # fullscreen measurements.
                # Reserve enough vertical room for all ten 28px slot rows at
                # the standard 900x550 window size. The row size and its two-line
                # labels stay unchanged; only excess outer/grid gaps are removed.
                saves_layout.setContentsMargins(14, 8, 14, 8)
                saves_layout.setSpacing(4)
                if hasattr(self, "state_slots_grid"):
                    self.state_slots_grid.setVerticalSpacing(1)
                    self.state_slots_grid.setContentsMargins(2, 0, 2, 0)
        for button in getattr(self, "state_slot_buttons", ()):
            height = CARD_ROW_HEIGHT_FULLSCREEN if fullscreen else CARD_ROW_HEIGHT_WINDOWED
            button.setMinimumHeight(height)
            button.setMaximumHeight(height)
        # Windowed mode intentionally has no visible scrollbar; the standard
        # 900x550 layout fits all twenty slots in two columns at 28px per row.
        # Preserve the previous as-needed scrollbar in fullscreen mode.
        if hasattr(self, "state_slots_scroll"):
            self.state_slots_scroll.setVerticalScrollBarPolicy(
                Qt.ScrollBarAsNeeded if fullscreen else Qt.ScrollBarAlwaysOff
            )
        widgets = [self.saves_page, self.saves_info, *getattr(self, "state_slot_buttons", ())]
        for widget in widgets:
            style = widget.style()
            style.unpolish(widget)
            style.polish(widget)
            widget.update()
        self.saves_page.updateGeometry()
        self._refresh_save_slot_labels_layout()
    def _saves_nav_button(self, index):
        """Return the single widget represented by a saves navigation index."""
        if 0 <= index < SAVE_SLOT_COUNT:
            buttons = getattr(self, "state_slot_buttons", ())
            return buttons[index] if index < len(buttons) else None
        action_index = index - SAVE_SLOT_COUNT
        actions = getattr(self, "_saves_action_buttons", ())
        return actions[action_index] if 0 <= action_index < len(actions) else None
    @staticmethod
    def _set_saves_nav_marker(button, selected):
        if button is None:
            return
        selected = bool(selected)
        changed = (
            button.property("navSelected") != selected
            or button.property("gamepadSelected") != selected
        )
        if not changed:
            return
        button.setProperty("navSelected", selected)
        button.setProperty("gamepadSelected", selected)
        button.style().unpolish(button)
        button.style().polish(button)
        button.update()
    def _update_saves_gamepad_selection(self):
        """Highlight exactly one item, updating only the old/new widgets."""
        selected_index = max(0, min(SAVE_SLOT_COUNT + 3, int(getattr(self, "_saves_nav_index", 0))))
        self._saves_nav_index = selected_index
        previous_index = getattr(self, "_saves_visual_index", None)
        new_button = self._saves_nav_button(selected_index)
        if (
            selected_index < SAVE_SLOT_COUNT
            and hasattr(self, "state_slots_scroll")
            and new_button is not None
            and self._saves_page_is_fullscreen()
        ):
            # In windowed mode all ten rows fit at once: never auto-scroll a
            # partially visible slot. In fullscreen, scroll only if Qt reports
            # that the selected slot is actually outside the viewport (no extra
            # 8px margin that can produce half-row movement).
            self.state_slots_scroll.ensureWidgetVisible(new_button, 0, 0)
        if previous_index == selected_index:
            return

        old_button = self._saves_nav_button(previous_index) if isinstance(previous_index, int) else None
        self._set_saves_nav_marker(old_button, False)
        self._set_saves_nav_marker(new_button, True)
        self._saves_visual_index = selected_index
    def _saves_gamepad_move(self, dx, dy):
        """Move through slots and actions as one stable 2-column spatial grid."""
        idx = max(0, min(SAVE_SLOT_COUNT + 3, int(getattr(self, "_saves_nav_index", 0))))
        grid = tuple((row, row + 10) for row in range(10)) + ((20, 21), (22, 23))
        row = next(i for i, cells in enumerate(grid) if idx in cells)
        col = 1 if grid[row][1] == idx else 0

        if dy < 0:
            row = max(0, row - 1)
        elif dy > 0:
            row = min(len(grid) - 1, row + 1)
        if dx < 0:
            col = 0
        elif dx > 0:
            col = 1

        self._saves_nav_index = grid[row][col]
        if self._saves_nav_index < SAVE_SLOT_COUNT:
            self.select_state_slot(self._saves_nav_index + 1)
        else:
            self._update_saves_gamepad_selection()
        self.setFocus()
    def _saves_gamepad_save(self):
        """X saves a slot, or activates Save when the Save action is focused."""
        idx = int(getattr(self, "_saves_nav_index", 0))
        if idx == SAVE_SLOT_COUNT:
            self.save_selected_button.click()
        elif 0 <= idx < SAVE_SLOT_COUNT:
            self.save_selected_state()
    def _saves_gamepad_load(self):
        """A loads a slot, or confirms the currently focused saves action."""
        idx = int(getattr(self, "_saves_nav_index", 0))
        if idx == SAVE_SLOT_COUNT:
            self.save_selected_button.click()
        elif idx == SAVE_SLOT_COUNT + 1:
            self.load_selected_button.click()
        elif idx == SAVE_SLOT_COUNT + 2:
            self.delete_selected_button.click()
        elif idx == SAVE_SLOT_COUNT + 3:
            self.return_game_from_saves_button.click()
        elif 0 <= idx < SAVE_SLOT_COUNT:
            self.load_selected_state()
    def _saves_gamepad_delete(self):
        """Y deletes a slot, or activates Delete when the Delete action is focused."""
        idx = int(getattr(self, "_saves_nav_index", 0))
        if idx == SAVE_SLOT_COUNT + 2:
            self.delete_selected_button.click()
        elif 0 <= idx < SAVE_SLOT_COUNT:
            self.delete_selected_state()
    def select_state_slot(self, slot):
        # Slot selection is locked for mouse, keyboard and controller routes
        # while the state worker is still operating on its captured slot.
        if self._state_operation_busy():
            return
        new_slot = max(1, min(SAVE_SLOT_COUNT, int(slot)))
        old_slot = int(getattr(self, "selected_state_slot", 1))
        self.selected_state_slot = new_slot
        if hasattr(self, "_saves_nav_index"):
            self._saves_nav_index = new_slot - 1
        buttons = getattr(self, "state_slot_buttons", ())
        if old_slot != new_slot:
            old_button = buttons[old_slot - 1] if 1 <= old_slot <= len(buttons) else None
            new_button = buttons[new_slot - 1] if 1 <= new_slot <= len(buttons) else None
            if old_button is not None:
                old_button.setChecked(False)
            if new_button is not None:
                new_button.setChecked(True)
        self._update_saves_gamepad_selection()
        self.menu_action(
            (f"Выбран слот {self.selected_state_slot}" if self.current_lang == "RU" else f"Slot {self.selected_state_slot} selected")
        )
    def _refresh_save_slot_labels_layout(self):
        """Use readable two-line labels in windowed mode and legacy labels fullscreen."""
        if not hasattr(self, "state_slot_buttons"):
            return
        windowed = not self._saves_page_is_fullscreen()
        for button in self.state_slot_buttons:
            payload = getattr(button, "_bb_slot_label", None)
            if not payload:
                continue
            slot, game, saved, ru = payload
            prefix = f"Слот {slot}  •  {game}" if ru else f"Slot {slot}  •  {game}"
            one_line = prefix + (f"   ·   {saved}" if saved else "")
            if windowed:
                # Put the timestamp on its own line so a normal window can show
                # the complete slot text without relying on a hover tooltip.
                # The source name usually fits the two-column slot width; retain
                # its full unelided value and the complete date/time below it.
                button.setText(f"{prefix}\n{saved}" if saved else prefix)
            else:
                # Preserve the old fullscreen presentation exactly: one compact
                # line. Native hover tooltips are disabled for save slots.
                metrics = QFontMetrics(button.font())
                available = max(0, button.width() - 24)
                if available > 0:
                    button.setText(metrics.elidedText(one_line, Qt.ElideMiddle, available))
                else:
                    button.setText(one_line)
            button.setToolTip("")
    def refresh_state_slots(self):
        if not hasattr(self, "state_slot_buttons"):
            return
        try:
            slots = self.bridge.get_state_slots()
        except Exception:
            slots = [{"slot": i, "exists": False} for i in range(1, SAVE_SLOT_COUNT + 1)]
        ru = self.current_lang == "RU"
        for item, button in zip(slots, self.state_slot_buttons):
            slot = int(item.get("slot", 0))
            if item.get("exists"):
                game = item.get("game_name") or ("Игра" if ru else "Game")
                saved = item.get("saved_at") or ""
                button._bb_slot_label = (slot, game, saved, ru)
            else:
                button._bb_slot_label = None
                button.setText((f"Слот {slot}  •  пусто" if ru else f"Slot {slot}  •  empty"))
            button.setChecked(slot == self.selected_state_slot)
        self._refresh_save_slot_labels_layout()
        refresh = getattr(self, "_refresh_status_context", None)
        if callable(refresh):
            refresh()
    def _set_state_action_buttons_enabled(self, enabled):
        enabled = bool(enabled)
        for name in (
            "save_selected_button", "load_selected_button",
            "delete_selected_button", "return_game_from_saves_button",
        ):
            button = getattr(self, name, None)
            if button is not None:
                button.setEnabled(enabled)
        # The worker result is bound to the slot passed at start. Lock selection
        # too, so the visible selection cannot imply a different in-flight slot.
        for button in getattr(self, "state_slot_buttons", ()):
            button.setEnabled(enabled)
    def _state_operation_busy(self):
        """Return true through both the operation and QThread-finished handoff."""
        if getattr(self, "_state_operation_pending", False):
            return True
        worker = getattr(self, "_state_worker", None)
        if worker is None:
            return False
        try:
            return bool(worker.isRunning())
        except (AttributeError, RuntimeError):
            # A deleted Qt wrapper cannot still be running from this object's
            # point of view; the authoritative pending flag was checked above.
            return False
    def _start_state_operation(self, operation, slot):
        if self._state_operation_busy() or getattr(self, "_game_load_busy", False):
            return False
        self._state_operation_pending = True
        # Stop all existing inputs before the core's serialize/unserialize call.
        # Otherwise a held key/button can remain logically pressed throughout the
        # paused operation and reappear as an unwanted action when the game resumes.
        try:
            self._release_all_input_states()
        except Exception as exc:
            print(f"[Input] save-state pre-release warning: {exc!r}")
        self._refresh_status_context()
        self._state_resume_after_operation = not bool(getattr(self, "game_paused", False))
        if hasattr(self, "render_timer"):
            self.render_timer.stop()
        self.game_paused = True
        self._set_state_action_buttons_enabled(False)
        self._state_worker = StateOperationThread(self.bridge, operation, int(slot), self)
        self._state_worker.operation_finished.connect(self._finish_state_operation)
        # operation_finished is emitted from run() before QThread has fully
        # returned. Keep the worker reference until QThread.finished so a
        # simultaneous window close cannot unload the bridge while serialization
        # is still unwinding. The UI thread remains non-blocking.
        self._state_worker.finished.connect(self._on_state_worker_finished)
        self._state_worker.finished.connect(self._state_worker.deleteLater)
        self._state_worker.start()
        return True
    def _finish_state_operation(self, operation, ok, path, completed_slot, reason):
        try:
            try:
                slot = int(completed_slot)
            except (TypeError, ValueError):
                slot = int(self.selected_state_slot)
            if operation == "save":
                if ok:
                    name = os.path.basename(path) if path else "state"
                    message = (f"Слот {slot} сохранён: {name}" if self.current_lang == "RU"
                               else f"Slot {slot} saved: {name}")
                    self._show_toast(message)
                    self._rumble_all_controllers(duration_ms=100, intensity=0x3600)
                    self.refresh_state_slots()
                else:
                    messages_ru = {
                        "no_rom": "Сначала загрузите игру",
                        "api_unavailable": "Save State недоступен в текущем ядре",
                        "serialize_failed": "Не удалось сериализовать состояние",
                        "invalid_size": "Ядро вернуло неверный размер состояния",
                        "metadata_unavailable": "Индекс сохранений повреждён или недоступен. Файл слота не перезаписан.",
                        "metadata_failed": "Файл состояния записан, но не удалось обновить список слотов. Проверьте папку states.",
                    }
                    messages_en = {
                        "no_rom": "Load a game first",
                        "api_unavailable": "Save State is unavailable in the current core",
                        "serialize_failed": "Failed to serialize state",
                        "invalid_size": "The core returned an invalid state size",
                        "metadata_unavailable": "The save-slot index is damaged or unavailable. The slot file was not replaced.",
                        "metadata_failed": "The state file was written, but the slot index could not be updated. Check the states folder.",
                    }
                    self._show_state_error((messages_ru if self.current_lang == "RU" else messages_en).get(reason, "Ошибка сохранения состояния" if self.current_lang == "RU" else "State save failed"))
            else:
                # Keep the slot returned by StateOperationThread; the user's
                # currently selected slot is not the transaction identifier.
                if ok:
                    slots = self.bridge.get_state_slots() if hasattr(self.bridge, "get_state_slots") else []
                    item = next((x for x in slots if int(x.get("slot", -1)) == slot), None)
                    saved_rom = (item or {}).get("rom_path")
                    message = (
                        f"Слот {slot} загружен: {(item or {}).get('game_name') or os.path.basename(saved_rom or 'game')}"
                        if self.current_lang == "RU" else
                        f"Slot {slot} loaded: {(item or {}).get('game_name') or os.path.basename(saved_rom or 'game')}"
                    )
                    self._show_toast(message)
                    self._rumble_all_controllers(duration_ms=100, intensity=0x3600)
                    self.screen_label.update()
                    self.refresh_state_slots()
                else:
                    messages_ru = {
                        "no_rom": "Сначала загрузите игру",
                        "api_unavailable": "Load State недоступен в текущем ядре",
                        "not_found": "Слот сохранения ещё не создан",
                        "empty": "Файл состояния пуст",
                        "rom_mismatch": "Состояние относится к другой версии игры",
                        "unsafe_path": "Недопустимый путь файла состояния",
                        "unserialize_failed": "Не удалось загрузить состояние",
                    }
                    messages_en = {
                        "no_rom": "Load a game first",
                        "api_unavailable": "Load State is unavailable in the current core",
                        "not_found": "The save slot has not been created yet",
                        "empty": "The state file is empty",
                        "rom_mismatch": "The state belongs to a different game version",
                        "unsafe_path": "Invalid state-file path",
                        "unserialize_failed": "Failed to load state",
                    }
                    self._show_state_error((messages_ru if self.current_lang == "RU" else messages_en).get(reason, "Ошибка загрузки состояния" if self.current_lang == "RU" else "State load failed"))
        finally:
            self._state_operation_pending = False
            self._refresh_status_context()
            self._set_state_action_buttons_enabled(True)
            if getattr(self, "_shutdown_requested", False):
                # Do not resume the game while closeEvent is waiting for the
                # worker to leave run(). _on_state_worker_finished() performs
                # the deferred close after QThread.finished.
                self._state_resume_after_operation = False
            else:
                if self._state_resume_after_operation and not getattr(self, "_closing", False):
                    self.game_paused = False
                self._state_resume_after_operation = False
                if hasattr(self, "render_timer") and not getattr(self, "_closing", False):
                    self._next_frame_time = time.perf_counter()
                    self._arm_render_timer()
    def _on_state_worker_finished(self):
        worker = self._state_worker
        self._state_worker = None
        if getattr(self, "_shutdown_requested", False) and not getattr(self, "_closing", False):
            self._shutdown_requested = False
            QTimer.singleShot(0, self.close)
        return worker
    def _save_state_slot(self, slot):
        if not self.is_rom_loaded:
            self._show_state_error("Сначала загрузите игру" if self.current_lang == "RU" else "Load a game first")
            return False
        if getattr(self, "_game_load_busy", False):
            return False
        if self._state_operation_busy():
            return False
        return self._start_state_operation("save", slot)
    def _load_state_slot(self, slot):
        """Load a state, resolving Library sources without blocking the GUI thread."""
        if self._state_operation_busy() or getattr(self, "_game_load_busy", False):
            return False
        slots = self.bridge.get_state_slots() if hasattr(self.bridge, "get_state_slots") else []
        item = next((entry for entry in slots if int(entry.get("slot", -1)) == int(slot)), None)
        if not item or not item.get("exists"):
            self._show_state_error("Слот сохранения ещё не создан" if self.current_lang == "RU" else "The save slot has not been created yet")
            return False

        saved_rom = item.get("rom_path")
        source_path = item.get("source_path") or saved_rom
        source_kind = str(item.get("source_kind") or "none").lower()
        current_rom = getattr(self.bridge, "current_rom_path", None)
        saved_fingerprint = item.get("rom_fingerprint")
        same_game = bool(
            current_rom and saved_rom and
            os.path.normcase(os.path.abspath(current_rom)) == os.path.normcase(os.path.abspath(saved_rom))
        )

        # Fingerprints can require disk I/O (including a legacy full-file hash).
        # For Library saves, the existing worker checks both the running title
        # and the saved Library source before deciding whether to reuse or load.
        if not same_game and source_kind != "library" and current_rom and os.path.isfile(current_rom) and saved_fingerprint:
            matcher = getattr(self.bridge, "rom_fingerprint_matches", None)
            if callable(matcher):
                same_game = bool(matcher(saved_fingerprint, current_rom))
            elif hasattr(self.bridge, "get_rom_fingerprint"):
                current_fingerprint = self.bridge.get_rom_fingerprint(current_rom)
                same_game = bool(current_fingerprint and saved_fingerprint == current_fingerprint)

        # Drag & Drop is intentionally session-only; never resurrect its source.
        if source_kind == "drag_drop" and not same_game:
            self._show_state_error(
                "Сначала снова сделайте Drag & Drop этой игры, затем выполните Load State"
                if self.current_lang == "RU" else
                "Drag & Drop this game again, then use Load State"
            )
            return False

        if not same_game and source_kind == "library":
            if not source_path or not os.path.isfile(source_path):
                self._show_state_error(
                    "Игра из библиотеки больше не найдена" if self.current_lang == "RU" else
                    "The Library game could not be found"
                )
                return False
            return self._start_library_game_load(
                source_path,
                source_kind="library",
                preferred_archive_member=item.get("archive_member"),
                expected_fingerprint=saved_fingerprint,
                prefer_current_match=bool(current_rom and saved_fingerprint),
                state_slot=int(slot),
            )

        if source_kind == "library" and same_game and hasattr(self.bridge, "set_state_source"):
            self.bridge.set_state_source(
                source_path,
                "library",
                archive_member=getattr(self.bridge, "current_archive_member", None),
            )

        # Drag/drop and legacy/unspecified sources are session-only.
        if not same_game and source_kind not in {"library", "drag_drop"}:
            self._show_state_error(
                "Сначала снова загрузите игру (Drag & Drop), затем выполните Load State"
                if self.current_lang == "RU" else
                "Load the game again (Drag & Drop), then use Load State"
            )
            return False

        return self._start_state_operation("load", slot)

    def open_saves_from_game(self):
        """Open the Save/Load slots page from the paused game menu.

        Saving is intentionally explicit: the user first opens the 10-slot list,
        chooses a slot, then presses Save. This prevents accidental overwrites.
        """
        if not self.is_rom_loaded:
            self._show_state_error("Сначала загрузите игру" if self.current_lang == "RU" else "Load a game first")
            return
        self._release_all_input_states()
        self.saves_from_game = True
        self.game_menu_open = False
        self.game_paused = True
        for state in getattr(self, "stick_states", {}).values():
            state.update({"up": False, "down": False, "left": False, "right": False})
        if hasattr(self, "game_menu"):
            self.game_menu.hide()
        self.pages.setCurrentIndex(2)
        theme_getter = getattr(self, "_current_theme_stylesheet", None)
        theme_apply = getattr(self, "_apply_saves_theme_styles", None)
        if callable(theme_getter) and callable(theme_apply):
            theme_apply(theme_getter())
        self._apply_saves_page_presentation(force=True)
        self._saves_nav_index = max(0, min(SAVE_SLOT_COUNT - 1, int(self.selected_state_slot) - 1))
        self.refresh_state_slots()
        self._update_saves_gamepad_selection()
        self.setFocus()
    def return_to_game_from_saves(self):
        """Return from the Save/Load slots page to the running game."""
        if self._state_operation_busy():
            self.menu_action(
                "Подождите: операция с сохранением ещё выполняется"
                if self.current_lang == "RU" else
                "Please wait: the save-state operation is still running"
            )
            return False
        self.saves_from_game = False
        self.game_paused = False
        self.game_menu_open = False
        for state in getattr(self, "stick_states", {}).values():
            state.update({"up": False, "down": False, "left": False, "right": False})
        if hasattr(self, "game_menu"):
            self.game_menu.hide()
        self.pages.setCurrentIndex(0)
        self.gui_nav_index = 0
        self._update_gui_selection()
        self.setFocus()
        if hasattr(self, "render_timer") and self.is_rom_loaded:
            self._next_frame_time = time.perf_counter()
            self._arm_render_timer()
        self.update()
    def save_selected_state(self):
        self._save_state_slot(self.selected_state_slot)
    def delete_selected_state(self):
        slot = int(getattr(self, "selected_state_slot", 1))
        ok, reason = self.bridge.delete_state(slot)
        if ok:
            message = (
                f"Состояние слота {slot} удалено" if self.current_lang == "RU"
                else f"Slot {slot} state deleted"
            )
            self._show_toast(message)
            self._rumble_all_controllers(duration_ms=100, intensity=0x3600)
            self.refresh_state_slots()
        else:
            messages_ru = {
                "no_state": "Слот уже пуст",
                "exception": "Не удалось удалить состояние",
                "metadata_unavailable": "Не удалось прочитать список сохранений; файл не удалён",
                "metadata_write_failed": "Файл удалён, но список слотов не удалось обновить",
            }
            messages_en = {
                "no_state": "The slot is already empty",
                "exception": "Failed to delete state",
                "metadata_unavailable": "Could not read the save-slot index; the file was not deleted",
                "metadata_write_failed": "The file was deleted, but the slot index could not be updated",
            }
            self._show_state_error((messages_ru if self.current_lang == "RU" else messages_en).get(reason, "Не удалось удалить состояние" if self.current_lang == "RU" else "Failed to delete state"))
    def load_selected_state(self):
        self._load_state_slot(self.selected_state_slot)
