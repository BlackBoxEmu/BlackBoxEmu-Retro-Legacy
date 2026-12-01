#!/usr/bin/env python3
"""Guard the two BSNES-only compact sliders against global UI regressions."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent.parent
PAGES = (ROOT / "gui" / "settings_pages.py").read_text(encoding="utf-8")
STYLES = (ROOT / "gui" / "style_settings.py").read_text(encoding="utf-8")
WIDGETS = (ROOT / "gui" / "settings_widgets.py").read_text(encoding="utf-8")


def check(condition, message):
    if not condition:
        raise AssertionError(message)


# Exactly these two BSNES controls receive named native QSliders and 12px height.
for attr, object_name in (
    ("bsnes_luminance", "BsnesLuminanceSlider"),
    ("bsnes_saturation", "BsnesSaturationSlider"),
):
    block = re.search(
        rf"self\.{attr}\s*=\s*CoreOptionSlider\([^\n]+\)\n(?P<next>[^\n]+\n[^\n]+)",
        PAGES,
    )
    check(block is not None, f"{attr}: CoreOptionSlider construction not found")
    text = block.group(0)
    check(f'setObjectName("{object_name}")' in text, f"{attr}: missing dedicated object name")
    check("._slider.setFixedHeight(12)" in text, f"{attr}: inner slider must be 12px")

# The QSS block must target the two named sliders only, without generic QSlider rules.
marker = "# ===== BSNES-ONLY COMPACT PERCENTAGE SLIDERS ====="
check(marker in STYLES, "BSNES-only QSS block missing")
block = STYLES.split(marker, 1)[1].split("def _make_settings_page_qss", 1)[0]
ids = set(re.findall(r"QSlider#([A-Za-z_][A-Za-z0-9_]*)", block))
check(ids == {"BsnesLuminanceSlider", "BsnesSaturationSlider"}, f"Unexpected QSlider targets: {ids}")
check("#VideoSettingsPage QSlider {" not in block, "Generic Video QSlider rule was added")
check("#AudioSettingsPage" not in block, "Audio page must not be modified by the BSNES block")
check("min-height: 12px" in block and "max-height: 12px" in block, "12px slider height missing")
check("height: 4px" in block, "4px track missing")
check("width: 12px" in block and "height: 12px" in block, "12px round handle dimensions missing")
check("border: none" in block and "border-radius: 6px" in block, "Borderless round handle styling missing")
for color in ("TEAL", "GRAPHITE", "STEEL_AQUA"):
    check(f'[bbTheme="{color}"]' in block, f"Palette {color} missing")

check('BSNES_COMPACT_SLIDERS_QSS' in STYLES, "Dedicated bsnes-only slider stylesheet is missing")
for attr in ("bsnes_luminance", "bsnes_saturation"):
    check(f"self.{attr}._slider.setStyleSheet(BSNES_COMPACT_SLIDERS_QSS)" in PAGES,
          f"{attr}: local compact stylesheet is not attached to its slider")
theme_refresh = (ROOT / "gui" / "main_window_styles.py").read_text(encoding="utf-8")
check('surface.objectName() == "BsnesAdvancedVideoSection"' in theme_refresh
      and 'slider_names = {"BsnesLuminanceSlider", "BsnesSaturationSlider"}' in theme_refresh
      and 'child.setProperty("bbTheme", self.current_theme)' in theme_refresh,
      "The two local sliders refresh their palette when the user switches themes")

# Do not modify the shared wrapper implementation: all other CoreOptionSliders stay as before.
check("class CoreOptionSlider(QWidget):" in WIDGETS, "CoreOptionSlider implementation unexpectedly changed")
check('self._slider.setObjectName("CoreOptionDiscreteSlider")' in WIDGETS,
      "Shared CoreOptionSlider base object name changed")
check("self._slider.setFixedHeight(12)" not in WIDGETS,
      "A global fixed height was added to every CoreOptionSlider")

# Existing audio controls and their own 12px dimensions remain separate and intact.
check("self.volume.setFixedHeight(12)" in PAGES, "Audio volume slider geometry changed")
check("self.audio_stereo_separation.setFixedHeight(12)" in PAGES,
      "Audio stereo separation geometry changed")
check("#AudioSettingsPage QSlider {" in STYLES, "Existing audio slider stylesheet missing")

print("BSNES compact slider isolation: PASS")
print("Only bsnes Luminance/Saturation are styled; audio and shared CoreOptionSlider remain unchanged.")
