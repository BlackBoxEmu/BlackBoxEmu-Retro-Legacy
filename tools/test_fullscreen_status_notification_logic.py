# -*- coding: utf-8 -*-
"""Regression checks for full-width transient game/status feedback and HUD alignment."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATUS = (ROOT / "gui/status_bar.py").read_text(encoding="utf-8-sig")
UI = (ROOT / "gui/main_window_ui.py").read_text(encoding="utf-8-sig")
VIDEO = (ROOT / "gui/main_window_video.py").read_text(encoding="utf-8-sig")
DIAGNOSTICS = (ROOT / "gui/main_window_diagnostics.py").read_text(encoding="utf-8-sig")
MAIN = (ROOT / "gui/main_window.py").read_text(encoding="utf-8-sig")
LIBRARY = (ROOT / "gui/main_window_library_controller.py").read_text(encoding="utf-8-sig")

checks = {
    "temporary status keeps the complete message until width-based rendering":
        "self._transient_message = full" in STATUS
        and "self._transient_message = full if len(full) <= 80" not in STATUS,
    "temporary message replaces persistent game context and takes the free left zone":
        "self.game_label.setVisible(not active)" in STATUS
        and "self.transient_label.setVisible(active)" in STATUS
        and "self._root_layout.activate()" in STATUS,
    "persistent technical context is restored when transient message expires":
        "def _expire_transient(self):" in STATUS
        and "self._expired_priority_reset()" in STATUS
        and "self._render_labels()" in STATUS,
    "theme success accent remains in use for game-load notifications":
        'if kind == "success":' in STATUS and 'color = c["accent"]' in STATUS
        and 'self.set_status("success"' in LIBRARY,
    "fullscreen transient notification uses a full-width left-aligned line":
        'label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)' in VIDEO
        and "available_width = max(180, int(host.width()) - 32)" in VIDEO
        and "fullscreen_status.setGeometry(status_x, status_y, status_width, status_height)" in VIDEO,
    "toast-based typed errors use the same full-width line in immersive mode":
        'if getattr(self, "immersive_fullscreen", False):' in MAIN
        and 'self._show_fullscreen_status(raw, duration_ms=toast_duration, kind=kind)' in MAIN
        and 'self._show_toast(raw, duration_ms=toast_duration)' in MAIN,
    "fullscreen status expires to hidden state, matching V1.1.5 transient-only behavior":
        'def _hide_fullscreen_status(self):' in VIDEO
        and 'label.hide()' in VIDEO and 'label.clear()' in VIDEO
        and 'def _show_fullscreen_context(self):' not in VIDEO
        and 'if self._show_fullscreen_context():' not in VIDEO,
    "fullscreen status never overlays settings and active messages clear on page change":
        'host.currentIndex() != 0' in VIDEO
        and 'def _on_fullscreen_page_changed(self, page_index):' in VIDEO
        and 'self.pages.currentChanged.connect(self._on_fullscreen_page_changed)' in UI,
    "persistent status context contains engine/system/region but no game title":
        'refresh_fullscreen_context()' not in DIAGNOSTICS
        and 'bar.update_context(core, region, system)' in DIAGNOSTICS
        and 'parts = [values[k] for k in ("core", "region", "system") if values[k]]' in STATUS
        and 'system_for_path(str(rom_path or ""))' in DIAGNOSTICS,
    "game title is shown only as a short-lived notification without a file extension":
        'os.path.splitext(os.path.basename(worker.rom_path))[0]' in LIBRARY
        and 'Загружена игра: {name}' in LIBRARY
        and 'Loaded game: {name}' in LIBRARY,
    "fullscreen controller badges align to the top FPS row":
        "setContentsMargins(12, 5, 12, 0)" in UI
        and "Qt.AlignTop | Qt.AlignLeft" in STATUS
        and "Qt.AlignTop | Qt.AlignRight" in STATUS,
}

for name, ok in checks.items():
    print(("PASS" if ok else "FAIL") + " | " + name)
if not all(checks.values()):
    raise SystemExit(1)
print(f"RESULT: {sum(checks.values())}/{len(checks)} passed")
