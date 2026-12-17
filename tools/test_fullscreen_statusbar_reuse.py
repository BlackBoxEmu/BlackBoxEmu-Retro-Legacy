# -*- coding: utf-8 -*-
"""Regression test: immersive fullscreen reuses actual status-bar indicators."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATUS = (ROOT / "gui/status_bar.py").read_text(encoding="utf-8-sig")
UI = (ROOT / "gui/main_window_ui.py").read_text(encoding="utf-8-sig")
VIDEO = (ROOT / "gui/main_window_video.py").read_text(encoding="utf-8-sig")
MAIN = (ROOT / "gui/main_window.py").read_text(encoding="utf-8-sig")

checks = {
    "fullscreen overlay is a transparent child of the active game surface":
        'QWidget(self.screen_label)' in UI and 'setObjectName("FullscreenStatusBadges")' in UI
        and 'Qt.WA_TransparentForMouseEvents' in UI,
    "fullscreen reuses original Player 1/Player 2/FPS labels":
        'controller_1 = self.badges["controller"]' in STATUS
        and 'controller_2 = self.badges["controller_2"]' in STATUS
        and 'self._metrics_layout.removeWidget(self.fps_label)' in STATUS,
    "Player 1 is left while Player 2 and FPS are right":
        'overlay_layout.insertWidget(0, controller_1' in STATUS
        and 'overlay_layout.insertWidget(2, controller_2' in STATUS
        and 'overlay_layout.insertWidget(3, self.fps_label' in STATUS
        and 'overlay_layout.addStretch(1)' in STATUS,
    "windowed status groups FPS · Frame · BIOS tightly at the right edge":
        'self.metrics_host.setObjectName("StatusMetricsHost")' in STATUS
        and 'self._metrics_layout.setSpacing(0)' in STATUS
        and 'self.fps_frame_separator = QLabel("●", self.metrics_host)' in STATUS
        and 'self.frame_bios_separator' not in STATUS
        and 'self.fps_label.setMinimumWidth(0)' in STATUS
        and 'self.frame_label.setMinimumWidth(0)' in STATUS
        and STATUS.index('self._metrics_layout.addWidget(self.fps_label, 0)')
            < STATUS.index('self._metrics_layout.addWidget(self.fps_frame_separator, 0)')
            < STATUS.index('self._metrics_layout.addWidget(self.frame_label, 0)')
            < STATUS.index('self._metrics_layout.addWidget(self.badges_host, 0)')
        and 'self._set_windowed_metrics_visibility()' in STATUS,
    "fullscreen FPS keeps the status bar's exact accent/font styling":
        'self.fps_label.setStyleSheet(' in STATUS and 'font-size: 10px; font-weight: 700; background: transparent;' in STATUS,
    "controller/FPS state remains live while the labels are moved":
        'self._controller_indicators_enabled' in STATUS and 'self._fps_visible' in STATUS
        and 'self._controller_connected' in STATUS
        and 'self._sync_controller_indicator_visibility()' in STATUS
        and 'label.setVisible(enabled and connected)' in STATUS
        and 'self.fps_label.setVisible(self._fps_visible)' in STATUS,
    "leaving immersive fullscreen returns the same widgets to the status bar":
        'self.badges_layout.insertWidget(2, controller_1)' in STATUS
        and 'self.badges_layout.insertWidget(3, controller_2)' in STATUS
        and 'self._metrics_layout.insertWidget(0, self.fps_label, 0)' in STATUS,
    "widget transfer happens only for immersive game fullscreen and reverses on exit":
        'self._set_fullscreen_status_badges(True)' in VIDEO
        and 'self._set_fullscreen_status_badges(False)' in VIDEO
        and 'getattr(self, "immersive_fullscreen", False)' in VIDEO,
    "overlay follows the video widget if the rendering surface is replaced":
        'fullscreen_badges.setParent(new)' in VIDEO and 'fullscreen_badges.raise_()' in VIDEO,
    "redundant game-surface FPS/controller labels are removed":
        'controller_status_label_1' not in UI and 'controller_status_label_2' not in UI
        and 'self.fps_label = QLabel(self.screen_label)' not in UI
        and 'controller_status_label_1' not in VIDEO and 'self.fps_label' not in VIDEO
        and 'StatusFrameLabel' in STATUS and 'VSync  {requested} → {effective}' in STATUS,
}
for label, ok in checks.items():
    print(("PASS" if ok else "FAIL") + " | " + label)
if not all(checks.values()):
    raise SystemExit(1)
print(f"RESULT: {sum(checks.values())}/{len(checks)} passed")
