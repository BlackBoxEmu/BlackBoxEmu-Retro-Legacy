# -*- coding: utf-8 -*-
"""Source-level regressions for the Paths/Joypad/FPS user-requested fixes."""
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "gui/main_window.py").read_text(encoding="utf-8-sig")
LOOP = (ROOT / "gui/main_window_frame_loop.py").read_text(encoding="utf-8-sig")
UI = (ROOT / "gui/main_window_ui.py").read_text(encoding="utf-8-sig")
STYLES = (ROOT / "gui/style_settings.py").read_text(encoding="utf-8-sig")
STYLES_FACADE = (ROOT / "gui/styles.py").read_text(encoding="utf-8-sig")
THEMES = (ROOT / "gui/style_themes.py").read_text(encoding="utf-8-sig")
VIDEO = (ROOT / "gui/main_window_video.py").read_text(encoding="utf-8-sig")
STATUS = (ROOT / "gui/status_bar.py").read_text(encoding="utf-8-sig")
DIAG = (ROOT / "gui/main_window_diagnostics.py").read_text(encoding="utf-8-sig")
INPUT = (ROOT / "gui/main_window_input.py").read_text(encoding="utf-8-sig")
PAGES = (ROOT / "gui/settings_pages.py").read_text(encoding="utf-8-sig")
checks = {
    "FPS and frame timing are published to the status bar": 'self.status_bar.set_fps_metrics(' in LOOP and '_fps_frame_ms_sum += frame_ms' in LOOP and "Audio: queue" not in LOOP and 'self.fps_label.setText(f"FPS:' not in LOOP,
    "FPS hot path only increments frame count": "self._fps_frames += 1" in LOOP and "_perf_last_frame_at" not in LOOP,
    "FPS and Frame are toggled in the status bar without a dead video-surface label": 'status_bar.set_fps_visible(visible)' in MAIN and 'self.frame_label.setVisible(visible)' in STATUS and 'visible = bool(self._fps_visible and not self._game_indicators_in_overlay)' in STATUS and 'self.fps_label = QLabel(self.screen_label)' not in UI and 'StatusFPSLabel' in STATUS and 'StatusFrameLabel' in STATUS,
    "Saved FPS preference is applied on first launch": 'if first_application or changed("show_fps"):' in VIDEO,
    "Sound indicator is not visible in the status bar": 'if key == "audio":' in STATUS and 'label.hide()' in STATUS,
    "Systems settings page and nested paths foldout receive active theme on entry": 'if tab_index == 4:' in MAIN and 'page.setProperty("bbTheme", self.current_theme)' in MAIN and 'paths_content.setProperty("bbTheme", self.current_theme)' in MAIN and 'paths_section.setProperty("bbTheme", self.current_theme)' in MAIN and 'self._apply_active_settings_styles(initial=initial)' in (ROOT / "gui/main_window_styles.py").read_text(encoding="utf-8-sig"),
    "Paths fields have distinct filled backgrounds per theme inside Systems": all(x in STYLES for x in ['#PathsSettingsSectionContent[bbTheme="TEAL"] QLineEdit', '#PathsSettingsSectionContent[bbTheme="GRAPHITE"] QLineEdit', '#PathsSettingsSectionContent[bbTheme="STEEL_AQUA"] QLineEdit', 'background:rgba(10,35,42,230);', 'background:rgba(35,35,38,235);', 'background:rgba(28,42,57,235);']),
    "Paths labels white and buttons theme-filled inside foldout": '#PathsSettingsSectionContent QLabel {' in STYLES and 'color:#FFFFFF;' in STYLES and '#PathsSettingsSectionContent[bbTheme="GRAPHITE"] QPushButton' in STYLES and 'paths_content.setStyleSheet(paths_qss)' in MAIN,
    "Paths navigation entry removed and section is folded under Systems": 'self.btn_paths' not in UI and 'self._paths_section()' in (ROOT / "gui/settings_pages.py").read_text(encoding="utf-8-sig") and 'SystemPathsSection' in (ROOT / "gui/settings_pages.py").read_text(encoding="utf-8-sig"),
    "Left navigation restores V1.1.5 width, margins, spacing and native per-theme button sizes without a Paths item": 'self.side_bar.setFixedWidth(200)' in UI and 'side_layout.setContentsMargins(10, 15, 10, 15)' in UI and 'side_layout.setSpacing(8)' in UI and '_NAV_BUTTON_GEOMETRY' not in THEMES and 'padding: 10px 15px;' in THEMES and 'padding: 5px 8px;' in THEMES and 'NavBtn[navPath="true"]' not in THEMES and 'setProperty("navPath", True)' not in UI,
    "Selected left-nav border padding remains stable for the remaining menu entries": all(x in THEMES for x in ['border: 2px solid #00F2FE; padding: 10px 13px;', 'border: 2px solid #0A84FF; padding: 10px 13px;', 'border: 2px solid #56C4DC; padding: 5px 7px;']),
    "Player 1 and player 2 controller badges exist": '"controller_2"' in STATUS and 'controller_2_state=controller_2_state' in DIAG,
    "Redundant game-surface controller labels are removed": 'controller_status_label_1' not in UI and 'controller_status_label_2' not in UI,
    "Status toggle controls status-bar badges": 'bar.set_controller_indicators_enabled(self.controller_status_visible)' in MAIN and 'set_controller_indicators_enabled(' in STATUS,
    "Systems foldout uses locally applied themed BlackBoxEmu styling instead of native Win95 appearance": all(x in STYLES for x in ['SYSTEM_PATHS_FOLDOUT_QSS = r"""', '#SystemPathsSection QPushButton#AdvancedSettingsDisclosure {', 'border-radius: 4px; padding: 1px 3px; text-align: left;', '#SystemPathsSection[bbTheme="TEAL"] QPushButton#AdvancedSettingsDisclosure:hover', '#SystemPathsSection[bbTheme="GRAPHITE"] QPushButton#AdvancedSettingsDisclosure:hover', '#SystemPathsSection[bbTheme="STEEL_AQUA"] QPushButton#AdvancedSettingsDisclosure:hover']) and 'SYSTEM_PATHS_FOLDOUT_QSS' in STYLES_FACADE and 'paths_section.setStyleSheet(SYSTEM_PATHS_FOLDOUT_QSS)' in MAIN,
    "Advanced settings category label is white in the Systems foldout": '#SystemPathsSection QLabel#AdvancedSettingsCategory {\n    color: #FFFFFF;' in STYLES,
    "Gamepad remap activation press is quarantined through release": INPUT.index('self._mark_controller_ui_token_consumed(event_slot, token)', INPUT.index('# Когда открыты настройки')) < INPUT.index('self.settings_panel.gamepad_activate(); continue', INPUT.index('# Когда открыты настройки')),
    "Gamepad remap only captures a newly pressed button and leaves release available for quarantine": 'if is_pressed and token and self.settings_panel.controller_event(token):' in INPUT,
    "Gamepad remap controls remain wired to capture handler": 'pad_btn.clicked.connect(lambda _, p=player, k=key, e=pad_edit, b=pad_btn: self._begin_controller_capture(p, k, e, b))' in PAGES and 'self._mark_dirty()' in (ROOT / "gui/settings_panel.py").read_text(encoding="utf-8-sig"),
}
for label, ok in checks.items():
    print(("PASS" if ok else "FAIL") + " | " + label)
if not all(checks.values()):
    raise SystemExit(1)
print(f"RESULT: {sum(checks.values())}/{len(checks)} passed")
