#!/usr/bin/env python3
"""Regression: core cards and settings navigation must always reveal options."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PANEL = (ROOT / "gui" / "settings_panel.py").read_text(encoding="utf-8-sig")
MAIN = (ROOT / "gui" / "main_window.py").read_text(encoding="utf-8-sig")
click = PANEL.split("def _on_core_settings_card_clicked(self, page_key, core_key, index):", 1)[1].split("def _sync_core_settings_cards", 1)[0]
sync = PANEL.split("def _sync_core_settings_cards(self, target_engine=None):", 1)[1].split("def _refresh_core_settings_card_texts", 1)[0]
availability = PANEL.split("def _update_nestopia_controls(self):", 1)[1].split("def _update_genesis_audio_controls", 1)[0]
mgba_dependencies = PANEL.split("def _update_mgba_controls(self, *args):", 1)[1].split("def _connect_dirty_signals", 1)[0]
navigate = MAIN.split("def switch_settings_tab(self, index):", 1)[1].split("def return_to_game_from_settings", 1)[0]
checks = {
    "card click stores the requested core": 'self._core_settings_selected = str(core_key)' in click,
    "card click is not rejected because another core is configured": 'if target is not None and core_key != target' not in click,
    "all three page stacks are synchronized": 'stack.setCurrentIndex(index)' in sync,
    "all core cards remain clickable": 'button.setEnabled(True)' in sync,
    "the visual card does not rewrite Engine/System": 'engine_combo.setCurrentIndex' not in click and 'system_combo.setCurrentIndex' not in click,
    "core controls are not disabled as a whole by Engine/System": 'widget.setEnabled(genesis_enabled)' not in availability and 'widget.setEnabled(mgba_enabled)' not in availability,
    "mGBA's own option dependencies remain active": 'self._update_mgba_controls()' in availability,
    "mGBA dependency fields are not blocked by another launch core": '_settings_target_engine()' not in mgba_dependencies and 'threshold_enabled = frameskip_mode == "auto_threshold"' in mgba_dependencies,
    "left-menu tab transition matches V1.1.6 ordering": navigate.find('self.settings_panel.tabs.setCurrentIndex(index + 1)') < navigate.find('self.pages.setCurrentIndex(3)'),
    "left-menu transition uses the V1.1.6 active-page theme guard": 'self._apply_active_settings_styles()' in navigate and 'setStyleSheet(' not in navigate,
    "left-menu transition avoids forced relayout/repaint": 'updateGeometry()' not in navigate and 'active_settings_page.update()' not in navigate,
}
for label, ok in checks.items():
    print(("[PASS] " if ok else "[FAIL] ") + label)
failed = [label for label, ok in checks.items() if not ok]
print(f"RESULT: {len(checks)-len(failed)}/{len(checks)} passed")
raise SystemExit(1 if failed else 0)
