#!/usr/bin/env python3
"""Regressions for documentation-reviewed Test 2 responsiveness changes."""
from __future__ import annotations

import ast
import hashlib
import os
import tempfile
import unittest
from pathlib import Path

from source_helpers import read_main_window_source, read_settings_source

ROOT = Path(__file__).resolve().parents[1]
SOURCE_PATH = ROOT / "gui" / "main_window.py"
SOURCE = read_main_window_source(ROOT, encoding="utf-8-sig")
TREE = ast.parse(SOURCE, filename=str(SOURCE_PATH))
VIDEO_PATH = ROOT / "gui" / "video_widgets.py"
VIDEO_SOURCE = VIDEO_PATH.read_text(encoding="utf-8-sig")
VIDEO_TREE = ast.parse(VIDEO_SOURCE, filename=str(VIDEO_PATH))
ARCHIVE_PATH = ROOT / "gui" / "main_window_archive.py"
ARCHIVE_SOURCE = ARCHIVE_PATH.read_text(encoding="utf-8-sig")
ARCHIVE_TREE = ast.parse(ARCHIVE_SOURCE, filename=str(ARCHIVE_PATH))
LIBRARY_PATH = ROOT / "gui" / "main_window_library.py"
LIBRARY_SOURCE = LIBRARY_PATH.read_text(encoding="utf-8-sig")
LIBRARY_TREE = ast.parse(LIBRARY_SOURCE, filename=str(LIBRARY_PATH))
SETTINGS_PATH = ROOT / "gui" / "settings_panel.py"
SETTINGS_SOURCE = read_settings_source(ROOT, encoding="utf-8-sig")
SETTINGS_TREE = ast.parse(SETTINGS_SOURCE, filename=str(SETTINGS_PATH))

# Exercise the filesystem-only scanner without importing PyQt5/SDL2; it must be
# pure Python because this CI/audit environment intentionally lacks GUI binaries.
scanner_node = next(
    node for node in LIBRARY_TREE.body
    if isinstance(node, ast.FunctionDef) and node.name == "_scan_library_tree"
)
module = ast.fix_missing_locations(ast.Module(body=[scanner_node], type_ignores=[]))
namespace = {"os": os, "hashlib": hashlib}
exec(compile(module, str(LIBRARY_PATH) + "#scanner-test", "exec"), namespace)
scan_library_tree = namespace["_scan_library_tree"]

SETTINGS_CLASS = next(
    node for node in SETTINGS_TREE.body
    if isinstance(node, ast.ClassDef) and node.name == "SettingsPanel"
)
SETTINGS_METHODS = {
    node.name: node for node in SETTINGS_CLASS.body
    if isinstance(node, ast.FunctionDef)
}
BIOS_SIGNATURE_NODE = SETTINGS_METHODS["_bios_directory_signature"]
BIOS_SIGNATURE_CLASS = ast.ClassDef(
    name="BiosSignatureHarness", bases=[], keywords=[],
    body=[BIOS_SIGNATURE_NODE], decorator_list=[],
)
BIOS_SIGNATURE_MODULE = ast.fix_missing_locations(
    ast.Module(body=[BIOS_SIGNATURE_CLASS], type_ignores=[])
)
BIOS_SIGNATURE_NAMESPACE = {"os": os}
exec(
    compile(BIOS_SIGNATURE_MODULE, str(SETTINGS_PATH) + "#bios-signature-test", "exec"),
    BIOS_SIGNATURE_NAMESPACE,
)
bios_directory_signature = BIOS_SIGNATURE_NAMESPACE["BiosSignatureHarness"]._bios_directory_signature


class ResponsivenessRegressionTests(unittest.TestCase):
    def test_worker_scanner_matches_legacy_signature_and_supported_entries(self):
        with tempfile.TemporaryDirectory(prefix="bbe-test2-scan-") as temp:
            root = Path(temp)
            (root / "z-dir").mkdir()
            (root / ".git").mkdir()
            (root / "alpha.nes").write_bytes(b"rom")
            (root / "z-dir" / "Game.ZIP").write_bytes(b"archive")
            (root / "z-dir" / "note.txt").write_text("ignore", encoding="utf-8")
            (root / ".git" / "hidden.nes").write_bytes(b"ignore")
            folders = [str(root), str(root / "missing")]
            entries, signature = scan_library_tree(folders, (".nes", ".zip"))
            self.assertEqual(
                [Path(value).name for value in entries], ["alpha.nes", "Game.ZIP"]
            )
            # This is the original synchronous signature algorithm, independent
            # of the new scanner, so cache hits remain compatible across Test 1/2.
            records = []
            for folder in sorted(folders, key=str.casefold):
                folder_abs = os.path.abspath(folder)
                if not os.path.isdir(folder_abs):
                    records.append(f"MISSING\0{os.path.normcase(folder_abs)}")
                    continue
                for walk_root, dirs, files in os.walk(folder_abs):
                    dirs[:] = sorted((name for name in dirs if name not in {".git", "__pycache__"}), key=str.casefold)
                    records.append(f"DIRS\0{os.path.abspath(walk_root)}\0{chr(0).join(dirs)}")
                    for filename in sorted(files, key=str.casefold):
                        records.append(f"FILE\0{os.path.abspath(os.path.join(walk_root, filename))}")
                    try:
                        stat = os.stat(walk_root)
                        records.append(f"STAT\0{os.path.normcase(os.path.abspath(walk_root))}\0{stat.st_mtime_ns}\0{stat.st_ctime_ns}")
                    except OSError:
                        records.append(f"UNAVAILABLE\0{os.path.normcase(os.path.abspath(walk_root))}")
            expected = hashlib.sha256("\n".join(records).encode("utf-8", errors="surrogatepass")).hexdigest()
            self.assertEqual(signature, expected)

    def test_worker_scanner_honors_cancellation(self):
        with tempfile.TemporaryDirectory(prefix="bbe-test2-cancel-") as temp:
            Path(temp, "game.nes").write_bytes(b"x")
            self.assertIsNone(scan_library_tree([temp], (".nes",), lambda: True))

    def test_library_scan_uses_worker_and_gui_only_for_render(self):
        classes = {node.name: node for node in LIBRARY_TREE.body if isinstance(node, ast.ClassDef)}
        self.assertIn("LibraryScanThread", classes)
        worker = classes["LibraryScanThread"]
        worker_source = ast.get_source_segment(LIBRARY_SOURCE, worker) or ""
        self.assertIn("_scan_library_tree", worker_source)
        self.assertNotIn("QApplication", worker_source)
        self.assertNotIn("self.bridge", worker_source)
        main_class = next(node for node in TREE.body if isinstance(node, ast.ClassDef) and node.name == "MainWindow")
        methods = {node.name: node for node in main_class.body if isinstance(node, ast.FunctionDef)}
        self.assertIn("LibraryScanThread", ast.get_source_segment(SOURCE, methods["scan_library"]) or "")
        completion = ast.get_source_segment(SOURCE, methods["_on_library_scan_completed"]) or ""
        self.assertIn("self._begin_library_scan_render(selected_path=None)", completion)
        self.assertNotIn("self._render_library_entries(selected_path=None)", completion)
        render = ast.get_source_segment(SOURCE, methods["_begin_library_scan_render"]) or ""
        self.assertIn("QTimer.singleShot(1", render)
        self.assertIn("_continue_library_scan_render", render)

    def test_delegate_caches_paint_objects(self):
        delegate = next(node for node in LIBRARY_TREE.body if isinstance(node, ast.ClassDef) and node.name == "LibraryGameDelegate")
        methods = {node.name: node for node in delegate.body if isinstance(node, ast.FunctionDef)}
        for cache in ("_color_cache", "_pen_cache", "_font_cache", "_metric_cache"):
            self.assertIn(cache, ast.get_source_segment(LIBRARY_SOURCE, methods["__init__"]) or "")
        paint = ast.get_source_segment(LIBRARY_SOURCE, methods["paint"]) or ""
        self.assertNotIn("QFontMetrics(", paint)
        self.assertNotIn("QFont(opt.font)", paint)
        self.assertNotIn("QColor(", paint)
        self.assertNotIn("QPen(", paint)

    def test_overlay_layout_guards_redundant_size_and_position_changes(self):
        main_class = next(node for node in TREE.body if isinstance(node, ast.ClassDef) and node.name == "MainWindow")
        method = next(node for node in main_class.body if isinstance(node, ast.FunctionDef) and node.name == "_update_video_overlays_position")
        source = ast.get_source_segment(SOURCE, method) or ""
        self.assertIn("badge_overlay.setGeometry(0, 0, max(1, self.screen_label.width()), 70)", source)
        self.assertIn("fullscreen_status.setMaximumWidth(status_width)", source)
        self.assertIn("fullscreen_status.setGeometry(status_x, status_y, status_width, status_height)", source)
        self.assertNotIn("controller_status_label_1", source)
        self.assertNotIn("controller_status_label_2", source)
        self.assertNotIn("max_controller_width", source)
        self.assertNotIn("FPSOverlay", source)

    def test_startup_mode_is_applied_after_styles(self):
        main_class = next(node for node in TREE.body if isinstance(node, ast.ClassDef) and node.name == "MainWindow")
        methods = {node.name: node for node in main_class.body if isinstance(node, ast.FunctionDef)}
        init_ui = ast.get_source_segment(SOURCE, methods["init_ui"]) or ""
        startup = ast.get_source_segment(SOURCE, methods["show_initial_window_state"]) or ""
        apply_runtime = ast.get_source_segment(SOURCE, methods["apply_runtime_settings"]) or ""
        self.assertLess(init_ui.index("self.apply_styles()"), init_ui.index("self._ui_ready = True"))
        self.assertIn("self.showFullScreen()", startup)
        self.assertIn("self.enter_immersive_fullscreen()", startup)
        self.assertNotIn("self.showFullScreen()", apply_runtime.split("if not self._ui_ready:", 1)[1].split("elif not self.immersive_fullscreen:", 1)[0])

    def test_precise_timer_already_configured_and_no_unmatched_timer_period_request(self):
        self.assertIn("self.render_timer.setTimerType(Qt.PreciseTimer)", SOURCE)
        self.assertNotIn("timeBeginPeriod(1)", SOURCE)
        # This is intentional: no API timer request is added until FPS telemetry
        # confirms the Windows scheduler, rather than VSync/display cadence, is limiting it.

    def test_async_progress_completion_does_not_pump_nested_event_loop(self):
        main_class = next(node for node in TREE.body if isinstance(node, ast.ClassDef) and node.name == "MainWindow")
        methods = {node.name: node for node in main_class.body if isinstance(node, ast.FunctionDef)}
        setter = ast.get_source_segment(SOURCE, methods["_set_busy_progress"]) or ""
        ender = ast.get_source_segment(SOURCE, methods["_end_busy_indicator"]) or ""
        completion = ast.get_source_segment(SOURCE, methods["_on_library_scan_completed"]) or ""
        self.assertIn("process_events=True", setter)
        self.assertIn("process_events=True", ender)
        self.assertIn("process_events=False", completion)
        self.assertIn("self._set_busy_progress(90, determinate=True, process_events=False)", completion)
        self.assertIn("self._library_badge_cache = dict(badge_cache)", completion)
        self.assertIn("self._end_busy_indicator(process_events=False)", completion)


    def test_bios_metadata_signature_invalidates_new_files_without_hashing_contents(self):
        signature_source = ast.get_source_segment(SETTINGS_SOURCE, BIOS_SIGNATURE_NODE) or ""
        # Windows can expose a directory mtime that changes between consecutive
        # stat calls. Recursive entry enumeration detects content additions/removals,
        # so volatile directory size/mtime must not be part of the cache key.
        self.assertIn("0 if directory else int(info.st_size)", signature_source)
        self.assertIn("0 if directory else int(getattr(info, \"st_mtime_ns\"", signature_source)
        self.assertIn("stat_key(info, directory=is_dir)", signature_source)
        with tempfile.TemporaryDirectory(prefix="bbe-bios-cache-") as temp:
            root = Path(temp)
            missing = root / "bios"
            self.assertIsNone(bios_directory_signature(str(missing)))

            missing.mkdir()
            empty_signature = bios_directory_signature(str(missing))
            self.assertEqual(empty_signature, ())
            (missing / "nested").mkdir()
            (missing / "nested" / "disksys.rom").write_bytes(b"bios")
            with_file_signature = bios_directory_signature(str(missing))
            self.assertIsNotNone(with_file_signature)
            self.assertNotEqual(empty_signature, with_file_signature)
            self.assertEqual(with_file_signature, bios_directory_signature(str(missing)))

            # Size/mtime/inode metadata changes invalidate the cache; no file
            # contents are opened by the signature helper itself.
            (missing / "nested" / "disksys.rom").write_bytes(b"bios-updated")
            self.assertNotEqual(with_file_signature, bios_directory_signature(str(missing)))

    def test_language_change_reuses_bios_scan_only_when_metadata_signature_matches(self):
        scan_source = ast.get_source_segment(SETTINGS_SOURCE, SETTINGS_METHODS["_scan_bios_folder"]) or ""
        signature_source = ast.get_source_segment(SETTINGS_SOURCE, SETTINGS_METHODS["_bios_directory_signature"]) or ""
        language_source = ast.get_source_segment(SETTINGS_SOURCE, SETTINGS_METHODS["set_language"]) or ""
        self.assertIn("self._bios_scan_path = path", scan_source)
        self.assertIn("signature_before = self._bios_directory_signature(path)", scan_source)
        self.assertIn("self._bios_scan_signature = signature_before", scan_source)
        self.assertNotIn("signature_after", scan_source)
        self.assertIn("current_bios_signature = self._bios_directory_signature(bios_path)", language_source)
        self.assertIn("cached_bios_signature == current_bios_signature", language_source)
        self.assertIn('getattr(self, "_bios_scan_path", None) == bios_path', language_source)
        self.assertIn("format_bios_summary(found, self.current_lang)", language_source)
        self.assertIn("os.scandir(current)", signature_source)
        self.assertIn("entry.stat(follow_symlinks=False)", signature_source)
        self.assertNotIn("hashlib", signature_source)
        scan_calls = [
            node for node in ast.walk(SETTINGS_METHODS["set_language"])
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr == "_scan_bios_folder"
        ]
        self.assertEqual(len(scan_calls), 1)
        self.assertIn("else:", language_source)

    def test_render_timer_does_not_restart_when_active_interval_is_unchanged(self):
        main_class = next(node for node in TREE.body if isinstance(node, ast.ClassDef) and node.name == "MainWindow")
        methods = {node.name: node for node in main_class.body if isinstance(node, ast.FunctionDef)}
        source = ast.get_source_segment(SOURCE, methods["_arm_render_timer"]) or ""
        self.assertIn("self.render_timer.interval() != interval_ms", source)
        self.assertIn("self.render_timer.interval() != 16", source)
        self.assertEqual(source.count("self.render_timer.start(interval_ms)"), 1)
        self.assertIn("if (not self.render_timer.isActive()", source)

    def test_controller_button_token_lookup_is_cached(self):
        main_class = next(node for node in TREE.body if isinstance(node, ast.ClassDef) and node.name == "MainWindow")
        methods = {node.name: node for node in main_class.body if isinstance(node, ast.FunctionDef)}
        self.assertIn("_CONTROLLER_BUTTON_TOKENS = None", ast.get_source_segment(SOURCE, main_class) or "")
        map_source = ast.get_source_segment(SOURCE, methods["_controller_button_token_map"]) or ""
        token_source = ast.get_source_segment(SOURCE, methods["_controller_token_for_button"]) or ""
        self.assertIn("if names is None:", map_source)
        self.assertIn("cls._CONTROLLER_BUTTON_TOKENS = names", map_source)
        self.assertIn("self._controller_button_token_map().get(btn)", token_source)
        self.assertNotIn("names = {}", token_source)
        self.assertNotIn("for const_name, token", token_source)

    def test_frame_images_keep_the_external_buffer_without_deep_copy(self):
        classes = {node.name: node for node in VIDEO_TREE.body if isinstance(node, ast.ClassDef)}
        for class_name, paint_name in (("EmulatorQtWidget", "paintEvent"), ("EmulatorOpenGLWidget", "paintGL")):
            methods = {node.name: node for node in classes[class_name].body if isinstance(node, ast.FunctionDef)}
            init_source = ast.get_source_segment(VIDEO_SOURCE, methods["__init__"]) or ""
            update_source = ast.get_source_segment(VIDEO_SOURCE, methods["update_frame"]) or ""
            paint_source = ast.get_source_segment(VIDEO_SOURCE, methods[paint_name]) or ""
            self.assertIn("self._frame_bytes_keepalive = None", init_source)
            self.assertIn("self._frame_bytes_keepalive = frame_bytes", update_source)
            self.assertNotIn(").copy()", update_source)
            self.assertIn("QImage(", update_source)
        qt_paint = ast.get_source_segment(VIDEO_SOURCE, {
            node.name: node for node in classes["EmulatorQtWidget"].body
            if isinstance(node, ast.FunctionDef)
        }["paintEvent"]) or ""
        gl_paint = ast.get_source_segment(VIDEO_SOURCE, {
            node.name: node for node in classes["EmulatorOpenGLWidget"].body
            if isinstance(node, ast.FunctionDef)
        }["paintGL"]) or ""
        self.assertIn("painter.drawImage(target_rect, image_to_draw, source_rect)", qt_paint)
        self.assertNotIn("self.frame_image.copy(crop_x", qt_paint)
        # A failed shader is disabled until explicit reload; the frame path
        # must preserve the external QImage buffer without copying it.
        self.assertIn("use_shader_pipeline = (", gl_paint)
        self.assertIn('self.shader_path != "__NONE__"', gl_paint)
        self.assertIn("not self._shader_disabled_until_reload", gl_paint)
        self.assertNotIn("self.frame_image.copy(crop_x, crop_y, crop_w, crop_h)", gl_paint)
        self.assertIn("self._draw_with_shader(image_to_draw, target_rect, source_rect)", gl_paint)
        self.assertIn("painter.drawImage(target_rect, image_to_draw, source_rect)", gl_paint)

        shader_source = ast.get_source_segment(VIDEO_SOURCE, {
            node.name: node for node in classes["EmulatorOpenGLWidget"].body
            if isinstance(node, ast.FunctionDef)
        }["_draw_with_shader"]) or ""
        self.assertIn("u0 = source_rect.x() / image_w", shader_source)
        self.assertIn("v_top = 1.0 - source_rect.y() / image_h", shader_source)
        self.assertIn("v_bottom = 1.0 - (source_rect.y() + source_rect.height()) / image_h", shader_source)
        self.assertIn("round(u0, 8)", shader_source)

    def test_7z_listing_preflight_pumps_events_without_blocking_subprocess_run(self):
        archive_class = next(node for node in ARCHIVE_TREE.body if isinstance(node, ast.ClassDef) and node.name == "MainWindowArchiveMixin")
        method = next(node for node in archive_class.body if isinstance(node, ast.FunctionDef) and node.name == "_extract_archive_impl")
        source = ast.get_source_segment(ARCHIVE_SOURCE, method) or ""
        listing_section = source.split("listing_started = time.monotonic()", 1)[0]
        self.assertIn("subprocess.Popen(", listing_section)
        self.assertIn('stdout=listing_capture', listing_section)
        self.assertIn('stderr=listing_errors', listing_section)
        self.assertNotIn("list_proc = subprocess.run(", listing_section)
        self.assertIn("self._pump_busy_indicator()", source)
        self.assertIn("time.monotonic() - listing_started > 120", source)
        self.assertIn("Проверка содержимого 7Z превысила допустимое время.", source)

    def test_shader_preflight_program_is_promoted_without_duplicate_compile(self):
        gl_class = next(node for node in VIDEO_TREE.body if isinstance(node, ast.ClassDef) and node.name == "EmulatorOpenGLWidget")
        methods = {node.name: node for node in gl_class.body if isinstance(node, ast.FunctionDef)}
        probe_source = ast.get_source_segment(VIDEO_SOURCE, methods["_probe_shader_program"]) or ""
        ensure_source = ast.get_source_segment(VIDEO_SOURCE, methods["_ensure_shader_program"]) or ""
        set_source = ast.get_source_segment(VIDEO_SOURCE, methods["set_shader"]) or ""
        self.assertIn("self._shader_probe_program = probe", probe_source)
        self.assertIn("probe = None", probe_source)
        self.assertIn("candidate_program = self._shader_probe_program", set_source)
        self.assertIn("self._ensure_shader_program(candidate_program=candidate_program)", set_source)
        self.assertIn("def _ensure_shader_program(self, candidate_program=None):", VIDEO_SOURCE)
        self.assertIn("if program is None:", ensure_source)
        self.assertIn('self._shader_log("PRECOMPILED_CANDIDATE_REUSED", force=True)', ensure_source)
        # Newly selected shaders are compile/linked once, then the already-linked
        # candidate is promoted; the fallback path still compiles when no candidate exists.
        self.assertLess(ensure_source.index("if program is None:"), ensure_source.index("program.addShaderFromSourceCode"))

    def test_shader_fallback_creates_one_painter_only_after_shader_failure(self):
        gl_class = next(node for node in VIDEO_TREE.body if isinstance(node, ast.ClassDef) and node.name == "EmulatorOpenGLWidget")
        paint = next(node for node in gl_class.body if isinstance(node, ast.FunctionDef) and node.name == "paintGL")
        source = ast.get_source_segment(VIDEO_SOURCE, paint) or ""
        self.assertEqual(source.count("painter = QPainter(self)"), 2)
        self.assertIn("use_shader_pipeline = (", source)
        self.assertIn("if use_shader_pipeline:", source)
        self.assertIn("not self._shader_disabled_until_reload", source)
        fallback_marker = "# A failed shader must not be recompiled/retried on every emulation"
        self.assertIn(fallback_marker, source)
        fallback_start = source.index(fallback_marker)
        shader_fallback = source.index("painter = QPainter(self)", fallback_start)
        # First constructor belongs to the shader-off branch; the second is
        # only reached once the shader draw has failed.
        self.assertIn("if shader_ok:\n                return", source)
        self.assertGreater(shader_fallback, source.index("if shader_ok:"))
        self.assertIn("self._shader_disabled_until_reload = True", source[fallback_start:])


if __name__ == "__main__":
    unittest.main(verbosity=2)
