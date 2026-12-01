#!/usr/bin/env python3
"""Regression tests for release preflight's canonical/runtime JSON separation."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "tools"))
import release_preflight  # noqa: E402

REQUIRED = (
    "controller_layout_lock.json",
    "core_manifest.json",
    "libretro_contracts.json",
    "settings.json",
)


class ReleasePreflightJsonTests(unittest.TestCase):
    def write_required_files(self, config: Path) -> None:
        for name in REQUIRED:
            (config / name).write_text("{}\n", encoding="utf-8")

    def test_known_runtime_library_json_does_not_break_release_preflight(self):
        with tempfile.TemporaryDirectory(prefix="bb-preflight-json-") as tmp:
            config = Path(tmp)
            self.write_required_files(config)
            (config / "library.json").write_text(
                json.dumps({"favorites": ["sample.rom"]}), encoding="utf-8"
            )

            loaded, errors, count, runtime_names = release_preflight.load_release_json_configs(config)

            self.assertEqual(errors, [])
            self.assertEqual(count, 4)
            self.assertEqual(set(loaded), set(REQUIRED))
            self.assertEqual(runtime_names, ["library.json"])

    def test_legacy_settings_location_json_is_not_a_release_input(self):
        with tempfile.TemporaryDirectory(prefix="bb-preflight-json-") as tmp:
            config = Path(tmp)
            self.write_required_files(config)
            (config / "settings_location.json").write_text(
                '{"path":"C:/old/location"}\n', encoding="utf-8"
            )

            _, errors, count, runtime_names = release_preflight.load_release_json_configs(config)

            self.assertEqual(errors, [])
            self.assertEqual(count, 4)
            self.assertEqual(runtime_names, ["settings_location.json"])

    def test_unknown_extra_json_still_blocks_release_preflight(self):
        with tempfile.TemporaryDirectory(prefix="bb-preflight-json-") as tmp:
            config = Path(tmp)
            self.write_required_files(config)
            (config / "unexpected.json").write_text("{}\n", encoding="utf-8")

            _, errors, _, _ = release_preflight.load_release_json_configs(config)

            self.assertTrue(any("unexpected release JSON: unexpected.json" in item for item in errors))

    def test_invalid_canonical_json_still_blocks_release_preflight(self):
        with tempfile.TemporaryDirectory(prefix="bb-preflight-json-") as tmp:
            config = Path(tmp)
            self.write_required_files(config)
            (config / "core_manifest.json").write_text("{bad json", encoding="utf-8")

            _, errors, _, _ = release_preflight.load_release_json_configs(config)

            self.assertTrue(any("core_manifest.json:" in item for item in errors))

    def test_non_object_json_root_fails_cleanly(self):
        with tempfile.TemporaryDirectory(prefix="bb-preflight-json-") as tmp:
            config = Path(tmp)
            self.write_required_files(config)
            (config / "settings.json").write_text("[]\n", encoding="utf-8")

            loaded, errors, _, _ = release_preflight.load_release_json_configs(config)

            self.assertNotIn("settings.json", loaded)
            self.assertTrue(any("settings.json: top-level JSON value must be an object" in item for item in errors))


if __name__ == "__main__":
    unittest.main(verbosity=2)
