#!/usr/bin/env python3
"""Regression checks for direct, compact and theme-filled mGBA option surfaces."""
from __future__ import annotations

from pathlib import Path
import ast
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gui.styles import CORE_SETTINGS_CARD_QSS

PAGES = (ROOT / "gui" / "settings_pages.py").read_text(encoding="utf-8")
MAIN = (ROOT / "gui" / "main_window.py").read_text(encoding="utf-8")
STYLE_MIXIN = (ROOT / "gui" / "main_window_styles.py").read_text(encoding="utf-8")


def method_body(source: str, class_name: str, method_name: str) -> str:
    tree = ast.parse(source)
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == class_name)
    fn = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == method_name)
    return ast.get_source_segment(source, fn) or ""


CARD_THEME_REFRESH = method_body(STYLE_MIXIN, "MainWindowStylesMixin", "_refresh_core_settings_card_theme")


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)
    print(f"PASS: {message}")

check('self.mgba_video_section, self.mgba_video_title, self.mgba_video_category = self._make_core_settings_surface(' in PAGES,
      "mGBA video controls use a direct non-collapsible options surface")
check('self.mgba_audio_section, self.mgba_audio_title, self.mgba_audio_category = self._make_core_settings_surface(' in PAGES,
      "mGBA audio controls use a direct non-collapsible options surface")
check('self.mgba_system_section, self.mgba_system_title, self.mgba_system_category = self._make_core_settings_surface(' in PAGES,
      "mGBA systems/performance controls use a direct non-collapsible options surface")
check('surface.setProperty("coreSettingsOptionsSurface", True)' in PAGES
      and 'content_widget.setVisible(True)' in PAGES,
      "Selecting mGBA shows the control body directly below the compact card row")
for theme in ("TEAL", "GRAPHITE", "STEEL_AQUA"):
    check(f'QFrame[coreSettingsOptionsSurface="true"][bbTheme="{theme}"]' in CORE_SETTINGS_CARD_QSS,
          f"mGBA option surface is filled with the {theme} theme color")
check('button.setMinimumHeight(34)' in PAGES and 'button.setMaximumHeight(38)' in PAGES
      and 'min-height: 34px; max-height: 38px;' in CORE_SETTINGS_CARD_QSS,
      "mGBA selector cards use the shared 50%-reduced height")
check('panel_key_by_tab = {1: "Video", 2: "Audio", 4: "Systems"}' in MAIN
      and 'self._refresh_core_settings_card_theme(selector)' in MAIN
      and 'card_panel.setStyleSheet(CORE_SETTINGS_CARD_QSS)' in STYLE_MIXIN
      and 'for surface in selector.get("surfaces", ())' in STYLE_MIXIN
      and 'page.findChildren(QWidget)' not in MAIN and 'findChildren(QWidget)' not in CARD_THEME_REFRESH,
      "The active-page theme path styles mGBA options through direct references without a full-tree scan")
check('AdvancedSettingsDisclosure' not in PAGES[PAGES.find('self.mgba_video_section'):PAGES.find('def _audio_page')],
      "The mGBA video content has no additional disclosure heading")
print("mGBA direct-surface style checks complete")
