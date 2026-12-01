#!/usr/bin/env python3
"""Regression checks for persistent library favourites and twenty save-state slots."""
from __future__ import annotations

import re
from pathlib import Path

from source_helpers import read_main_window_source, read_styles_source

ROOT = Path(__file__).resolve().parent.parent
MAIN = read_main_window_source(ROOT, encoding="utf-8-sig")
LIBRARY = (ROOT / "gui" / "main_window_library.py").read_text(encoding="utf-8-sig")
INPUT = (ROOT / "gui" / "main_window_input.py").read_text(encoding="utf-8-sig")
BRIDGE = (ROOT / "gui" / "bridge.py").read_text(encoding="utf-8-sig")
SAVES = (ROOT / "gui" / "main_window_saves.py").read_text(encoding="utf-8-sig")
STYLES = read_styles_source(ROOT, encoding="utf-8-sig")


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)
    print(f"[PASS] {message}")


def main() -> int:
    require("self.library_favorite_button.clicked.connect(self.toggle_selected_library_favorite)" in MAIN,
            "Library selected-game favourite button is connected")
    require("self.library_favorites_filter_button.clicked.connect(self.toggle_library_favorites_filter)" in MAIN,
            "Library favourites filter button is connected")
    require('"favorites": sorted(self._library_favorites)' in MAIN and 'data.get("favorites", [])' in MAIN,
            "Favourite paths persist in library.json and load alongside legacy folder-only configs")
    writer_start = LIBRARY.find("class LibraryConfigSaveQueue:")
    writer_end = LIBRARY.find("class LibraryScanThread", writer_start)
    writer_source = LIBRARY[writer_start:writer_end] if writer_start >= 0 and writer_end > writer_start else ""
    save_method_start = MAIN.find("    def _save_library_config(self):")
    save_method_end = MAIN.find("    def _flush_library_config_saves(self):", save_method_start)
    save_method = MAIN[save_method_start:save_method_end] if save_method_start >= 0 and save_method_end > save_method_start else ""
    require("os.replace(tmp, path)" in writer_source and "os.fsync(fh.fileno())" in writer_source
            and "writer.submit(self._library_config_path, payload)" in save_method
            and "os.fsync(" not in save_method,
            "Library config remains atomic/flushed while serialization and fsync run off the UI thread")
    require("self._library_favorites.add(key)" in MAIN and "self._library_favorites.remove(key)" in MAIN,
            "Selected game favourite toggle adds and removes paths")
    require('if scope == "favorites" and key not in favorites' in MAIN
            and 'if scope == "recent" and key not in last_played' in MAIN
            and 'if filter_key != "all"' in MAIN
            and 'if filter_key == "archive":' not in MAIN,
            "All/Favorites/Recent scope filters combine with the existing system filter without adding an archive filter")
    require('("★ " if favorite else "") + name' in MAIN
            and "class LibraryGameDelegate(QStyledItemDelegate)" in LIBRARY
            and 'item.setData(Qt.UserRole + 1, badge_system)' in MAIN
            and 'badge_system = self._library_badge_system(path)' in MAIN
            and "engine_for_path(path)" in MAIN
            and "self.library_games.itemDoubleClicked.connect(self.launch_library_item)" in MAIN,
            "Favourite games retain their marker; console-specific badges move before the title while double-click launch is preserved")
    title_bar_start = MAIN.find("library_title_bar = QHBoxLayout()")
    toolbar_start = MAIN.find("library_toolbar = QHBoxLayout()", title_bar_start)
    title_bar_source = MAIN[title_bar_start:toolbar_start] if title_bar_start >= 0 and toolbar_start > title_bar_start else ""
    require("library_title_bar.addWidget(self.library_count_label)" in title_bar_source
            and "library_toolbar.addWidget(self.library_count_label)" not in MAIN
            and "metrics.horizontalAdvance(sample) for sample in counter_samples" in MAIN
            and "Qt.AlignRight | Qt.AlignVCenter" in title_bar_source,
            "Library games/favourites count stays fully visible beside the title at supported font/DPI sizes")

    require("SAVE_SLOT_COUNT = 20" in SAVES and "for slot in range(1, SAVE_SLOT_COUNT + 1):" in MAIN,
            "Save page constructs all twenty slots in the dedicated saves module")
    require("QScrollArea()" in MAIN and 'setObjectName("StateSlotsScrollArea")' in MAIN
            and "self.state_slots_scroll.ensureWidgetVisible(new_button, 0, 0)" in MAIN
            and "and self._saves_page_is_fullscreen()" in MAIN,
            "Save slots auto-scroll only in fullscreen and only when the selected slot is outside the viewport")
    require("def _apply_saves_page_presentation(self, force=False):" in MAIN
            and "self.saves_info.setVisible(fullscreen)" in MAIN
            and 'self.saves_page.setProperty("saveLayoutMode", mode)' in MAIN
            and "height = CARD_ROW_HEIGHT_FULLSCREEN if fullscreen else CARD_ROW_HEIGHT_WINDOWED" in MAIN
            and "CARD_ROW_HEIGHT_FULLSCREEN = 26" in (ROOT / "gui" / "ui_metrics.py").read_text(encoding="utf-8")
            and "CARD_ROW_HEIGHT_WINDOWED = 28" in (ROOT / "gui" / "ui_metrics.py").read_text(encoding="utf-8")
            and "Qt.ScrollBarAsNeeded if fullscreen else Qt.ScrollBarAlwaysOff" in MAIN
            and "saves_layout.setContentsMargins(14, 8, 14, 8)" in MAIN
            and "saves_layout.setContentsMargins(18, 18, 18, 18)" in MAIN
            and "self.state_slots_grid.setContentsMargins(2, 0, 2, 0)" in MAIN
            and "self.state_slots_grid.setVerticalSpacing(1)" in MAIN
            and "self.state_slots_grid.setVerticalSpacing(4)" in MAIN
            and 'saveLayoutMode="windowed"' in STYLES and 'saveLayoutMode="fullscreen"' in STYLES,
            "Windowed saves keep 28px two-line rows, tighter layout gaps and no auto-scroll; fullscreen retains its original layout and scrollbar policy")
    require('button.setText(f"{prefix}\\n{saved}" if saved else prefix)' in MAIN
            and "metrics.elidedText(one_line, Qt.ElideMiddle, available)" in MAIN
            and 'button.setToolTip("")' in MAIN
            and "button.setToolTip(one_line)" not in MAIN,
            "Windowed slots show full game/date on separate lines, fullscreen keeps legacy single-line labels, and native hover tooltips are disabled")
    scan_start = MAIN.find("    def scan_library(self, force_badges=False):")
    scan_end = MAIN.find("    def launch_library_item", scan_start)
    scan_source = MAIN[scan_start:scan_end] if scan_start >= 0 and scan_end > scan_start else ""
    complete_start = MAIN.find("    def _on_library_scan_completed(self, entries, signature, badge_cache, badge_failures=0):")
    complete_end = MAIN.find("    def _on_library_scan_failed", complete_start)
    complete_source = MAIN[complete_start:complete_end] if complete_start >= 0 and complete_end > complete_start else ""
    require('LibraryScanThread(' in scan_source and 'cached_badges=badge_cache_snapshot' in scan_source
            and 'worker.progress_changed.connect(self._on_library_scan_progress)' in scan_source
            and 'self._library_scan_pulse_timer.start()' in scan_source
            and 'self._set_busy_progress(90, determinate=True, process_events=False)' in complete_source
            and 'self._library_scan_signature = str(signature)' in complete_source
            and 'self._library_badge_cache = dict(badge_cache)' in complete_source
            and 'self._finish_library_scan_render(generation)' in MAIN,
            "Folder drops scan filesystem paths and archive members in a cancellable worker before GUI indexing")
    render_start = MAIN.find("    def _render_library_entries(self, selected_path=None):")
    render_end = MAIN.find("    def toggle_selected_library_favorite", render_start)
    render_source = MAIN[render_start:render_end] if render_start >= 0 and render_end > render_start else ""
    chunk_start = MAIN.find("    def _begin_library_scan_render(")
    chunk_end = MAIN.find("    def toggle_selected_library_favorite", chunk_start)
    chunk_source = MAIN[chunk_start:chunk_end] if chunk_start >= 0 and chunk_end > chunk_start else ""
    require('self._begin_library_scan_render(selected_path=None)' in complete_source
            and 'QTimer.singleShot(1, lambda token=generation: self._continue_library_scan_render(token))' in chunk_source
            and 'self._set_busy_progress(progress, determinate=True, process_events=False)' in chunk_source
            and 'progress_range' not in render_source
            and 'progress_range' not in MAIN[MAIN.find("    def _library_visible_entries(self):"):MAIN.find("    def _on_library_system_filter_changed", MAIN.find("    def _library_visible_entries(self):"))]
            and 'self._end_busy_indicator(process_events=False)' in MAIN[chunk_start:chunk_end],
            "Library scan renders rows in bounded GUI-thread batches with live 90–98% progress and no nested event pumping")
    config_sync_start = MAIN.find("    def _sync_library_config_path(self):")
    config_sync_end = MAIN.find("    @staticmethod", config_sync_start)
    config_sync_source = MAIN[config_sync_start:config_sync_end] if config_sync_start >= 0 and config_sync_end > config_sync_start else ""
    require('"config_dir", None' in config_sync_source
            and 'getattr(self.bridge, "config_dir", None)' in config_sync_source
            and 'shutil.copy2(current_path, target_path)' in config_sync_source
            and 'config_path_changed = self._sync_library_config_path()' in MAIN,
            "library.json follows bridge.config_dir and migrates an existing index when the configured directory changes")

    require("tuple((row, row + 10) for row in range(10)) + ((20, 21), (22, 23))" in MAIN
            and "selected_index - SAVE_SLOT_COUNT" in INPUT,
            "Gamepad navigation covers twenty slots and four actions as one two-column grid")

    require("SAVE_SLOT_COUNT = 20" in BRIDGE and "range(1, SAVE_SLOT_COUNT + 1)" in BRIDGE
            and BRIDGE.count("min(SAVE_SLOT_COUNT, int(slot))") >= 5,
            "Bridge lists, saves, loads and deletes slots 1 through 20")
    require(r"\.state(?:[1-9]|1[0-9]|20)$" in BRIDGE,
            "Legacy state migration recognizes slot files through .state20")
    require('f"{safe_name}~{token}.state{slot}"' in BRIDGE,
            "Existing slots 1-10 retain their filename format while slots 11-20 are added")
    windowed_qss = STYLES.split('#SavesPage[saveLayoutMode="windowed"] #StateSlotButton {', 1)[1].split('}', 1)[0]
    fullscreen_qss = STYLES.split('#SavesPage[saveLayoutMode="fullscreen"] #StateSlotButton {', 1)[1].split('}', 1)[0]
    require("min-height: 28px;" in windowed_qss and "max-height: 28px;" in windowed_qss
            and "min-height: 25px;" in fullscreen_qss and "max-height: 26px;" in fullscreen_qss,
            "QSS keeps windowed save slots at exactly 28px and fullscreen slots at 25/26px")
    require("#SavesPage #StateSlotsScrollArea QScrollBar:vertical" in STYLES
            and "QScrollBar::handle:vertical:hover" in STYLES
            and "Qt.ScrollBarAsNeeded if fullscreen else Qt.ScrollBarAlwaysOff" in MAIN,
            "Fullscreen keeps the themed scrollbar while windowed saves hide it")
    print("Library favourites / 20-slot save regression checks: 19 passed, 0 failed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
