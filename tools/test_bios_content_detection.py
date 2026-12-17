#!/usr/bin/env python3
"""BIOS content discovery, Unicode filenames and compact UI status regressions."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gui.bios_catalog import (
    BIOS_CONTENT_MD5_ALIASES, FDS_BIOS_MD5, FDS_BIOS_SIZE,
    MGBA_BIOS_MD5, MGBA_BIOS_SIZES, classify_sega_cd_bios_region,
    detect_known_bios_aliases, detect_mgba_bios_family,
    format_bios_summary, normalize_bios_name, scan_bios_folder,
)


class _KnownDigest:
    def __init__(self, value: str):
        self.value = value

    def update(self, _chunk):
        pass

    def hexdigest(self):
        return self.value


class BiosContentDetectionTests(unittest.TestCase):
    def test_sega_cd_classifier_uses_catalog_md5_sha1_and_text_markers(self):
        self.assertEqual(classify_sega_cd_bios_region(md5_hex="278a9397d192149e84e820ac621a8edd"), "J")
        self.assertEqual(classify_sega_cd_bios_region(sha1_hex="0cba6b33b306a293471d3697cf30f2a4d20673eb"), "E")
        self.assertEqual(classify_sega_cd_bios_region(head_bytes=b"EXCLUSIVE USE IN JAPAN NTSC-COMPATIBLE"), "J")

    def test_sega_cd_bios_is_detected_by_content_under_arbitrary_name(self):
        with tempfile.TemporaryDirectory(prefix="bbe-sega-cd-bios-") as temp:
            source = Path(temp) / "БИОС номер 7.bin"
            original = b"x" * (128 * 1024)
            source.write_bytes(original)
            with patch("gui.bios_catalog.hashlib.sha1", return_value=_KnownDigest(
                "4846f448160059a7da0215a5df12ca160f26dd69"
            )):
                found = scan_bios_folder(temp)
            self.assertEqual(found["sega_cd"], [source.name])
            self.assertEqual(source.read_bytes(), original)

    def test_fds_bios_is_detected_by_content_under_numeric_name(self):
        with tempfile.TemporaryDirectory(prefix="bbe-fds-bios-") as temp:
            source = Path(temp) / "001.rom"
            original = b"x" * FDS_BIOS_SIZE
            source.write_bytes(original)
            with patch("gui.bios_catalog.hashlib.md5", return_value=_KnownDigest(FDS_BIOS_MD5)):
                found = scan_bios_folder(temp)
            self.assertEqual(found["nes_fds"], [source.name])
            self.assertEqual(source.read_bytes(), original)

    def test_genesis_firmware_is_detected_by_content_under_cyrillic_filename(self):
        with tempfile.TemporaryDirectory(prefix="bbe-genesis-bios-") as temp:
            source = Path(temp) / "Биос Мегадрайв 2.bin"
            source.write_bytes(b"x" * 2048)
            with patch("gui.bios_catalog.hashlib.md5", return_value=_KnownDigest(
                "45e298905a08f9cfb38fd504cd6dbc84"
            )):
                found = scan_bios_folder(temp)
                aliases = detect_known_bios_aliases(source)
            self.assertEqual(found["sega_system"], [source.name])
            self.assertIn("bios_MD.bin", aliases)

    def test_bsnes_sufami_firmware_is_detected_under_numbered_unicode_name(self):
        with tempfile.TemporaryDirectory(prefix="bbe-sufami-bios-") as temp:
            source = Path(temp) / "BIOS № 04 — русское имя.dump"
            source.write_bytes(b"s" * 262144)
            with patch("gui.bios_catalog.hashlib.md5", return_value=_KnownDigest(
                "d3a44ba7d42a74d3ac58cb9c14c6a5ca"
            )):
                found = scan_bios_folder(temp)
                aliases = detect_known_bios_aliases(source)
            self.assertEqual(found["bsnes_sufami"], [source.name])
            self.assertEqual(aliases, ("STBIOS.bin",))

    def test_bsnes_satellaview_variants_are_content_identified(self):
        for digest, alias in (
            ("fed4d8242cfbed61343d53d48432aced", "BS-X.bin"),
            ("33b62505da6ca4525e3839db4e1a7bca", "BS-X (En).bin"),
            ("4ed9648505ab33a4daec93707b16caba", "BS-X (En) (DRM-Free).bin"),
        ):
            with self.subTest(alias=alias), tempfile.TemporaryDirectory(prefix="bbe-bsx-") as temp:
                source = Path(temp) / "файл 123.dat"
                source.write_bytes(b"b" * 1024)
                with patch("gui.bios_catalog.hashlib.md5", return_value=_KnownDigest(digest)):
                    self.assertEqual(detect_known_bios_aliases(source), (alias,))
                    found = scan_bios_folder(temp)
                self.assertEqual(found["bsnes_bsx"], [source.name])

    def test_super_game_boy_program_roms_are_content_identified(self):
        for digest, alias in (
            ("b15ddb15721c657d82c5bab6db982ee9", "SGB1.sfc"),
            ("8ecd73eb4edf7ed7e81aef1be80031d5", "SGB2.sfc"),
        ):
            with self.subTest(alias=alias), tempfile.TemporaryDirectory(prefix="bbe-sgb-") as temp:
                source = Path(temp) / "任意名称 2.rom"
                source.write_bytes(b"g" * 1024)
                with patch("gui.bios_catalog.hashlib.md5", return_value=_KnownDigest(digest)):
                    self.assertEqual(detect_known_bios_aliases(source), (alias,))
                    found = scan_bios_folder(temp)
                self.assertEqual(found["bsnes_sgb"], [source.name])

    def test_mgba_bios_recognized_by_exact_size_and_md5_under_renamed_file(self):
        family = "gba_bios"
        with tempfile.TemporaryDirectory(prefix="bbe-mgba-bios-") as temp:
            source = Path(temp) / "任意ное_имя_firmware.dat"
            payload = b"x" * MGBA_BIOS_SIZES[family]
            source.write_bytes(payload)
            with patch("gui.bios_catalog.hashlib.md5", return_value=_KnownDigest(MGBA_BIOS_MD5[family])):
                self.assertEqual(detect_mgba_bios_family(source), family)
                found = scan_bios_folder(temp)
            self.assertEqual(found["mgba_gba"], [source.name])
            self.assertEqual(source.read_bytes(), payload)

    def test_known_content_overrides_a_misleading_canonical_filename(self):
        with tempfile.TemporaryDirectory(prefix="bbe-bios-misleading-name-") as temp:
            source = Path(temp) / "gba_bios.bin"
            source.write_bytes(b"x" * 2048)
            with patch("gui.bios_catalog.hashlib.md5", return_value=_KnownDigest(
                "45e298905a08f9cfb38fd504cd6dbc84"
            )):
                found = scan_bios_folder(temp)
            self.assertEqual(found["sega_system"], [source.name])
            self.assertEqual(found["mgba_gba"], [])

    def test_mgba_canonical_filename_with_invalid_content_is_not_recognized(self):
        with tempfile.TemporaryDirectory(prefix="bbe-mgba-invalid-bios-") as temp:
            source = Path(temp) / "gba_bios.bin"
            source.write_bytes(b"not a BIOS")
            found = scan_bios_folder(temp)
            self.assertIsNone(detect_mgba_bios_family(source))
            self.assertEqual(found["mgba_gba"], [])

    def test_all_mgba_reference_hashes_have_canonical_aliases(self):
        self.assertEqual(set(MGBA_BIOS_SIZES), set(MGBA_BIOS_MD5))
        self.assertEqual(MGBA_BIOS_SIZES, {
            "gba_bios": 16_384, "gb_bios": 256,
            "gbc_bios": 2_304, "sgb_bios": 256,
        })
        for family, digest in MGBA_BIOS_MD5.items():
            with self.subTest(family=family):
                self.assertEqual(len(BIOS_CONTENT_MD5_ALIASES[digest]), 1)

    def test_bios_summary_is_compact_and_hides_hashes_and_expected_filenames(self):
        summary = format_bios_summary({
            "sega_system": ["BIOS 1.bin"],
            "mgba_gba": ["БИОС GBA.bin"],
            "nes_fds": ["диск.sys"],
        }, "RU")
        self.assertIn("BIOS обнаружено: 3", summary)
        self.assertIn("Sega / SMS / GG 1", summary)
        self.assertIn("mGBA · Game Boy Advance 1", summary)
        self.assertNotIn("MD5", summary)
        self.assertNotIn("байт", summary)
        self.assertNotIn("ожидается", summary)
        self.assertNotIn("gba_bios.bin", summary)
        self.assertIn("BIOS detected: 1", format_bios_summary({"sega_system": ["1.bin"]}, "EN"))

    def test_filename_normalization_uses_unicode_nfkc_and_casefold(self):
        self.assertEqual(normalize_bios_name(" BIOS ＭＤ.BIN "), "bios md.bin")
        self.assertEqual(normalize_bios_name("БИОС.bin"), "биос.bin")

    def test_verbose_mgba_bios_inventory_is_not_in_settings_ui(self):
        pages = (ROOT / "gui" / "settings_pages.py").read_text(encoding="utf-8")
        panel = (ROOT / "gui" / "settings_panel.py").read_text(encoding="utf-8")
        self.assertNotIn("bios_details_label", pages + panel)
        self.assertNotIn("format_mgba_bios_details", pages + panel)
        self.assertIn("format_bios_summary(found, self.current_lang)", panel)

    def test_status_bar_matches_control_point_aggregate_bios_policy(self):
        diagnostics_source = (ROOT / "gui" / "main_window_diagnostics.py").read_text(encoding="utf-8")
        main_source = (ROOT / "gui" / "main_window.py").read_text(encoding="utf-8")
        catalog_source = (ROOT / "core_catalog.py").read_text(encoding="utf-8")
        self.assertIn('families = ("sega_cd", "nes_fds")', diagnostics_source)
        self.assertIn('"sega_cd": "Sega CD"', diagnostics_source)
        self.assertIn('"nes_fds": "Famicom Disk System"', diagnostics_source)
        self.assertIn('bios_state = len(present_families) == len(families)', diagnostics_source)
        self.assertIn('bios_details = "BIOS: " + ", ".join(', diagnostics_source)
        self.assertNotIn("required_bios_family_for_path", main_source + diagnostics_source + catalog_source)

    def test_bios_catalog_has_all_integrated_core_families(self):
        with tempfile.TemporaryDirectory(prefix="bbe-bios-policy-") as temp:
            source = Path(temp) / "dsp1.program.rom"
            source.write_bytes(b"placeholder, not a BIOS image")
            found = scan_bios_folder(temp)
            self.assertEqual(set(found), {
                "sega_cd", "sega_system", "sega_addons", "nes_fds", "bsnes_sgb", "bsnes_bsx",
                "bsnes_sufami", "mgba_gba", "mgba_gb", "mgba_gbc", "mgba_sgb",
            })
            self.assertTrue(all(not values for values in found.values()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
