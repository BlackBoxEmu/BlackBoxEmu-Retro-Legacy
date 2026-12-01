#!/usr/bin/env python3
"""V1.1.6 Paths, performance HUD, and status-bar wiring regressions."""
from pathlib import Path
import os
import sys
import tempfile
sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gui.settings_store import SettingsStore

UI = (ROOT / "gui/main_window_ui.py").read_text(encoding="utf-8-sig")
PANEL = (ROOT / "gui/settings_panel.py").read_text(encoding="utf-8-sig")
PAGES = (ROOT / "gui/settings_pages.py").read_text(encoding="utf-8-sig")
STORE = (ROOT / "gui/settings_store.py").read_text(encoding="utf-8-sig")
from source_helpers import read_main_window_source
MAIN = read_main_window_source(ROOT, encoding="utf-8-sig")
STATUS = (ROOT / "gui/status_bar.py").read_text(encoding="utf-8-sig")
BAT = (ROOT / "build_blackbox_exe.bat").read_text(encoding="ascii", errors="strict").lower()
PRE = (ROOT / "tools/release_preflight.py").read_text(encoding="utf-8-sig")
checks=[]
def check(cond, msg):
    checks.append((bool(cond),msg))
    print(("[PASS] " if cond else "[FAIL] ") + msg)

# Проверяем настоящую очистку, сохранение и загрузку настроек, а не только текст исходников.
with tempfile.TemporaryDirectory(prefix="bbemu116_paths_") as temp:
    project = os.path.join(temp, "portable")
    external_rom = os.path.join(temp, "shared ROM library")
    os.makedirs(project, exist_ok=True)
    os.makedirs(external_rom, exist_ok=True)
    store = SettingsStore(project)
    data = store._deep_copy(store.defaults)
    data["paths"]["rom"] = external_rom
    store.save(data)
    reloaded = SettingsStore(project).load()
    rom_after_load = reloaded.get("paths", {}).get("rom", None)
    check(rom_after_load and os.path.normcase(os.path.abspath(rom_after_load)) == os.path.normcase(os.path.abspath(external_rom)),
          "External ROM library path survives a real SettingsStore save/restart/load roundtrip")
    blank_data = SettingsStore(project)._deep_copy(SettingsStore(project).defaults)
    blank_data["paths"]["rom"] = ""
    SettingsStore(project)._sanitize(blank_data)
    check(blank_data["paths"]["rom"] == "", "Empty optional ROM path remains empty rather than becoming the project root")

check('"rom": ""' in STORE and 'if key == "rom"' in STORE and 'safe_paths[key] = ""' in STORE,
      "SettingsStore schema and sanitizer explicitly preserve optional ROM path")
check('self.tabs.addTab(self.systems_page, "⚙️ Системные")' in PANEL
      and 'self.tabs.addTab(self.paths_page' not in PANEL
      and 'self.tabs.setTabText(5' not in PANEL
      and 'self._mark_dirty' in PANEL
      and 'self.path_edits.items()' in PANEL
      and 'paths = dict(self.data.get("paths", {}) or {})' in PANEL
      and 'self.btn_paths' not in UI,
      "Standalone Paths navigation is removed and all hidden legacy path keys survive Save Settings")
check('self.path_edits = {}' in PAGES and '"rom", "Папка ROM / библиотеки"' not in PAGES
      and 'edit.setFixedHeight(21)' in PAGES
      and 'PATH_BROWSE_BUTTON_WIDTH = 130' in PAGES
      and 'PATH_DEFAULT_BUTTON_WIDTH = 126' in PAGES
      and 'browse.setFixedSize(PATH_BROWSE_BUTTON_WIDTH, 21)' in PAGES
      and 'reset.setFixedSize(PATH_DEFAULT_BUTTON_WIDTH, 21)' in PAGES
      and 'self.bios_folder_button.setFixedSize(PATH_BROWSE_BUTTON_WIDTH, 21)' in PAGES
      and 'self.bios_reset_button.setFixedSize(PATH_DEFAULT_BUTTON_WIDTH, 21)' in PAGES
      and 'reset = QPushButton("↺ По умолчанию")' in PAGES
      and 'self._reset_path(k)' in PAGES
      and 'form.addRow(self.bios_enabled)' in PAGES
      and 'form.addRow(self.bios_folder_label, self.bios_path_row)' in PAGES
      and 'form.addRow("", self.bios_status_label)' in PAGES
      and 'form.setVerticalSpacing(4)' in PAGES
      and 'form.setHorizontalSpacing(8)' in PAGES
      and 'edit.setMinimumWidth(100)' in PAGES
      and 'form.addRow(label, row)' in PAGES
      and 'self.sgb_bios_preference' not in PAGES
      and 'Game Boy Color, Super Game Boy и Game Boy Advance' in PAGES
      and 'form = QFormLayout()' in PAGES[PAGES.index('    def _paths_section(self):'):]
      and 'self._browse_path(k)' in PAGES and 'self._finish_browse_path' in PANEL
      and 'def _reset_path(self, key)' in PANEL
      and 'ROM / Library folder' not in PANEL
      and 'self._paths_section()' in PAGES and 'SystemPathsSection' in PAGES,
      "All path and BIOS controls live in the collapsible subsection with matching 21px browse/reset rows; ROM remains managed by Library")
STYLES = (ROOT / "gui/style_settings.py").read_text(encoding="utf-8-sig")
MAIN_STYLE_SOURCE = (ROOT / "gui/main_window.py").read_text(encoding="utf-8-sig")
FRAME_LOOP = (ROOT / "gui/main_window_frame_loop.py").read_text(encoding="utf-8-sig")
check('SYSTEM_PATHS_SECTION_QSS = r"""' in STYLES
      and '#PathsSettingsSectionContent QLineEdit {min-height:21px;max-height:21px;' in STYLES
      and '#PathsSettingsSectionContent QPushButton {min-height:21px;max-height:21px;' in STYLES
      and 'font-weight:700;' in STYLES
      and 'background:rgba(10,35,42,230);color:#EAFBFF;border:1px solid rgba(0,242,254,90);' in STYLES
      and 'result["paths"] = SYSTEM_PATHS_SECTION_QSS.strip()' in STYLES
      and 'paths_content.setStyleSheet(paths_qss)' in MAIN_STYLE_SOURCE
      and '4: ("systems", "SystemsSettingsPage")' in (ROOT / "gui/main_window_styles.py").read_text(encoding="utf-8-sig"),
      "Строки путей имеют высоту и стиль BIOS-контролов во всех трёх темах")
check('"show_fps": False' in STORE and 'self.fps_visible = False' in MAIN
      and 'if not self.fps_visible:' in FRAME_LOOP
      and 'ToggleSwitch("Показывать FPS" if self.current_lang == "RU" else "Show FPS")' in PAGES
      and 'self.show_fps.setText("Показывать FPS" if ru else "Show FPS")' in PANEL
      and 'Монитор производительности' not in PAGES + PANEL
      and '"Показ FPS"' not in PAGES + PANEL,
      "Переключатель «Показывать FPS» отключён по умолчанию и включается по запросу пользователя")
check('self.status_bar.set_fps_metrics(' in FRAME_LOOP
      and 'self._fps_frames += 1' in FRAME_LOOP
      and 'self._fps_frame_ms_sum += frame_ms' in FRAME_LOOP
      and 'self._fps_frame_ms_max = max(self._fps_frame_ms_max, frame_ms)' in FRAME_LOOP
      and 'self.fps_label.setText(f"FPS:' not in FRAME_LOOP,
      "HUD samples FPS and actual frame intervals at a low-frequency UI refresh")
check('self.fps_label.setVisible(self._fps_visible)' in STATUS
      and 'self._set_windowed_metrics_visibility()' in STATUS
      and 'self.frame_label.setVisible(visible)' in STATUS
      and 'self.fps_frame_separator.setVisible(visible)' in STATUS
      and 'self.frame_bios_separator' not in STATUS
      and 'status_bar.set_fps_visible(visible)' in MAIN
      and 'self.status_bar.set_fps_metrics(' in FRAME_LOOP
      and 'move_game_indicators_to_overlay' in STATUS
      and 'self._set_fullscreen_status_badges(True)' in (ROOT / "gui/main_window_video.py").read_text(encoding="utf-8-sig")
      and 'StatusFrameLabel' in STATUS and 'VSync  {requested} → {effective}' in STATUS,
      "windowed mode shows Frame beside FPS; immersive fullscreen uses a three-line themed HUD")
check('get_audio_queue_frames' in MAIN,
      "Native audio queue telemetry remains available in status context, without being appended to the FPS HUD")
check('"audio", "controller", "controller_2", "shader", "vsync"' in STATUS
      and 'state_busy' not in STATUS and 'StatusBadge_state_busy' not in STATUS
      and 'if key == "audio":' in STATUS and 'label.hide()' in STATUS
      and '"save_slot": (' not in STATUS and 'StatusBadge_save_slot' not in STATUS
      and 'controller_state=controller_1_state' in MAIN
      and 'controller_2_state=controller_2_state' in MAIN
      and 'save_slot_detail' not in MAIN,
      "Status bar removes the save-state icon while retaining independent Player 1/Player 2 badges")
check('tools\\test_v116_paths_hud_status.py' in BAT and 'tools/test_v116_paths_hud_status.py' in PRE,
      "New paths/HUD/status regression is included in Windows build gate and release inventory")

failed=[msg for ok,msg in checks if not ok]
if failed:
    raise SystemExit(f"{len(failed)} paths/HUD/status regression(s) failed")
print(f"V1.1.6 paths/HUD/status: {len(checks)}/{len(checks)} passed")
