#!/usr/bin/env python3
"""Regression coverage for temporary status-bar progress during long archive/library operations."""
from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[1]
STATUS_PATH = ROOT / "gui" / "status_bar.py"
MAIN_PATH = ROOT / "gui" / "main_window.py"
LIBRARY_PATH = ROOT / "gui" / "main_window_library_controller.py"
STATUS = STATUS_PATH.read_text(encoding="utf-8-sig")
MAIN = MAIN_PATH.read_text(encoding="utf-8-sig")
LIBRARY = LIBRARY_PATH.read_text(encoding="utf-8-sig")

checks = {}

def get_method(source, class_name, method_name):
    tree = ast.parse(source)
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == class_name)
    method = next(node for node in cls.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == method_name)
    return ast.get_source_segment(source, method) or ""

status_ast = ast.parse(STATUS)
status_class = next(node for node in status_ast.body if isinstance(node, ast.ClassDef) and node.name == "StatusBar")
status_methods = {node.name: node for node in status_class.body if isinstance(node, ast.FunctionDef)}
status_init = ast.get_source_segment(STATUS, next(node for node in status_class.body if isinstance(node, ast.FunctionDef) and node.name == "__init__")) or ""
render = ast.get_source_segment(STATUS, status_methods["_render_labels"]) or ""
begin = ast.get_source_segment(STATUS, status_methods["begin_operation_progress"]) or ""
update = ast.get_source_segment(STATUS, status_methods["set_operation_progress"]) or ""
show = ast.get_source_segment(STATUS, status_methods["show_operation_progress"]) or ""
finish = ast.get_source_segment(STATUS, status_methods["end_operation_progress"]) or ""

checks["progress lane is added before the persistent context label at the left of the status bar"] = (
    'self.operation_progress_host.setObjectName("StatusOperationProgressHost")' in status_init
    and 'layout.addWidget(self.operation_progress_host, 5)' in status_init
    and status_init.index('layout.addWidget(self.operation_progress_host, 5)') < status_init.index('layout.addWidget(self.game_label, 5)')
)
checks["percentage is placed in a separate label to the right of a one-pixel thinner bar"] = (
    'self.operation_progress_percent = QLabel("0%")' in status_init
    and 'self.operation_progress_percent.setObjectName("StatusOperationProgressPercent")' in status_init
    and status_init.index('self.operation_progress_layout.addWidget(self.operation_progress_bar, 0)')
        < status_init.index('self.operation_progress_layout.addWidget(self.operation_progress_percent, 0)')
    and 'self.operation_progress_bar.setFixedSize(132, 14)' in status_init
    and 'self.operation_progress_bar.setTextVisible(False)' in status_init
    and 'QLabel#StatusOperationProgressPercent' in STATUS
    and 'QProgressBar#StatusOperationProgressBar::chunk' in STATUS
)
checks["percentage label stays visible at 100 percent and reflects determinate/indeterminate states"] = (
    'self.operation_progress_percent.setText(f"{value}%")' in update
    and 'self.operation_progress_percent.setText("…")' in update
    and 'self.operation_progress_percent.clear()' in finish
    and 'self.operation_progress_bar.setTextVisible(False)' in update
)
checks["progress is hidden initially and can be revealed only after the operation takes long enough"] = (
    'self.operation_progress_host.hide()' in status_init
    and 'def show_operation_progress(self)' in STATUS
    and 'self._operation_progress_revealed = True' in show
    and 'if progress_active:' in render
)
checks["active progress temporarily replaces both left context/transient labels"] = (
    'self.game_label.hide()' in render and 'self.transient_label.hide()' in render
    and 'self.operation_progress_host.show()' in render
)
checks["percentage updates are clamped and completion restores the regular status bar"] = (
    'max(0, min(100, int(percent)))' in update
    and 'self._operation_progress_active = False' in finish
    and 'self.operation_progress_host.hide()' in render
    and 'self._render_labels()' in finish
)

busy_begin = get_method(MAIN, "MainWindow", "_begin_busy_indicator")
busy_set = get_method(MAIN, "MainWindow", "_set_busy_progress")
busy_end = get_method(MAIN, "MainWindow", "_end_busy_indicator")
busy_pump = get_method(MAIN, "MainWindow", "_pump_busy_indicator")
checks["busy indicator supports status and modal modes while keeping input suppression active"] = (
    'display_mode="dialog"' in busy_begin
    and 'self._busy_display_mode = requested_mode' in busy_begin
    and 'self._release_keyboard_inputs()' in busy_begin
    and 'self._release_controller_inputs()' in busy_begin
    and 'status_bar.begin_operation_progress(label_text, 0, visible=False)' in busy_begin
)
checks["reported percentages and unknown-total estimates update the status bar"] = (
    'status_bar.set_operation_progress(number, determinate=determinate)' in busy_set
    and 'status_bar.set_operation_progress(estimate, determinate=True)' in busy_pump
    and 'status_bar.show_operation_progress()' in busy_pump
)
checks["ending a nested/final operation restores the previous label and ends temporary progress"] = (
    'status_bar.set_operation_progress_message(previous)' in busy_end
    and 'status_bar.end_operation_progress()' in busy_end
)

scan = get_method(LIBRARY, "MainWindowLibraryMixin", "scan_library")
start_load = get_method(LIBRARY, "MainWindowLibraryMixin", "_start_library_game_load")
ensure = get_method(LIBRARY, "MainWindowLibraryMixin", "_ensure_game_load_progress_visible")
checks["adding/scanning a library uses the left status-bar progress display"] = (
    'self._begin_busy_indicator(message, display_mode="status")' in scan
    and 'worker.progress_changed.connect(self._on_library_scan_progress)' in scan
    and 'self._begin_library_scan_render' in LIBRARY
)
checks["only large archives use the temporary status-bar percentage; small ROMs stay quiet"] = (
    'archive_size_bytes >= MIN_ARCHIVE_PROGRESS_BYTES' in start_load
    and 'self._begin_busy_indicator(progress_message, display_mode="status")' in start_load
    and '_game_load_progress_has_percent = bool(show_archive_progress and archive_ext == ".zip")' in start_load
    and 'status_bar.show_operation_progress()' in ensure
    and 'getattr(self, "_busy_display_mode", "dialog")' in ensure
)

for label, ok in checks.items():
    print(("PASS" if ok else "FAIL") + " | " + label)
if not all(checks.values()):
    raise SystemExit(1)
print(f"RESULT: {sum(checks.values())}/{len(checks)} passed")
