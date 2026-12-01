#!/usr/bin/env python3
"""Regression tests for the library/settings/support/fingerprint feature pack."""
from __future__ import annotations

import ast
import builtins
import hashlib
import os
import sys
import tempfile
import shutil
import json
import unittest
from pathlib import Path

from source_helpers import read_settings_source
from types import SimpleNamespace
from unittest.mock import patch

from source_helpers import read_main_window_source

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gui.bridge import BlackBoxBridge
from core_catalog import ARCHIVE_EXTENSIONS


def extract_main_method(method_name: str, namespace: dict):
    source_path = ROOT / "gui" / "main_window.py"
    source = read_main_window_source(ROOT, encoding="utf-8-sig")
    tree = ast.parse(source, filename=str(source_path))
    main = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "MainWindow")
    method = next(node for node in main.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == method_name)
    probe = ast.ClassDef(name="Probe", bases=[], keywords=[], body=[method], decorator_list=[])
    module = ast.fix_missing_locations(ast.Module(body=[probe], type_ignores=[]))
    exec(compile(module, str(source_path), "exec"), namespace)
    return namespace["Probe"]


class FeaturePackTests(unittest.TestCase):
    def test_library_filter_combines_system_and_favorites_without_archive_filter(self):
        method_type = extract_main_method(
            "_library_visible_entries", {"os": os, "ARCHIVE_EXTENSIONS": ARCHIVE_EXTENSIONS}
        )
        class Filter:
            def __init__(self, token): self.token = token
            def currentData(self): return self.token
        probe = method_type()
        entries = ["C:/roms/a.md", "C:/roms/b.sfc", "C:/roms/c.nes", "C:/roms/d.zip"]
        engines = {
            entries[0]: "genesis", entries[1]: "bsnes", entries[2]: "nestopia", entries[3]: "bsnes"
        }
        probe._library_entries = entries
        probe._library_favorites = {os.path.normcase(entries[1]), os.path.normcase(entries[3])}
        probe._library_favorites_only = False
        probe.library_system_filter = Filter("bsnes")
        probe._library_path_key = lambda path: os.path.normcase(path)
        probe._library_badge_engine = lambda path: engines[path]
        self.assertEqual(probe._library_visible_entries(), [entries[1], entries[3]])
        # A stale/unknown filter token must not create an archive-only view.
        probe.library_system_filter = Filter("archive")
        self.assertEqual(probe._library_visible_entries(), [])
        probe._library_favorites_only = True
        probe.library_system_filter = Filter("all")
        self.assertEqual(probe._library_visible_entries(), [entries[1], entries[3]])

    def test_library_config_path_follows_runtime_config_and_migrates_legacy_file(self):
        method_type = extract_main_method("_sync_library_config_path", {"os": os, "shutil": shutil})
        with tempfile.TemporaryDirectory() as base:
            old_dir = os.path.join(base, "config")
            new_dir = os.path.join(base, "portable-config")
            os.makedirs(old_dir)
            old_path = os.path.join(old_dir, "library.json")
            with open(old_path, "w", encoding="utf-8") as handle:
                json.dump({"folders": ["legacy-roms"], "favorites": ["legacy-fav"]}, handle)
            probe = method_type()
            probe.bridge = SimpleNamespace(base_dir=base, config_dir=new_dir)
            probe._library_config_path = old_path
            self.assertTrue(probe._sync_library_config_path())
            self.assertEqual(probe._library_config_path, os.path.join(new_dir, "library.json"))
            with open(probe._library_config_path, "r", encoding="utf-8") as handle:
                self.assertEqual(json.load(handle)["favorites"], ["legacy-fav"])
            self.assertTrue(os.path.exists(old_path), "source config must not be deleted during migration")

    def test_library_config_path_does_not_overwrite_existing_destination(self):
        method_type = extract_main_method("_sync_library_config_path", {"os": os, "shutil": shutil})
        with tempfile.TemporaryDirectory() as base:
            old_dir = os.path.join(base, "config")
            new_dir = os.path.join(base, "custom")
            os.makedirs(old_dir)
            os.makedirs(new_dir)
            old_path = os.path.join(old_dir, "library.json")
            target_path = os.path.join(new_dir, "library.json")
            for path, marker in ((old_path, "old"), (target_path, "target")):
                with open(path, "w", encoding="utf-8") as handle:
                    json.dump({"marker": marker}, handle)
            probe = method_type()
            probe.bridge = SimpleNamespace(base_dir=base, config_dir=new_dir)
            probe._library_config_path = old_path
            self.assertTrue(probe._sync_library_config_path())
            with open(target_path, "r", encoding="utf-8") as handle:
                self.assertEqual(json.load(handle)["marker"], "target")

    def test_folder_drop_target_accepts_directories_and_rejects_files(self):
        source = (ROOT / "gui" / "main_window_library.py").read_text(encoding="utf-8-sig")
        main_source = read_main_window_source(ROOT, encoding="utf-8-sig")
        tree = ast.parse(source)
        cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "LibraryFoldersDropList")
        methods = {node.name: node for node in cls.body if isinstance(node, ast.FunctionDef)}
        self.assertIn("setAcceptDrops", source)
        self.assertIn("self.viewport().setAcceptDrops(True)", source)
        self.assertIn("self.folders_dropped.emit(folders)", source)
        local_source = "\n".join(source.splitlines()[methods["_local_folders"].lineno - 1:methods["_local_folders"].end_lineno])
        self.assertIn("os.path.isdir(path)", local_source)
        self.assertIn("os.path.normcase(path)", local_source)
        self.assertIn("add_library_folders_from_drop", main_source)
        main_tree = ast.parse(main_source)
        add_drop = next(node for node in ast.walk(main_tree) if isinstance(node, ast.FunctionDef) and node.name == "add_library_folders_from_drop")
        self.assertIn("self._save_library_config()", "\n".join(main_source.splitlines()[add_drop.lineno - 1:add_drop.end_lineno]))

    def test_library_games_drop_target_accepts_roms_and_folders_and_queues_roots(self):
        source = (ROOT / "gui" / "main_window_library.py").read_text(encoding="utf-8-sig")
        main_source = read_main_window_source(ROOT, encoding="utf-8-sig")
        tree = ast.parse(source)
        cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "LibraryGamesDropList")
        methods = {node.name: node for node in cls.body if isinstance(node, ast.FunctionDef)}
        local_source = ast.get_source_segment(source, methods["_library_roots"]) or ""
        self.assertIn("self.viewport().setAcceptDrops(True)", source)
        self.assertIn("ALL_CONTENT_EXTENSIONS", local_source)
        self.assertIn("os.path.isdir(path)", local_source)
        self.assertIn("os.path.dirname(path)", local_source)
        self.assertIn("self.roots_dropped.emit(roots)", ast.get_source_segment(source, methods["dropEvent"]) or "")
        self.assertIn("self.library_games = LibraryGamesDropList(library_page)", main_source)
        self.assertIn("self.library_games.roots_dropped.connect(self._queue_library_folders_from_drop)", main_source)
        self.assertIn("matched_existing = True", main_source)
        self.assertIn("self.refresh_library(force_scan=True)", main_source)

    def test_library_games_drop_target_has_no_drag_instruction_tooltip(self):
        source = (ROOT / "gui" / "main_window_library.py").read_text(encoding="utf-8-sig")
        tree = ast.parse(source)
        cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "LibraryGamesDropList")
        methods = {node.name: node for node in cls.body if isinstance(node, ast.FunctionDef)}
        init_source = ast.get_source_segment(source, methods["__init__"]) or ""
        self.assertNotIn("setToolTip", init_source)
        self.assertNotIn("Перетащите сюда игру", init_source)
        self.assertIn("self.viewport().setAcceptDrops(True)", init_source)
        self.assertIn("self.roots_dropped.emit(roots)", ast.get_source_segment(source, methods["dropEvent"]) or "")

    def test_drag_drop_game_load_is_delegated_to_background_worker(self):
        main_source = read_main_window_source(ROOT, encoding="utf-8-sig")
        tree = ast.parse(main_source)
        main = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "MainWindow")
        methods = {node.name: node for node in main.body if isinstance(node, ast.FunctionDef)}
        drop_source = ast.get_source_segment(main_source, methods["_handle_dropped_paths"]) or ""
        self.assertIn('_start_library_game_load(path, source_kind="drag_drop")', drop_source)
        self.assertNotIn("self.bridge.load_rom(", drop_source)

    def test_video_refresh_and_busy_dialog_do_not_force_synchronous_repaint(self):
        main_source = read_main_window_source(ROOT, encoding="utf-8-sig")
        self.assertNotIn(".repaint()", main_source)

    def test_scan_render_uses_bounded_batches_and_live_progress(self):
        source = read_main_window_source(ROOT, encoding="utf-8-sig")
        tree = ast.parse(source)
        main = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "MainWindow")
        methods = {node.name: node for node in main.body if isinstance(node, ast.FunctionDef)}
        begin = ast.get_source_segment(source, methods["_begin_library_scan_render"])
        step = ast.get_source_segment(source, methods["_continue_library_scan_render"])
        finish = ast.get_source_segment(source, methods["_finish_library_scan_render"])
        self.assertIn("max(25, min(200, int(batch_size)))", begin)
        self.assertIn("QTimer.singleShot(1, lambda token=generation: self._continue_library_scan_render(token))", begin)
        self.assertIn('start + int(state["batch_size"])', step)
        self.assertIn("90 + int(8 * end / total)", step)
        self.assertIn("process_events=False", step)
        self.assertIn("self._library_scan_pulse_timer.stop()", finish)
        self.assertIn("self._end_busy_indicator(process_events=False)", finish)

    def test_settings_dirty_dot_marks_changed_tab_and_clears_after_save(self):
        source = read_settings_source(ROOT, encoding="utf-8-sig")
        tree = ast.parse(source)
        cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "SettingsPanel")
        methods = {node.name: node for node in cls.body if isinstance(node, ast.FunctionDef)}
        text = lambda name: "\n".join(source.splitlines()[methods[name].lineno - 1:methods[name].end_lineno])
        self.assertIn('" •" if dirty else ""', text("_refresh_settings_tab_labels"))
        self.assertIn("self._dirty_settings_tabs.add(index)", text("_mark_dirty"))
        self.assertIn("self._clear_dirty_settings_tabs()", text("save"))
        self.assertIn("self._refresh_settings_tab_labels()", text("set_language"))

    def test_system_information_dialog_reports_os_ram_and_opengl(self):
        source = read_main_window_source(ROOT, encoding="utf-8-sig")
        tree = ast.parse(source)
        main = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "MainWindow")
        names = {node.name for node in main.body if isinstance(node, ast.FunctionDef)}
        self.assertIn("_physical_memory_total_bytes", names)
        self.assertIn("_active_opengl_system_info", names)
        self.assertIn("show_system_information", names)
        self.assertIn("self.about_system_info_button.clicked.connect(self.show_system_information)", source)
        self.assertIn("platform.system()", source)
        self.assertIn("platform.release()", source)
        self.assertIn("platform.version()", source)
        self.assertIn("GlobalMemoryStatusEx", source)
        self.assertIn("GL_RENDERER", source)

    def test_large_rom_fingerprint_reads_at_most_128_kib(self):
        with tempfile.TemporaryDirectory(prefix="bb-sampled-fingerprint-") as tmp:
            path = Path(tmp) / "large.chd"
            size = 24 * 1024 * 1024
            with path.open("wb") as stream:
                stream.write(b"A" * (64 * 1024))
                stream.truncate(size - 64 * 1024)
                stream.seek(size - 64 * 1024)
                stream.write(b"Z" * (64 * 1024))
            bytes_read = [0]
            real_open = builtins.open

            class MeteredFile:
                def __init__(self, inner): self.inner = inner
                def __enter__(self): self.inner.__enter__(); return self
                def __exit__(self, *args): return self.inner.__exit__(*args)
                def read(self, amount=-1):
                    data = self.inner.read(amount)
                    bytes_read[0] += len(data)
                    return data
                def seek(self, *args): return self.inner.seek(*args)

            def metered_open(file, *args, **kwargs):
                handle = real_open(file, *args, **kwargs)
                return MeteredFile(handle) if os.path.abspath(str(file)) == os.path.abspath(str(path)) else handle

            bridge = BlackBoxBridge.__new__(BlackBoxBridge)
            bridge._rom_fingerprint_cache = {}
            with patch("builtins.open", side_effect=metered_open):
                fingerprint = bridge._rom_fingerprint(str(path))
                self.assertTrue(fingerprint.startswith("sample-v2:"))
                self.assertEqual(bridge._rom_fingerprint(str(path)), fingerprint)
            self.assertLessEqual(bytes_read[0], 128 * 1024)

    def test_legacy_full_hash_states_remain_verifiable_for_large_rom(self):
        with tempfile.TemporaryDirectory(prefix="bb-legacy-fingerprint-") as tmp:
            path = Path(tmp) / "large.cuebin"
            size = 9 * 1024 * 1024
            with path.open("wb") as stream:
                stream.write(b"Q" * (64 * 1024))
                stream.truncate(size - 64 * 1024)
                stream.seek(size - 64 * 1024)
                stream.write(b"R" * (64 * 1024))
            digest = hashlib.sha256()
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
            bridge = BlackBoxBridge.__new__(BlackBoxBridge)
            bridge._rom_fingerprint_cache = {}
            self.assertTrue(bridge.rom_fingerprint_matches(digest.hexdigest(), str(path)))
            self.assertFalse(bridge.rom_fingerprint_matches("0" * 64, str(path)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
