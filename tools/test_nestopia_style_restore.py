#!/usr/bin/env python3
"""Static UI regression checks for the V1.1.4 inline Nestopia options/style."""
from pathlib import Path

from source_helpers import read_settings_source, read_styles_source
import ast
import copy
import sys

from source_helpers import read_main_window_source

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core_catalog import SYSTEMS, canonical_engine
PANEL = read_settings_source(ROOT, encoding="utf-8")
STYLES = read_styles_source(ROOT, encoding="utf-8")
MAIN = read_main_window_source(ROOT, encoding="utf-8")
checks = []

def check(ok: bool, label: str) -> None:
    checks.append((ok, label))
    print(f"[{'PASS' if ok else 'FAIL'}] {label}")

def run_core_availability_scenarios():
    """Engine/System still resolves the launch core without locking other saved profiles."""
    tree = ast.parse(PANEL)
    settings_class = next(
        node for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "SettingsPanel"
    )
    methods = [
        copy.deepcopy(node) for node in settings_class.body
        if isinstance(node, ast.FunctionDef)
        and node.name in ("_settings_target_engine", "_update_nestopia_controls")
    ]
    assert len(methods) == 2
    harness_node = ast.ClassDef(
        name="AvailabilityHarness", bases=[], keywords=[], body=methods, decorator_list=[]
    )
    module = ast.fix_missing_locations(ast.Module(body=[harness_node], type_ignores=[]))
    namespace = {"SYSTEMS": SYSTEMS, "canonical_engine": canonical_engine}
    exec(compile(module, "<settings-availability-methods>", "exec"), namespace)
    BaseHarness = namespace["AvailabilityHarness"]

    class FakeControl:
        def __init__(self):
            self.enabled = True
            self.value = 37
        def setEnabled(self, enabled):
            self.enabled = bool(enabled)

    class FakeCombo:
        def currentIndex(self):
            return 0

    class Harness(BaseHarness):
        def __init__(self, engine, system, active):
            self.selected_engine = engine
            self.selected_system = system
            self._active_core_context = active
            self.engine_combo = FakeCombo()
            self.system_combo = FakeCombo()
            self._fake_controls = {}
        def _engine_storage_by_index(self, _index):
            return self.selected_engine
        def _system_storage_by_index(self, _index):
            return self.selected_system
        def _update_mgba_controls(self):
            return None
        def _sync_core_settings_cards(self, target_engine=None):
            return None
        def __getattr__(self, name):
            controls = self.__dict__.setdefault("_fake_controls", {})
            if name not in controls:
                controls[name] = FakeControl()
            return controls[name]

    system_for = {
        canonical_engine(spec.engine): spec.key
        for spec in SYSTEMS
        if canonical_engine(spec.engine) in ("genesis", "bsnes", "nestopia")
    }
    scenarios = []
    cases = (
        ("genesis", "auto", "bsnes", "genesis"),
        ("auto", system_for["bsnes"], "genesis", "bsnes"),
        ("auto", system_for["nestopia"], "bsnes", "nestopia"),
        ("auto", "auto", "genesis", "genesis"),
        ("auto", "auto", None, None),
    )
    core_controls = (
        "genesis_audio_box", "genesis_video_box", "bsnes_video_box", "bsnes_audio_box",
        "nestopia_video_box", "nestopia_audio_box", "nestopia_system_box",
        "mgba_video_box", "mgba_audio_box", "mgba_system_box",
    )
    for engine, system, active, expected_target in cases:
        test = Harness(engine, system, active)
        actual_target = test._settings_target_engine()
        before = {name: getattr(test, name).value for name in core_controls}
        test._update_nestopia_controls()
        scenarios.append(actual_target == expected_target)
        scenarios.append(all(getattr(test, name).enabled for name in core_controls))
        scenarios.append(all(getattr(test, name).value == before[name] for name in core_controls))
    return all(scenarios), len(scenarios)


def main() -> int:
    pages = {
        "Video": ("VideoSettingsPage", "VideoSettingsScroll", "VideoSettingsContent"),
        "Audio": ("AudioSettingsPage", "AudioSettingsScroll", "AudioSettingsContent"),
        "Systems": ("SystemsSettingsPage", "SystemsSettingsScroll", "SystemsSettingsContent"),
    }
    for page, (page_id, scroll_id, content_id) in pages.items():
        check(f'page.setObjectName("{page_id}")' in PANEL, f"{page}: page objectName preserved")
        check(f'scroll.setObjectName("{scroll_id}")' in PANEL, f"{page}: scroll objectName preserved")
        check(f'content.setObjectName("{content_id}")' in PANEL, f"{page}: content objectName preserved")
        check(f"#{page_id} #{scroll_id} QScrollBar:vertical" in STYLES, f"{page}: rounded scrollbar selector targets actual page")

    check("width: 7px;" in STYLES and "min-width: 7px;" in STYLES and "max-width: 7px;" in STYLES,
          "Scrollbar keeps the established 7px geometry")
    check("min-height: 44px;" in STYLES and "border-radius: 3px;" in STYLES,
          "Scrollbar thumb keeps rounded 44px minimum geometry")
    check(PANEL.count("content_lay.setContentsMargins(0, 0, 7, 2)") >= 3
          and "content_lay.setContentsMargins(2, 2, 7, 2)" in PANEL,
          "Settings scrollbar gutter is balanced across Video/Audio/Controls/Systems")
    check("background: transparent;" in STYLES and "#SystemsSettingsPage #SystemsSettingsContent" in STYLES,
          "Scroll content / viewport remain transparent")
    for theme in ("TEAL", "GRAPHITE", "STEEL_AQUA"):
        check(f'QWidget[bbTheme="{theme}"] #SystemsSettingsPage #SystemsSettingsScroll QScrollBar::handle:vertical' in STYLES,
              f"{theme}: systems scrollbar keeps theme-specific colors")

    for old_box in ("NestopiaVideoOptionsBox", "NestopiaAudioOptionsBox", "NestopiaSystemOptionsBox"):
        check(old_box not in PANEL and old_box not in STYLES, f"{old_box}: separate titled card fully removed")
    check('self.nestopia_audio_box = QWidget()' in PANEL and 'NestopiaCoreAudioInline' in PANEL,
          "Nestopia audio channels remain inline without a new titled card")
    check('self.genesis_audio_box = QWidget()' in PANEL and 'GenesisCoreAudioInline' in PANEL,
          "Genesis advanced mixer is transparent inline content, not a filled group card")
    check('self.genesis_audio_section, self.genesis_audio_title, self.genesis_audio_category = self._make_core_settings_surface(' in PANEL
          and 'self.nestopia_audio_section, self.nestopia_audio_title, self.nestopia_audio_category = self._make_core_settings_surface(' in PANEL,
          "Genesis and Nestopia audio options use direct non-collapsible core surfaces")
    check('surface.setProperty("coreSettingsOptionsSurface", True)' in PANEL
          and 'surface_layout.addWidget(content_widget, 0, Qt.AlignTop)' in PANEL,
          "Selected core options render directly inside the theme-filled surface")
    check('self._make_collapsible_advanced_section(' in PANEL and 'content_widget.setVisible(bool(expanded))' in PANEL,
          "The independent Paths subsection retains its existing disclosure behavior")
    check('#AudioSettingsPage QPushButton#AdvancedSettingsDisclosure' in STYLES
          and 'font-size: 12px; font-weight: 600;' in STYLES,
          "Foldout headers use unified settings typography and transparent styling")
    foldout_styles = STYLES.split('#AudioSettingsPage QPushButton#AdvancedSettingsDisclosure {', 1)[1].split('/* ===== AUDIO CURSOR GEOMETRY', 1)[0]
    check('button.setMinimumHeight(34)' in (ROOT / "gui" / "settings_pages.py").read_text(encoding="utf-8")
          and 'button.setMaximumHeight(38)' in (ROOT / "gui" / "settings_pages.py").read_text(encoding="utf-8"),
          "All four core selection cards use the compact 50%-reduced height")
    shared_foldout_styles = STYLES.split('CORE_SETTINGS_FOLDOUT_QSS = r"""', 1)[1]
    check('border: 1px solid rgba(0, 242, 254, 155);' in shared_foldout_styles
          and 'border: 1px solid rgba(10, 132, 255, 160);' in shared_foldout_styles
          and 'border: 1px solid rgba(86, 196, 220, 165);' in shared_foldout_styles
          and 'min-height: 22px; max-height: 22px;' in shared_foldout_styles,
          "all core foldout headers use the same compact 1px theme accent and 22px geometry")
    check('self._value_label.setStyleSheet("color: #FFFFFF; background: transparent;")' in PANEL,
          "Core-option percentage values are explicitly white in both sections")
    for name in ("nestopia_palette_note", "nestopia_audio_filter_note", "nestopia_dmc_pop_note", "nestopia_fds_auto_note", "nestopia_fds_format_note"):
        check(f"self.{name} = self._make_nestopia_note" in PANEL, f"{name}: small core note is present")
    check('font-size: 10px; color: #A7B7C2; font-weight: normal;' in PANEL,
          "Nestopia notes use compact secondary typography")
    check('self.bsnes_no_sprite_limit.setObjectName("NoSpriteLimitToggle")' in PANEL
          and 'Отключить лимит спрайтов (если поддерживается ядром)' in PANEL,
          "Existing shared sprite-limit control retained and extended to supported cores")
    check('self.bridge.set_system_options' in MAIN and '{"system_region": data.get("system_region", "auto")}' in MAIN,
          "Only one shared saved region preference is sent to the bridge")
    check('"nestopia_system_region": data.get' not in MAIN and '"nestopia_favored_system": data.get' not in MAIN,
          "Removed separate Nestopia region/favored-system UI bindings")
    check('"famicom"' in (ROOT / "core_catalog.py").read_text(encoding="utf-8") and '"dendy"' in (ROOT / "core_catalog.py").read_text(encoding="utf-8"),
          "Famicom and Dendy remain in the shared selector")
    check("bsnes continues to detect region from the game" in PANEL,
          "UI explains bsnes DLL region-override limitation")

    check('def _settings_target_engine(self):' in PANEL and 'canonical_engine(selected_spec.engine)' in PANEL,
          "Selected Engine/System resolves to the proper core for control availability")
    check('active_engine = getattr(self, "_active_core_context", None)' in PANEL,
          "Auto/Auto mode still resolves the active core without locking saved preference panels")
    availability_body = PANEL.split("def _update_nestopia_controls(self):", 1)[1].split("def _update_genesis_audio_controls", 1)[0]
    check('setEnabled(genesis_enabled)' not in availability_body,
          "Genesis video/audio options remain editable as a saved core profile")
    check('setEnabled(bsnes_enabled)' not in availability_body,
          "bsnes video/audio options remain editable as a saved core profile")
    check('setEnabled(nestopia_enabled)' not in availability_body
          and 'setEnabled(mgba_enabled)' not in availability_body,
          "Nestopia/mGBA options remain editable as saved core profiles")
    check('self._gamepad_widgets_cache.clear()' in PANEL and 'AdvancedSettingsDisclosure' in PANEL,
          "Remaining Paths disclosure changes refresh gamepad focus/navigation cache")
    check('all(hasattr(self, name) for name in ("video_page", "audio_page", "controls_page", "systems_page"))' in PANEL,
          "Foldout construction cannot refresh gamepad focus before all pages exist")
    availability_ok, availability_count = run_core_availability_scenarios()
    check(availability_ok,
          f"Actual availability methods pass {availability_count} Engine/System/core-state scenarios without mutating setting values")

    failed = [label for ok, label in checks if not ok]
    print(f"\nRESULT: {len(checks) - len(failed)}/{len(checks)} passed; {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
