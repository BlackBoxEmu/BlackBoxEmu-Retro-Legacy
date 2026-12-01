#!/usr/bin/env python3
"""Offline regression tests for core routing and portable path policy."""
from pathlib import Path
import hashlib, json, os, sys, unittest
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import core_catalog as cc
import main as app_entry
from gui.bios_catalog import scan_bios_folder, format_bios_summary

class CoreCatalogTests(unittest.TestCase):
    def test_nestopia_content_routes(self):
        for ext in (".nes", ".fds", ".unf", ".unif", ".nsf"):
            with self.subTest(ext=ext):
                self.assertEqual(cc.engine_for_path("game" + ext), "nestopia")
                self.assertTrue(cc.engine_supports_path("nestopia", "game" + ext))
    def test_existing_routes_unchanged(self):
        self.assertEqual(cc.engine_for_path("game.sfc"), "bsnes")
        self.assertEqual(cc.engine_for_path("game.smc"), "bsnes")
        self.assertEqual(cc.engine_for_path("game.chd"), "genesis")
        self.assertEqual(cc.engine_for_path("game.cue"), "genesis")
        self.assertEqual(cc.engine_for_path("game.bin"), "genesis")
    def test_archive_badges_follow_default_rom_member_core(self):
        self.assertEqual(cc.engine_for_archive_members(["Sonic 2.bin", "readme.txt"]), "genesis")
        self.assertEqual(cc.engine_for_archive_members(["manual.txt", "Super Mario.sfc"]), "bsnes")
        self.assertEqual(cc.engine_for_archive_members(["folder/game.nes", "cover.png"]), "nestopia")
        # The archive-selection policy prefers a CD descriptor just like launch extraction.
        self.assertEqual(cc.engine_for_archive_members(["game.sfc", "Sega CD/game.cue", "Sega CD/game.bin"]), "genesis")
        self.assertIsNone(cc.engine_for_archive_members(["readme.txt", "cover.png"]))

    def test_mgba_routes_gb_gbc_gba_and_archive_cards(self):
        for path, system in (("Pokemon.gb", "game boy"),
                             ("Pokemon.gbc", "game boy color"),
                             ("Pokemon.gba", "game boy advance")):
            with self.subTest(path=path):
                self.assertEqual(cc.engine_for_path(path), "mgba")
                self.assertEqual(cc.system_for_path(path), system)
                self.assertTrue(cc.engine_supports_path("mgba", path))
        self.assertEqual(cc.engine_for_archive_members(["manual.txt", "folder/Title.gba"]), "mgba")
        self.assertEqual(cc.system_for_archive_members(["manual.txt", "folder/Title.gba"]), "game boy advance")
        # A manually selected SGB subsystem remains an explicit bsnes route.
        self.assertEqual(cc.engine_for_path("Title.gb", selected_system="super game boy"), "bsnes")
        self.assertEqual(cc.engine_for_path("Title.gbc", selected_system="super game boy"), "bsnes")

    def test_library_system_badges_distinguish_supported_console_families(self):
        expected = {
            "Sonic.gen": "mega drive / genesis",
            "Phantasy Star.sms": "master system",
            "Sonic.gg": "game gear",
            "F-16.sg": "sg-1000",
            "Learning Fun.68k": "pico",
            "Sonic.sms": "master system",  # The extension alone cannot distinguish SMS from Mark III.
            "Mark III/Sonic.sms": "mark-III",
            "MarkIII/Bubble Bobble.bin": "mark-III",
            "Sonic CD.cue": "sega cd",
            "Super Mario.sfc": "snes / super famicom",
            "Game Boy game.gb": "game boy",
            "Game Boy Color game.gbc": "game boy color",
            "Game Boy Advance game.gba": "game boy advance",
            "BS-X.bs": "bs-x satellaview",
            "Sufami.st": "sufami turbo",
            "Metroid.nes": "nes / famicom",
            "Disk System.fds": "famicom disk system",
            "Music.nsf": "nsf music",
        }
        for path, system in expected.items():
            with self.subTest(path=path):
                self.assertEqual(cc.system_for_path(path), system)
        self.assertEqual(
            cc.system_for_archive_members(["cart.sfc", "Sega CD/Game.cue", "Sega CD/Track.bin"]),
            "sega cd",
        )
        self.assertEqual(cc.system_for_archive_members(["manual.txt", "folder/game.fds"]), "famicom disk system")
        self.assertIsNone(cc.system_for_archive_members(["readme.txt", "cover.png"]))
    def test_engine_menu_and_system_catalog(self):
        self.assertEqual(cc.engine_display_items("EN"), ["Automatic", "Genesis Plus GX", "bsnes", "Nestopia", "mGBA"])
        self.assertEqual(cc.engine_for_system("nes / famicom"), "nestopia")
        self.assertEqual(cc.engine_for_system("famicom disk system"), "nestopia")
        self.assertEqual(cc.engine_for_system("nsf music"), "nestopia")
        self.assertEqual(cc.engine_for_system("pico"), "genesis")
        self.assertEqual(cc.engine_for_path("Learning Fun.68k"), "genesis")
        self.assertEqual(cc.canonical_system("PICO"), "pico")
        self.assertIn("pico", {spec.key for spec in cc.system_specs_for_engine("genesis")})
        self.assertEqual(cc.system_for_archive_members(["Sega PICO/Learning Fun.68k"]), "pico")
        contract = json.loads((ROOT / "config/libretro_contracts.json").read_text(encoding="utf-8"))
        genesis = contract["cores"]["genesis"]
        self.assertIn("Sega PICO", genesis["supported_systems"])
        self.assertIn("Sega 32X", genesis["unsupported_systems"])

    def test_system_keys_with_roman_numerals_are_case_insensitive(self):
        # The Settings combo stores spec.key, not its translated label. These
        # keys must not silently become Auto merely because they contain II/III.
        self.assertEqual(cc.canonical_system("master system II"), "master system II")
        self.assertEqual(cc.canonical_system("MASTER SYSTEM II"), "master system II")
        self.assertEqual(cc.canonical_system("mark-III"), "mark-III")
        self.assertEqual(cc.canonical_system("MARK-iii"), "mark-III")
        self.assertEqual(cc.engine_for_system("mark-III"), "genesis")
    def test_fds_bios_catalog(self):
        import tempfile
        with tempfile.TemporaryDirectory(prefix=".bb_test_", dir=ROOT) as tmp:
            bios = Path(tmp) / "DISKSYS.ROM"
            bios.write_bytes(b"test")
            found = scan_bios_folder(tmp)
            self.assertEqual(found["nes_fds"], ["disksys.rom"])
            self.assertIn("Famicom Disk System 1", format_bios_summary(found, "EN"))
    @unittest.skipIf(os.environ.get("BLACKBOX_SOURCE_ONLY", "").strip() == "1", "core DLLs are intentionally not delivered in the source repository")
    def test_core_manifest_matches_delivered_dll(self):
        manifest=json.loads((ROOT / "config/core_manifest.json").read_text(encoding="utf-8"))
        item=manifest["nestopia"]
        self.assertEqual(item["upstream_license"], "GPL-2.0-or-later")
        self.assertEqual(set(item["supported_extensions"]), {".nes", ".fds", ".unf", ".unif", ".nsf"})
        raw=(ROOT / "cores" / item["file"]).read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), item["sha256"])
        self.assertTrue(raw.startswith(b"MZ"))
    def test_legacy_generated_logs_are_removed_without_deleting_user_files(self):
        import tempfile
        with tempfile.TemporaryDirectory(prefix="BlackBoxEmu-log-cleanup-") as tmp:
            root = Path(tmp)
            log_dir = root / "logs"
            log_dir.mkdir()
            (log_dir / "blackboxemu.log").write_text("old runtime log", encoding="utf-8")
            (log_dir / "build_2026-10-12.log").write_text("old build log", encoding="utf-8")
            user_file = log_dir / "my-notes.txt"
            user_file.write_text("keep", encoding="utf-8")
            app_entry._cleanup_legacy_log_folder(root)
            self.assertFalse((log_dir / "blackboxemu.log").exists())
            self.assertFalse((log_dir / "build_2026-10-12.log").exists())
            self.assertEqual(user_file.read_text(encoding="utf-8"), "keep")
            self.assertTrue(log_dir.exists())

    def test_normal_runtime_has_no_persistent_logs_and_hides_staging(self):
        main_source=(ROOT / "main.py").read_text(encoding="utf-8")
        bridge_source=(ROOT / "gui" / "bridge.py").read_text(encoding="utf-8")
        self.assertNotIn("RotatingFileHandler", main_source)
        self.assertNotIn("log_dir.mkdir", main_source)
        self.assertIn('".bb_runtime"', bridge_source)
        self.assertIn("_remove_empty_runtime_temp_dir", bridge_source)
        self.assertIn("_hide_legacy_runtime_dir", bridge_source)

    def test_build_is_project_local_onefile(self):
        bat=(ROOT / "build_blackbox_exe.bat").read_text(encoding="ascii").lower()
        spec=(ROOT / "build_blackbox_exe.spec").read_text(encoding="utf-8")
        self.assertIn("build\\temp", bat)
        self.assertIn("dist\\blackboxemu.exe", bat)
        self.assertNotIn("runtime_tmp", bat)
        self.assertNotIn('set "log_dir=%cd%\\logs"', bat)
        self.assertNotIn("dist\\blackboxemu\\blackboxemu.exe", bat)
        self.assertNotIn("COLLECT(", spec)
        self.assertIn("a.binaries, a.datas", spec)
        self.assertIn("core_manifest.json", spec)
        self.assertNotIn("controller_layout_lock.json", spec)
        self.assertNotIn("libretro_contracts.json", spec)
        self.assertNotIn("exclude_binaries=True", spec)
        self.assertNotIn("%LOCALAPPDATA%", bat)
        self.assertNotIn("%APPDATA%", bat)
        self.assertNotIn("%TEMP%\\BlackBoxEmuBuild", bat)
        self.assertIn('set "log_dir=%cd%\\build\\logs"', bat)
        self.assertIn(":unsafe_project_paths", bat)
        self.assertIn("onefile exe build", bat)
        self.assertNotIn("call build_bridge.bat", bat)

if __name__ == "__main__":
    unittest.main(verbosity=2)
