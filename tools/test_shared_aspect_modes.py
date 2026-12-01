#!/usr/bin/env python3
"""Regression checks for the four added shared presentation aspect modes."""
from __future__ import annotations

import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VIDEO_PATH = ROOT / "gui" / "video_widgets.py"


class DummyRect:
    def __init__(self, x: int, y: int, width: int, height: int):
        self._x, self._y, self._width, self._height = x, y, width, height

    def left(self): return self._x
    def top(self): return self._y
    def width(self): return self._width
    def height(self): return self._height


def load_aspect_helpers():
    tree = ast.parse(VIDEO_PATH.read_text(encoding="utf-8"), filename=str(VIDEO_PATH))
    names = {
        "_fit_rect_to_aspect",
        "_aspect_ratio_for_mode",
        "_fit_rect_to_aspect_scaled",
    }
    nodes = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
    found = {node.name for node in nodes}
    if found != names:
        raise AssertionError(f"Missing aspect helpers: {sorted(names - found)}")
    namespace = {"QRect": DummyRect, "_FIXED_ASPECT_RATIOS": {"10:9": 10.0 / 9.0, "3:2": 3.0 / 2.0, "16:10": 16.0 / 10.0}}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(VIDEO_PATH), "exec"), namespace)
    return namespace


class SharedAspectModeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.helpers = load_aspect_helpers()

    def test_fixed_aspect_ratios(self):
        ratio_for = self.helpers["_aspect_ratio_for_mode"]
        self.assertAlmostEqual(ratio_for("10:9", 240, 160), 10 / 9)
        self.assertAlmostEqual(ratio_for("3:2", 160, 144), 3 / 2)
        self.assertAlmostEqual(ratio_for("16:10", 256, 224), 16 / 10)

    def test_one_to_one_par_uses_actual_framebuffer_geometry(self):
        ratio_for = self.helpers["_aspect_ratio_for_mode"]
        self.assertAlmostEqual(ratio_for("1:1 PAR", 240, 160), 3 / 2)
        self.assertAlmostEqual(ratio_for("1:1 PAR", 160, 144), 10 / 9)
        self.assertAlmostEqual(ratio_for("1:1 PAR", 256, 240), 256 / 240)

    def test_auto_scale_fills_centered_target_aspect(self):
        fit = self.helpers["_fit_rect_to_aspect_scaled"]
        cases = (
            (10 / 9, (360, 0, 1200, 1080)),
            (3 / 2, (150, 0, 1620, 1080)),
            (16 / 10, (96, 0, 1728, 1080)),
        )
        for ratio, expected in cases:
            with self.subTest(ratio=ratio):
                rect = fit(DummyRect(0, 0, 1920, 1080), ratio, 240, 160, None)
                self.assertEqual(
                    (rect.left(), rect.top(), rect.width(), rect.height()), expected
                )

    def test_explicit_scale_is_honored_and_clipped_to_viewport(self):
        fit = self.helpers["_fit_rect_to_aspect_scaled"]
        rect = fit(DummyRect(0, 0, 800, 600), 3 / 2, 240, 160, 2)
        self.assertEqual((rect.left(), rect.top(), rect.width(), rect.height()), (160, 140, 480, 320))

        clipped = fit(DummyRect(0, 0, 320, 180), 3 / 2, 240, 160, 2)
        self.assertEqual((clipped.left(), clipped.top(), clipped.width(), clipped.height()), (25, 0, 270, 180))

    def test_both_renderers_route_all_new_modes_through_shared_geometry(self):
        source = VIDEO_PATH.read_text(encoding="utf-8")
        branch = 'self.aspect_mode in ("1:1 PAR", "10:9", "3:2", "16:10")'
        self.assertEqual(source.count(branch), 2)
        self.assertEqual(source.count("_fit_rect_to_aspect_scaled("), 3)

    def test_settings_offer_ordered_options_in_both_languages_and_persist_them(self):
        pages = (ROOT / "gui" / "settings_pages.py").read_text(encoding="utf-8")
        panel = (ROOT / "gui" / "settings_panel.py").read_text(encoding="utf-8")
        store = (ROOT / "gui" / "settings_store.py").read_text(encoding="utf-8")
        ordered = '["Исходное", "1:1 PAR", "3:2", "4:3", "10:9", "16:9 Растянуть", "16:9 Сохранить пропорции", "16:10"]'
        self.assertIn(f"self.aspect.addItems({ordered})", pages)
        self.assertIn(ordered, panel)
        self.assertIn('["Native", "1:1 PAR", "3:2", "4:3", "10:9", "16:9 Stretch", "16:9 Keep Aspect", "16:10"]', panel)
        for option in ("1:1 PAR", "10:9", "3:2", "16:10"):
            self.assertIn(f'"{option}"', store)
        # Reordering must not change the selected aspect when RU/EN labels rebuild.
        self.assertIn('aspect_choice = {', panel)
        self.assertIn('selected_index = texts.index(localized_aspect_choice)', panel)


if __name__ == "__main__":
    unittest.main(verbosity=2)
