#!/usr/bin/env python3
"""Regression tests: archive-member badge inference runs off the UI render path."""
from __future__ import annotations

import ast
import os
import re
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

from source_helpers import read_main_window_source

ROOT = Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0, str(ROOT))
SOURCE_PATH = ROOT / "gui" / "main_window.py"
SOURCE = read_main_window_source(ROOT, encoding="utf-8-sig")
TREE = ast.parse(SOURCE, filename=str(SOURCE_PATH))
LIBRARY_PATH = ROOT / "gui" / "main_window_library.py"
LIBRARY_SOURCE = LIBRARY_PATH.read_text(encoding="utf-8-sig")
LIBRARY_TREE = ast.parse(LIBRARY_SOURCE, filename=str(LIBRARY_PATH))

from core_catalog import ARCHIVE_EXTENSIONS, engine_for_archive_members, system_for_archive_members

# Execute just pure module-level functions so these checks can run where PyQt/SDL
# are not installed (the release runner separately checks the pinned Windows deps).
funcs = {node.name: node for node in LIBRARY_TREE.body if isinstance(node, ast.FunctionDef)}
selected = [funcs["_archive_member_names_for_badge_path"], funcs["_scan_archive_badges"]]
namespace = {
    "os": os,
    "zipfile": zipfile,
    "subprocess": subprocess,
    "re": re,
    "ARCHIVE_EXTENSIONS": ARCHIVE_EXTENSIONS,
    "_RESOURCE_DIR": str(ROOT),
    "engine_for_archive_members": engine_for_archive_members,
    "system_for_archive_members": system_for_archive_members,
    "list_rar_files": lambda *args, **kwargs: [],
}
module = ast.fix_missing_locations(ast.Module(body=selected, type_ignores=[]))
exec(compile(module, str(LIBRARY_PATH) + "#archive-badge-tests", "exec"), namespace)
scan_badges = namespace["_scan_archive_badges"]


class ArchiveBadgeWorkerTests(unittest.TestCase):
    def test_zip_badge_is_precomputed_with_existing_console_family(self):
        with tempfile.TemporaryDirectory(prefix="bbe-test3-badge-") as temp:
            archive_path = Path(temp) / "test.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("folder/Super Game.sfc", b"rom")
            progress = []
            result = scan_badges([str(archive_path)], temp, {}, lambda: False, progress.append)
            self.assertIsNotNone(result)
            cache, failures = result
            record = cache[os.path.normcase(os.path.abspath(archive_path))]
            stat = archive_path.stat()
            self.assertEqual(record[:2], (stat.st_mtime_ns, stat.st_size))
            self.assertEqual(record[2], "bsnes")
            self.assertEqual(record[3], "snes / super famicom")
            self.assertEqual(failures, 0)
            self.assertTrue(progress and progress[-1] == 88)

    def test_game_gear_archive_member_gets_gg_badge_and_genesis_core(self):
        with tempfile.TemporaryDirectory(prefix="bbe-gg-badge-") as temp:
            archive_path = Path(temp) / "Sonic.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("Sonic The Hedgehog.gg", b"rom")
            result = scan_badges([str(archive_path)], temp, {})
            key = os.path.normcase(os.path.abspath(archive_path))
            self.assertEqual(result[0][key][2:], ("genesis", "game gear"))
            self.assertEqual(result[1], 0)

    def test_rar_listing_failure_falls_back_to_bundled_7zip(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory(prefix="bbe-rar-7zip-fallback-") as temp:
            root = Path(temp)
            helper_dir = root / "tools" / "7z"
            helper_dir.mkdir(parents=True)
            (helper_dir / "7za.exe").write_bytes(b"stub")
            archive_path = root / "Sonic The Hedgehog.rar"
            archive_path.write_bytes(b"not a real RAR; subprocess is stubbed")
            fake_listing = (
                "Path = Sonic The Hedgehog.rar\nType = Rar5\nPhysical Size = 128\n\n"
                "Path = Sonic The Hedgehog.gg\nFolder = -\nSize = 4096\nPacked Size = 2000\n\n"
            ).encode("utf-8")
            original_run = namespace["subprocess"].run
            namespace["subprocess"].run = lambda *args, **kwargs: SimpleNamespace(
                returncode=0, stdout=fake_listing
            )
            try:
                names = namespace["_archive_member_names_for_badge_path"](str(archive_path), temp)
            finally:
                namespace["subprocess"].run = original_run
            self.assertIn("Sonic The Hedgehog.gg", names)
            self.assertEqual(engine_for_archive_members(names), "genesis")
            self.assertEqual(system_for_archive_members(names), "game gear")

    def test_7z_badges_accept_regular_members_without_folder_field(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory(prefix="bbe-7z-badge-missing-folder-") as temp:
            root = Path(temp)
            helper_dir = root / "tools" / "7z"
            helper_dir.mkdir(parents=True)
            (helper_dir / "7za.exe").write_bytes(b"stub")
            archive_path = root / "Jaguar XJ220.7z"
            archive_path.write_bytes(b"stub archive")
            fake_listing = (
                "Path = Jaguar XJ220.7z\nType = 7z\nPhysical Size = 1000\n\n"
                "Path = Jaguar XJ220.cue\nSize = 120\nAttributes = A\n\n"
                "Path = Jaguar XJ220 (Track 03 of 13).wav\nSize = 64000\nAttributes = A\n\n"
                "Path = extra-folder\nAttributes = D\n\n"
                "Path = linked-file.wav\nSize = 100\nAttributes = lrwxrwxrwx\n"
                "Symbolic Link = target\n\n"
            ).encode("utf-8")
            original_run = namespace["subprocess"].run
            namespace["subprocess"].run = lambda *args, **kwargs: SimpleNamespace(
                returncode=0, stdout=fake_listing
            )
            try:
                names = namespace["_archive_member_names_for_badge_path"](str(archive_path), temp)
            finally:
                namespace["subprocess"].run = original_run

            self.assertIn("Jaguar XJ220.cue", names)
            self.assertIn("Jaguar XJ220 (Track 03 of 13).wav", names)
            self.assertNotIn("Jaguar XJ220.7z", names)
            self.assertNotIn("extra-folder", names)
            self.assertNotIn("linked-file.wav", names)

    def test_failed_archive_badge_is_not_permanently_cached(self):
        with tempfile.TemporaryDirectory(prefix="bbe-badge-retry-") as temp:
            archive_path = Path(temp) / "game.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("game.gg", b"rom")
            key = os.path.normcase(os.path.abspath(archive_path))
            stat = archive_path.stat()
            cached = {key: (stat.st_mtime_ns, stat.st_size, "archive", "archive")}
            result = scan_badges([str(archive_path)], temp, cached)
            self.assertEqual(result[0][key][2:], ("genesis", "game gear"))

    def test_archive_name_hint_is_used_only_when_members_cannot_be_read(self):
        with tempfile.TemporaryDirectory(prefix="bbe-gg-hint-") as temp:
            archive_path = Path(temp) / "Sonic (GG).7z"
            archive_path.write_bytes(b"test archive")
            original_reader = namespace["_archive_member_names_for_badge_path"]
            namespace["_archive_member_names_for_badge_path"] = lambda *args, **kwargs: []
            try:
                result = scan_badges([str(archive_path)], temp, {})
            finally:
                namespace["_archive_member_names_for_badge_path"] = original_reader
            key = os.path.normcase(os.path.abspath(archive_path))
            self.assertEqual(result[0][key][2:], ("genesis", "game gear"))

    def test_unchanged_archives_reuse_badge_cache_without_opening_archive(self):
        with tempfile.TemporaryDirectory(prefix="bbe-test3-cache-") as temp:
            archive_path = Path(temp) / "game.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("game.nes", b"rom")
            key = os.path.normcase(os.path.abspath(archive_path))
            stat = archive_path.stat()
            cached = {key: (stat.st_mtime_ns, stat.st_size, "nestopia", "nes / famicom")}
            original_reader = namespace["_archive_member_names_for_badge_path"]
            def forbidden_reader(*args, **kwargs):
                raise AssertionError("unchanged archive should be read from cache")
            namespace["_archive_member_names_for_badge_path"] = forbidden_reader
            try:
                result = scan_badges([str(archive_path)], temp, cached)
            finally:
                namespace["_archive_member_names_for_badge_path"] = original_reader
            self.assertEqual(result[0][key], cached[key])
            self.assertEqual(result[1], 0)

    def test_changed_archive_invalidates_cache_and_updates_family(self):
        with tempfile.TemporaryDirectory(prefix="bbe-test3-invalidate-") as temp:
            archive_path = Path(temp) / "game.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("game.nes", b"rom")
            key = os.path.normcase(os.path.abspath(archive_path))
            stat = archive_path.stat()
            cached = {key: (stat.st_mtime_ns, stat.st_size, "nestopia", "nes / famicom")}
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("A much longer game.sfc", b"rom-content-that-changes-the-file-size")
            result = scan_badges([str(archive_path)], temp, cached)
            record = result[0][key]
            self.assertEqual(record[2], "bsnes")
            self.assertEqual(record[3], "snes / super famicom")

    def test_invalid_archive_falls_back_without_crashing_scan(self):
        with tempfile.TemporaryDirectory(prefix="bbe-test3-invalid-") as temp:
            archive_path = Path(temp) / "broken.zip"
            archive_path.write_bytes(b"not a zip")
            result = scan_badges([str(archive_path)], temp, {})
            key = os.path.normcase(os.path.abspath(archive_path))
            self.assertEqual(result[0][key][2:], ("archive", "archive"))
            self.assertEqual(result[1], 1)

    def test_render_badge_methods_never_open_archives(self):
        main_class = next(node for node in TREE.body if isinstance(node, ast.ClassDef) and node.name == "MainWindow")
        methods = {node.name: node for node in main_class.body if isinstance(node, ast.FunctionDef)}
        for name in ("_library_badge_engine", "_library_badge_system", "_render_library_entries"):
            source = ast.get_source_segment(SOURCE, methods[name]) or ""
            self.assertNotIn("_archive_member_names_for_badge_path", source)
            self.assertNotIn("_archive_member_names_for_badge(", source)
        self.assertIn("worker.progress_changed.connect(self._on_library_scan_progress)", SOURCE)
        self.assertIn("scan_completed = pyqtSignal(list, str, object, int)", LIBRARY_SOURCE)
        badge_reader_source = ast.get_source_segment(LIBRARY_SOURCE, funcs["_archive_member_names_for_badge_path"]) or ""
        self.assertIn("timeout=10.0", badge_reader_source)
        self.assertIn('ceiling = 49 if bool(getattr(self, "_library_scan_busy", False)) else 94', SOURCE)

    def test_manual_scan_button_forces_badge_rebuild(self):
        self.assertIn("self.library_scan_button.clicked.connect(lambda: self.scan_library(force_badges=True))", SOURCE)
        main_class = next(node for node in TREE.body if isinstance(node, ast.ClassDef) and node.name == "MainWindow")
        method = next(node for node in main_class.body if isinstance(node, ast.FunctionDef) and node.name == "scan_library")
        source = ast.get_source_segment(SOURCE, method) or ""
        self.assertIn("{} if force_badges else dict(getattr(self, \"_library_badge_cache\", {}))", source)

    def test_7z_listing_forces_the_declared_handler_for_zip_and_7z_files(self):
        source = LIBRARY_SOURCE
        self.assertIn('handler_by_extension = {".7z": "7z", ".zip": "zip"}', source)
        self.assertIn('command.append("-t" + handler)', source)
        self.assertLess(source.index('command.append("-t" + handler)'), source.index('command.append(archive_path)'))


if __name__ == "__main__":
    unittest.main(verbosity=2)
