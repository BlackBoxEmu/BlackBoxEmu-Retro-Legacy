#!/usr/bin/env python3
"""Regression tests for the Library card and About system-info UI patch."""
from __future__ import annotations

import ast
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from source_helpers import read_settings_source, read_main_window_source, read_styles_source
import core_catalog

ROOT = Path(__file__).resolve().parents[1]
MAIN_PATH = ROOT / "gui" / "main_window.py"
METRICS_PATH = ROOT / "gui" / "ui_metrics.py"
LIBRARY_PATH = ROOT / "gui" / "main_window_library.py"
UI_PATH = ROOT / "gui" / "main_window_ui.py"
SAVES_PATH = ROOT / "gui" / "main_window_saves.py"
DIAGNOSTICS_PATH = ROOT / "gui" / "main_window_diagnostics.py"

def parse_library():
    source = LIBRARY_PATH.read_text(encoding="utf-8-sig")
    tree = ast.parse(source, filename=str(LIBRARY_PATH))
    return source, tree


def parse_main():
    source = read_main_window_source(ROOT, encoding="utf-8-sig")
    tree = ast.parse(source, filename=str(MAIN_PATH))
    main = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "MainWindow")
    methods = {n.name: n for n in main.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    return source, tree, methods


class LibraryCardPresentationTests(unittest.TestCase):
    def test_system_info_imports_qopenglwidget_used_by_runtime_type_check(self):
        source = DIAGNOSTICS_PATH.read_text(encoding="utf-8-sig")
        tree = ast.parse(source, filename=str(DIAGNOSTICS_PATH))
        qt_widgets_imports = {
            alias.asname or alias.name
            for node in tree.body
            if isinstance(node, ast.ImportFrom) and node.module == "PyQt5.QtWidgets"
            for alias in node.names
        }
        self.assertIn(
            "QOpenGLWidget", qt_widgets_imports,
            "main_window_diagnostics._active_opengl_system_info uses QOpenGLWidget and must import it",
        )
        cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "MainWindowDiagnosticsMixin")
        method_node = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == "_active_opengl_system_info")
        method = ast.get_source_segment(source, method_node)
        self.assertIn("isinstance(surface, QOpenGLWidget)", method)

    def test_system_info_does_not_reference_missing_qmessagebox(self):
        source, _, methods = parse_main()
        method = ast.get_source_segment(source, methods["show_system_information"])
        self.assertIn("QDialog(", method)
        self.assertIn("QTextBrowser()", method)
        self.assertIn("QApplication.clipboard()", method)
        self.assertNotIn("QMessageBox", method)

    def test_system_info_button_is_included_in_about_theme_styles(self):
        source, _, methods = parse_main()
        ui_source = UI_PATH.read_text(encoding="utf-8-sig")
        styles_source = (ROOT / "gui" / "main_window_styles.py").read_text(encoding="utf-8-sig")
        about_method = ast.get_source_segment(source, methods["_apply_about_widget_styles"])
        # About controls use a compact direct palette because the Windows Qt
        # native button palette can override broad shell selectors. The cached
        # About style method is invoked at startup and on real theme changes.
        for name in ("about_licenses_button", "about_legal_button", "about_system_info_button"):
            self.assertIn(f"self.{name}", ui_source)
            self.assertIn(f"self.{name}", about_method)
        self.assertIn("button.setStyleSheet(button_css)", about_method)
        self.assertIn('self._apply_about_widget_styles()', styles_source)
        self.assertIn('if getattr(self, "_about_style_last_theme", None) == theme:', about_method)

    def test_system_info_dialog_is_compact_and_text_wraps(self):
        source, _, methods = parse_main()
        method = ast.get_source_segment(source, methods["show_system_information"])
        self.assertIn("dialog.resize(495, 320)", method)
        self.assertIn("info.setLineWrapMode(QTextEdit.WidgetWidth)", method)
        self.assertIn("QTextOption.WrapAtWordBoundaryOrAnywhere", method)
        self.assertIn("info.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)", method)

    def test_system_info_fonts_and_geometry_match_requested_values(self):
        source, _, methods = parse_main()
        method = ast.get_source_segment(source, methods["show_system_information"])
        self.assertIn("dialog.resize(495, 320)", method)
        self.assertIn("QTextBrowser#SystemInformationText {{ background: {c['panel']}; color: {c['text']}; border: 1px solid {c['border']}; border-radius: 7px; padding: 5px; font-size: 12px; }}", method)
        self.assertIn('font-size: 10px; font-weight: 700; min-height: 22px;', method)
        self.assertIn('title_label.setStyleSheet(f"font-size: 12px; font-weight: 800;', method)

    def test_system_info_reports_physical_cores_separately_from_logical_threads(self):
        source, _, methods = parse_main()
        helper = ast.get_source_segment(source, methods["_system_cpu_topology_counts"])
        display = ast.get_source_segment(source, methods["show_system_information"])
        self.assertIn("GetLogicalProcessorInformationEx", helper)
        self.assertIn("RelationProcessorCore == 0", helper)
        self.assertIn('Path("/sys/devices/system/cpu")', helper)
        self.assertIn('"hw.physicalcpu"', helper)
        self.assertIn("return physical_count, logical_count", helper)
        self.assertIn("physical_cores, logical_threads = self._system_cpu_topology_counts()", display)
        self.assertIn('"Физические ядра / логические потоки"', display)
        self.assertIn('"Physical cores / logical threads"', display)
        self.assertNotIn('"Logical CPUs"', display)
        self.assertIn('"не определено" if ru else "unknown"', display)

    def test_system_info_reads_real_cpu_model_from_os_and_displays_it(self):
        source, _, methods = parse_main()
        helper = ast.get_source_segment(source, methods["_system_cpu_model"])
        display = ast.get_source_segment(source, methods["show_system_information"])
        self.assertIn("import winreg", helper)
        self.assertIn(r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", helper)
        self.assertIn('"ProcessorNameString"', helper)
        self.assertIn('/proc/cpuinfo', helper)
        self.assertIn('"machdep.cpu.brand_string"', helper)
        self.assertIn("cpu_model = self._system_cpu_model()", display)
        self.assertIn('("Процессор" if ru else "CPU")', display)
        self.assertIn('("GPU / active OpenGL renderer" if not ru else "Видеокарта / активный OpenGL-рендерер")', display)
        self.assertIn('cpu_model_text = cpu_model or cpu_unavailable', display)

    def test_system_info_gl_query_avoids_unavailable_context_functions_binding(self):
        source, _, methods = parse_main()
        method = ast.get_source_segment(source, methods["_active_opengl_system_info"])
        self.assertNotIn("context.functions()", method)
        self.assertIn('get_proc_address(b"glGetString")', method)
        self.assertIn("ctypes.string_at(value_pointer)", method)
        self.assertIn('"gpu": unavailable', method)
        self.assertNotIn('"query failed: " + str(exc)', method)

    def test_system_info_title_close_button_resets_global_button_padding(self):
        source, _, methods = parse_main()
        method = ast.get_source_segment(source, methods["show_system_information"])
        self.assertIn('close_title.setObjectName("SystemInformationCloseButton")', method)
        self.assertIn('close_title.setFixedSize(28, 28)', method)
        self.assertIn('border: none; border-radius: 5px; padding: 0px; margin: 0px;', method)
        self.assertIn('close_title.clicked.connect(dialog.reject)', method)

    def test_about_page_lists_all_four_cores_in_a_clipping_safe_column(self):
        ui_source = UI_PATH.read_text(encoding="utf-8-sig")
        main_source, _, _ = parse_main()
        expected = (
            "Genesis Plus GX — Mega Drive / Genesis, Sega CD, Master System, Game Gear",
            "bsnes — SNES / Super Famicom, Super Game Boy, BS-X, Sufami Turbo",
            "Nestopia — NES / Famicom, FDS, NSF",
            "mGBA — Game Boy, Game Boy Color, Game Boy Advance",
        )
        self.assertIn("QScrollArea", ui_source)
        self.assertIn('about_scroll.setObjectName("AboutTextScroll")', ui_source)
        self.assertIn("about_scroll.setWidgetResizable(True)", ui_source)
        self.assertIn("about_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)", ui_source)
        self.assertIn("about_top.addWidget(about_scroll, 1)", ui_source)
        self.assertIn("self.about_text_scroll = about_scroll", ui_source)
        self.assertIn("Поддерживаемые ядра · 4", ui_source)
        self.assertIn("Supported cores · 4", main_source)
        for item in expected:
            with self.subTest(core=item):
                self.assertIn(item, ui_source)
                self.assertGreaterEqual(main_source.count(item), 2)
        self.assertNotIn("Genesis Plus GX не поддерживает 32X", ui_source + main_source)
        self.assertNotIn("Genesis Plus GX does not support 32X", ui_source + main_source)
        self.assertNotIn("Примечание:", ui_source + main_source)
        self.assertIn("QScrollArea#AboutTextScroll QWidget#AboutTextContent { background: transparent; }", main_source)
        self.assertIn("QScrollArea#AboutTextScroll QScrollBar::handle:vertical", main_source)
        self.assertIn("QScrollArea#AboutTextScroll QScrollBar::handle:vertical:hover", main_source)
        self.assertIn("QScrollArea#AboutTextScroll QScrollBar::add-line:vertical", main_source)
        self.assertIn("width: 7px; min-width: 7px; max-width: 7px", main_source)

    def test_video_bridge_rebuild_batch_does_not_silently_exit_on_early_guard(self):
        batch = (ROOT / "rebuild_video_bridge.bat").read_text(encoding="ascii").lower()
        self.assertIn("call :find_python", batch)
        self.assertIn("bridge_rebuild_latest.log", batch)
        self.assertIn(r'"%py_exec%" %py_args% tools\check_project_location.py', batch)
        self.assertIn(":project_location_failed", batch)
        self.assertIn(":python_missing", batch)
        self.assertIn(":bridge_failed", batch)
        self.assertIn(":export_failed", batch)
        self.assertIn(":hash_failed", batch)
        self.assertGreaterEqual(batch.count("pause >nul"), 5)
        self.assertNotIn('set "blackbox_cc=mingw"', batch)
        self.assertLess(batch.index(r"tools\check_native_bridge_exports.py"), batch.index(r"tools\update_release_hashes.py"))

    def test_library_delegate_imports_qrect_and_always_restores_painter(self):
        source, tree = parse_library()
        imports_qrect = any(
            isinstance(node, ast.ImportFrom)
            and node.module == "PyQt5.QtCore"
            and any(alias.name == "QRect" for alias in node.names)
            for node in tree.body
        )
        self.assertTrue(imports_qrect, "LibraryGameDelegate uses QRect and must import it from PyQt5.QtCore")
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "LibraryGameDelegate")
        paint = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == "paint")
        self.assertIn("QRect(", ast.get_source_segment(source, paint))
        self.assertTrue(
            any(isinstance(node, ast.Try) and any(
                isinstance(child, ast.Expr) and isinstance(child.value, ast.Call)
                and isinstance(child.value.func, ast.Attribute)
                and child.value.func.attr == "restore"
                for child in node.finalbody
            ) for node in ast.walk(paint)),
            "QPainter.restore() must run in finally even if delegate painting raises",
        )

    def test_library_delegate_paints_rounded_card_itself(self):
        source, tree = parse_library()
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "LibraryGameDelegate")
        methods = {n.name: n for n in cls.body if isinstance(n, ast.FunctionDef)}
        paint = ast.get_source_segment(source, methods["paint"])
        self.assertIn("drawRoundedRect", paint)
        self.assertIn("QStyle.State_Selected", paint)
        self.assertIn("CARD_BORDER_SELECTED", paint)
        self.assertNotIn("drawControl", paint)
        self.assertIn("_saves_page_is_fullscreen", ast.get_source_segment(source, methods["sizeHint"]))
        self.assertNotIn("library_games.setFocusPolicy(Qt.NoFocus)", source)

    def test_orange_focus_rect_is_not_delegated_to_native_item_style(self):
        source, tree = parse_library()
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "LibraryGameDelegate")
        paint = ast.get_source_segment(source, next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == "paint"))
        styles = read_styles_source(ROOT, encoding="utf-8-sig")
        self.assertNotIn("drawPrimitive(QStyle.PE_FrameFocusRect", paint)
        self.assertIn("#LibraryPage #LibraryGamesList::item:focus { outline: none; border: none; }", styles)
        self.assertIn("#LibraryPage #LibraryGamesList::item { background: transparent", styles)

    def test_archive_filter_is_not_shown_in_library_filter_combo(self):
        source, _, _ = parse_main()
        start = source.index("for _token, _label in (")
        end = source.index("self.library_favorite_button = QPushButton", start)
        combo_block = source[start:end]
        self.assertIn('("all", "Все системы")', combo_block)
        self.assertIn('("nestopia", "NES")', combo_block)
        self.assertNotIn('("archive", "Архивы")', combo_block)
        self.assertNotIn('if filter_key == "archive":', source)
        self.assertNotIn('("All systems", "Genesis", "SNES", "NES", "Archives")', source)
        update_text = source[source.index("    def update_navigation_text(self):"):]
        self.assertIn('("Все системы", "Genesis", "SNES", "NES")', update_text)

    def test_shared_card_metrics_are_used_by_library_and_save(self):
        metrics = METRICS_PATH.read_text(encoding="utf-8")
        main, _, _ = parse_main()
        library_source, _ = parse_library()
        styles = read_styles_source(ROOT, encoding="utf-8-sig")
        self.assertIn("CARD_RADIUS = 8", metrics)
        self.assertIn("CARD_PADDING_H = 8", metrics)
        self.assertIn("CARD_ROW_HEIGHT_WINDOWED = 28", metrics)
        self.assertIn("CARD_ROW_HEIGHT_FULLSCREEN = 26", metrics)
        self.assertIn("CARD_TEXT_SIZE_PX = 11", metrics)
        saves_source = SAVES_PATH.read_text(encoding="utf-8-sig")
        self.assertIn("CARD_RADIUS", library_source)
        self.assertIn("CARD_ROW_HEIGHT_WINDOWED", library_source)
        self.assertIn("CARD_ROW_HEIGHT_WINDOWED", saves_source)
        self.assertIn("font-size: 11px;\n    font-weight: 500;", styles)


    def test_card_border_colors_expand_rgba_tuples_correctly(self):
        source, tree = parse_library()
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "LibraryGameDelegate")
        paint = ast.get_source_segment(source, next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == "paint"))
        self.assertIn('self._color(theme["hover_border"])', paint)
        self.assertIn('self._color(theme["border"])', paint)
        self.assertIn('self._pen(border_color, CARD_BORDER_SELECTED if selected else 1)', paint)
        self.assertNotIn('QColor(theme["accent"] if selected else theme["border"])', paint)

    def test_library_filter_reuses_the_existing_bbselect_component(self):
        source, _, _ = parse_main()
        ui_source = UI_PATH.read_text(encoding="utf-8-sig")
        ui_tree = ast.parse(ui_source, filename=str(UI_PATH))
        imports = next(n for n in ui_tree.body if isinstance(n, ast.ImportFrom) and n.module == "gui.settings_panel")
        imported = {alias.name for alias in imports.names}
        self.assertIn("FixedPopupComboBox", imported)
        self.assertIn("self.library_system_filter = FixedPopupComboBox()", source)
        # No private native-combo paint/delegate workaround remains in MainWindow.
        self.assertNotIn("class LibrarySystemFilterComboBox", source)
        self.assertNotIn("class LibraryFilterPopupDelegate", source)
        self.assertNotIn("QStylePainter", source)
        self.assertNotIn("QStyleOptionComboBox", source)
        self.assertIn("self.library_system_filter.setFixedHeight(24)", source)

    def test_bbselect_library_popup_has_explicit_visible_mouse_cursor(self):
        settings = read_settings_source(ROOT, encoding="utf-8-sig")
        self.assertIn('self.list.setCursor(Qt.PointingHandCursor if owner.objectName() == "LibrarySystemFilter" else Qt.ArrowCursor)', settings)
        # The popup remains the existing in-window BBSelect and retains mouse activation.
        self.assertIn("class _BBSelectPopup(QWidget):", settings)
        self.assertIn("self.list.itemClicked.connect(self._activate_item)", settings)
        self.assertIn("class FixedPopupComboBox(QComboBox):", settings)

    def test_library_hint_banner_is_hidden_and_not_added_to_layout(self):
        source, _, _ = parse_main()
        self.assertIn("self.library_hint.hide()", source)
        self.assertNotIn("library_layout.addWidget(self.library_hint)", source)
        self.assertIn("library_layout.addWidget(self.library_games, 1)", source)

    def test_library_platform_detection_and_manual_tag_are_consistent(self):
        # Execute the four pure classification methods without importing PyQt5.
        # This exercises the same methods used by Library card rendering.
        controller_path = ROOT / "gui" / "main_window_library_controller.py"
        source = controller_path.read_text(encoding="utf-8-sig")
        tree = ast.parse(source, filename=str(controller_path))
        cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "MainWindowLibraryMixin")
        names = {
            "_library_detected_badge_system", "_library_platform_tag_valid",
            "_library_badge_system", "_library_badge_engine",
        }
        methods = [node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name in names]
        namespace = {
            "os": os,
            "ARCHIVE_EXTENSIONS": core_catalog.ARCHIVE_EXTENSIONS,
            "SYSTEMS": core_catalog.SYSTEMS,
            "canonical_system": core_catalog.canonical_system,
            "engine_for_path": core_catalog.engine_for_path,
            "path_suggests_mark_iii": core_catalog.path_suggests_mark_iii,
            "spec_for": core_catalog.spec_for,
            "system_for_path": core_catalog.system_for_path,
        }
        module = ast.Module(body=methods, type_ignores=[])
        exec(compile(ast.fix_missing_locations(module), str(controller_path), "exec"), namespace)

        class Harness:
            _library_detected_badge_system = namespace["_library_detected_badge_system"]
            _library_platform_tag_valid = namespace["_library_platform_tag_valid"]
            _library_badge_system = namespace["_library_badge_system"]
            _library_badge_engine = namespace["_library_badge_engine"]

            def __init__(self, tags=None):
                self._library_platform_tags = dict(tags or {})
                self._library_badge_cache = {}

            @staticmethod
            def _library_path_key(path):
                return os.path.normcase(os.path.abspath(str(path)))

            def _library_archive_badge_record(self, path):
                return self._library_badge_cache.get(os.path.normcase(os.path.abspath(path)))

        sms = os.path.abspath("Sonic.sms")
        mark_iii = os.path.abspath("Mark III/Sonic.sms")
        pico = os.path.abspath("Learning Fun.68k")
        self.assertEqual(Harness()._library_badge_system(sms), "master system")
        self.assertEqual(Harness()._library_badge_system(mark_iii), "mark-III")
        self.assertEqual(Harness()._library_badge_system(pico), "pico")

        tagged = Harness({Harness._library_path_key(sms): "mark-III"})
        self.assertEqual(tagged._library_badge_system(sms), "mark-III")
        incompatible = Harness({Harness._library_path_key(sms): "nes / famicom"})
        self.assertEqual(incompatible._library_badge_system(sms), "master system")

    def test_library_badges_are_console_specific_not_core_only(self):
        source, _, methods = parse_main()
        library_source, _ = parse_library()
        delegate_start = library_source.index("class LibraryGameDelegate")
        delegate_end = library_source.index("class LibraryFoldersDropList", delegate_start)
        delegate = library_source[delegate_start:delegate_end]
        for badge in ("SCD", "SMS", "SMS2", "MKIII", "PICO", "GG", "SG1", "SG1+R", "SGB", "BSX", "ST", "FDS", "NSF"):
            self.assertIn(f'("{badge}",', delegate)
        self.assertIn("system_for_archive_members(names)", library_source)
        self.assertIn("_scan_archive_badges", library_source)
        self.assertIn("badge_system = self._library_badge_system(path)", source)
        main = next(n for n in ast.parse(source).body if isinstance(n, ast.ClassDef) and n.name == "MainWindow")
        methods = {n.name: n for n in main.body if isinstance(n, ast.FunctionDef)}
        for name in ("_library_badge_engine", "_library_badge_system", "_render_library_entries"):
            body = ast.get_source_segment(source, methods[name]) or ""
            self.assertNotIn("_archive_member_names_for_badge_path", body)
        self.assertIn("item.setData(Qt.UserRole + 1, badge_system)", source)
        controller = (ROOT / "gui" / "main_window_library_controller.py").read_text(encoding="utf-8-sig")
        self.assertIn("def show_library_platform_menu(self, pos):", controller)
        self.assertIn('"platform_tags": dict(sorted(getattr(self, "_library_platform_tags", {}).items()))', controller)
        self.assertIn('raw_platform_tags = data.get("platform_tags", {})', controller)
        self.assertIn("path_suggests_mark_iii(path)", controller)
        self.assertIn('reset.setChecked(not manual_tag_valid)', controller)
        ui_source = (ROOT / "gui" / "main_window_ui.py").read_text(encoding="utf-8-sig")
        self.assertIn("self.library_games.setContextMenuPolicy(Qt.CustomContextMenu)", ui_source)
        self.assertIn("self.library_games.customContextMenuRequested.connect(self.show_library_platform_menu)", ui_source)

    def test_library_card_palette_matches_save_slot_theme_colors(self):
        source, _, _ = parse_main()
        library_source, _ = parse_library()
        expected = (
            '"selected": (2, 103, 106, 255)',
            '"selected": (58, 58, 60, 255)',
            '"selected": (39, 77, 96, 255)',
            '"hover_border": (0, 242, 254, 87)',
            '"hover_border": (10, 132, 255, 77)',
            '"hover_border": (86, 196, 220, 87)',
        )
        for token in expected:
            self.assertIn(token, library_source)

    def test_library_filter_does_not_show_unneeded_hover_tooltip(self):
        source, _, _ = parse_main()
        self.assertNotIn("self.library_system_filter.setToolTip", source)
        self.assertNotIn("Filter by game system; archives with a recognized ROM follow that system", source)
        self.assertNotIn("Фильтр по игровой системе; архивы с распознанным ROM относятся к его системе", source)

    def test_library_filter_choice_only_contains_playable_systems_and_all(self):
        source, _, _ = parse_main()
        start = source.index("for _token, _label in (")
        end = source.index("self.library_favorite_button = QPushButton", start)
        combo_block = source[start:end]
        expected = ['("all", "Все системы")', '("genesis", "Genesis")', '("bsnes", "SNES")', '("nestopia", "NES")', '("mgba", "Game Boy")']
        for token in expected:
            self.assertIn(token, combo_block)
        self.assertEqual(combo_block.count('("'), 5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
