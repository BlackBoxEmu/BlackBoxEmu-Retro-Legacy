#!/usr/bin/env python3
"""Regression checks for the context-aware three-zone status bar (2026-10-18)."""
import ast
from pathlib import Path

from source_helpers import read_settings_source
import xml.etree.ElementTree as ET

from source_helpers import read_main_window_source

ROOT = Path(__file__).resolve().parent.parent
MAIN = read_main_window_source(ROOT, encoding="utf-8")
VIDEO = (ROOT / "gui" / "video_widgets.py").read_text(encoding="utf-8")
UI = (ROOT / "gui" / "main_window_ui.py").read_text(encoding="utf-8")
STYLES = (ROOT / "gui" / "main_window_styles.py").read_text(encoding="utf-8-sig")
ALL_GUI = MAIN + "\n" + UI + "\n" + VIDEO + "\n" + STYLES
STATUS = (ROOT / "gui" / "status_bar.py").read_text(encoding="utf-8")
SETTINGS = read_settings_source(ROOT, encoding="utf-8")
checks = []

try:
    status_ast = ast.parse(STATUS)
    svg_defs = next(
        ast.literal_eval(node.value)
        for node in ast.walk(status_ast)
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "_BADGE_SVGS" for target in node.targets)
    )
    expected_svg_keys = {"audio", "controller", "shader", "vsync"}
    svg_icons_valid = set(svg_defs) == expected_svg_keys and all(
        ET.fromstring(svg.format(color="#00F2FE")).attrib.get("viewBox") == "0 0 24 24"
        for svg in svg_defs.values()
    )
except (SyntaxError, StopIteration, TypeError, ValueError, ET.ParseError):
    svg_icons_valid = False

def check(condition, label):
    checks.append((bool(condition), label))
    print(("[PASS] " if condition else "[FAIL] ") + label)

check("from gui.status_bar import StatusBar" in UI and "self.status_bar = StatusBar()" in UI,
      "MainWindow UI composition hosts the dedicated StatusBar widget")
check('self.game_label.setObjectName("StatusGameLabel")' in STATUS and 'self.transient_label.setObjectName("StatusTransientLabel")' in STATUS,
      "status bar has separate persistent and transient zones")
check('self.setObjectName("StatusLabel")' in STATUS and 'self.setFixedHeight(24)' in STATUS,
      "status bar keeps the established selector name and compact fixed height")
check('bar.set_status(kind, raw, ttl_ms)' in MAIN and 'def set_status(self, kind: str, message: str, ttl_ms: int = 4000' in MAIN,
      "all application feedback is routed through the typed status API")
check("self.status_label.setText" not in MAIN,
      "MainWindow no longer writes transient status messages directly to QLabel")
check('self._context = None' in STATUS and "def update_context(self, core, region, system):" in STATUS,
      "persistent engine/system/region context has its own state and excludes the ROM title")
check('getattr(bridge, "current_rom_path", None)' in MAIN and 'getattr(bridge, "_active_engine", None)' in MAIN
      and 'system_for_path(str(rom_path or ""))' in MAIN,
      "context is read from the actually loaded content, active core, and detected console family")
check('bar.update_context(core, region, system)' in MAIN
      and 'parts = [values[k] for k in ("core", "region", "system") if values[k]]' in STATUS
      and '"game":' not in STATUS,
      "persistent status contains engine/system/region only; the ROM title is never restored after notification expiry")
check('"system_region"' in MAIN and '"NTSC-U"' in MAIN and '"PAL"' in MAIN,
      "current region setting is translated to a compact readable label")
check('StatusBadge_bios' in STATUS and 'StatusBadge_audio' in STATUS and 'StatusBadge_controller' in STATUS
      and 'StatusBadge_shader' in STATUS and 'StatusBadge_vsync' in STATUS
      and 'StatusBadge_save_slot' not in STATUS and 'StatusBadge_state_busy' not in STATUS
      and 'state_busy' not in STATUS,
      "BIOS/audio/controller/shader/VSync badges exist; save-state badge and implementation are removed")
check('audio_state=audio_enabled' in MAIN and 'controller_state=controller_1_state' in MAIN
      and 'controller_2_state=controller_2_state' in MAIN
      and 'save_slot_detail' not in MAIN and 'get_audio_queue_frames' in MAIN
      and 'Backend does not expose a buffer-error counter' in MAIN,
      "status indicators report configured audio and independent player 1/player 2 controller states")
check('shader_badge_state = "error" if shader_error else shader_active' in MAIN
      and 'vsync_matches_request is False' in MAIN
      and 'vsync_effective' in MAIN and 'vsync_apply_ok' in MAIN
      and 'active == "error"' in STATUS and 'active == "warn"' in STATUS,
      "shader failure and mismatched/unconfirmed effective VSync are distinguished from normal off/on states")
check('self.bios_scan_result = {str(key): list(value or []) for key, value in found.items()}' in SETTINGS,
      "BIOS badge consumes cached scan results rather than rescanning the filesystem")
check('bios_scan_updated = pyqtSignal(object)' in SETTINGS and SETTINGS.count('self.bios_scan_updated.emit(self.bios_scan_result)') == 3
      and 'self.settings_panel.bios_scan_updated.connect(self._on_bios_scan_updated)' in MAIN,
      "status bar refreshes immediately after BIOS rescan in Settings")
check('families = ("sega_cd", "nes_fds")' in MAIN
      and '"sega_cd": "Sega CD"' in MAIN
      and '"nes_fds": "Famicom Disk System"' in MAIN
      and '"sega_system": "Sega / SMS / GG"' not in MAIN
      and 'bios_state = len(present_families) == len(families)' in MAIN
      and 'bios_details = "BIOS: " + ", ".join(' in MAIN
      and 'family_labels[name]}={len(found.get(name, []))}' in MAIN,
      "BIOS status badge checks and displays only Sega CD and Famicom Disk System")
check('if key == "audio":' in STATUS and 'label.hide()' in STATUS and 'QLabel#StatusFPSLabel' in STATUS
      and 'QLabel#StatusFrameLabel' in STATUS and 'def set_fps_visible(self, enabled):' in STATUS
      and 'def set_fps_metrics(self, fps, target_fps, frame_ms, max_frame_ms,' in STATUS
      and 'StatusFrameLabel' in STATUS and 'VSync  {requested} → {effective}' in STATUS,
      "FPS and Frame timing share the theme accent; fullscreen adds VSync while audio stays hidden")
check('label.setFixedSize(24, 22)' in STATUS
      and 'from PyQt5.QtSvg import QSvgRenderer' in STATUS
      and 'def _render_badge_icon(self, key, color):' in STATUS
      and 'label.setPixmap(pixmap)' in STATUS and svg_icons_valid,
      "audio/controller/shader/VSync badges render valid embedded SVG icons inside the established 24x22 boxes")
check('QLabel#StatusTransientLabel' in STATUS and 'font-size: 10px; font-weight: 600; background: transparent;' in STATUS
      and 'StatusBadge_bios' in STATUS and 'font-size: 9px; font-weight: 700; background: transparent;' in STATUS,
      "transient notification typography and BIOS badge font size stay unchanged")
check('QLabel#StatusMetricSeparator { color: #FFC107; font-size: 9px; font-weight: 700; background: transparent; }' in STATUS
      and 'QLabel#StatusBadge_bios' in STATUS
      and 'font-size: 9px; font-weight: 700; background: transparent;' in STATUS
      and 'label.setContentsMargins(0, 1, 0, 0)' in STATUS,
      "FPS/Frame separator matches BIOS warning yellow and BIOS text is lowered by one pixel")
check('self.fps_frame_separator = QLabel("●", self.metrics_host)' in STATUS
      and 'self.frame_bios_separator' not in STATUS
      and 'self._metrics_layout.setSpacing(0)' in STATUS
      and 'self.fps_label.setMinimumWidth(0)' in STATUS
      and 'self.frame_label.setMinimumWidth(0)' in STATUS,
      "only one dot separates FPS and Frame; BIOS keeps its native dot before BIOS text")
check('self._badge_tooltip = QLabel("", self, Qt.ToolTip | Qt.FramelessWindowHint)' in STATUS
      and 'QLabel#StatusBadgeTooltip' in STATUS and 'font-size: 10px; font-weight: 600;' in STATUS
      and "font-family: 'Segoe UI'" in STATUS and 'background-color: #FFFFFF' in STATUS
      and 'label.installEventFilter(self)' in STATUS,
      "all operational status explanations use a dedicated white popup with explicit notification-sized typography")
check('if event.type() == QEvent.ToolTip:' in STATUS and 'self._show_badge_tooltip(watched, event.globalPos())' in STATUS
      and 'event.accept()' in STATUS and 'return True' in STATUS and 'QEvent.Leave and self._active_badge_tooltip is watched' in STATUS
      and 'def _hide_badge_tooltip(self):' in STATUS and 'tuple(self.badges.values())' in STATUS,
      "custom popup suppresses the inherited native tooltip and hides on leave for all status badges")
check('self._expiry_timer.setSingleShot(True)' in STATUS and 'self._expiry_timer.start(ttl_ms)' in STATUS,
      "transient events expire via a single-shot timer without periodic polling")
check('_PRIORITY = {"neutral": 0, "info": 1, "success": 2, "warn": 3, "error": 4}' in STATUS and 'old_priority > priority' in STATUS,
      "active warning/error messages resist lower-priority overwrite until expiry")
check('QPropertyAnimation(self._fade_effect, b"opacity", self)' in STATUS and 'self._fade_animation.setDuration(120)' in STATUS,
      "transient messages use a short fade-in animation")
check('def update_controls_text(self):' in MAIN and 'self._refresh_status_context()' in MAIN and '3 libretro-движка •' not in MAIN,
      "legacy static technology banner is replaced by live context refresh")
check('self._show_fullscreen_status(raw, duration_ms=ttl_ms or 4000, kind=kind)' in MAIN and 'self._show_toast(raw' in MAIN,
      "typed status routes to fullscreen; high-salience toast remains available")
check('self.status_label = self.status_bar' in MAIN and 'self.status_label.hide()' in MAIN and 'self.status_label.show()' in MAIN,
      "existing immersive fullscreen hide/show logic controls the full status strip")
check('self._refresh_status_context()' in MAIN and 'self.status_bar.set_theme(self.current_theme)' in STYLES,
      "status context refreshes after setting/state changes and follows the active theme")
check('self._vsync_apply_attempted' in ALL_GUI
      and 'VSync enabled in settings; waiting for OpenGL context' in MAIN
      and 'VSync request applied; WGL state readback unavailable' in MAIN
      and 'VSync requested; WGL state not confirmed' not in ALL_GUI,
      "VSync pending-context state is not incorrectly presented as a driver failure")
check('def _schedule_vsync_status_refresh(self):' in VIDEO
      and ALL_GUI.count('self._schedule_vsync_status_refresh()') >= 2
      and 'QTimer.singleShot(0, refresh)' in VIDEO,
      "VSync status is refreshed after both live toggles and initializeGL readback")

failures = [label for ok, label in checks if not ok]
print(f"Context status bar regressions: {len(checks) - len(failures)}/{len(checks)} passed")
if failures:
    raise SystemExit(1)
