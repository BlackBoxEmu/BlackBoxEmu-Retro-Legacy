#!/usr/bin/env python3
"""Focused regression checks for FDS BIOS preflight and Genesis VDP UI removal."""
from pathlib import Path
import ast
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from gui.bridge import BlackBoxBridge


class FdsBiosPreflightTests(unittest.TestCase):
    def test_fds_bios_stage_check_requires_current_staged_disksys_rom(self):
        with tempfile.TemporaryDirectory(prefix="bbemu-fds-bios-") as tmp:
            stage = Path(tmp) / "stage"
            stage.mkdir()
            bridge = BlackBoxBridge.__new__(BlackBoxBridge)
            bridge._bios_system_stage_dir = str(stage)
            bridge._fds_bios_staged = False
            self.assertFalse(bridge._has_staged_fds_bios())
            (stage / "disksys.rom").write_bytes(b"FDS BIOS")
            bridge._fds_bios_staged = True
            self.assertTrue(bridge._has_staged_fds_bios())
            bridge._fds_bios_staged = False
            self.assertFalse(bridge._has_staged_fds_bios())
            bridge._fds_bios_staged = True
            (stage / "disksys.rom").unlink()
            self.assertFalse(bridge._has_staged_fds_bios())

    def test_fds_missing_bios_is_blocked_before_core_switch_and_has_specific_status(self):
        source = (ROOT / "gui" / "bridge.py").read_text(encoding="utf-8-sig")
        tree = ast.parse(source)
        bridge_class = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "BlackBoxBridge")
        load_rom = next(n for n in bridge_class.body if isinstance(n, ast.FunctionDef) and n.name == "load_rom")
        body = ast.get_source_segment(source, load_rom)
        check_pos = body.index('if requested_engine == "nestopia" and ext == ".fds":')
        switch_pos = body.index('if requested_engine in ENGINE_CORE_FILES and not self._ensure_supported_core(requested_engine):')
        self.assertLess(check_pos, switch_pos)
        self.assertIn('self.last_load_status = "fds_bios_missing"', body)
        self.assertIn('"disksys.rom"', source)

    def test_missing_fds_bios_has_localized_library_and_restart_message(self):
        controller = (ROOT / "gui" / "main_window_library_controller.py").read_text(encoding="utf-8-sig")
        main = (ROOT / "gui" / "main_window.py").read_text(encoding="utf-8-sig")
        for source in (controller, main):
            self.assertIn('"fds_bios_missing"', source)
            self.assertIn('"Для запуска FDS добавьте BIOS disksys.rom в папку bios."', source)
            self.assertIn('"To launch FDS, add the disksys.rom BIOS to the bios folder."', source)

    def test_genesis_vdp_frequency_is_not_exposed_or_staged(self):
        sources = [
            ROOT / "gui" / "settings_pages.py", ROOT / "gui" / "settings_panel.py",
            ROOT / "gui" / "settings_store.py", ROOT / "gui" / "bridge.py",
            ROOT / "gui" / "main_window_video.py", ROOT / "config" / "settings.json",
            ROOT / "config" / "libretro_contracts.json",
        ]
        for path in sources:
            with self.subTest(path=path.name):
                self.assertNotIn("genesis_vdp_mode", path.read_text(encoding="utf-8-sig"))
                self.assertNotIn("genesis_plus_gx_vdp_mode", path.read_text(encoding="utf-8-sig"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
