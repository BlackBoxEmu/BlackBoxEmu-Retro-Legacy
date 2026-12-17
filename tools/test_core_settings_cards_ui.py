#!/usr/bin/env python3
"""Source-level checks for the four-core card selector prototype."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGES = (ROOT / "gui" / "settings_pages.py").read_text(encoding="utf-8")
PANEL = (ROOT / "gui" / "settings_panel.py").read_text(encoding="utf-8")
MAIN = (ROOT / "gui" / "main_window.py").read_text(encoding="utf-8")
STYLES = (ROOT / "gui" / "style_settings.py").read_text(encoding="utf-8")
STYLE_MIXIN = (ROOT / "gui" / "main_window_styles.py").read_text(encoding="utf-8")
FACADE = (ROOT / "gui" / "styles.py").read_text(encoding="utf-8")

checks: list[tuple[bool, str]] = []

def check(condition: bool, message: str) -> None:
    checks.append((bool(condition), message))
    print(f"[{'PASS' if condition else 'FAIL'}] {message}")


check("QButtonGroup" in PAGES and "class CoreSettingsStack(QWidget):" in PAGES
      and "QStackedWidget," not in PAGES,
      "Core cards use an exclusive button group and a visible-page-only content host")
check("def _make_core_settings_cards(self, page_key, entries):" in PAGES,
      "All three settings pages share one card-selector factory")

surface_helper = PAGES.split("def _make_core_settings_surface(", 1)[1].split("def _set_core_settings_card_text", 1)[0]
check(surface_helper.find("surface_layout.addWidget(content_widget") >= 0
      and surface_helper.find("surface_layout.addWidget(content_widget") < surface_helper.find("content_widget.setVisible(True)")
      and 'section_widget.setVisible(True)' in PAGES
      and 'empty_surface.setVisible(True)' in PAGES,
      "Core settings controls remain visible after every reparent into their final card page")
check('button.setObjectName("CoreSettingsCard")' in PAGES
      and 'panel.setProperty("coreSettingsCardPanel", True)' in PAGES
      and 'button.setCheckable(True)' in PAGES,
      "Every core card is checkable, individually addressable and accessible")
check('group.setExclusive(True)' in PAGES and 'stack.addWidget(page)' in PAGES,
      "Only one core card is active and its page is shown in the visible-page host")

for core in ("genesis", "bsnes", "nestopia", "mgba"):
    check(f'("{core}", self.{core}_video_section)' in PAGES,
          f"Video card opens the existing {core} options")
    check(f'("{core}", self.{core}_audio_section)' in PAGES,
          f"Audio card opens the existing {core} options")
check('("genesis", self.genesis_system_section)' in PAGES
      and '("bsnes", self.bsnes_system_section)' in PAGES
      and '("nestopia", self.nestopia_system_section)' in PAGES
      and '("mgba", self.mgba_system_section)' in PAGES,
      "Systems cards open the connected settings for all four cores")

for page_key in ("Video", "Audio", "Systems"):
    check(f'self.{page_key.lower()}_core_cards_panel = self._make_core_settings_cards(' in PAGES,
          f"{page_key} page uses the shared core-card selector")

# Guard the exact attribute consumed by _systems_page(). A mismatched singular/plural
# spelling here prevents SettingsPanel from starting before the first window is shown.
check('self.systems_core_cards_panel = self._make_core_settings_cards(' in PAGES
      and 'content_lay.addWidget(self.systems_core_cards_panel, 0, Qt.AlignTop)' in PAGES
      and 'content_lay.addWidget(self.system_core_cards_panel, 0, Qt.AlignTop)' not in PAGES,
      "Systems page adds the exact core-card panel attribute created during construction")

check('self._core_settings_selectors[page_key]' in PAGES,
      "Each page selector is registered for cross-page synchronization")
check('def _on_core_settings_card_clicked(self, page_key, core_key, index):' in PANEL
      and 'self._core_settings_selected = str(core_key)' in PANEL,
      "Card clicks select the visual settings core without rewriting stored preferences")
check('def _sync_core_settings_cards(self, target_engine=None):' in PANEL
      and 'stack.setCurrentIndex(index)' in PANEL
      and 'button.setChecked(core_key == selected)' in PANEL,
      "Video, Audio and Systems keep the same selected core")
click_handler = PANEL.split("def _on_core_settings_card_clicked(self, page_key, core_key, index):", 1)[1].split("def _sync_core_settings_cards", 1)[0]
sync_handler = PANEL.split("def _sync_core_settings_cards(self, target_engine=None):", 1)[1].split("def _refresh_core_settings_card_texts", 1)[0]
check('self._core_settings_selected = str(core_key)' in click_handler
      and 'if target is not None and core_key != target' not in click_handler
      and 'button.setEnabled(True)' in sync_handler,
      "Every card opens its saved options regardless of the launch Engine/System selection")
check('self._refresh_core_settings_card_texts()' in PANEL,
      "Core card headings and empty states refresh when the UI language changes")
check('self._gamepad_widgets_cache.pop(tab_index, None)' in PANEL
      and 'self._gamepad_visible_chain_ids.pop(tab_index, None)' in PANEL,
      "Switching a core card invalidates stale gamepad chains on all three settings pages")
check('if card is not None and card in chain:' in PANEL
      and 'self._gamepad_focus_index = chain.index(card)' in PANEL
      and 'self._refresh_gamepad_selection(ensure_visible=False)' in PANEL,
      "The clicked core card remains the selected gamepad cursor after its stacked page changes")

check('CORE_SETTINGS_CARD_QSS = r"""' in STYLES
      and 'CORE_SETTINGS_CARD_QSS' in FACADE,
      "Card stylesheet is exported through the existing public styles facade")
for theme in ("TEAL", "GRAPHITE", "STEEL_AQUA"):
    check(f'QWidget[coreSettingsCardPanel="true"][bbTheme="{theme}"] QPushButton#CoreSettingsCard' in STYLES
          and f'QWidget[coreSettingsCardPanel="true"][bbTheme="{theme}"] QPushButton#CoreSettingsCard:checked' in STYLES,
          f"Card has normal and selected styles for {theme}")
check('self._refresh_core_settings_card_theme(selector)' in MAIN
      and 'def _refresh_core_settings_card_theme(self, selector):' in STYLE_MIXIN
      and 'card_panel.setStyleSheet(CORE_SETTINGS_CARD_QSS)' in STYLE_MIXIN
      and 'card_panel.setProperty("bbTheme", self.current_theme)' in STYLE_MIXIN
      and 'panel_key_by_tab = {1: "Video", 2: "Audio", 4: "Systems"}' in MAIN
      and 'page.findChildren(QWidget)' not in MAIN,
      "Cards receive the active theme through direct references without recursive widget scans")

# Guard against reintroducing separate always-visible core sections.
for stale in (
    'content_lay.addWidget(self.genesis_video_section, 0, Qt.AlignTop)',
    'content_lay.addWidget(self.bsnes_video_section, 0, Qt.AlignTop)',
    'content_lay.addWidget(self.nestopia_video_section, 0, Qt.AlignTop)',
    'content_lay.addWidget(self.mgba_video_section, 0, Qt.AlignTop)',
    'content_lay.addWidget(self.genesis_audio_section, 0, Qt.AlignTop)',
    'content_lay.addWidget(self.bsnes_audio_section, 0, Qt.AlignTop)',
    'content_lay.addWidget(self.nestopia_audio_section, 0, Qt.AlignTop)',
    'content_lay.addWidget(self.mgba_audio_section, 0, Qt.AlignTop)',
):
    check(stale not in PAGES, f"Legacy standalone foldout removed: {stale.split('(')[1].split(',')[0]}")

failed = [message for ok, message in checks if not ok]
print(f"\nRESULT: {len(checks) - len(failed)}/{len(checks)} passed; {len(failed)} failed")
raise SystemExit(1 if failed else 0)
