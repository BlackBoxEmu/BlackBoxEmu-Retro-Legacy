# -*- coding: utf-8 -*-
"""Library application logic: configuration, filtering, rendering, scans and async ROM launch.

The methods are kept as a mixin so MainWindow remains the public window class.
"""
from __future__ import annotations

import json
import os
import shutil
import time

from PyQt5.QtWidgets import QFileDialog, QListWidgetItem, QMenu
from PyQt5.QtCore import Qt, QTimer

from core_catalog import (
    ARCHIVE_EXTENSIONS, SYSTEMS, canonical_system, engine_for_path,
    path_suggests_mark_iii, spec_for, system_for_path,
)
from gui.main_window_library import LibraryConfigSaveQueue, LibraryGameLoadThread, LibraryScanThread


# Не показывать отдельное окно прогресса для обычных маленьких ZIP/ROM.
# Индикатор нужен только для архивов от 64 МиБ, распаковка которых обычно заметна пользователю.
MIN_ARCHIVE_PROGRESS_BYTES = 64 * 1024 * 1024


class MainWindowLibraryMixin:
    """Library application logic: configuration, filtering, rendering, scans and async ROM launch."""

    def _sync_library_config_path(self):
        """Follow bridge.config_dir and preserve the previous index on path changes."""
        base_dir = os.path.abspath(str(getattr(self.bridge, "base_dir", os.getcwd())))
        default_dir = os.path.join(base_dir, "config")
        active_dir = os.path.abspath(str(getattr(self.bridge, "config_dir", None) or default_dir))
        target_path = os.path.join(active_dir, "library.json")
        current_path = os.path.abspath(str(getattr(self, "_library_config_path", os.path.join(default_dir, "library.json"))))
        if os.path.normcase(current_path) == os.path.normcase(target_path):
            self._library_config_path = target_path
            return False

        # A queued snapshot must finish at the old destination before a config
        # directory migration copies/redirects the index. This path runs only
        # when the configured writable-data location changes.
        flush_config_saves = getattr(self, "_flush_library_config_saves", None)
        if callable(flush_config_saves):
            flush_config_saves()

        # Keep the previous library index/favourites when the config folder is
        # moved. Never overwrite an existing library.json in the destination.
        if os.path.isfile(current_path) and not os.path.exists(target_path):
            try:
                os.makedirs(active_dir, exist_ok=True)
                shutil.copy2(current_path, target_path)
            except OSError as exc:
                print(f"[Library] Config migration warning: {current_path!r} -> {target_path!r}: {exc}")
                return False

        self._library_config_path = target_path
        return True


    @staticmethod
    def _library_path_key(path):
        """Normalize ROM paths consistently for favourite persistence and lookup."""
        if not path:
            return ""
        return os.path.normcase(os.path.abspath(str(path)))


    def _load_library_config(self):
        try:
            import json
            if not os.path.exists(self._library_config_path):
                self._library_folder_paths = []
                self._library_favorites = set()
                self._library_platform_tags = {}
                self._library_last_played = {}
                self._library_cached_entries = []
                self._library_cache_available = False
                self._library_scan_signature = ""
                return
            with open(self._library_config_path, 'r', encoding='utf-8') as fh:
                data = json.load(fh)
            folders = data.get("folders", []) if isinstance(data, dict) else []
            cleaned = []
            for folder in folders if isinstance(folders, list) else []:
                folder = os.path.abspath(str(folder))
                if os.path.isdir(folder) and folder not in cleaned:
                    cleaned.append(folder)
            raw_favorites = data.get("favorites", []) if isinstance(data, dict) else []
            if not isinstance(raw_favorites, list):
                raw_favorites = []
            self._library_folder_paths = cleaned
            raw_entries = data.get("entries") if isinstance(data, dict) else None
            self._library_cache_available = isinstance(raw_entries, list)
            self._library_cached_entries = [os.path.abspath(path) for path in raw_entries if isinstance(path, str) and path.strip()] if isinstance(raw_entries, list) else []
            raw_signature = data.get("scan_signature", "") if isinstance(data, dict) else ""
            self._library_scan_signature = raw_signature if isinstance(raw_signature, str) else ""
            # Keep paths even while a disk/library folder is temporarily unavailable;
            # they will reappear automatically when the same ROM path is available.
            self._library_favorites = {
                self._library_path_key(path) for path in raw_favorites
                if isinstance(path, str) and path.strip()
            }
            raw_platform_tags = data.get("platform_tags", {}) if isinstance(data, dict) else {}
            if not isinstance(raw_platform_tags, dict):
                raw_platform_tags = {}
            self._library_platform_tags = {
                self._library_path_key(path): canonical_system(value)
                for path, value in raw_platform_tags.items()
                if isinstance(path, str) and path.strip()
                and isinstance(value, str) and canonical_system(value) != "auto"
            }
            raw_last_played = data.get("last_played", {}) if isinstance(data, dict) else {}
            if not isinstance(raw_last_played, dict):
                raw_last_played = {}
            last_played = {}
            for path, timestamp in raw_last_played.items():
                if not isinstance(path, str) or not path.strip():
                    continue
                try:
                    value = float(timestamp)
                except (TypeError, ValueError, OverflowError):
                    continue
                if value > 0:
                    last_played[self._library_path_key(path)] = value
            self._library_last_played = last_played
        except Exception as exc:
            print(f"[Library] Config load warning: {exc}")
            self._library_folder_paths = []
            self._library_favorites = set()
            self._library_platform_tags = {}
            self._library_last_played = {}


    def _save_library_config(self):
        """Queue an atomic library-index snapshot without blocking UI actions on disk I/O."""
        try:
            payload = {
                "folders": list(self._library_folder_paths),
                "favorites": sorted(self._library_favorites),
                "platform_tags": dict(sorted(getattr(self, "_library_platform_tags", {}).items())),
                "last_played": dict(sorted(getattr(self, "_library_last_played", {}).items())),
                "entries": list(getattr(self, "_library_entries", [])),
                "scan_signature": str(getattr(self, "_library_scan_signature", "") or ""),
            }
            writer = getattr(self, "_library_config_writer", None)
            if writer is None:
                # MainWindow creates the queue before init_ui(), but preserve a
                # safe fallback for test harnesses and partially initialized UI.
                writer = LibraryConfigSaveQueue()
                self._library_config_writer = writer
            writer.submit(self._library_config_path, payload)
        except Exception as exc:
            print(f"[Library] Config save queue warning: {exc}")


    def _flush_library_config_saves(self):
        """Finish queued config writes before changing path or exiting the process."""
        writer = getattr(self, "_library_config_writer", None)
        if writer is not None:
            try:
                writer.flush()
            except Exception as exc:
                print(f"[Library] Config save flush warning: {exc}")


    def _update_library_folder_buttons(self):
        has_folder = bool(self.library_folders.selectedItems())
        self.library_remove_folder_button.setEnabled(has_folder)


    def _update_library_count_label(self, visible_entries=None):
        entries = getattr(self, "_library_entries", [])
        total = len(entries)
        favorites = self._library_favorites
        favorite_total = sum(1 for path in entries if self._library_path_key(path) in favorites)
        shown = len(visible_entries) if visible_entries is not None else len(self._library_visible_entries())
        if self.current_lang == "RU":
            text = f"Игры: {shown}/{total} · Избранное: {favorite_total}"
            if self._library_favorites_only:
                text = f"Избранное: {shown}"
        else:
            text = f"Games: {shown}/{total} · Favorites: {favorite_total}"
            if self._library_favorites_only:
                text = f"Favorites: {shown}"
        self.library_count_label.setText(text)
        # Reserve enough width for the full counter in both languages and for
        # large libraries; derive it from the active font so DPI scaling is safe.
        metrics = self.library_count_label.fontMetrics()
        counter_samples = (
            "Игры: 00000/00000 · Избранное: 00000",
            "Games: 00000/00000 · Favorites: 00000",
        )
        required_width = max(metrics.horizontalAdvance(sample) for sample in counter_samples) + 26
        self.library_count_label.setMinimumWidth(required_width)


    def _library_visible_entries(self):
        """Apply search, scope, platform and stable sort without filesystem I/O."""
        entries = list(getattr(self, "_library_entries", []))
        filter_key = str(getattr(self, "_library_system_filter", "all") or "all")
        if hasattr(self, "library_system_filter"):
            try:
                filter_key = str(self.library_system_filter.currentData() or filter_key)
            except Exception:
                pass
        scope = str(getattr(self, "_library_scope_filter", "favorites" if getattr(self, "_library_favorites_only", False) else "all") or "all")
        query = str(getattr(self, "_library_search_query", "") or "").strip().casefold()
        favorites = getattr(self, "_library_favorites", set())
        last_played = getattr(self, "_library_last_played", {})
        visible = []
        for path in entries:
            key = self._library_path_key(path)
            if scope == "favorites" and key not in favorites:
                continue
            if scope == "recent" and key not in last_played:
                continue
            if query and query not in os.path.splitext(os.path.basename(path))[0].casefold():
                continue
            if filter_key != "all":
                # Archive members are classified by worker-cached metadata.
                if self._library_badge_engine(path) != filter_key:
                    continue
            visible.append(path)

        sort_mode = str(getattr(self, "_library_sort_mode", "name") or "name")
        if hasattr(self, "library_sort_filter"):
            try:
                sort_mode = str(self.library_sort_filter.currentData() or sort_mode)
            except Exception:
                pass
        if sort_mode == "platform":
            visible.sort(key=lambda p: (str(self._library_badge_system(p) or "").casefold(), os.path.basename(p).casefold()))
        elif sort_mode == "last_played":
            visible.sort(key=lambda p: (-float(last_played.get(self._library_path_key(p), 0.0)), os.path.basename(p).casefold()))
        else:
            visible.sort(key=lambda p: os.path.splitext(os.path.basename(p))[0].casefold())
        return visible


    def _on_library_search_text_changed(self, text):
        self._library_search_query = str(text or "")
        timer = getattr(self, "_library_search_timer", None)
        if timer is not None:
            timer.start()
        else:
            self._render_library_entries()


    def _on_library_scope_filter_changed(self, index=None):
        token = "all"
        try:
            token = str(self.library_scope_filter.currentData() or "all")
        except Exception:
            pass
        if token not in ("all", "favorites", "recent"):
            token = "all"
        self._library_scope_filter = token
        self._library_favorites_only = token == "favorites"
        self._update_library_favorite_button()
        self._render_library_entries()


    def _on_library_sort_changed(self, index=None):
        try:
            self._library_sort_mode = str(self.library_sort_filter.currentData() or "name")
        except Exception:
            self._library_sort_mode = "name"
        self._render_library_entries()


    def _record_library_launch(self, path):
        """Persist the successful launch time for the Library's Recent scope."""
        if not path:
            return False
        key = self._library_path_key(path)
        if not key:
            return False
        self._library_last_played[key] = time.time()
        self._save_library_config()
        return True


    def _on_library_system_filter_changed(self, index=None):
        try:
            self._library_system_filter = str(self.library_system_filter.currentData() or "all")
        except Exception:
            self._library_system_filter = "all"
        self._render_library_entries()


    def _queue_library_folders_from_drop(self, folders):
        """Defer library scan until Qt has returned from the QEvent::Drop handler."""
        queued_folders = tuple(
            os.path.abspath(str(path))
            for path in (folders or [])
            if isinstance(path, (str, os.PathLike)) and str(path).strip()
        )
        if not queued_folders:
            return False
        # add_library_folders_from_drop() refreshes the recursive library index.
        # Calling it directly from folders_dropped made the entire scan part of
        # QEvent::Drop dispatch, keeping the native drag/drop operation open and
        # producing misleading multi-second Drop-event timings. Defer that work
        # just as ROM drag/drop is deferred until after dropEvent returns.
        QTimer.singleShot(
            0,
            lambda pending=queued_folders: self.add_library_folders_from_drop(pending),
        )
        return True


    def add_library_folders_from_drop(self, folders):
        """Add existing local folders dropped onto the folder list, without moving files."""
        existing = {os.path.normcase(os.path.abspath(p)) for p in self._library_folder_paths}
        added = []
        matched_existing = False
        for raw in folders or []:
            path = os.path.abspath(str(raw or ""))
            if not os.path.isdir(path):
                continue
            key = os.path.normcase(path)
            if key in existing:
                matched_existing = True
                continue
            existing.add(key)
            added.append(path)
        if not added:
            if matched_existing:
                # A dropped ROM can live inside a folder that is already a root.
                # Rescan asynchronously so newly copied files appear immediately.
                self.refresh_library(force_scan=True)
                self.set_status(
                    "info",
                    "Проверяю папку библиотеки…" if self.current_lang == "RU" else "Refreshing Library folder…",
                    2500,
                )
                return True
            self.set_status("neutral", "Нет новых папок для добавления" if self.current_lang == "RU" else "No new folders to add", 3000)
            return False
        self._library_folder_paths.extend(added)
        self._library_folder_paths.sort(key=str.casefold)
        self._save_library_config()
        self.refresh_library()
        self.set_status("success", f"Добавлено папок: {len(added)}" if self.current_lang == "RU" else f"Folders added: {len(added)}", 3000)
        return True


    def _update_library_favorite_button(self, current=None, previous=None):
        if not hasattr(self, "library_favorite_button"):
            return
        item = current if current is not None else self.library_games.currentItem()
        path = item.data(Qt.UserRole) if item is not None else None
        is_favorite = bool(path and self._library_path_key(path) in self._library_favorites)
        ru = getattr(self, "current_lang", "RU") == "RU"
        if not path:
            self.library_favorite_button.setText("☆ В избранное" if ru else "☆ Add to Favorites")
            self.library_favorite_button.setEnabled(False)
        elif is_favorite:
            self.library_favorite_button.setText("★ Убрать из избранного" if ru else "★ Remove Favorite")
            self.library_favorite_button.setEnabled(True)
        else:
            self.library_favorite_button.setText("☆ В избранное" if ru else "☆ Add to Favorites")
            self.library_favorite_button.setEnabled(True)
        if hasattr(self, "library_favorites_filter_button"):
            if self._library_scope_filter == "favorites":
                self.library_favorites_filter_button.setText("★ Все игры" if ru else "★ All Games")
            else:
                self.library_favorites_filter_button.setText("☆ Только избранное" if ru else "☆ Favorites Only")
            self.library_favorites_filter_button.setProperty("selectedFilter", self._library_scope_filter == "favorites")
            self.library_favorites_filter_button.style().unpolish(self.library_favorites_filter_button)
            self.library_favorites_filter_button.style().polish(self.library_favorites_filter_button)


    def _library_archive_badge_record(self, path):
        """Return the last worker-validated archive badge without filesystem I/O on the UI thread."""
        path = os.path.abspath(str(path or ""))
        cache = getattr(self, "_library_badge_cache", None)
        if not isinstance(cache, dict):
            return None
        cached = cache.get(os.path.normcase(path))
        # LibraryScanThread validates archive stat signatures before it publishes
        # this cache. Re-statting every archive during filtering made ordinary UI
        # actions synchronously hit disk; stale entries are refreshed on the next scan.
        return cached if cached and len(cached) >= 4 else None


    def _library_detected_badge_system(self, path):
        """Infer the best available platform label without touching archives on the GUI thread."""
        path = os.path.abspath(str(path or ""))
        ext = os.path.splitext(path)[1].casefold()
        if ext not in ARCHIVE_EXTENSIONS:
            system = system_for_path(path)
            if system:
                return system
            engine = self._library_badge_engine(path)
            return {
                "genesis": "mega drive / genesis",
                "bsnes": "snes / super famicom",
                "nestopia": "nes / famicom",
                "mgba": "game boy advance",
            }.get(engine, "archive")
        cached = self._library_archive_badge_record(path)
        if not cached:
            return "archive"
        system = str(cached[3])
        # Archive filename/directory labels are an explicit metadata hint when
        # the chosen member is otherwise ambiguous between Mark III and SMS.
        if system == "master system" and path_suggests_mark_iii(path):
            return "mark-III"
        return system


    def _library_platform_tag_valid(self, path, tag):
        """Reject stale/incompatible tags while allowing console variants sharing an extension."""
        try:
            spec = spec_for(tag)
        except (KeyError, TypeError, ValueError):
            return False
        engine = self._library_badge_engine(path)
        if engine not in {"genesis", "bsnes", "nestopia", "mgba"} or spec.engine != engine:
            return False
        ext = os.path.splitext(str(path or ""))[1].casefold()
        if ext in ARCHIVE_EXTENSIONS:
            # The archive worker already classified its selected content/core;
            # the user tag is presentation metadata within that same core family.
            return True
        return ext in set(spec.extensions)


    def _library_badge_system(self, path):
        """Return a platform badge, honoring an explicit per-game Library tag."""
        path = os.path.abspath(str(path or ""))
        detected = self._library_detected_badge_system(path)
        tags = getattr(self, "_library_platform_tags", {})
        tag = canonical_system(tags.get(self._library_path_key(path), "auto")) if isinstance(tags, dict) else "auto"
        if tag != "auto" and self._library_platform_tag_valid(path, tag):
            return tag
        return detected


    def show_library_platform_menu(self, pos):
        """Let users disambiguate console variants in the Library without changing emulator settings."""
        if not hasattr(self, "library_games"):
            return
        item = self.library_games.itemAt(pos)
        if item is None:
            return
        path = os.path.abspath(str(item.data(Qt.UserRole) or ""))
        if not path:
            return
        detected_engine = self._library_badge_engine(path)
        if detected_engine not in {"genesis", "bsnes", "nestopia", "mgba"}:
            return
        ext = os.path.splitext(path)[1].casefold()
        is_archive = ext in ARCHIVE_EXTENSIONS
        choices = [
            spec for spec in SYSTEMS
            if spec.key != "auto" and spec.engine == detected_engine
            and (is_archive or ext in set(spec.extensions))
        ]
        if len(choices) < 2:
            return

        ru = getattr(self, "current_lang", "RU") == "RU"
        menu = QMenu(self.library_games)
        submenu = menu.addMenu("Платформа в библиотеке" if ru else "Library platform tag")
        reset = submenu.addAction("Автоопределение" if ru else "Auto-detect")
        reset.setData("__auto__")
        reset.setCheckable(True)
        submenu.addSeparator()
        current_tag = getattr(self, "_library_platform_tags", {}).get(self._library_path_key(path), "")
        manual_tag_valid = bool(current_tag and self._library_platform_tag_valid(path, current_tag))
        reset.setChecked(not manual_tag_valid)
        for spec in choices:
            action = submenu.addAction(spec.ru if ru else spec.en)
            action.setData(spec.key)
            action.setCheckable(True)
            action.setChecked(manual_tag_valid and spec.key == current_tag)
        chosen = menu.exec_(self.library_games.viewport().mapToGlobal(pos))
        if chosen is None:
            return
        tag = str(chosen.data() or "__auto__")
        tags = getattr(self, "_library_platform_tags", None)
        if not isinstance(tags, dict):
            tags = {}
            self._library_platform_tags = tags
        key = self._library_path_key(path)
        if tag == "__auto__":
            tags.pop(key, None)
        elif self._library_platform_tag_valid(path, tag):
            tags[key] = canonical_system(tag)
        else:
            return
        self._save_library_config()
        self._render_library_entries(selected_path=path)
        if tag == "__auto__":
            message = "Значок платформы возвращён к автоопределению" if ru else "Library platform badge reset to auto-detect"
        else:
            try:
                label = spec_for(tag).ru if ru else spec_for(tag).en
            except Exception:
                label = tag
            message = (f"Значок в библиотеке: {label}" if ru else f"Library badge: {label}")
        self.set_status("success", message, 2500)


    def _library_badge_engine(self, path):
        """Return a bundled core key; archive members are never opened on the GUI thread."""
        path = os.path.abspath(str(path or ""))
        ext = os.path.splitext(path)[1].casefold()
        if ext not in ARCHIVE_EXTENSIONS:
            return engine_for_path(path) or "unknown"
        cached = self._library_archive_badge_record(path)
        return str(cached[2]) if cached else "archive"


    def _make_library_list_item(self, path):
        name = os.path.splitext(os.path.basename(path))[0]
        favorite = self._library_path_key(path) in self._library_favorites
        badge_system = self._library_badge_system(path)
        item = QListWidgetItem(("★ " if favorite else "") + name)
        item.setData(Qt.UserRole, path)
        item.setData(Qt.UserRole + 1, badge_system)
        return item


    def _render_library_entries(self, selected_path=None):
        """Refresh filters/favourites in bounded batches instead of rebuilding every row in one UI event."""
        if selected_path is None:
            current = self.library_games.currentItem() if hasattr(self, "library_games") else None
            selected_path = current.data(Qt.UserRole) if current is not None else None
        visible = self._library_visible_entries()
        self._begin_library_scan_render(
            selected_path=selected_path, visible=visible, scan_result=False
        )


    def _begin_library_scan_render(self, selected_path=None, batch_size=75, visible=None, scan_result=True):
        """Render scan results or user-filtered rows in short GUI-thread batches."""
        if selected_path is None:
            current = self.library_games.currentItem() if hasattr(self, "library_games") else None
            selected_path = current.data(Qt.UserRole) if current is not None else None
        if visible is None:
            visible = self._library_visible_entries()
        previous_state = getattr(self, "_library_render_state", None)
        # If the user changes a filter while a batch is pending, invalidate the
        # old generation but preserve the original widget states for restoration.
        signals_were_blocked = (
            bool(previous_state.get("signals_were_blocked", False))
            if previous_state is not None else self.library_games.signalsBlocked()
        )
        updates_were_enabled = (
            bool(previous_state.get("updates_were_enabled", True))
            if previous_state is not None else self.library_games.updatesEnabled()
        )
        selected_key = (
            self._library_path_key(selected_path) if selected_path
            else str(previous_state.get("selected_key", "") or "") if previous_state is not None
            else ""
        )
        self._library_render_generation += 1
        generation = self._library_render_generation
        self._library_render_state = {
            "visible": visible,
            "index": 0,
            "batch_size": max(25, min(200, int(batch_size))),
            "selected_key": selected_key,
            "selected_item": None,
            "signals_were_blocked": signals_were_blocked,
            "updates_were_enabled": updates_were_enabled,
            "scan_result": bool(scan_result),
        }
        self._library_render_busy = True
        self.library_games.blockSignals(True)
        if updates_were_enabled:
            self.library_games.setUpdatesEnabled(False)
        self.library_games.clear()
        # A short non-zero timer yields to painting/input and avoids a tight
        # zero-timeout loop while retaining responsiveness during large scans.
        QTimer.singleShot(1, lambda token=generation: self._continue_library_scan_render(token))


    def _continue_library_scan_render(self, generation):
        state = getattr(self, "_library_render_state", None)
        if state is None or generation != getattr(self, "_library_render_generation", -1):
            return
        if getattr(self, "_shutdown_requested", False):
            self._finish_library_scan_render(generation, cancelled=True)
            return
        try:
            visible = state["visible"]
            start = int(state["index"])
            end = min(len(visible), start + int(state["batch_size"]))
            selected_key = state["selected_key"]
            for path in visible[start:end]:
                item = self._make_library_list_item(path)
                self.library_games.addItem(item)
                if selected_key and self._library_path_key(path) == selected_key:
                    state["selected_item"] = item
            state["index"] = end
            total = len(visible)
            if state.get("scan_result", False):
                progress = 98 if total == 0 else 90 + int(8 * end / total)
                self._set_busy_progress(progress, determinate=True, process_events=False)
            if end < total:
                QTimer.singleShot(1, lambda token=generation: self._continue_library_scan_render(token))
                return
            self._finish_library_scan_render(generation)
        except Exception as exc:
            self._finish_library_scan_render(generation, error=exc)


    def _finish_library_scan_render(self, generation, error=None, cancelled=False):
        state = getattr(self, "_library_render_state", None)
        if state is None or generation != getattr(self, "_library_render_generation", -1):
            return

        scan_result = bool(state.get("scan_result", False))
        try:
            if not cancelled and error is None and state.get("selected_item") is not None:
                self.library_games.setCurrentItem(state["selected_item"])
            if error is None and not cancelled:
                self._update_library_favorite_button()
                self._update_library_count_label(state.get("visible", []))
                if scan_result:
                    self._update_library_folder_buttons()
                    self._save_library_config()
                    if getattr(self, "_library_scan_used_cache", False):
                        print(f"[Library] Startup index unchanged: folders={len(self._library_folder_paths)} games={len(self._library_entries)}")
                    else:
                        print(f"[Library] Scan complete: folders={len(self._library_folder_paths)} games={len(self._library_entries)} favorites={sum(1 for path in self._library_entries if self._library_path_key(path) in self._library_favorites)}")
        except Exception as exc:
            error = exc
            print(f"[Library] Finalizing scanned entries failed: {exc!r}")
        finally:
            # Restore widget state even if row selection, counters, or persistence
            # fail. In particular, never leave signals or viewport painting disabled.
            try:
                self.library_games.blockSignals(bool(state.get("signals_were_blocked", False)))
                if state.get("updates_were_enabled", False):
                    self.library_games.setUpdatesEnabled(True)
                    self.library_games.viewport().update()
            except RuntimeError as exc:
                print(f"[Library] List restoration warning: {exc!r}")
            self._library_render_state = None
            self._library_render_busy = False
            if scan_result:
                self._library_scan_busy = False
                self._library_scan_pulse_timer.stop()
                self._end_busy_indicator(process_events=False)

        if error is not None and hasattr(self, "status_label"):
            self.set_status("error", "Ошибка отображения библиотеки" if self.current_lang == "RU" else "Library display failed", 6000)
        if getattr(self, "_shutdown_requested", False) and not getattr(self, "_closing", False):
            self._shutdown_requested = False
            QTimer.singleShot(0, self.close)
        elif getattr(self, "_library_scan_rescan_requested", False) and getattr(self, "_library_scan_worker", None) is None:
            self._library_scan_rescan_requested = False
            QTimer.singleShot(0, self.scan_library)


    def toggle_selected_library_favorite(self):
        item = self.library_games.currentItem()
        path = item.data(Qt.UserRole) if item is not None else None
        if not path:
            return False
        key = self._library_path_key(path)
        if key in self._library_favorites:
            self._library_favorites.remove(key)
            message = "Игра удалена из избранного" if self.current_lang == "RU" else "Game removed from favorites"
        else:
            self._library_favorites.add(key)
            message = "Игра добавлена в избранное" if self.current_lang == "RU" else "Game added to favorites"
        self._save_library_config()
        self._render_library_entries(selected_path=path)
        self._show_toast(message)
        return True


    def toggle_library_favorites_filter(self):
        # Backward-compatible quick toggle; synchronize the All/Favorites/Recent selector.
        target = "all" if self._library_scope_filter == "favorites" else "favorites"
        self._library_scope_filter = target
        self._library_favorites_only = target == "favorites"
        combo = getattr(self, "library_scope_filter", None)
        if combo is not None:
            index = combo.findData(target)
            if index >= 0 and combo.currentIndex() != index:
                combo.blockSignals(True)
                combo.setCurrentIndex(index)
                combo.blockSignals(False)
        self._update_library_favorite_button()
        self._render_library_entries()
        message = (
            "Показаны только избранные игры" if self._library_favorites_only else "Показаны все игры"
        ) if self.current_lang == "RU" else (
            "Showing favorite games only" if self._library_favorites_only else "Showing all games"
        )
        self.set_status("info", message, 3000)


    def add_library_folder(self):
        """Open the Library folder picker without holding a mouse event open."""
        existing = getattr(self, "_library_folder_dialog", None)
        try:
            if existing is not None and existing.isVisible():
                existing.raise_()
                existing.activateWindow()
                return
        except RuntimeError:
            self._library_folder_dialog = None
        dialog = QFileDialog(self)
        dialog.setObjectName("LibraryFolderDialog")
        dialog.setWindowTitle("Выберите папку с играми" if self.current_lang == "RU" else "Choose games folder")
        dialog.setFileMode(QFileDialog.Directory)
        dialog.setOption(QFileDialog.ShowDirsOnly, True)
        dialog.setWindowModality(Qt.WindowModal)
        self._library_folder_dialog = dialog
        dialog.accepted.connect(lambda d=dialog: self._finish_add_library_folder_dialog(d, True))
        dialog.rejected.connect(lambda d=dialog: self._finish_add_library_folder_dialog(d, False))
        dialog.open()

    def _finish_add_library_folder_dialog(self, dialog, accepted):
        try:
            selected = dialog.selectedFiles() if accepted else []
        except RuntimeError:
            selected = []
        if getattr(self, "_library_folder_dialog", None) is dialog:
            self._library_folder_dialog = None
        try:
            dialog.deleteLater()
        except RuntimeError:
            pass
        if not selected:
            return
        folder = os.path.abspath(str(selected[0]))
        if folder not in self._library_folder_paths:
            self._library_folder_paths.append(folder)
            self._library_folder_paths.sort(key=str.casefold)
            self._save_library_config()
        self.refresh_library()
        self.set_status("success", ("Папка библиотеки добавлена: " + folder) if self.current_lang == "RU" else ("Library folder added: " + folder), 4000)


    def remove_selected_library_folder(self):
        selected = self.library_folders.selectedItems()
        if not selected:
            return
        folder = selected[0].data(Qt.UserRole)
        self._library_folder_paths = [p for p in self._library_folder_paths if p != folder]
        self._save_library_config()
        self.refresh_library()
        self.set_status("info", "Папка удалена из библиотеки" if self.current_lang == "RU" else "Folder removed from library", 3000)


    def refresh_library(self, force_scan=True):
        """Refresh folders and delegate recursive disk work to LibraryScanThread."""
        self.library_folders.blockSignals(True)
        self.library_folders.clear()
        valid_folders = []
        for folder in self._library_folder_paths:
            if os.path.isdir(folder):
                item = QListWidgetItem("📁 " + folder)
                item.setData(Qt.UserRole, folder)
                self.library_folders.addItem(item)
                valid_folders.append(folder)
        self._library_folder_paths = valid_folders
        self.library_folders.blockSignals(False)
        self._update_library_folder_buttons()
        self._library_scan_use_cache = not bool(force_scan)
        self.scan_library()


    def scan_library(self, force_badges=False):
        """Scan paths and precompute archive badges off-thread; render rows in short GUI batches."""
        if getattr(self, "_library_scan_busy", False) or getattr(self, "_library_render_busy", False):
            self._library_scan_rescan_requested = True
            return
        worker = getattr(self, "_library_scan_worker", None)
        if worker is not None and worker.isRunning():
            self._library_scan_rescan_requested = True
            return

        self._library_scan_busy = True
        self._library_scan_cache_candidate = bool(getattr(self, "_library_scan_use_cache", False))
        self._library_scan_use_cache = False
        folders = tuple(self._library_folder_paths)
        exts = tuple(self._library_supported_exts)
        message = "Сканирование библиотеки…" if self.current_lang == "RU" else "Scanning library…"
        self._begin_busy_indicator(message, display_mode="status")
        try:
            badge_cache_snapshot = {} if force_badges else dict(getattr(self, "_library_badge_cache", {}))
            resource_dir = getattr(self.bridge, "resource_dir", None) or self.bridge.base_dir
            worker = LibraryScanThread(
                folders, exts, self, resource_dir=resource_dir, cached_badges=badge_cache_snapshot
            )
            self._library_scan_worker = worker
            worker.scan_completed.connect(self._on_library_scan_completed)
            worker.scan_failed.connect(self._on_library_scan_failed)
            worker.progress_changed.connect(self._on_library_scan_progress)
            worker.finished.connect(self._on_library_scan_thread_finished)
            worker.finished.connect(worker.deleteLater)
            self._library_scan_pulse_timer.start()
            worker.start()
        except Exception as exc:
            self._library_scan_busy = False
            self._library_scan_pulse_timer.stop()
            self._end_busy_indicator(process_events=False)
            self._library_scan_worker = None
            print(f"[Library] Scan start failed: {exc}")
            if hasattr(self, "status_label"):
                self.set_status("error", "Не удалось запустить сканирование библиотеки" if self.current_lang == "RU" else "Could not start library scan", 6000)


    def _pulse_library_scan(self):
        """Refresh library-scan progress without nested processEvents calls."""
        self._pump_busy_indicator(force=False, process_events=False)


    def _on_library_scan_progress(self, percent):
        """Display archive-member indexing progress emitted by the scan worker."""
        if getattr(self, "_shutdown_requested", False):
            return
        self._set_busy_progress(percent, determinate=True, process_events=False)


    def _on_library_scan_completed(self, entries, signature, badge_cache, badge_failures=0):
        if getattr(self, "_shutdown_requested", False):
            self._library_scan_pulse_timer.stop()
            self._end_busy_indicator(process_events=False)
            return

        self._library_badge_cache = dict(badge_cache) if isinstance(badge_cache, dict) else {}
        if badge_failures:
            print(f"[Library] Archive badge metadata unavailable for {int(badge_failures)} entries; generic fallback badges used where metadata could not be read")
        cached = list(getattr(self, "_library_cached_entries", []))
        # The worker just enumerated the current tree and computed its signature.
        # Validate the persisted index against that worker result in memory; do
        # not stat every cached ROM synchronously in this GUI-thread slot.
        use_cache = (
            bool(getattr(self, "_library_scan_cache_candidate", False))
            and bool(getattr(self, "_library_cache_available", False))
            and bool(getattr(self, "_library_scan_signature", ""))
            and signature == self._library_scan_signature
            and cached == list(entries)
        )
        resolved_entries = cached if use_cache else list(entries)
        self._library_entries = resolved_entries
        self._library_scan_signature = str(signature)
        self._library_cached_entries = list(resolved_entries)
        self._library_cache_available = True
        self._library_scan_used_cache = bool(use_cache)

        try:
            if self._busy_dialog is not None:
                self._busy_dialog.setLabelText(
                    "Отображение библиотеки…" if self.current_lang == "RU" else "Displaying library…"
                )
            self._set_busy_progress(90, determinate=True, process_events=False)
            # Add rows in bounded GUI-thread batches so the modal progress card
            # can repaint and the event loop can dispatch window messages.
            self._begin_library_scan_render(selected_path=None)
        except Exception as exc:
            print(f"[Library] Could not start batched row rendering: {exc!r}")
            self._library_scan_pulse_timer.stop()
            self._library_scan_busy = False
            self._library_render_busy = False
            self._end_busy_indicator(process_events=False)
            if hasattr(self, "status_label"):
                self.set_status("error", "Ошибка отображения библиотеки" if self.current_lang == "RU" else "Library display failed", 6000)


    def _on_library_scan_failed(self, error):
        self._library_scan_pulse_timer.stop()
        self._end_busy_indicator(process_events=False)
        if str(error) != "cancelled" and not getattr(self, "_shutdown_requested", False):
            print(f"[Library] Scan failed: {error}")
            if hasattr(self, "status_label"):
                self.set_status("error", ("Ошибка сканирования библиотеки: " if self.current_lang == "RU" else "Library scan failed: ") + str(error), 8000)


    def _on_library_scan_thread_finished(self):
        self._library_scan_worker = None
        if not getattr(self, "_library_render_busy", False):
            self._library_scan_busy = False
        if getattr(self, "_shutdown_requested", False) and not getattr(self, "_closing", False):
            if getattr(self, "_library_render_busy", False):
                return
            self._shutdown_requested = False
            QTimer.singleShot(0, self.close)
            return
        if getattr(self, "_library_scan_rescan_requested", False) and not getattr(self, "_library_render_busy", False):
            self._library_scan_rescan_requested = False
            QTimer.singleShot(0, self.scan_library)


    def launch_library_item(self, item):
        """Queue a Library launch; never extract archives or initialize cores in the click handler."""
        if getattr(self, "_game_load_busy", False):
            return
        state_busy = getattr(self, "_state_operation_busy", None)
        if callable(state_busy) and state_busy():
            self.set_status("info", "Дождитесь завершения Save/Load State" if self.current_lang == "RU" else "Wait for Save/Load State to finish", 3500)
            return
        path = item.data(Qt.UserRole) if item is not None else None
        if not path:
            self.set_status("error", "Файл больше не найден" if self.current_lang == "RU" else "File no longer exists", 8000)
            return
        self._start_library_game_load(path, source_kind="library")


    def _start_library_game_load(
        self, source_path, source_kind="library", *, preferred_archive_member=None,
        expected_fingerprint=None, prefer_current_match=False, state_slot=None,
    ):
        """Run archive extraction, core validation and ROM loading outside the UI thread."""
        if getattr(self, "_game_load_busy", False):
            return False
        state_busy = getattr(self, "_state_operation_busy", None)
        if callable(state_busy) and state_busy():
            self.set_status(
                "info",
                "Подождите завершения операции Save/Load State" if self.current_lang == "RU" else
                "Wait for the Save/Load State operation to finish",
                3500,
            )
            return False

        # The command-line region is a one-ROM override. The very first launch
        # consumes the pending marker and retains the override for that game;
        # every later launch restores the saved UI region before loading another ROM.
        if getattr(self, "_launch_region_override_pending", False):
            self._launch_region_override_pending = False
        elif getattr(self, "_launch_region_override", None):
            self._launch_region_override = None
            panel = getattr(self, "settings_panel", None)
            saved = getattr(panel, "data", {}) or {}
            saved_region = saved.get("system_region", "auto")
            bridge = getattr(self, "bridge", None)
            if bridge is not None and hasattr(bridge, "set_system_options"):
                try:
                    bridge.set_system_options(
                        saved.get("system", "auto"), saved_region,
                        saved.get("bios_enabled", True), saved.get("engine", "auto"),
                        {"system_region": saved_region},
                    )
                except Exception as exc:
                    print("[CMD] Could not restore saved region before next ROM:", repr(exc))

        worker = getattr(self, "_library_game_load_worker", None)
        if worker is not None:
            try:
                if worker.isRunning():
                    return False
            except RuntimeError:
                pass

        self._pending_library_state_slot = int(state_slot) if state_slot is not None else None
        self._pending_library_launch_path = (os.path.abspath(str(source_path))
            if source_kind == "library" and state_slot is None else None)
        self._game_load_busy = True
        self._game_load_previous_paused = bool(getattr(self, "game_paused", True))
        self._game_load_timer_state = {
            "sram": bool(getattr(self, "_sram_timer", None) and self._sram_timer.isActive()),
            "controller": bool(getattr(self, "_controller_rescan_timer", None) and self._controller_rescan_timer.isActive()),
            "fps": bool(getattr(self, "_fps_update_timer", None) and self._fps_update_timer.isActive()),
        }
        # Release every input source and stop all timer paths that can touch the
        # native core while load/unload is running in the worker thread.
        try:
            self._release_all_input_states()
        except Exception as exc:
            print("[Input] pre-load release warning:", repr(exc))
        self.game_paused = True
        for timer_name in ("render_timer", "_sram_timer", "_controller_rescan_timer", "_fps_update_timer"):
            timer = getattr(self, timer_name, None)
            if timer is not None:
                try:
                    timer.stop()
                except RuntimeError:
                    pass

        # Обычные ROM запускаются без индикатора. Для крупных архивов проценты
        # временно занимают левую часть строки состояния; рабочий поток передаёт
        # значения сигналами Qt, без прямого доступа к QWidget из другого потока.
        archive_ext = os.path.splitext(str(source_path))[1].casefold()
        archive_source = archive_ext in (".zip", ".rar", ".7z")
        # Обычные игровые ZIP часто открываются мгновенно. Не показываем
        # процентное окно для каждого такого файла — только для крупных архивов.
        try:
            archive_size_bytes = os.path.getsize(source_path) if archive_source else 0
        except (OSError, TypeError, ValueError):
            archive_size_bytes = 0
        show_archive_progress = bool(
            archive_source and archive_size_bytes >= MIN_ARCHIVE_PROGRESS_BYTES
        )
        self._game_load_progress_active = show_archive_progress
        # ZIP позволяет вычислять проценты по фактически распакованным байтам.
        # Не запускаем общий расчёт во время предварительной проверки архива,
        # иначе значение откатилось бы назад к 0%.
        self._game_load_progress_has_percent = bool(show_archive_progress and archive_ext == ".zip")
        if show_archive_progress:
            progress_message = "Распаковка архива…" if self.current_lang == "RU" else "Extracting archive…"
            self._begin_busy_indicator(progress_message, display_mode="status")
            # Для крупных RAR/7Z объём распаковки неизвестен, поэтому обновляем
            # индикатор импульсами. Для маленьких архивов таймер не запускается.
            progress_timer = getattr(self, "_game_load_progress_timer", None)
            if progress_timer is None:
                progress_timer = QTimer(self)
                progress_timer.setInterval(100)
                progress_timer.timeout.connect(self._on_game_load_progress_pulse)
                self._game_load_progress_timer = progress_timer
            progress_timer.start()
            QTimer.singleShot(160, self._ensure_game_load_progress_visible)
        worker = LibraryGameLoadThread(
            self, source_path, source_kind, self,
            preferred_archive_member=preferred_archive_member,
            expected_fingerprint=expected_fingerprint,
            prefer_current_match=prefer_current_match,
        )
        self._library_game_load_worker = worker
        if show_archive_progress:
            worker.progress_changed.connect(self._on_game_load_progress)
            worker.progress_pulse.connect(self._on_game_load_progress_pulse)
        worker.finished.connect(self._on_library_game_load_finished)
        worker.start()
        return True


    def _on_game_load_progress(self, percent):
        """Обновить процент распаковки архива в потоке Qt-интерфейса."""
        if getattr(self, "_game_load_progress_active", False):
            self._set_busy_progress(percent, determinate=True, process_events=False)


    def _on_game_load_progress_pulse(self):
        """Обновлять индикатор RAR/7Z, когда общее количество байтов неизвестно."""
        if not getattr(self, "_game_load_progress_active", False):
            return
        if getattr(self, "_game_load_progress_has_percent", False):
            # Для ZIP известен процент. Здесь только показываем карточку;
            # реальное значение начнёт меняться после проверки содержимого архива.
            self._ensure_game_load_progress_visible()
        else:
            self._pump_busy_indicator(force=False, process_events=False)


    def _ensure_game_load_progress_visible(self):
        """Показать временный индикатор после короткой задержки, чтобы избежать мигания."""
        if not getattr(self, "_game_load_progress_active", False):
            return
        if getattr(self, "_game_load_progress_has_percent", False):
            if getattr(self, "_busy_display_mode", "dialog") == "status":
                status_bar = getattr(self, "status_bar", None)
                if status_bar is not None and time.monotonic() >= float(getattr(self, "_busy_show_at", time.monotonic())):
                    status_bar.show_operation_progress()
                return
            dialog = getattr(self, "_busy_dialog", None)
            now = time.monotonic()
            if dialog is not None and not dialog.isVisible() and now >= float(getattr(self, "_busy_show_at", now)):
                frame = self.frameGeometry()
                dialog.move(frame.center() - dialog.rect().center())
                dialog.show()
                dialog.update()
            return
        self._pump_busy_indicator(force=True, process_events=False)


    def _finish_game_load_progress_indicator(self):
        """Закрыть только тот уровень индикатора, который открылся для этого архива."""
        if not getattr(self, "_game_load_progress_active", False):
            return
        self._game_load_progress_active = False
        self._game_load_progress_has_percent = False
        progress_timer = getattr(self, "_game_load_progress_timer", None)
        if progress_timer is not None:
            progress_timer.stop()
        self._end_busy_indicator(process_events=False)


    def _on_library_game_load_finished(self):
        """Apply the worker result on the GUI thread and restore timer/UI state."""
        worker = getattr(self, "_library_game_load_worker", None)
        if worker is None:
            return
        self._finish_game_load_progress_indicator()
        self._library_game_load_worker = None
        self._game_load_busy = False
        pending_state_slot = getattr(self, "_pending_library_state_slot", None)
        self._pending_library_state_slot = None
        pending_library_launch_path = getattr(self, "_pending_library_launch_path", None)
        self._pending_library_launch_path = None
        if getattr(self, "_shutdown_requested", False) and not getattr(self, "_closing", False):
            self._pending_library_state_slot = None
            self._shutdown_requested = False
            worker.deleteLater()
            QTimer.singleShot(0, self.close)
            return

        try:
            self.is_rom_loaded = bool(worker.rom_loaded)
            if not worker.success:
                # A rejected launch must not leave an already-playing title
                # stuck paused. Restore its previous pause state only if the
                # bridge confirms a ROM is still loaded after the failed attempt.
                self.game_paused = (
                    bool(getattr(self, "_game_load_previous_paused", True))
                    if self.is_rom_loaded else True
                )
            if worker.success:
                if pending_library_launch_path:
                    self._record_library_launch(pending_library_launch_path)
                if getattr(worker, "reuse_current", False) and hasattr(self.bridge, "set_state_source"):
                    self.bridge.set_state_source(
                        worker.source_path, worker.source_kind,
                        archive_member=(worker.preferred_archive_member or
                                        getattr(self.bridge, "current_archive_member", None)),
                    )
                name = os.path.splitext(os.path.basename(worker.rom_path))[0] or os.path.basename(worker.rom_path)
                self.is_rom_loaded = True
                self.apply_saved_cheats_for_current_game()
                self.settings_panel.refresh_libretro_tools_state(self)
                self.set_status("success", (f"Загружена игра: {name}" if self.current_lang == "RU" else f"Loaded game: {name}"), 3000)
                self._rumble_all_controllers(duration_ms=110, intensity=0x3800)
                try:
                    self._target_fps = float(self.bridge.get_runtime_fps()) if hasattr(self.bridge, "get_runtime_fps") else 59.92
                    self._refresh_active_core_settings()
                except Exception as ui_exc:
                    print("[Library] FPS/UI timing update warning:", repr(ui_exc))
                try:
                    # The core was initialized by the worker. OpenGL calls remain
                    # on the GUI thread and use the already-prepared shader program.
                    self.game_paused = False
                    self.pages.setCurrentIndex(0)
                    self.gui_nav_index = 0
                    self._update_gui_selection()
                    self.setFocus()
                    self._prewarm_first_frame_video_resources()
                    if hasattr(self, "render_timer") and self.is_rom_loaded and pending_state_slot is None:
                        self._next_frame_time = time.perf_counter()
                        self._arm_render_timer()
                except Exception as ui_exc:
                    print("[Library] Post-load GUI navigation warning:", repr(ui_exc))
            elif pending_state_slot is not None:
                if worker.error_kind == "fingerprint_mismatch":
                    self._show_state_error(
                        "Состояние не соответствует игре из библиотеки" if self.current_lang == "RU" else
                        "The state does not match the Library game"
                    )
                elif worker.error_kind == "archive_no_rom":
                    self._show_state_error(
                        "В библиотечном архиве не найден поддерживаемый ROM" if self.current_lang == "RU" else
                        "No supported ROM was found in the Library archive"
                    )
                elif worker.error_kind == "missing":
                    self._show_state_error(
                        "Игра из библиотеки больше не найдена" if self.current_lang == "RU" else
                        "The Library game could not be found"
                    )
                elif worker.error_kind == "system_mismatch":
                    self._show_state_error(worker.error_message or (
                        "Формат ROM не поддерживается выбранной системой." if self.current_lang == "RU" else
                        "ROM format is not supported by the selected system."
                    ))
                elif worker.load_status == "fds_bios_missing":
                    self.set_status(
                        "warn",
                        "Для запуска FDS добавьте BIOS disksys.rom в папку bios." if self.current_lang == "RU" else
                        "To launch FDS, add the disksys.rom BIOS to the bios folder.",
                        8000,
                    )
                elif worker.load_status == "bios_missing":
                    self.set_status(
                        "warn",
                        "BIOS отсутствует: добавьте BIOS Sega CD в папку bios." if self.current_lang == "RU" else
                        "BIOS missing: add the Sega CD BIOS to the bios folder.",
                        8000,
                    )
                elif worker.load_status == "engine_mismatch":
                    self.set_status(
                        "warn",
                        "Выбранный движок не поддерживает это расширение ROM." if self.current_lang == "RU" else
                        "The selected engine does not support this ROM extension.",
                        8000,
                    )
                elif worker.error_kind == "exception":
                    print("[State] Library source resolve error:", worker.error_message)
                    self._show_state_error(
                        "Не удалось открыть игру из библиотеки" if self.current_lang == "RU" else
                        "Failed to open the Library game"
                    )
                else:
                    self._show_state_error(
                        "Не удалось открыть игру из библиотеки" if self.current_lang == "RU" else
                        "Failed to open the Library game"
                    )
            elif worker.error_kind == "archive_no_rom":
                self.set_status(
                    "error",
                    "В архиве не найден поддерживаемый ROM или необходимый архивный компонент недоступен."
                    if self.current_lang == "RU" else
                    "No supported ROM found in archive or the required archive component is unavailable.",
                    8000,
                )
            elif worker.error_kind == "missing":
                self.set_status("error", "Файл больше не найден" if self.current_lang == "RU" else "File no longer exists", 8000)
            elif worker.error_kind == "system_mismatch":
                self.set_status("warn", worker.error_message or ("Формат ROM не поддерживается выбранной системой." if self.current_lang == "RU" else "ROM format is not supported by the selected system."), 8000)
            elif worker.load_status == "fds_bios_missing":
                self.set_status(
                    "warn",
                    "Для запуска FDS добавьте BIOS disksys.rom в папку bios." if self.current_lang == "RU" else
                    "To launch FDS, add the disksys.rom BIOS to the bios folder.",
                    8000,
                )
            elif worker.load_status == "bios_missing":
                engine = getattr(self.bridge, "_selected_engine", "genesis")
                if engine == "bsnes":
                    message_ru = "BIOS/Boot ROM отсутствует: проверьте папку bios."
                    message_en = "BIOS/Boot ROM is missing: check the bios folder."
                else:
                    message_ru = "BIOS отсутствует: добавьте BIOS Sega CD в папку bios."
                    message_en = "BIOS missing: add the Sega CD BIOS to the bios folder."
                self.set_status("warn", message_ru if self.current_lang == "RU" else message_en, 8000)
            elif worker.load_status == "engine_mismatch":
                self.set_status("warn", "Выбранный движок не поддерживает это расширение ROM." if self.current_lang == "RU" else "The selected engine does not support this ROM extension.", 8000)
            elif worker.error_kind == "exception":
                context_en = "Library launch" if worker.source_kind == "library" else "Game load"
                print(f"[{context_en}] exception:", worker.error_message)
                prefix_ru = "Ошибка запуска из библиотеки: " if worker.source_kind == "library" else "Ошибка загрузки игры: "
                prefix_en = "Library launch error: " if worker.source_kind == "library" else "Game load error: "
                self.set_status("error", (prefix_ru if self.current_lang == "RU" else prefix_en) + worker.error_message, 8000)
            else:
                self.set_status(
                    "error",
                    (f"Ошибка загрузки: {os.path.basename(worker.rom_path)}" if self.current_lang == "RU" else f"Load failed: {os.path.basename(worker.rom_path)}"),
                    8000,
                )
        finally:
            if not worker.success and getattr(self, "_launch_region_override", None):
                # A per-launch region is valid only for a game that actually
                # loaded. Do not leave it active after an asynchronous rejection.
                self._launch_region_override = None
                self._launch_region_override_pending = False
                panel = getattr(self, "settings_panel", None)
                saved = getattr(panel, "data", {}) or {}
                saved_region = saved.get("system_region", "auto") or "auto"
                bridge = getattr(self, "bridge", None)
                if bridge is not None and hasattr(bridge, "set_system_options"):
                    try:
                        bridge.set_system_options(
                            saved.get("system", "auto"), saved_region,
                            saved.get("bios_enabled", True), saved.get("engine", "auto"),
                            {"system_region": saved_region},
                        )
                    except Exception as exc:
                        print("[CMD] Could not restore saved region after failed ROM load:", repr(exc))
            launch_fullscreen_pending = bool(getattr(self, "_pending_launcher_fullscreen_after_load", False))
            self._pending_launcher_fullscreen_after_load = False
            worker.deleteLater()
            if launch_fullscreen_pending and worker.success and not getattr(self, "_closing", False):
                # The ROM load is asynchronous. Switch to immersive game fullscreen
                # only after success and after the Game page has become active.
                QTimer.singleShot(0, self.enter_immersive_fullscreen)
            if not getattr(self, "_closing", False):
                if self._game_load_timer_state.get("sram") and hasattr(self, "_sram_timer"):
                    self._sram_timer.start(15000)
                if self._game_load_timer_state.get("controller") and hasattr(self, "_controller_rescan_timer"):
                    self._controller_rescan_timer.start()
                if self._game_load_timer_state.get("fps") and hasattr(self, "_fps_update_timer"):
                    self._fps_update_timer.start()
                # A failed launch stays on the Library page. The normal page
                # transition will arm rendering if the previous game remains loaded.
                if (
                    pending_state_slot is None
                    and self.pages.currentIndex() == 0
                    and self.is_rom_loaded
                    and not self.game_paused
                ):
                    self._next_frame_time = time.perf_counter()
                    self._arm_render_timer()
            self._game_load_timer_state = {}
            if pending_state_slot is not None and worker.success and not getattr(self, "_closing", False):
                if not self._start_state_operation("load", pending_state_slot):
                    self._show_state_error(
                        "Не удалось запустить загрузку состояния" if self.current_lang == "RU" else
                        "Could not start the state load"
                    )


    def _update_gui_selection(self):
        """Update only navigation buttons whose selected state actually changed.

        Re-polishing every navigation button on every click forces needless
        QSS recalculation and repaint work while Qt is still handling the input
        event. Keep the selector contract intact, but limit the expensive style
        refresh to the old and new selected buttons.
        """
        selected_index = int(getattr(self, "gui_nav_index", 0))
        for i, button in enumerate(getattr(self, "gui_nav_buttons", [])):
            selected = i == selected_index
            if bool(button.property("navSelected")) == selected:
                continue
            button.setProperty("navSelected", selected)
            button.style().unpolish(button)
            button.style().polish(button)
            button.update()


    def _gui_move(self, delta):
        if not self.gui_nav_buttons: return
        self.gui_nav_index = (self.gui_nav_index + delta) % len(self.gui_nav_buttons)
        self._update_gui_selection()


    def _gui_activate(self):
        if self.gui_nav_buttons: self.gui_nav_buttons[self.gui_nav_index].click()
