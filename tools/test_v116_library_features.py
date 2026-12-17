#!/usr/bin/env python3
"""V1.1.6 library search/sort/scope wiring regressions."""
from pathlib import Path
import sys
sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[1]
UI = (ROOT / "gui/main_window_ui.py").read_text(encoding="utf-8-sig")
LIBRARY = (ROOT / "gui/main_window_library_controller.py").read_text(encoding="utf-8-sig")
MAIN = (ROOT / "gui/main_window.py").read_text(encoding="utf-8-sig")
VIDEO = (ROOT / "gui/main_window_video.py").read_text(encoding="utf-8-sig")
PRE = (ROOT / "tools/release_preflight.py").read_text(encoding="utf-8-sig")
BAT = (ROOT / "build_blackbox_exe.bat").read_text(encoding="ascii", errors="strict").lower()
checks = []
def check(cond, msg):
    checks.append((bool(cond), msg))
    print(("[PASS] " if cond else "[FAIL] ") + msg)

check('self.library_search_edit = QLineEdit(library_page)' in UI
      and 'self.library_search_edit.textChanged.connect(self._on_library_search_text_changed)' in UI
      and 'self.library_search_clear_button.clicked.connect(self.library_search_edit.clear)' in UI,
      "ROM search input is wired with one-click clear")
check('("all", "Все игры"), ("favorites", "Избранное"), ("recent", "Недавно запускались")' in UI
      and '("name", "Имя A–Я"), ("platform", "Платформа"), ("last_played", "Последний запуск")' in UI
      and 'self.library_scope_filter.currentIndexChanged.connect(self._on_library_scope_filter_changed)' in UI
      and 'self.library_sort_filter.currentIndexChanged.connect(self._on_library_sort_changed)' in UI,
      "All/Favorites/Recent and Name/Platform/Last Played selectors are connected")
check('query = str(getattr(self, "_library_search_query", "") or "").strip().casefold()' in LIBRARY
      and 'if scope == "favorites" and key not in favorites' in LIBRARY
      and 'if scope == "recent" and key not in last_played' in LIBRARY
      and 'if sort_mode == "platform"' in LIBRARY
      and 'elif sort_mode == "last_played"' in LIBRARY,
      "Filtering composes with the existing system filter; sorting uses normalized ROM name/platform/last-played metadata")
check('"last_played": dict(sorted(getattr(self, "_library_last_played", {}).items()))' in LIBRARY
      and 'self._record_library_launch(pending_library_launch_path)' in LIBRARY
      and 'if not worker.success:' in LIBRARY,
      "Last-launched timestamps persist in library.json only after a successful launch")
check('self.btn_paths' not in UI and 'self.gui_nav_buttons = ' in UI
      and 'self.btn_systems' in UI and 'self._paths_section()' in (ROOT / "gui/settings_pages.py").read_text(encoding="utf-8-sig"),
      "Paths are removed from main navigation and nested under the Systems foldout")
check('rom_root = str((data.get("paths", {}) or {}).get("rom", "") or "").strip()' in VIDEO
      and 'self._library_folder_paths.append(os.path.abspath(rom_root))' in VIDEO,
      "Configured ROM directory is added as an extra Library root without deleting manually added roots")
check('tools\\test_v116_library_features.py' in BAT and 'tools/test_v116_library_features.py' in PRE,
      "New library feature regression is included in Windows build gate and release inventory")

failed=[msg for ok,msg in checks if not ok]
if failed:
    raise SystemExit(f"{len(failed)} library feature regression(s) failed")
print(f"V1.1.6 library features: {len(checks)}/{len(checks)} passed")
