#!/usr/bin/env python3
"""Regression tests for compact core cards and direct theme-filled option surfaces."""
from __future__ import annotations

from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[1]
PAGES = (ROOT / "gui" / "settings_pages.py").read_text(encoding="utf-8")
PANEL = (ROOT / "gui" / "settings_panel.py").read_text(encoding="utf-8")
MAIN = (ROOT / "gui" / "main_window.py").read_text(encoding="utf-8")
STYLES = (ROOT / "gui" / "style_settings.py").read_text(encoding="utf-8")
FACADE = (ROOT / "gui" / "styles.py").read_text(encoding="utf-8")
STYLE_MIXIN = (ROOT / "gui" / "main_window_styles.py").read_text(encoding="utf-8")


def method_body(source: str, class_name: str, method_name: str) -> str:
    tree = ast.parse(source)
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == class_name)
    fn = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == method_name)
    return ast.get_source_segment(source, fn) or ""


CARD_THEME_REFRESH = method_body(STYLE_MIXIN, "MainWindowStylesMixin", "_refresh_core_settings_card_theme")
checks: list[tuple[bool, str]] = []


def check(condition: bool, message: str) -> None:
    checks.append((bool(condition), message))
    print(f"[{'PASS' if condition else 'FAIL'}] {message}")


# All 12 core option groups are direct surfaces, not disclosure/foldout widgets.
core_surface_names = (
    "GenesisAdvancedVideoSection", "BsnesAdvancedVideoSection",
    "NestopiaAdvancedVideoSection", "MgbaAdvancedVideoSection",
    "GenesisAdvancedMixerSection", "BsnesAdvancedAudioSection",
    "NestopiaAdvancedAudioSection", "MgbaAdvancedAudioSection",
    "GenesisAdvancedSystemSection", "BsnesAdvancedSystemSection",
    "NestopiaAdvancedSystemSection", "MgbaAdvancedSystemSection",
)
check(PAGES.count("= self._make_core_settings_surface(") == 13,
      "Every Video/Audio/Systems core group uses the direct surface factory")
check(all(f'"{name}"' in PAGES for name in core_surface_names),
      "Existing stable object names remain assigned to each core surface")
check("def _make_core_settings_surface(" in PAGES
      and 'surface.setProperty("coreSettingsOptionsSurface", True)' in PAGES
      and "surface_layout.addWidget(content_widget, 0, Qt.AlignTop)" in PAGES
      and "content_widget.setVisible(True)" in PAGES,
      "Selecting a core displays its controls directly without a collapsed body")
check('self._make_collapsible_advanced_section(' in PAGES
      and '"SystemPathsSection"' in PAGES,
      "Only the separate Paths subsection retains its disclosure control")
check('toggle.setCheckable(True)' in PANEL and 'content_widget.setVisible(bool(expanded))' in PANEL,
      "Reusable collapsible helper remains available for the Paths subsection")
check('self.genesis_channel_foldout' in PAGES
      and '"GenesisChannelMixerFoldout"' in PAGES
      and 'self._make_collapsible_advanced_section(' in PAGES
      and 'genesis_audio_form.addRow(self.genesis_channel_foldout)' in PAGES,
      "Only the 19-channel Genesis advanced mixer is moved into the existing compact collapsible foldout")
check('self.genesis_channel_sliders = {}' in PAGES
      and 'genesis_psg_channel_{i}' in PAGES
      and 'genesis_md_channel_{i}' in PAGES
      and 'genesis_sms_fm_channel_{i}' in PAGES
      and 'CoreOptionSlider(list(range(0, 101, 10)), 100)' in PAGES
      and 'genesis_channel_box' in PAGES,
      "All 19 Genesis channel sliders retain their existing controls, ranges and persistence identities")

# Card dimensions are exactly half of the previous 68–76 px range.
check("button.setMinimumHeight(34)" in PAGES and "button.setMaximumHeight(38)" in PAGES,
      "All core cards are reduced to 34–38 px (half the previous height range)")
card_qss = STYLES.split('CORE_SETTINGS_CARD_QSS = r"""', 1)[1].split('"""', 1)[0]
check("min-height: 34px; max-height: 38px;" in card_qss and "padding: 3px 5px;" in card_qss,
      "The shared card stylesheet matches the compact 34–38 px geometry")

# The same factory is still used on all three pages, with synchronized selection.
for page in ("Video", "Audio", "Systems"):
    check(f'self.{page.lower()}_core_cards_panel = self._make_core_settings_cards(' in PAGES,
          f"{page}: retains shared core-card selector")
check('self._core_settings_selectors[page_key]' in PAGES
      and 'def _sync_core_settings_cards(self, target_engine=None):' in PANEL
      and 'stack.setCurrentIndex(index)' in PANEL,
      "The selected core remains synchronized across all three pages")
check('def _on_core_settings_card_clicked(self, page_key, core_key, index):' in PANEL
      and 'self._core_settings_selected = str(core_key)' in PANEL,
      "Card selection remains a presentation-only change")

# Each selected core body, including empty states, sits in a filled theme surface.
check('empty_surface, _empty_title, _empty_category = self._make_core_settings_surface(' in PAGES,
      "Empty systems states receive the same filled surface as real core options")
check('QFrame[coreSettingsOptionsSurface="true"]' in card_qss,
      "Inline options use a visible filled container rather than a disclosure row")
for theme in ("TEAL", "GRAPHITE", "STEEL_AQUA"):
    check(f'QFrame[coreSettingsOptionsSurface="true"][bbTheme="{theme}"]' in card_qss,
          f"Options surface follows the {theme} theme")
check('selector = selectors.get(selector_key, {})' in MAIN
      and 'self._refresh_core_settings_card_theme(selector)' in MAIN
      and 'card_panel.setStyleSheet(CORE_SETTINGS_CARD_QSS)' in STYLE_MIXIN
      and 'surface.setProperty("bbTheme", self.current_theme)' in STYLE_MIXIN
      and 'page.findChildren(QWidget)' not in MAIN and 'findChildren(QWidget)' not in CARD_THEME_REFRESH,
      "Theme changes update the selected card panel and its four direct option surfaces without a recursive scan")
check('CORE_SETTINGS_CARD_QSS' in FACADE,
      "Shared card/surface stylesheet remains publicly exported")

# The selected option surface immediately follows the card row in the shared stack.
check('cards_row.addWidget(button, 1)' in PAGES and 'panel_layout.addLayout(cards_row)' in PAGES
      and 'panel_layout.addWidget(stack, 0)' in PAGES
      and 'page_layout.addWidget(section_widget, 0, Qt.AlignTop)' in PAGES,
      "After selecting a card, its options surface is rendered immediately underneath")

# All existing control groups and BIOS/performance routing remain present.
for token in (
    'genesis_video_form = QFormLayout(self.genesis_video_box)',
    'bsnes_video_form = QFormLayout(self.bsnes_video_box)',
    'nestopia_video_form.addRow(self.nestopia_palette_label, palette_field)',
    'mgba_video_form.addRow(self.mgba_color_correction_label, self.mgba_color_correction)',
    'genesis_audio_form.addRow(self.audio_fm_psg_balance_label, self.audio_fm_psg_balance)',
    'bsnes_audio_form.addRow(self.bsnes_dsp_cubic)',
    'nestopia_audio_form.addRow(self.nestopia_audio_filter)',
    'mgba_audio_form.addRow(self.mgba_audio_low_pass_filter)',
    'genesis_system_form.addRow(self.genesis_system_bram_label, self.genesis_system_bram)',
    ' _bsnes_percent_combo("bsnes_cpu_overclock"'.strip(),
    'nestopia_system_form.addRow(self.nestopia_fds_auto_insert)',
    'mgba_system_form.addRow(self.mgba_frameskip_label, self.mgba_frameskip)',
):
    check(token in PAGES, f"Existing core control remains in its original group: {token.split('(')[0]}")

# Core cards are a preference editor. Launch Engine/System must not lock out
# settings for the other cores; runtime routing still decides which values apply.
availability_body = PANEL.split("def _update_nestopia_controls(self):", 1)[1].split("def _update_genesis_audio_controls", 1)[0]
check('self._core_settings_selected' not in availability_body or 'self._sync_core_settings_cards()' in availability_body,
      "Core-panel refresh remains independent from the launch engine")
check('setEnabled(genesis_enabled)' not in availability_body
      and 'setEnabled(bsnes_enabled)' not in availability_body
      and 'setEnabled(nestopia_enabled)' not in availability_body
      and 'setEnabled(mgba_enabled)' not in availability_body,
      "Engine/System no longer grays out saved settings for other core profiles")
check('self._update_mgba_controls()' in availability_body,
      "mGBA-specific dependent controls remain governed by their own options")
check('self._gamepad_widgets_cache.pop(tab_index, None)' in PANEL
      and 'self._gamepad_visible_chain_ids.pop(tab_index, None)' in PANEL,
      "Changing cards still invalidates stale gamepad navigation chains")

failed = [message for ok, message in checks if not ok]
print(f"\nRESULT: {len(checks) - len(failed)}/{len(checks)} passed; {len(failed)} failed")
raise SystemExit(1 if failed else 0)
