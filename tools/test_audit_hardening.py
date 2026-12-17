#!/usr/bin/env python3
"""Focused regression tests for safe V1.1.4 audit fixes."""
from __future__ import annotations

import ast
import hashlib
import ctypes
import os
import re
import shutil
import tempfile
import unittest
from unittest.mock import Mock, patch
from pathlib import Path
from types import SimpleNamespace
import sys

from source_helpers import read_main_window_source

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from gui.bridge import BlackBoxBridge, SPECIAL_ROM_MMAP_THRESHOLD, _MappedSpecialFileBuffer
from gui.unrar_backend import (RARHeaderDataEx, RAROpenArchiveDataEx,
                                _header_is_directory, _header_is_unsupported_link, extract_rar)


class QSize:
    def __init__(self, width, height):
        self._width, self._height = width, height
    def width(self): return self._width
    def height(self): return self._height


class FakeTabBase:
    def tabSizeHint(self, index):
        return QSize(80, 26)


class FakeWidget:
    def __init__(self, width=0, parent=None, count=3):
        self._width, self._parent, self._count = width, parent, count
    def width(self): return self._width
    def parentWidget(self): return self._parent
    def count(self): return self._count


def extract_class_method(source_path: Path, class_name: str, method_name: str, namespace: dict):
    source = (read_main_window_source(ROOT, encoding="utf-8-sig")
              if source_path.name == "main_window.py"
              else source_path.read_text(encoding="utf-8-sig"))
    tree = ast.parse(source, filename=str(source_path))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == class_name)
    method = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == method_name)
    if class_name == "FullWidthTabBar":
        probe = ast.ClassDef(name="Probe", bases=[ast.Name(id="FakeTabBase", ctx=ast.Load())], keywords=[],
                             body=[method], decorator_list=[])
    else:
        probe = ast.ClassDef(name="Probe", bases=[], keywords=[], body=[method], decorator_list=[])
    module = ast.fix_missing_locations(ast.Module(body=[probe], type_ignores=[]))
    exec(compile(module, str(source_path), "exec"), namespace)
    return namespace["Probe"]


class AuditHardeningTests(unittest.TestCase):
    def test_keyboard_held_sources_release_the_original_retro_id(self):
        send_type = extract_class_method(
            ROOT / "gui" / "main_window.py", "MainWindow", "_send_keyboard_action", {}
        )
        release_type = extract_class_method(
            ROOT / "gui" / "main_window.py", "MainWindow", "_release_keyboard_inputs", {}
        )

        class FakeBridge:
            def __init__(self):
                self.events = []
            def send_button_event(self, retro_id, pressed, player):
                self.events.append((retro_id, pressed, player))

        probe = send_type()
        probe._release_keyboard_inputs = release_type._release_keyboard_inputs.__get__(probe, type(probe))
        probe._keyboard_held_inputs = {0: {}, 1: {}}
        probe.retro_action_ids = {"A": 1, "L": 1}
        probe.bridge = FakeBridge()
        probe._refresh_retro_action_profile = lambda: None

        probe._send_keyboard_action("A", True, 0, "SC:1E")
        probe._send_keyboard_action("A", True, 0, "SC:1E")
        probe._send_keyboard_action("L", True, 0, "SC:26")
        self.assertEqual(probe.bridge.events, [(1, True, 0)])

        # Simulate a core/profile switch: releasing both physical keys must use
        # the ID stored at key-down, not the new core's mapping.
        probe.retro_action_ids = {"A": 8, "L": 10}
        probe._send_keyboard_action("A", False, 0, "SC:1E")
        self.assertEqual(probe.bridge.events, [(1, True, 0)])
        probe._send_keyboard_action("L", False, 0, "SC:26")
        self.assertEqual(probe.bridge.events, [(1, True, 0), (1, False, 0)])

        # A stale key-up after a settings rebuild must be a no-op.
        probe._send_keyboard_action("A", True, 0, "SC:1E")
        probe._release_keyboard_inputs()
        probe.retro_action_ids = {"A": 3}
        probe._send_keyboard_action("A", False, 0, "SC:1E")
        self.assertEqual(probe.bridge.events[-2:], [(8, True, 0), (8, False, 0)])
        self.assertEqual(probe._keyboard_held_inputs, {0: {}, 1: {}})

    def test_input_settings_releases_keyboard_before_rebuilding_mappings(self):
        source = read_main_window_source(ROOT, encoding="utf-8-sig")
        body = source.split("    def _apply_input_settings(self, data):", 1)[1].split("\n    def ", 1)[0]
        self.assertLess(
            body.index("self._release_keyboard_inputs()"),
            body.index("self.keyboard_bindings = {0: {}, 1: {}}"),
        )

    def test_switching_to_game_is_blocked_while_state_worker_runs(self):
        busy_type = extract_class_method(
            ROOT / "gui" / "main_window.py", "MainWindow", "_state_operation_busy", {}
        )
        switch_type = extract_class_method(
            ROOT / "gui" / "main_window.py", "MainWindow", "switch_page", {}
        )
        return_type = extract_class_method(
            ROOT / "gui" / "main_window.py", "MainWindow", "return_to_game_from_saves", {}
        )

        class RunningWorker:
            def isRunning(self):
                return True

        class FakePages:
            def __init__(self): self.index = 2
            def currentIndex(self): return self.index
            def setCurrentIndex(self, index): self.index = index

        probe = switch_type()
        probe._state_operation_busy = busy_type._state_operation_busy.__get__(probe, type(probe))
        probe._state_operation_pending = False
        probe._state_worker = RunningWorker()
        probe.current_lang = "RU"
        notices = []
        probe.menu_action = notices.append
        probe.pages = FakePages()
        probe.game_paused = True
        probe.saves_from_game = True
        probe.settings_from_game = False
        probe.game_menu_open = False
        probe.return_to_game_from_saves = return_type.return_to_game_from_saves.__get__(probe, type(probe))

        probe.switch_page(0)
        self.assertEqual(probe.pages.currentIndex(), 2)
        self.assertTrue(probe.game_paused)
        self.assertTrue(notices and "операция с сохранением" in notices[0])
        self.assertFalse(probe.return_to_game_from_saves())
        self.assertEqual(probe.pages.currentIndex(), 2)
        self.assertTrue(probe.game_paused)

    def test_geometry_revision_token_has_separate_python_and_native_fields(self):
        method_type = extract_class_method(
            ROOT / "gui" / "bridge.py", "BlackBoxBridge", "get_runtime_geometry_revision", {}
        )
        probe = method_type()
        probe._runtime_geometry_revision = 1
        probe._runtime_geometry = None
        native_revision = [1_000_000]
        probe.wrapper = SimpleNamespace(get_runtime_geometry_revision=lambda: native_revision[0])
        self.assertEqual(probe.get_runtime_geometry_revision(), (1, 1_000_000))
        probe._runtime_geometry_revision = 2
        native_revision[0] = 0
        self.assertEqual(probe.get_runtime_geometry_revision(), (2, 0))
        probe._runtime_geometry = object()
        self.assertEqual(probe.get_runtime_geometry_revision(), (2, 0))

    def test_core_hash_streams_and_checks_manifest(self):
        with tempfile.TemporaryDirectory(prefix="bb-core-hash-") as tmp:
            base = Path(tmp)
            cores = base / "cores"
            cores.mkdir()
            core = cores / "genesis_plus_gx_libretro.dll"
            payload = b"MZ" + bytes(range(256)) * 8192
            core.write_bytes(payload)
            config = base / "config"
            config.mkdir()
            (config / "core_manifest.json").write_text(
                '{"genesis":{"sha256":"' + hashlib.sha256(payload).hexdigest() + '"}}', encoding="utf-8")
            bridge = BlackBoxBridge.__new__(BlackBoxBridge)
            bridge.resource_dir = str(base)
            bridge.base_dir = str(base)
            bridge._verified_core_cache = {}
            self.assertTrue(bridge._ensure_supported_core("genesis"))
            self.assertTrue(bridge._ensure_supported_core("genesis"))
            core.write_bytes(b"MZ" + b"changed-content" * 100)
            self.assertFalse(bridge._ensure_supported_core("genesis"))

    def test_core_hash_source_uses_bounded_reads(self):
        source = (ROOT / "gui" / "bridge.py").read_text(encoding="utf-8-sig")
        self.assertIn('core_file.read(1024 * 1024)', source)
        self.assertNotIn('Path(current).read_bytes()', source)

    def test_bridge_path_fence_resolves_symlinks(self):
        with tempfile.TemporaryDirectory(prefix="bb-path-fence-") as tmp:
            base = Path(tmp)
            root = base / "project"
            outside = base / "outside"
            root.mkdir(); outside.mkdir()
            inside = root / "child"
            inside.mkdir()
            self.assertTrue(BlackBoxBridge._path_is_within(str(root), str(inside)))
            self.assertFalse(BlackBoxBridge._path_is_within(str(root), str(outside)))
            link = root / "redirect"
            try:
                link.symlink_to(outside, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("Directory symlinks are not available")
            self.assertFalse(BlackBoxBridge._path_is_within(str(root), str(link / "escape.bin")))

    def test_main_window_path_fence_resolves_symlinks(self):
        method = extract_class_method(ROOT / "gui" / "main_window_archive.py", "MainWindowArchiveMixin", "_path_is_within", {"os": os})
        with tempfile.TemporaryDirectory(prefix="bb-window-path-fence-") as tmp:
            base = Path(tmp); root = base / "project"; outside = base / "outside"
            root.mkdir(); outside.mkdir()
            self.assertTrue(method._path_is_within(str(root), str(root / "new.bin")))
            self.assertFalse(method._path_is_within(str(root), str(outside / "escape.bin")))
            link = root / "redirect"
            try:
                link.symlink_to(outside, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("Directory symlinks are not available")
            self.assertFalse(method._path_is_within(str(root), str(link / "escape.bin")))

    def test_special_large_rom_uses_mmap_without_changing_libretro_contract(self):
        with tempfile.TemporaryDirectory(prefix="bb-special-mmap-") as tmp:
            rom = Path(tmp) / "large.sfc"
            with rom.open("wb") as fh:
                fh.write(b"ROM!")
                fh.truncate(SPECIAL_ROM_MMAP_THRESHOLD + 1)
            bridge = BlackBoxBridge.__new__(BlackBoxBridge)
            bridge._stage_special_file = lambda path: str(path)
            info, holder, staged = bridge._special_file_info(str(rom), required=True)
            try:
                self.assertIsInstance(holder, _MappedSpecialFileBuffer)
                self.assertEqual(info.size, SPECIAL_ROM_MMAP_THRESHOLD + 1)
                self.assertTrue(info.data)
                self.assertEqual(ctypes.string_at(info.data, 4), b"ROM!")
                self.assertEqual(staged, str(rom))
            finally:
                holder.close()

    def test_extracted_tree_rejects_symlinked_directories(self):
        method = extract_class_method(
            ROOT / "gui" / "main_window_archive.py", "MainWindowArchiveMixin", "_validate_extracted_tree",
            {"os": os},
        )
        path_method = extract_class_method(
            ROOT / "gui" / "main_window_archive.py", "MainWindowArchiveMixin", "_path_is_within", {"os": os}
        )
        method._path_is_within = staticmethod(path_method._path_is_within)
        instance = method()
        with tempfile.TemporaryDirectory(prefix="bb-extract-tree-") as tmp:
            base = Path(tmp)
            root = base / "extract"
            outside = base / "outside"
            root.mkdir(); outside.mkdir()
            (root / "normal").mkdir()
            ok, reason = instance._validate_extracted_tree(str(root))
            self.assertTrue(ok, reason)
            link = root / "redirect"
            try:
                link.symlink_to(outside, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("Directory symlinks are not available")
            ok, reason = instance._validate_extracted_tree(str(root))
            self.assertFalse(ok)
            self.assertTrue(reason)

    def test_controller_disconnect_releases_old_logical_slots_before_compacting(self):
        class FakeController:
            def __init__(self, instance_id):
                self.instance_id = instance_id

        class FakeSDL:
            @staticmethod
            def SDL_GameControllerClose(_ctrl):
                pass

        probe_type = extract_class_method(
            ROOT / "gui" / "main_window.py", "MainWindow", "_remove_controller_instance",
            {"sdl2": FakeSDL},
        )
        calls = []
        probe = probe_type()
        probe.controllers = {0: FakeController(10), 1: FakeController(20)}
        probe.stick_states = {}
        probe.controller_axis_states = {}
        probe._controller_instance_to_slot = {10: 0, 20: 1}
        probe._controller_instance_id = lambda ctrl: ctrl.instance_id
        probe._release_controller_inputs = lambda players=None: calls.append(players)
        probe._compact_controller_slots = lambda: None
        probe._refresh_controller_display = lambda: None
        probe._controller_ui_consumed_tokens = {(0, "B"), (1, "A")}
        self.assertTrue(probe._remove_controller_instance(10))
        self.assertEqual(calls, [(0, 1)])
        self.assertEqual(probe._controller_ui_consumed_tokens, set(),
                         "Removing/reindexing player 1 must clear consumed tokens for both affected logical slots")

        calls.clear()
        probe.controllers = {0: FakeController(30), 1: FakeController(40)}
        probe._controller_instance_to_slot = {30: 0, 40: 1}
        probe._controller_ui_consumed_tokens = {(0, "B"), (1, "A")}
        self.assertTrue(probe._remove_controller_instance(40))
        self.assertEqual(calls, [(1,)])
        self.assertEqual(probe._controller_ui_consumed_tokens, {(0, "B")},
                         "Removing player 2 must clear only that player's pending tokens")

    def test_release_controller_inputs_clears_only_selected_players_and_dealiases(self):
        probe_type = extract_class_method(
            ROOT / "gui" / "main_window.py", "MainWindow", "_release_controller_inputs", {}
        )
        class FakeBridge:
            def __init__(self): self.events = []
            def send_button_event(self, retro_id, pressed, player):
                self.events.append((retro_id, pressed, player))

        probe = probe_type()
        bridge = FakeBridge()
        probe.bridge = bridge
        probe._controller_held_inputs = {
            0: {"A": ("A", 8), "X_ALIAS": ("X", 8), "B": ("B", 0)},
            1: {"START": ("START", 3)},
        }
        probe._release_controller_inputs((0,))
        self.assertEqual(sorted(bridge.events), [(0, False, 0), (8, False, 0)])
        self.assertEqual(probe._controller_held_inputs[0], {})
        self.assertIn("START", probe._controller_held_inputs[1])

    def test_autosave_skips_state_operation_pending_or_still_running(self):
        probe_type = extract_class_method(
            ROOT / "gui" / "main_window.py", "MainWindow", "_autosave_battery_memory", {}
        )
        class RunningWorker:
            def isRunning(self): return True
        for pending, worker in ((True, None), (False, RunningWorker())):
            probe = probe_type()
            probe._closing = False
            probe.is_rom_loaded = True
            probe._state_operation_pending = pending
            probe._state_worker = worker
            probe.bridge = Mock()
            probe._autosave_battery_memory()
            probe.bridge.save_battery_memory.assert_not_called()

    def test_archive_extraction_rejects_windows_special_file_names(self):
        method = extract_class_method(
            ROOT / "gui" / "main_window_archive.py",
            "MainWindowArchiveMixin",
            "_safe_archive_member_path",
            {
                "os": os,
                "re": re,
                "_WINDOWS_RESERVED_DEVICE_NAMES": frozenset({
                    "con", "prn", "aux", "nul", "conin$", "conout$",
                    *(f"com{number}" for number in range(1, 10)),
                    *(f"lpt{number}" for number in range(1, 10)),
                    "com¹", "com²", "com³", "lpt¹", "lpt²", "lpt³",
                }),
            },
        )
        safe_path = method._safe_archive_member_path

        self.assertEqual(safe_path(r"games\sonic.cue"), os.path.join("games", "sonic.cue"))
        self.assertEqual(safe_path("folder/Street Fighter II.sfc"),
                         os.path.join("folder", "Street Fighter II.sfc"))
        self.assertEqual(safe_path("./folder//game.rom"), os.path.join("folder", "game.rom"))

        unsafe_names = (
            "game.rom:payload",       # NTFS alternate data stream
            "folder/name:stream.bin",
            "CON", "con.txt", "folder/NUL.rom", "AUX.data", "CONIN$", "CONOUT$",
            "PRN.log", "COM1.rom", "LPT9.bin", "COM¹.rom", "LPT².txt",
            "trailing-dot.", "trailing-space ",
            "bad<name>.rom", 'bad"name.rom', "bad|name.rom",
            "bad?name.rom", "bad*name.rom", "control\x01name.rom",
            "../outside.rom", r"C:\outside.rom", r"\\server\share\game.rom",
        )
        for name in unsafe_names:
            with self.subTest(name=name):
                self.assertIsNone(safe_path(name), name)

    def test_7z_preflight_rejects_links_and_ntfs_alternate_streams(self):
        method = extract_class_method(
            ROOT / "gui" / "main_window_archive.py",
            "MainWindowArchiveMixin",
            "_is_unsafe_7z_entry",
            {},
        )
        is_unsafe = method._is_unsafe_7z_entry
        self.assertFalse(is_unsafe("A -rw-r--r--"))
        self.assertFalse(is_unsafe("drwxr-xr-x"))
        self.assertFalse(is_unsafe("D"))
        self.assertTrue(is_unsafe("lrwxrwxrwx"))
        self.assertTrue(is_unsafe("prw-------"))
        self.assertTrue(is_unsafe("LA"))
        self.assertTrue(is_unsafe("d"))
        self.assertTrue(is_unsafe("A -rw-r--r--", link="target.rom"))
        self.assertTrue(is_unsafe("A -rw-r--r--", symbolic_link="target.rom"))
        self.assertTrue(is_unsafe("A -rw-r--r--", hard_link="target.rom"))
        self.assertTrue(is_unsafe("A -rw-r--r--", copy_link="target.rom"))
        self.assertTrue(is_unsafe("A -rw-r--r--", reparse_point="+"))
        self.assertTrue(is_unsafe("A -rw-r--r--", alternate_stream="+"))

        source = (ROOT / "gui" / "main_window_archive.py").read_text(encoding="utf-8")
        for field in ("Attributes", "Link", "Symbolic Link", "Hard Link", "Copy Link",
                      "Reparse Point", "Alternate Stream"):
            self.assertIn(f"line.startswith('{field} = ')", source)
        self.assertIn("'-sns-'", source)
        self.assertIn("'-sns'", source)
        self.assertIn("MAX_7Z_LISTING_BYTES = 32 * 1024 * 1024", source)
        self.assertIn("os.fstat(listing_capture.fileno()).st_size", source)
        self.assertLess(source.index("if listing_output_exceeds_limit():"),
                        source.index("listing_bytes = listing_capture.read()"))

    def test_7z_listing_accepts_regular_members_without_folder_field(self):
        classifier = extract_class_method(
            ROOT / "gui" / "main_window_archive.py",
            "MainWindowArchiveMixin",
            "_classify_7z_listing_entry",
            {},
        )._classify_7z_listing_entry

        # Some 7-Zip archive handlers omit Folder for ordinary files. In a
        # multi-track CD image this includes WAV sidecars referenced by CUE.
        self.assertEqual(classifier(None, False, "", "7z"), "archive")
        self.assertEqual(classifier(None, True, "A", ""), "file")
        self.assertEqual(classifier(None, True, "A -rw-r--r--", ""), "file")
        self.assertEqual(classifier(None, True, "D", ""), "directory")
        self.assertEqual(classifier(None, True, "AD", ""), "directory")
        self.assertEqual(classifier(None, True, "drwxr-xr-x", ""), "directory")
        self.assertEqual(classifier(False, True, "A", ""), "file")
        self.assertEqual(classifier(True, False, "D", ""), "directory")
        self.assertEqual(classifier(None, False, "", ""), "unknown")

        safe_path = extract_class_method(
            ROOT / "gui" / "main_window_archive.py",
            "MainWindowArchiveMixin",
            "_safe_archive_member_path",
            {
                "os": os,
                "re": re,
                "_WINDOWS_RESERVED_DEVICE_NAMES": frozenset({
                    "con", "prn", "aux", "nul", "conin$", "conout$",
                    *(f"com{number}" for number in range(1, 10)),
                    *(f"lpt{number}" for number in range(1, 10)),
                    "com¹", "com²", "com³", "lpt¹", "lpt²", "lpt³",
                }),
            },
        )._safe_archive_member_path
        wav_member = "Jaguar XJ220 (1993)(Victor)(NTSC)(JP)(en-ja)(Track 03 of 13)[!].wav"
        self.assertEqual(safe_path(wav_member), wav_member)

        source = (ROOT / "gui" / "main_window_archive.py").read_text(encoding="utf-8")
        self.assertIn("self._classify_7z_listing_entry(", source)
        self.assertIn("current_has_size = True", source)

    def test_unrar_ctypes_structures_match_packed_dll_abi(self):
        self.assertEqual(RAROpenArchiveDataEx._pack_, 1)
        self.assertEqual(RARHeaderDataEx._pack_, 1)
        self.assertEqual(RAROpenArchiveDataEx.ArcName.offset, 0)
        self.assertEqual(RAROpenArchiveDataEx.ArcNameW.offset, 8)
        self.assertEqual(RAROpenArchiveDataEx.OpenMode.offset, 16)
        self.assertEqual(RAROpenArchiveDataEx.CmtBuf.offset, 24)
        self.assertEqual(RAROpenArchiveDataEx.Flags.offset, 44)
        self.assertEqual(RAROpenArchiveDataEx.Reserved.offset, 48)
        self.assertEqual(ctypes.sizeof(RAROpenArchiveDataEx), 176)

        wchar_size = ctypes.sizeof(ctypes.c_wchar)
        header_prefix = 1024 + (1024 * wchar_size) + 1024 + (1024 * wchar_size) + (11 * 4)
        self.assertEqual(RARHeaderDataEx.CmtBuf.offset, header_prefix)
        self.assertEqual(RARHeaderDataEx.RedirType.offset,
                         header_prefix + 8 + (5 * 4) + 32)
        self.assertEqual(RARHeaderDataEx.RedirName.offset,
                         RARHeaderDataEx.RedirType.offset + 4)
        self.assertEqual(RARHeaderDataEx.RedirNameSize.offset,
                         RARHeaderDataEx.RedirName.offset + ctypes.sizeof(ctypes.c_void_p))
        self.assertEqual(RARHeaderDataEx.DirTarget.offset,
                         RARHeaderDataEx.RedirNameSize.offset + 4)

        # The bundled Windows DLL uses 2-byte wchar_t. Its disassembled
        # RARReadHeaderEx writes these exact offsets (including unaligned ptrs).
        windows_header_prefix = 1024 + 2048 + 1024 + 2048 + (11 * 4)
        self.assertEqual(windows_header_prefix, 0x182C)
        self.assertEqual(windows_header_prefix + 8 + (5 * 4) + 32, 0x1868)
        self.assertEqual(windows_header_prefix + 8 + (5 * 4) + 32 + 4, 0x186C)

    def test_rar_link_headers_are_rejected_before_unrar_extract(self):
        header = RARHeaderDataEx()
        self.assertEqual(header.RedirType, 0)
        self.assertFalse(_header_is_unsupported_link(header))

        for redir_type in (1, 2, 3, 4, 5):
            header = RARHeaderDataEx()
            header.RedirType = redir_type
            self.assertTrue(_header_is_unsupported_link(header), redir_type)

        for host_os in (1, 3):
            header = RARHeaderDataEx()
            header.HostOS = host_os
            header.FileAttr = 0xA000 | 0x1FF
            self.assertTrue(_header_is_unsupported_link(header), host_os)

        header = RARHeaderDataEx()
        header.HostOS = 0
        header.FileAttr = 0x0400
        self.assertTrue(_header_is_unsupported_link(header))

        header = RARHeaderDataEx()
        header.HostOS = 1
        header.FileAttr = 0x81A4
        self.assertFalse(_header_is_unsupported_link(header))

        # Unix st_mode must not be confused with the DOS DIRECTORY/REPARSE bits.
        for host_os in (1, 3):
            header = RARHeaderDataEx()
            header.HostOS = host_os
            header.FileAttr = 0x81B4  # regular file, POSIX mode 0664
            self.assertFalse(_header_is_directory(header))
            self.assertFalse(_header_is_unsupported_link(header))

            header.FileAttr = 0x85B4  # regular file with setgid bit
            self.assertFalse(_header_is_unsupported_link(header))

            header.FileAttr = 0x41ED  # directory, POSIX mode 0755
            self.assertTrue(_header_is_directory(header))

        header = RARHeaderDataEx()
        header.HostOS = 2
        header.FileAttr = 0x10
        self.assertTrue(_header_is_directory(header))
        header.FileAttr = 0x0400
        self.assertTrue(_header_is_unsupported_link(header))

        class FakeUnrar:
            def __init__(self):
                self.extract_calls = []
                self.close_calls = 0

            @staticmethod
            def RAROpenArchiveEx(pointer):
                pointer._obj.OpenResult = 0
                return 1

            @staticmethod
            def RARReadHeaderEx(_handle, pointer):
                entry = pointer._obj
                entry.FileNameW = "link.rom"
                entry.RedirType = 2
                return 0

            def RARProcessFileW(self, *_args):
                self.extract_calls.append(_args)
                return 0

            def RARCloseArchive(self, _handle):
                self.close_calls += 1
                return 0

        fake = FakeUnrar()
        with tempfile.TemporaryDirectory(prefix="bb-rar-link-preflight-") as temp:
            with patch("gui.unrar_backend._load_dll", return_value=fake):
                with self.assertRaisesRegex(ValueError, "Ссылки и специальные типы файлов"):
                    extract_rar("sample.rar", temp, lambda name: name)
        self.assertEqual(fake.extract_calls, [])
        self.assertEqual(fake.close_calls, 1)

    def test_rar_directory_headers_with_trailing_separators_are_skipped(self):
        class FakeUnrar:
            def __init__(self):
                self.entries = [
                    ("games/", True, 0),
                    ("games/title.rom", False, 7),
                ]
                self.index = 0
                self.process_calls = []
                self.close_calls = 0

            @staticmethod
            def RAROpenArchiveEx(pointer):
                pointer._obj.OpenResult = 0
                return 1

            def RARReadHeaderEx(self, _handle, pointer):
                if self.index >= len(self.entries):
                    return 10  # ERAR_END_ARCHIVE
                name, is_dir, size = self.entries[self.index]
                self.index += 1
                header = pointer._obj
                header.FileNameW = name
                header.HostOS = 2
                header.FileAttr = 0x10 if is_dir else 0x20
                header.UnpSize = size
                return 0

            def RARProcessFileW(self, _handle, operation, destination, _new_name):
                self.process_calls.append((operation, destination))
                if operation == 2:  # RAR_EXTRACT
                    target = Path(destination) / "games" / "title.rom"
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(b"1234567")
                return 0

            def RARCloseArchive(self, _handle):
                self.close_calls += 1
                return 0

        fake = FakeUnrar()
        validated_names = []
        def safe_path(name):
            validated_names.append(name)
            if not name or name.startswith(("/", "\\")) or ".." in name.split("/"):
                return None
            return name.replace("/", os.sep)

        with tempfile.TemporaryDirectory(prefix="bb-rar-directory-header-") as temp:
            with patch("gui.unrar_backend._load_dll", return_value=fake):
                extract_rar("sample.rar", temp, safe_path)
            self.assertTrue((Path(temp) / "games" / "title.rom").is_file())

        self.assertEqual(validated_names, ["games", "games/title.rom"])
        self.assertEqual([call[0] for call in fake.process_calls], [0, 2])
        self.assertEqual(fake.close_calls, 1)

    def test_drag_drop_accepts_zip_rar_and_7z_from_temp_rar_sources(self):
        from core_catalog import ALL_CONTENT_EXTENSIONS, ARCHIVE_EXTENSIONS

        self.assertEqual(set(ARCHIVE_EXTENSIONS), {".zip", ".rar", ".7z"})
        main_source = read_main_window_source(ROOT, encoding="utf-8-sig")
        main_tree = ast.parse(main_source)
        main_class = next(node for node in main_tree.body
                          if isinstance(node, ast.ClassDef) and node.name == "MainWindow")
        handle_method = next(node for node in main_class.body
                             if isinstance(node, ast.FunctionDef) and node.name == "_handle_dropped_paths")
        handle_source = ast.get_source_segment(main_source, handle_method) or ""

        archive_path = ROOT / "gui" / "main_window_archive.py"
        archive_source = archive_path.read_text(encoding="utf-8-sig")
        archive_tree = ast.parse(archive_source)
        archive_class = next(node for node in archive_tree.body
                             if isinstance(node, ast.ClassDef) and node.name == "MainWindowArchiveMixin")
        methods = {node.name: node for node in archive_class.body if isinstance(node, ast.FunctionDef)}
        drop_source = ast.get_source_segment(archive_source, methods["dropEvent"]) or ""
        extract_source = ast.get_source_segment(archive_source, methods["_extract_archive_impl"]) or ""

        self.assertIn("endswith(ALL_CONTENT_EXTENSIONS)", handle_source)
        self.assertIn('_start_library_game_load(path, source_kind="drag_drop")', handle_source)
        handler_type = extract_class_method(
            ROOT / "gui" / "main_window.py", "MainWindow", "_handle_dropped_paths",
            {"os": os, "ALL_CONTENT_EXTENSIONS": ALL_CONTENT_EXTENSIONS},
        )
        probe = handler_type()
        started = []
        probe.current_lang = "RU"
        probe.set_status = lambda *args: self.fail(f"unexpected drop rejection: {args!r}")
        probe._start_library_game_load = lambda path, source_kind: started.append((path, source_kind)) or True
        with tempfile.TemporaryDirectory(prefix="bb-rar-drop-source-") as temp:
            source_root = Path(temp) / "Temp-rar$dRa0.311-blackboxemu-tools-7z"
            source_root.mkdir()
            for ext in (".rar", ".7z", ".zip"):
                archive_path = source_root / f"game{ext}"
                archive_path.write_bytes(b"archive-source-stub")
                self.assertTrue(probe._handle_dropped_paths([str(archive_path)]), ext)
                self.assertEqual(started[-1], (str(archive_path.resolve()), "drag_drop"))
        self.assertIn("event.acceptProposedAction()", drop_source)
        self.assertIn("toLocalFile()", drop_source)
        self.assertIn("QTimer.singleShot(100", drop_source)
        self.assertIn("zipfile.ZipFile", extract_source)
        self.assertIn("extract_rar(archive_path", extract_source)
        self.assertIn("tools', '7z', '7za.exe", extract_source)
        self.assertIn("dir=runtime_temp_dir", extract_source)
        self.assertIn("bbemu_archive_", extract_source)
        self.assertNotIn("is_temporary_project_root", handle_source)
        self.assertNotIn("_is_project_root_in_temp", handle_source)

    def test_archive_member_metadata_rejects_traversal_and_rooted_paths(self):
        bridge = BlackBoxBridge.__new__(BlackBoxBridge)
        bridge.set_state_source("source.zip", "library", "games/../outside.rom")
        self.assertIsNone(bridge.current_archive_member)
        bridge.set_state_source("source.zip", "library", r"C:\outside.rom")
        self.assertIsNone(bridge.current_archive_member)
        bridge.set_state_source("source.zip", "library", r"games\sonic.cue")
        self.assertEqual(bridge.current_archive_member, "games/sonic.cue")

    def test_nested_descriptor_cache_is_scoped_to_stage_directory(self):
        with tempfile.TemporaryDirectory(prefix="bb-nested-cue-cache-") as tmp:
            root = Path(tmp)
            source = root / "source"
            stage_a, stage_b = root / "stage-a", root / "stage-b"
            source.mkdir(); stage_a.mkdir(); stage_b.mkdir()
            (source / "track.bin").write_bytes(b"track payload")
            descriptor = source / "shared.cue"
            descriptor.write_text('FILE "track.bin" BINARY\n  TRACK 01 MODE1/2352\n', encoding="utf-8")

            bridge = BlackBoxBridge.__new__(BlackBoxBridge)
            bridge._stage_manifest = {}
            first = bridge._stage_descriptor_file(str(descriptor), str(stage_a), set())
            second = bridge._stage_descriptor_file(str(descriptor), str(stage_b), set())
            self.assertNotEqual(Path(first).parent, Path(second).parent)
            self.assertTrue(Path(first).is_file())
            self.assertTrue(Path(second).is_file())
            for staged in (Path(first), Path(second)):
                track_name = staged.read_text(encoding="utf-8").split('"', 2)[1]
                self.assertTrue((staged.parent / track_name).is_file())

    def test_bios_stage_updates_existing_aliases_and_removes_stale_files(self):
        with tempfile.TemporaryDirectory(prefix="bb-bios-stage-sync-") as tmp:
            root = Path(tmp)
            bios = root / "bios"
            stage = root / ".bb_runtime" / "BlackBoxEmu_system_bios_test"
            bios.mkdir(); stage.mkdir(parents=True)
            (bios / "bios_md.bin").write_bytes(b"new BIOS contents")
            (stage / "bios_md.bin").write_bytes(b"old BIOS contents")
            (stage / "SGB1.sfc").write_bytes(b"stale alias")

            bridge = BlackBoxBridge.__new__(BlackBoxBridge)
            bridge.runtime_temp_dir = str(stage.parent)
            bridge._bios_system_stage_dir = str(stage)
            bridge._temp_pid = os.getpid()
            bridge.bios_dir = str(bios)
            bridge._system_dir_bytes = b""
            bridge._windows_short_path = lambda path: path
            # A refresh must not require deleting the whole directory first.
            with patch("gui.bridge.shutil.rmtree", side_effect=AssertionError("stage must not be recursively removed")):
                bridge._refresh_system_bios_stage()
            self.assertEqual((stage / "bios_md.bin").read_bytes(), b"new BIOS contents")
            self.assertFalse((stage / "SGB1.sfc").exists())
            self.assertTrue(bridge._bios_stage_refresh_ok)

    def test_bios_stage_records_locked_file_refresh_failure(self):
        with tempfile.TemporaryDirectory(prefix="bb-bios-stage-locked-") as tmp:
            root = Path(tmp)
            bios = root / "bios"
            stage = root / ".bb_runtime" / "BlackBoxEmu_system_bios_test"
            bios.mkdir(); stage.mkdir(parents=True)
            (bios / "bios_md.bin").write_bytes(b"new BIOS contents")
            (stage / "bios_md.bin").write_bytes(b"old BIOS contents")
            bridge = BlackBoxBridge.__new__(BlackBoxBridge)
            bridge.runtime_temp_dir = str(stage.parent)
            bridge._bios_system_stage_dir = str(stage)
            bridge._temp_pid = os.getpid()
            bridge.bios_dir = str(bios)
            bridge._system_dir_bytes = b""
            bridge._windows_short_path = lambda path: path
            bridge._bios_stage_warning_notified = False
            delivered = []
            bridge.core_message_callback = lambda message, frames: delivered.append((message, frames))
            with patch("gui.bridge.os.replace", side_effect=PermissionError("file is locked")):
                bridge._refresh_system_bios_stage()
                bridge._refresh_system_bios_stage()
            self.assertFalse(bridge._bios_stage_refresh_ok)
            self.assertEqual((stage / "bios_md.bin").read_bytes(), b"old BIOS contents")
            self.assertFalse(Path(str(stage / "bios_md.bin") + f".bbemu-tmp-{os.getpid()}").exists())
            self.assertEqual(len(delivered), 1, "BIOS staging warning should not spam on repeated refresh failures")
            self.assertIn("BIOS staging incomplete", delivered[0][0])

    def test_rom_fingerprint_cache_retains_multiple_recent_games(self):
        with tempfile.TemporaryDirectory(prefix="bb-rom-hash-cache-") as tmp:
            root = Path(tmp)
            first, second = root / "first.chd", root / "second.chd"
            first.write_bytes(b"first content")
            second.write_bytes(b"second content")
            bridge = BlackBoxBridge.__new__(BlackBoxBridge)
            bridge._rom_fingerprint_cache = {}
            import builtins
            real_open = builtins.open
            with patch("builtins.open", wraps=real_open) as opened:
                a1 = bridge._rom_fingerprint(str(first))
                b1 = bridge._rom_fingerprint(str(second))
                a2 = bridge._rom_fingerprint(str(first))
            self.assertEqual(a1, a2)
            self.assertNotEqual(a1, b1)
            self.assertEqual(opened.call_count, 2)
            self.assertLessEqual(len(bridge._rom_fingerprint_cache), 32)

    def test_special_subsystem_failure_cleanup_releases_ctypes_handle_and_resets_state(self):
        class FakeWrapper:
            def __init__(self): self.shutdowns = 0
            def shutdown_core(self): self.shutdowns += 1

        bridge = BlackBoxBridge.__new__(BlackBoxBridge)
        bridge.wrapper = FakeWrapper()
        core_api = object()
        bridge._core_api = core_api
        bridge._core_path = "core.dll"
        bridge._staged_content_path = "staged.sfc"
        bridge.core_loaded = bridge.rom_loaded = True
        bridge._active_engine = "bsnes"
        bridge._special_buffers = [object()]
        bridge._special_stage_paths = ["staged.sfc"]
        with patch.object(BlackBoxBridge, "_force_unload_ctypes_dll") as unload:
            bridge._cleanup_failed_special_subsystem()
        unload.assert_called_once_with(core_api, "special failure ctypes handle")
        self.assertEqual(bridge.wrapper.shutdowns, 1)
        self.assertIsNone(bridge._core_api)
        self.assertIsNone(bridge._core_path)
        self.assertFalse(bridge.core_loaded)
        self.assertFalse(bridge.rom_loaded)
        self.assertIsNone(bridge._active_engine)
        self.assertEqual(bridge._special_buffers, [])
        self.assertEqual(bridge._special_stage_paths, [])

    def test_special_subsystem_failure_paths_share_cleanup_helper(self):
        tree = ast.parse((ROOT / "gui" / "bridge.py").read_text(encoding="utf-8-sig"))
        bridge_class = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "BlackBoxBridge")
        load_method = next(n for n in bridge_class.body if isinstance(n, ast.FunctionDef) and n.name == "_load_special_subsystem")
        helper_calls = [n for n in ast.walk(load_method) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "_cleanup_failed_special_subsystem"]
        self.assertEqual(len(helper_calls), 3)

    def test_sega_cd_bios_prepare_refuses_locked_stale_stage_directory(self):
        with tempfile.TemporaryDirectory(prefix="bb-segacd-stage-locked-") as tmp:
            root = Path(tmp)
            bios = root / "bios"
            runtime = root / ".bb_runtime"
            stage = runtime / f"BlackBoxEmu_sega_cd_bios_{os.getpid()}"
            bios.mkdir(); runtime.mkdir(); stage.mkdir()
            bridge = BlackBoxBridge.__new__(BlackBoxBridge)
            bridge.bios_dir = str(bios)
            bridge.base_dir = str(root)
            bridge.runtime_temp_dir = str(runtime)
            bridge._temp_pid = os.getpid()
            bridge._sega_cd_bios_stage_dir = None
            bridge._sega_cd_bios_original_system_dir_bytes = None
            bridge._system_dir_bytes = b"original-system"
            bridge._bios_system_stage_dir = str(runtime / "system-bios")
            bridge._windows_short_path = lambda path: path
            bridge._rmtree_retry = Mock(return_value=False)
            self.assertFalse(bridge._prepare_sega_cd_bios())
            bridge._rmtree_retry.assert_called_once_with(str(stage))
            self.assertEqual(bridge._sega_cd_bios_stage_dir, str(stage))

    def test_sega_cd_bios_atomically_replaces_alias_and_fails_on_replace_error(self):
        with tempfile.TemporaryDirectory(prefix="bb-segacd-stage-replace-") as tmp:
            root = Path(tmp)
            bios = root / "bios"
            runtime = root / ".bb_runtime"
            bios.mkdir(); runtime.mkdir()
            (bios / "unknown_firmware.bin").write_bytes(b"U" * (64 * 1024))
            bridge = BlackBoxBridge.__new__(BlackBoxBridge)
            bridge.bios_dir = str(bios)
            bridge.base_dir = str(root)
            bridge.runtime_temp_dir = str(runtime)
            bridge._temp_pid = os.getpid()
            bridge._sega_cd_bios_stage_dir = None
            bridge._sega_cd_bios_original_system_dir_bytes = None
            bridge._system_dir_bytes = b"original-system"
            bridge._bios_system_stage_dir = str(runtime / "system-bios")
            bridge._windows_short_path = lambda path: path
            bridge._classify_sega_cd_bios = lambda _md5, _sha1, _head: ("U", "USA")
            with patch("gui.bridge.os.replace", side_effect=PermissionError("BIOS alias locked")):
                self.assertFalse(bridge._prepare_sega_cd_bios())
            stage = runtime / f"BlackBoxEmu_sega_cd_bios_{os.getpid()}"
            self.assertFalse(stage.exists())
            self.assertIsNone(bridge._sega_cd_bios_stage_dir)

    def test_tabs_have_nonzero_fallback_before_layout(self):
        probe = extract_class_method(ROOT / "gui" / "settings_widgets.py", "FullWidthTabBar", "tabSizeHint",
                                    {"QSize": QSize, "FakeTabBase": FakeTabBase})
        widget = FakeWidget(width=0, parent=FakeWidget(width=0), count=3)
        widget.__class__ = type("ProbeWidget", (probe, FakeWidget), {})
        hint = widget.tabSizeHint(0)
        self.assertGreaterEqual(hint.width(), 80)
        self.assertEqual(hint.height(), 26)


if __name__ == "__main__":
    unittest.main(verbosity=2)
