#!/usr/bin/env python3
"""Static preflight for BlackBoxEmu V2.0 Windows ONEFILE source/build package targeted for 2026-12-01.

This script validates source syntax, JSON, optional release hash inventories, PE x64 headers,
required release files, core metadata, bridge export declarations, and shader inventory.
Set BLACKBOX_BUILD_ONLY=1 during compilation to skip SHA-256 equality checks; build-time
validation must not block locally modified source trees solely because their manifests are stale.
It does not execute the Windows GUI or certify runtime behavior.
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import sys
from pathlib import Path

# Importing the local core_catalog during preflight must not create a dirty release tree.
sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from source_helpers import read_main_window_source, read_settings_source, read_styles_source  # noqa: E402

MAIN_WINDOW_SOURCE = read_main_window_source(ROOT, encoding="utf-8-sig")
EXPECTED_VERSION = "2.0"
EXPECTED_RELEASE_DATE = "2026-12-01"
EXPECTED_SHADERS = 25
EXPECTED_SHADER_PARAMETERS = 73
EXPECTED_BRIDGE_EXPORTS = 51
REQUIRED_RELEASE_JSON = frozenset({
    "controller_layout_lock.json",
    "core_manifest.json",
    "libretro_contracts.json",
    "settings.json",
})
# These are user/runtime artifacts under config/, not release inputs. The library
# database and the validated settings-location pointer are created/updated by the app;
# they are intentionally not shipped as user state in the clean source archive.
RUNTIME_CONFIG_JSON = frozenset({"library.json", "settings_location.json"})
EXPECTED_SDL2_SHA256 = 'b37740a72a7a9706216df9f0134894bb7a850b356fd149398c67d874cbcfacb4'
EXPECTED_SDL2_COMMIT = '5d249570393f7a37e037abf22cd6012a4cc56a71'
EXPECTED_7ZIP_HASHES = {
    'tools/7z/7za.exe': 'dd3757f31c97e33776f2590317d4fb12f2da075db3dbb1e3f94d0f2a01d84ffa',
    'tools/7z/7za.dll': '2fcf9cea76d55f16c8c9113b63ffb82c66e96bc679b22459436031c252916551',
    'tools/7z/7zxa.dll': '25b19512a0482bca7db4b3e000f41ebe25bed40225dee4ccb86417b7e35a4f57',
}
EXPECTED_7ZIP_LICENSE_SHA256 = '39d2187b942cc88818dd959e53c6b7dddd152097a42061467c4d56050168d646'
EXPECTED_7ZIP_README_SHA256 = '2c4ff75bfd65fb994b51d68f579b8d64ba9199c72b4cd88af0103f8bea390d03'
EXPECTED_7ZIP_HISTORY_SHA256 = '48f1715bba8b10ef8f9d3acdb895f34b805f6814df93b4aef8f68d58cc1016e2'
REQUIRED_FILES = [
    "main.py", "tools/run_full_diagnostics.py", "run_full_diagnostics.bat", "tools/run_audit_test_pack.py", "gui/ui_metrics.py", "gui/status_bar.py", "gui/video_widgets.py", "gui/settings_pages.py", "gui/settings_store.py", "gui/settings_widgets.py", "gui/settings_constants.py", "gui/settings_shader_dialogs.py", "gui/style_themes.py", "gui/style_settings.py", "gui/style_saves.py", "gui/style_library.py", "gui/style_game_menu.py", "gui/main_window_archive.py",
    "gui/main_window_library.py", "gui/main_window_input.py", "gui/main_window_ui.py", "gui/main_window_styles.py",
    "gui/main_window_video.py", "gui/main_window_frame_loop.py", "gui/main_window_diagnostics.py",
    "gui/dialog_drag.py",
    "gui/main_window_library_controller.py", "gui/main_window_saves.py", "gui/main_window_libretro_tools.py", "gui/cht_cheats.py", "gui/runtime_settings.py", "gui/bios_catalog.py",
    "tools/source_helpers.py", "tools/test_main_window_architecture.py",
    "tools/test_library_card_presentation.py", "core_catalog.py", "LICENSES/BLACKBOXEMU_LICENSE_AND_COMPONENTS.txt", "LICENSES/BLACKBOXEMU_TRADEMARK_NOTICE.txt", "LICENSES/ONEFILE_QT_RELINK_GUIDE_RU.txt", "LICENSES/SOURCE_REVISION_REGISTER_RU.txt", "LICENSES/SOURCE_REVISION_MANIFEST.json",
    "LICENSES/SDL2_RUNTIME_README.txt", "LICENSES/SDL2_RELEASE_METADATA.txt",
    "LICENSES/7ZIP_EXTRA_README.txt", "LICENSES/7ZIP_EXTRA_METADATA.txt", "LICENSES/7ZIP_EXTRA_HISTORY.txt", "LICENSES/7ZIP_EXTRA_SOURCE_OFFER.txt",
    "requirements-build.txt", "version_info.txt", "release/BINARY_SHA256_2026-12-01.txt", "release/SOURCE_ACCESS_2026-12-01_RU.txt", "tools/test_startup_flicker_fix.py",
    "bridge.c", "build_blackbox_exe.bat", "build_blackbox_exe.spec", "tools/rebuild_native_bridge.py",
    "config/core_manifest.json", "config/libretro_contracts.json",
    "config/settings.json", "LICENSES/GPL-3.0.txt", "LICENSES/GPL-2.0.txt",
    "LICENSES/LGPL-2.1.txt", "LICENSES/LGPL-3.0.txt", "LICENSES/PSF-2.0.txt",
    "LICENSES/APACHE-2.0.txt", "LICENSES/PYINSTALLER_LICENSE_NOTICE.txt",
    "LICENSES/LEGAL_README_RU.txt", "LICENSES/THIRD_PARTY_NOTICES.txt",
    "LICENSES/GENESIS_PLUS_GX_UPSTREAM_CORE_LICENSE.txt", "LICENSES/MPL-2.0.txt", "LICENSES/MGBA_UPSTREAM_CORE_NOTICE.txt",
    "tools/test_release_licenses.py", "tools/write_exe_sha256.py", "tools/check_build_environment.py", "gui/video_modes.py", "gui/controller_hardware.py", "gui/controller_profiles.py", "gui/keyboard_profiles.py", "config/controller_layout_lock.json", "tools/release_preflight.py", "tools/test_controller_profiles.py", "tools/test_controller_autodetect.py", "tools/test_ui_polish_regressions.py", "tools/test_core_catalog.py", "tools/test_video_fixes.py", "tools/test_audit_hardening.py", "tools/test_region_support.py", "tools/test_nestopia_options.py", "tools/test_nestopia_style_restore.py", "tools/test_stick_controls.py", "tools/test_bios_external_paths.py", "tools/test_keyboard_profiles.py", "tools/test_game_menu_restore.py", "tools/test_library_favorites_saves20.py", "tools/update_release_hashes.py", "tools/test_frame_loop_optimization.py", "tools/project_audit.py", "tools/test_stage3_project_support.py", "verify_project.bat", "rebuild_video_bridge.bat",
    "cores/README.txt", "tools/7z/README.txt", "tools/unrar/README.txt", ".gitignore",
]

# Keep all regression tests and necessary build entrypoints in the release inventory.
REQUIRED_FILES.extend([
    "tools/test_added_core_options.py",
    "tools/test_shared_aspect_modes.py",
    "tools/test_genesis_remaining_options.py",
    "tools/test_mgba_advanced_options.py",
    "tools/test_mgba_foldout_theme_style.py",
    "tools/test_unified_core_settings_foldouts.py",
    "tools/test_bridge_ui_hooks.py",
    "tools/test_source_text_hygiene.py", "tools/test_build_environment_sdl_path.py", "tools/test_cheat_empty_code_notice.py", "tools/test_controller_capture_dirty_sender.py",
    "tools/test_controller_input_state_reconcile.py",
    "tools/test_general_libretro_input_api.py",
    "tools/test_settings_game_tools_migration.py",
    "tools/test_core_lifecycle_phase1.py",
    "tools/test_runtime_safety_regressions.py",
    "tools/test_project_entrypoints.py",
    "tools/test_remaining_audit_test9.py",
    "tools/test_save_state_durability.py",
    "tools/test_runtime_regressions.py",
    "tools/test_responsiveness_regressions.py",
    "tools/test_feature_pack_regressions.py",
    "tools/test_archive_badges_worker.py",
    "tools/test_rom_core_matrix.py",
    "tools/test_bios_content_detection.py",
    "tools/test_fds_bios_preflight.py",
    "tools/check_native_bridge_exports.py",
    "tools/test_ui_responsiveness_profile.py",
    "tools/test_ui_event_filter_hotpath.py",
    "tools/test_ui_dispatch_profile.py",
    "tools/test_ui_navigation_hotpath.py",
    "tools/test_context_status_bar.py",
    "tools/test_release_preflight_json.py",
    "tools/test_input_and_config_persistence_v11.py",
    "tools/test_wasapi_shared_audio.py",
    "tools/test_audio_output_device_selection.py",
    "tools/test_monitor_selection_and_two_player_controls.py",
    "tools/test_first_frame_prewarm.py",
    "tools/test_library_ui_latency.py",
    "tools/test_statusbar_inline_progress.py",
    "tools/test_runtime_settings_diff.py", "tools/test_shader_presentation_perf.py",
    "tools/test_stylesheet_scope_performance.py",
    "tools/test_settings_styles_lazy.py",
    "tools/test_navigation_theme_refresh_regression.py",
    "tools/test_gamepad_navigation_stability.py",
    "tools/test_theme_switch_fps_fix.py",
    "tools/test_theme_switch_v116_visible_page.py",
    "tools/test_transient_libretro_dialog_theme.py",
    "tools/test_dialog_drag_behavior.py",
    "tools/test_bsnes_compact_slider_style.py",
    "tools/test_save_page_theme_scope.py",
    "tools/test_library_tooltip_suppression.py",
    "tools/test_drag_hover_fastpath.py",
    "tools/test_async_directory_dialogs.py",
    "tools/test_settings_page_factory_structure.py",
    "tools/test_audit_contract_regressions.py",
    "tools/test_deep_audit_regressions_2026.py",
    "tools/test_v116_library_features.py",
    "tools/test_startup_transient_windows.py",
    "tools/test_v116_paths_hud_status.py",
    "tools/test_fullscreen_statusbar_reuse.py",
    "tools/test_connected_controller_status_visibility.py",
    "tools/test_fullscreen_status_notification_logic.py",
    "tools/test_requested_ui_regressions.py",
    "tools/test_xbox_one_guide_menu_fix.py",
    "tools/test_core_settings_cards_ui.py",
    "tools/test_core_settings_card_selection_independent.py",
    "tools/test_core_settings_stack_geometry_v116_navigation.py",
    "tools/test_core_settings_stack_excludes_hidden_pages.py",
    "gui/settings_shader_dialogs.py",
    "gui/style_themes.py", "gui/style_settings.py", "gui/style_saves.py",
    "gui/style_library.py", "gui/style_game_menu.py",
])

ERRORS: list[str] = []
PASSES: list[str] = []
BUILD_MODE = os.environ.get("BLACKBOX_BUILD_ONLY", "").strip() == "1"
SOURCE_ONLY_MODE = os.environ.get("BLACKBOX_SOURCE_ONLY", "").strip() == "1"

def skip(label: str, detail: str = "") -> None:
    print(f"[SKIP] {label}" + (f" — {detail}" if detail else ""))

def check(condition: bool, label: str, detail: str = "") -> None:
    if condition:
        PASSES.append(label)
        print(f"[PASS] {label}" + (f" — {detail}" if detail else ""))
    else:
        ERRORS.append(label)
        print(f"[FAIL] {label}" + (f" — {detail}" if detail else ""))

def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def _as_mapping(value: object) -> dict[str, object]:
    """Return a JSON object as a mapping, safely normalizing other JSON types."""
    return value if isinstance(value, dict) else {}


def load_release_json_configs(config_dir: Path) -> tuple[dict[str, dict[str, object]], list[str], int, list[str]]:
    """Load canonical release JSON while excluding known runtime/user-state JSON.

    Normal application use writes config/library.json. settings_location.json is
    also runtime state; SettingsStore validates its target against the portable
    project root before using it. Neither file is a build input. Unknown additional
    JSON remains a hard error so this exception cannot hide accidental config.
    """
    discovered = sorted(config_dir.glob("*.json")) if config_dir.is_dir() else []
    runtime_files = [p for p in discovered if p.name in RUNTIME_CONFIG_JSON]
    release_files = [p for p in discovered if p.name not in RUNTIME_CONFIG_JSON]
    discovered_names = {p.name for p in release_files}
    errors: list[str] = []
    missing = sorted(REQUIRED_RELEASE_JSON - discovered_names)
    unexpected = sorted(discovered_names - REQUIRED_RELEASE_JSON)
    errors.extend(f"missing required file: {name}" for name in missing)
    errors.extend(f"unexpected release JSON: {name}" for name in unexpected)

    loaded: dict[str, dict[str, object]] = {}
    for path in release_files:
        try:
            parsed = json.loads(path.read_text(encoding="utf-8-sig"))
            if not isinstance(parsed, dict):
                errors.append(f"{path.name}: top-level JSON value must be an object, got {type(parsed).__name__}")
                continue
            loaded[path.name] = parsed
        except (json.JSONDecodeError, UnicodeError, OSError) as exc:
            errors.append(f"{path.name}: {exc}")
    return loaded, errors, len(release_files), sorted(p.name for p in runtime_files)

def pe_machine(path: Path) -> int | None:
    try:
        with path.open("rb") as f:
            if f.read(2) != b"MZ":
                return None
            f.seek(0x3C)
            offset_raw = f.read(4)
            if len(offset_raw) != 4:
                return None
            offset = int.from_bytes(offset_raw, "little")
            f.seek(offset)
            if f.read(4) != b"PE\0\0":
                return None
            raw = f.read(2)
            return int.from_bytes(raw, "little") if len(raw) == 2 else None
    except OSError:
        return None

def pe_export_names(path: Path) -> list[str] | None:
    """Read named exports from a PE image without external Python packages."""
    try:
        data = path.read_bytes()
        if data[:2] != b"MZ" or len(data) < 0x40:
            return None
        pe_offset = int.from_bytes(data[0x3C:0x40], "little")
        if data[pe_offset:pe_offset + 4] != b"PE\0\0":
            return None
        coff = pe_offset + 4
        section_count = int.from_bytes(data[coff + 2:coff + 4], "little")
        optional_size = int.from_bytes(data[coff + 16:coff + 18], "little")
        optional = coff + 20
        if int.from_bytes(data[optional:optional + 2], "little") != 0x20B:
            return None
        export_rva = int.from_bytes(data[optional + 112:optional + 116], "little")
        if not export_rva:
            return []
        section_base = optional + optional_size
        sections = []
        for i in range(section_count):
            off = section_base + i * 40
            if off + 40 > len(data):
                return None
            virtual_size = int.from_bytes(data[off + 8:off + 12], "little")
            virtual_address = int.from_bytes(data[off + 12:off + 16], "little")
            raw_size = int.from_bytes(data[off + 16:off + 20], "little")
            raw_ptr = int.from_bytes(data[off + 20:off + 24], "little")
            sections.append((virtual_address, max(virtual_size, raw_size), raw_ptr, raw_size))

        def rva_to_offset(rva: int) -> int | None:
            for va, span, raw, raw_size in sections:
                if va <= rva < va + span:
                    delta = rva - va
                    if delta >= raw_size:
                        return None
                    return raw + delta
            return None

        def u32(offset: int) -> int:
            return int.from_bytes(data[offset:offset + 4], "little")

        def c_string(rva: int) -> str | None:
            off = rva_to_offset(rva)
            if off is None or off >= len(data):
                return None
            end = data.find(b"\0", off, min(len(data), off + 4096))
            if end < 0:
                return None
            return data[off:end].decode("ascii", errors="strict")

        directory_offset = rva_to_offset(export_rva)
        if directory_offset is None or directory_offset + 40 > len(data):
            return None
        number_of_names = u32(directory_offset + 24)
        names_rva = u32(directory_offset + 32)
        names_offset = rva_to_offset(names_rva)
        if names_offset is None or number_of_names > 10000:
            return None
        names = []
        for i in range(number_of_names):
            entry = names_offset + i * 4
            if entry + 4 > len(data):
                return None
            name = c_string(u32(entry))
            if name is None:
                return None
            names.append(name)
        return names
    except (OSError, ValueError, IndexError, UnicodeError):
        return None

def main() -> int:
    missing = [name for name in REQUIRED_FILES if not (ROOT / name).is_file()]
    check(not missing, "Required source/release files", ", ".join(missing) if missing else f"{len(REQUIRED_FILES)} present")
    root_bats = sorted(path.name for path in ROOT.glob("*.bat"))
    expected_bats = ["build_blackbox_exe.bat", "rebuild_video_bridge.bat", "run_full_diagnostics.bat", "verify_project.bat"]
    check(root_bats == expected_bats, "Approved root BAT inventory", f"found={root_bats}")
    if SOURCE_ONLY_MODE:
        forbidden = [p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*") if p.is_file() and p.suffix.lower() in {".dll", ".exe", ".pyd", ".so", ".lib", ".obj", ".o"}]
        check(not forbidden, "GitHub source package contains no native binaries", ", ".join(forbidden) if forbidden else "no DLL/EXE/PYD/shared-library/object files")
    declared_files = {Path(name).as_posix() for name in REQUIRED_FILES}
    test_and_guide_files = {
        path.relative_to(ROOT).as_posix()
        for path in (ROOT / "tools").glob("test_*.py")
    }
    unlisted_test_assets = sorted(test_and_guide_files - declared_files)
    check(not unlisted_test_assets,
          "All regression test files are covered by release inventory",
          ", ".join(unlisted_test_assets) if unlisted_test_assets else f"{len(test_and_guide_files)} test files inventoried")
    stale_test_guides = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "tools").glob("TEST_*.txt"))
    check(not stale_test_guides, "Historical per-TEST instructions consolidated", ", ".join(stale_test_guides) if stale_test_guides else "no stale TEST_*.txt files")

    python_files = sorted([p for p in ROOT.rglob("*.py") if "__pycache__" not in p.parts])
    syntax_errors = []
    for path in python_files:
        try:
            ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
        except (SyntaxError, UnicodeError, OSError) as exc:
            syntax_errors.append(f"{path.relative_to(ROOT)}: {exc}")
    check(not syntax_errors, "Python AST syntax", f"{len(python_files)} files" + ("; " + "; ".join(syntax_errors) if syntax_errors else ""))

    loaded, json_errors, release_json_count, runtime_json_names = load_release_json_configs(ROOT / "config")
    json_detail = f"{release_json_count} canonical release files validated"
    if runtime_json_names:
        json_detail += f"; excluded runtime/legacy state: {', '.join(runtime_json_names)}"
    if json_errors:
        json_detail += "; " + "; ".join(json_errors)
    check(not json_errors, "JSON configuration", json_detail)

    ver_text = (ROOT / "version_info.txt").read_text(encoding="utf-8-sig", errors="replace") if (ROOT / "version_info.txt").is_file() else ""
    try:
        compile(ver_text, str(ROOT / "version_info.txt"), "exec")
        version_resource_syntax_ok = "VSVersionInfo(" in ver_text and "FixedFileInfo(" in ver_text
    except SyntaxError:
        version_resource_syntax_ok = False
    check(version_resource_syntax_ok, "PyInstaller VSVersionInfo syntax", "valid Python-style version resource")
    check("OS=0x40004" in ver_text, "Windows VERSIONINFO OS constant", "matches the audited V1.1.0 Windows resource")
    product_version = re.search(r"StringStruct\(\s*u?['\"]ProductVersion['\"]\s*,\s*u?['\"](\d+\.\d+\.\d+\.\d+)['\"]\s*\)", ver_text)
    file_version = re.search(r"StringStruct\(\s*u?['\"]FileVersion['\"]\s*,\s*u?['\"](\d+\.\d+\.\d+\.\d+)['\"]\s*\)", ver_text)
    expected_tuple = ".".join((EXPECTED_VERSION, "0", "0"))
    check(bool(product_version and product_version.group(1) == expected_tuple and file_version and file_version.group(1) == expected_tuple), "Windows EXE version metadata", product_version.group(1) if product_version else "ProductVersion missing/invalid")
    expected_numeric_version = tuple(int(part) for part in expected_tuple.split("."))
    fixed_file_version = re.search(r"filevers\s*=\s*\(([^)]*)\)", ver_text)
    fixed_product_version = re.search(r"prodvers\s*=\s*\(([^)]*)\)", ver_text)
    def parse_fixed_version(match):
        if not match:
            return None
        try:
            return tuple(int(part.strip()) for part in match.group(1).split(",") if part.strip())
        except ValueError:
            return None
    fixed_versions_match = (
        parse_fixed_version(fixed_file_version) == expected_numeric_version
        and parse_fixed_version(fixed_product_version) == expected_numeric_version
    )
    check(fixed_versions_match, "Windows numeric VERSIONINFO tuples", f"expected {expected_numeric_version}; filevers={parse_fixed_version(fixed_file_version)} prodvers={parse_fixed_version(fixed_product_version)}")
    build_date_ok = bool(re.search(r"StringStruct\(\s*u?['\"]Comments['\"]\s*,\s*u?['\"][^'\"]*" + re.escape(EXPECTED_RELEASE_DATE) + r"[^'\"]*['\"]\s*\)", ver_text))
    check(build_date_ok, "Windows EXE release-date metadata", EXPECTED_RELEASE_DATE if build_date_ok else "release date missing from Comments")
    libretro_contracts = _as_mapping(loaded.get("libretro_contracts.json", {}))
    contract_release = libretro_contracts.get("release")
    check(contract_release == EXPECTED_VERSION, "Libretro contract release", str(contract_release))
    core_manifest = _as_mapping(loaded.get("core_manifest.json", {}))
    _mgba_display_version = _as_mapping(_as_mapping(core_manifest.get("mgba")).get("libretro_info")).get("display_version")
    check(_mgba_display_version == "0.11-212", "mGBA display metadata matches bundled DLL", str(_mgba_display_version))

    requirements_text = (ROOT / "requirements-build.txt").read_text(encoding="utf-8-sig", errors="replace") if (ROOT / "requirements-build.txt").is_file() else ""
    required_pins = ("PyQt5==5.15.11", "PyQt5-Qt5==5.15.2", "PySDL2==0.9.17", "PyInstaller==6.22.3")
    sip_requirement_ok = bool(re.search(r"(?mi)^\s*PyQt5-sip\s*>=\s*12\.15\s*,\s*<\s*13\s*$", requirements_text))
    requirements_ok = (
        all(re.search(r"(?mi)^\s*" + re.escape(pin) + r"\s*$", requirements_text) for pin in required_pins)
        and sip_requirement_ok
    )
    check(requirements_ok, "Windows build dependency pins/compatibility ranges", "; ".join(required_pins) + "; PyQt5-sip>=12.15,<13" if requirements_ok else "requirements-build.txt missing/changed a required pin or SIP compatibility range")

    manifest = _as_mapping(loaded.get("core_manifest.json", {}))
    component_mapping = {
        "genesis": "cores/genesis_plus_gx_libretro.dll",
        "bsnes": "cores/bsnes_libretro.dll",
        "nestopia": "cores/nestopia_libretro.dll",
        "mgba": "cores/mgba_libretro.dll",
        "bridge": "cores/bridge_wrapper.dll",
    }
    component_errors = []
    if SOURCE_ONLY_MODE:
        manifest_entries_ok = all(
            re.fullmatch(r"[0-9a-f]{64}", str(_as_mapping(manifest.get(key, {})).get("sha256", "")).lower())
            for key in component_mapping
        )
        check(manifest_entries_ok, "Core/bridge source manifest", "all five expected SHA-256 identities are recorded; binaries are intentionally not tracked in the GitHub source repository")
        skip("Core/bridge binary hashes", "native runtime DLLs are intentionally excluded from the source-only repository")
    else:
        for key, relpath in component_mapping.items():
            component_path = ROOT / relpath
            expected = str(_as_mapping(manifest.get(key, {})).get("sha256", "")).lower()
            actual = sha256(component_path) if component_path.is_file() else ""
            if not expected or actual != expected:
                component_errors.append(relpath)
        check(not component_errors, "Core/bridge hashes against canonical config manifest", ", ".join(component_errors) if component_errors else "all five native components match config/core_manifest.json")

    # Test catalog routing directly, including the historically ambiguous .bin extension.
    try:
        import sys
        sys.path.insert(0, str(ROOT))
        import core_catalog as catalog
        routing_ok = (
            all(catalog.engine_for_path("test" + ext) == "nestopia" for ext in (".nes", ".fds", ".unf", ".unif", ".nsf"))
            and catalog.engine_for_path("test.sfc") == "bsnes"
            and catalog.engine_for_path("test.chd") == "genesis"
            and catalog.engine_for_path("test.bin") == "genesis"
            and "nestopia" in catalog.ENGINE_CORE_FILES
            and "mgba" in catalog.ENGINE_CORE_FILES
            and all(catalog.engine_for_path("test" + ext) == "mgba" for ext in (".gb", ".gbc", ".gba"))
        )
        check(routing_ok, "Four-core content routing", "GB/GBC/GBA -> mGBA; NES/FDS/UNIF/UNF/NSF -> Nestopia; SNES -> bsnes; Sega CD and .bin unchanged")
    except Exception as exc:
        check(False, "Four-core content routing", repr(exc))

    try:
        shared_region_tokens = ["auto", "ntsc-u", "pal", "ntsc-j", "famicom", "dendy"]
        region_catalog_ok = (
            all([key for key, _ in catalog.region_choices_for_engine(engine, "EN")] == shared_region_tokens
                for engine in ("genesis", "nestopia", "bsnes", "mgba", "auto"))
            and catalog.normalize_nestopia_system("Dendy") == "dendy"
            and catalog.normalize_nestopia_system("NTSC-J") == "famicom"
            and catalog.normalize_genesis_region("NTSC-J") == "ntsc-j"
            and catalog.normalize_genesis_region("Famicom") == "ntsc-j"
            and catalog.normalize_genesis_region("Dendy") == "pal"
        )
        settings_source = read_settings_source(ROOT, encoding="utf-8-sig", errors="replace")
        main_source = MAIN_WINDOW_SOURCE
        bridge_source = (ROOT / "gui" / "bridge.py").read_text(encoding="utf-8-sig", errors="replace")
        binary_bsnes_path = ROOT / "cores" / "bsnes_libretro.dll"
        binary_bsnes = binary_bsnes_path.read_bytes() if binary_bsnes_path.is_file() else b""
        region_catalog_ok = (
            region_catalog_ok
            and '"system_region": data.get("system_region", "auto")' in main_source
            and "migrate_legacy_region_preferences(data)" in settings_source
            and "nestopia_force_system" in bridge_source
            and '"nestopia_system_region": data.get' not in main_source
            and '"nestopia_favored_system": data.get' not in main_source
            and (SOURCE_ONLY_MODE or b"bsnes_region" not in binary_bsnes)
        )
        check(region_catalog_ok, "Shared region/system selector", "One menu for all cores; Genesis + Nestopia mapped to supported tokens; bsnes/mGBA remain game-detected; legacy values migrated")
    except Exception as exc:
        check(False, "Per-core region support", repr(exc))

    nestopia_info = _as_mapping(manifest.get("nestopia", {}))
    nestopia_path = ROOT / "cores" / str(nestopia_info.get("file", "nestopia_libretro.dll"))
    expected_nestopia_hash = str(nestopia_info.get("sha256", "")).lower()
    if SOURCE_ONLY_MODE:
        skip("Nestopia binary SHA-256", "binary is a local, untracked build prerequisite")
    elif BUILD_MODE:
        skip("Nestopia binary SHA-256", "disabled during build; release audit verifies exact file hash")
    else:
        check(nestopia_path.is_file() and bool(expected_nestopia_hash) and sha256(nestopia_path) == expected_nestopia_hash, "Nestopia binary SHA-256", "matches config/core_manifest.json")
    check(set(nestopia_info.get("supported_extensions", [])) == {".nes", ".fds", ".unf", ".unif", ".nsf"}, "Nestopia extension metadata", str(nestopia_info.get("supported_extensions")))
    check(nestopia_info.get("upstream_license") == "GPL-2.0-or-later", "Nestopia upstream license identifier", "README at the pinned upstream commit explicitly says GPL-2.0-or-later")
    mgba_info = _as_mapping(manifest.get("mgba", {}))
    mgba_path = ROOT / "cores" / str(mgba_info.get("file", "mgba_libretro.dll"))
    expected_mgba_hash = str(mgba_info.get("sha256", "")).lower()
    if SOURCE_ONLY_MODE:
        skip("mGBA binary SHA-256", "binary is a local, untracked build prerequisite")
    elif BUILD_MODE:
        skip("mGBA binary SHA-256", "disabled during build; release audit verifies exact file hash")
    else:
        check(mgba_path.is_file() and bool(expected_mgba_hash) and sha256(mgba_path) == expected_mgba_hash, "mGBA binary SHA-256", "matches config/core_manifest.json")
    check(set(mgba_info.get("supported_extensions", [])) == {".gb", ".gbc", ".gba"}, "mGBA extension metadata", str(mgba_info.get("supported_extensions")))
    check(mgba_info.get("upstream_license") == "MPL-2.0", "mGBA upstream license identifier", "MPL-2.0 notice and license are included in the runtime payload")
    mgba_contract = _as_mapping(_as_mapping(libretro_contracts.get("cores", {})).get("mgba", {}))
    bios_contract_ok = (len(mgba_contract.get("bios", [])) == 4 and all(
        bool(_as_mapping(item).get("optional")) and _as_mapping(item).get("size_bytes") and _as_mapping(item).get("md5")
        for item in mgba_contract.get("bios", [])
    )) if isinstance(mgba_contract.get("bios", []), list) else False
    check(bios_contract_ok, "mGBA BIOS inventory contract", "GB/GBC/GBA/SGB boot ROMs are optional and have exact sizes + MD5 identities")
    mgba_binary = mgba_path.read_bytes() if mgba_path.is_file() else b""
    mgba_required_options = (
        b"mgba_use_bios", b"mgba_skip_bios", b"mgba_gb_model", b"mgba_sgb_borders",
        b"mgba_color_correction", b"mgba_interframe_blending", b"mgba_audio_low_pass_filter",
        b"mgba_audio_low_pass_range", b"mgba_idle_optimization", b"mgba_frameskip",
        b"mgba_frameskip_threshold", b"mgba_frameskip_interval", b"mgba_gb_colors",
        b"mgba_gb_colors_preset", b"mgba_solar_sensor_level", b"mgba_force_gbp",
        b"mgba_allow_opposing_directions",
    )
    if SOURCE_ONLY_MODE:
        skip("mGBA core option symbols", "native core DLL is intentionally not tracked in the source repository")
    else:
        check(all(token in mgba_binary for token in mgba_required_options), "mGBA core option symbols", "the supplied DLL contains the complete set of exposed mGBA options")
    mgba_settings_text = (ROOT / "gui" / "settings_store.py").read_text(encoding="utf-8-sig", errors="replace")
    mgba_bridge_text = (ROOT / "gui" / "bridge.py").read_text(encoding="utf-8-sig", errors="replace")
    mgba_ui_text = (ROOT / "gui" / "settings_pages.py").read_text(encoding="utf-8-sig", errors="replace")
    mgba_advanced_ui_ok = all(
        token in mgba_settings_text and token in mgba_bridge_text and token in mgba_ui_text
        for token in (
            "mgba_color_correction", "mgba_interframe_blending", "mgba_audio_low_pass_filter",
            "mgba_idle_optimization", "mgba_frameskip", "mgba_gb_colors",
            "mgba_gb_colors_preset", "mgba_solar_sensor_level", "mgba_force_gbp",
            "mgba_allow_opposing_directions",
        )
    )
    check(mgba_advanced_ui_ok and "RETRO_ENVIRONMENT_SET_AUDIO_BUFFER_STATUS_CALLBACK" in mgba_bridge_text
          and "RETRO_ENVIRONMENT_GET_RUMBLE_INTERFACE" in mgba_bridge_text,
          "mGBA advanced options frontend wiring", "settings persistence, GUI and bridge tokens include audio-buffer feedback and rumble callbacks")
    bios_catalog_text = (ROOT / "gui" / "bios_catalog.py").read_text(encoding="utf-8-sig", errors="replace")
    settings_panel_text = read_settings_source(ROOT, encoding="utf-8-sig", errors="replace")
    check('"disksys.rom"' in bios_catalog_text and '"nes_fds"' in bios_catalog_text and "format_bios_summary(found, self.current_lang)" in settings_panel_text, "Nestopia FDS BIOS discovery", "project-local BIOS catalogue recognizes disksys.rom and the result is shown inline without a hover popup")
    bios_policy_source = (ROOT / "core_catalog.py").read_text(encoding="utf-8-sig", errors="replace")
    bios_status_policy_ok = (
        'families = ("sega_cd", "nes_fds")' in MAIN_WINDOW_SOURCE
        and '"sega_cd": "Sega CD"' in MAIN_WINDOW_SOURCE
        and '"nes_fds": "Famicom Disk System"' in MAIN_WINDOW_SOURCE
        and "bios_state = len(present_families) == len(families)" in MAIN_WINDOW_SOURCE
        and 'bios_details = "BIOS: " + ", ".join(' in MAIN_WINDOW_SOURCE
        and "required_bios_family_for_path" not in bios_policy_source
        and "required_bios_family_for_path" not in MAIN_WINDOW_SOURCE
    )
    check(bios_status_policy_ok, "Control-point BIOS status policy", "the badge checks Sega CD and FDS together and displays both family counts, matching STARTUP_PARITY_V1.1.1")
    nestopia_contract = _as_mapping(_as_mapping(libretro_contracts.get("cores", {})).get("nestopia", {}))
    nestopia_ui_contract = _as_mapping(nestopia_contract.get("frontend_options", {}))
    nestopia_options_ok = (
        _as_mapping(nestopia_ui_contract.get("favored_system", {})).get("supported_values") == ["ntsc", "pal", "famicom", "dendy"]
        and _as_mapping(nestopia_ui_contract.get("fds_savefile_format", {})).get("supported_values") == ["sav_ups", "ups", "ips"]
        and len(_as_mapping(nestopia_ui_contract.get("palette", {})).get("supported_values", [])) == 17
        and _as_mapping(nestopia_ui_contract.get("no_sprite_limit", {})).get("settings_key") == "bsnes_no_sprite_limit"
        and _as_mapping(nestopia_ui_contract.get("overscan", {})).get("presentation_crop_bypassed_for_nestopia") is True
        and "nestopia_dmc_pop_reducer" in settings_panel_text
        and "nestopia_audio_filter" in settings_panel_text
    )
    check(nestopia_options_ok and _as_mapping(nestopia_contract.get("region_override", {})).get("settings_key") == "system_region" and _as_mapping(nestopia_ui_contract.get("favored_system", {})).get("settings_key") is None and "Для ядра Nestopia" in settings_panel_text, "Nestopia frontend option contract", "Shared region + inline FDS/palette/Aspect/Overscan/audio/sprite/DMC options; favored system is an internal fallback only")

    pe_files = ["SDL2.dll", "cores/bridge_wrapper.dll", "cores/genesis_plus_gx_libretro.dll", "cores/bsnes_libretro.dll", "cores/nestopia_libretro.dll", "cores/mgba_libretro.dll", "tools/unrar/UnRAR64.dll", "tools/7z/7za.dll", "tools/7z/7zxa.dll", "tools/7z/7za.exe"]
    wrong_pe = []
    for relpath in pe_files:
        p = ROOT / relpath
        if not p.is_file() or pe_machine(p) != 0x8664:
            wrong_pe.append(f"{relpath} (machine={pe_machine(p) if p.exists() else 'missing'})")
    if SOURCE_ONLY_MODE:
        skip("Bundled PE architecture", "binary payloads are excluded from the public source tree")
    else:
        check(not wrong_pe, "Bundled PE architecture", "all x64" if not wrong_pe else "; ".join(wrong_pe))

    sdl_metadata = (ROOT / "LICENSES" / "SDL2_RELEASE_METADATA.txt").read_text(encoding="utf-8", errors="replace") if (ROOT / "LICENSES" / "SDL2_RELEASE_METADATA.txt").is_file() else ""
    sdl_readme = (ROOT / "LICENSES" / "SDL2_RUNTIME_README.txt").read_text(encoding="utf-8", errors="replace") if (ROOT / "LICENSES" / "SDL2_RUNTIME_README.txt").is_file() else ""
    sdl_binary = (ROOT / "SDL2.dll").read_bytes() if (ROOT / "SDL2.dll").is_file() else b""
    sdl_source_identity_ok = (
        "Version: 2.32.10" in sdl_metadata
        and "Architecture: Windows x64 (PE32+ / AMD64)" in sdl_metadata
        and f"Upstream source commit: {EXPECTED_SDL2_COMMIT}" in sdl_metadata
        and f"SHA-256 (SDL2.dll): {EXPECTED_SDL2_SHA256}" in sdl_metadata
        and "SHA-256 (input archive SDL2.zip): 6db03f53638174815e2b2424be69a302a94718d3a2c0da8772e463be0ce16547" in sdl_metadata
        and "distribute this file with the sdl runtime environment" in sdl_readme.casefold()
    )
    sdl_identity_ok = sdl_source_identity_ok and (
        SOURCE_ONLY_MODE or (
            (ROOT / "SDL2.dll").is_file()
            and sha256(ROOT / "SDL2.dll") == EXPECTED_SDL2_SHA256
            and b"SDL2-2.32.10" in sdl_binary
        )
    )
    check(sdl_identity_ok, "SDL2 2.32.10 x64 runtime identity / SHA-256 / upstream README", f"commit={EXPECTED_SDL2_COMMIT}; SHA-256={EXPECTED_SDL2_SHA256}")
    if SOURCE_ONLY_MODE:
        skip("SDL2 export inventory", "SDL2.dll is a local, untracked build prerequisite")
        skip("SDL2 GameController/joystick/audio exports", "SDL2.dll is a local, untracked build prerequisite")
    else:
        sdl_exports = set(pe_export_names(ROOT / "SDL2.dll") or [])
        critical_sdl_exports = {"SDL_Init", "SDL_Quit", "SDL_GetVersion", "SDL_GetError", "SDL_GameControllerOpen", "SDL_GameControllerUpdate", "SDL_GameControllerGetAxis", "SDL_GameControllerGetButton", "SDL_JoystickOpen", "SDL_OpenAudioDevice"}
        check(critical_sdl_exports.issubset(sdl_exports), "SDL2 GameController/joystick/audio exports", f"{len(critical_sdl_exports & sdl_exports)}/{len(critical_sdl_exports)} required exports")
        check(len(sdl_exports) == 845 and "SDL_GameControllerGetSteamHandle" in sdl_exports, "SDL2 2.32.10 named-export inventory", f"{len(sdl_exports)} exports; SDL_GameControllerGetSteamHandle present")

    sevenzip_metadata_path = ROOT / "LICENSES" / "7ZIP_EXTRA_METADATA.txt"
    sevenzip_metadata = sevenzip_metadata_path.read_text(encoding="utf-8", errors="replace") if sevenzip_metadata_path.is_file() else ""
    sevenzip_readme = (ROOT / "LICENSES" / "7ZIP_EXTRA_README.txt").read_text(encoding="utf-8", errors="replace") if (ROOT / "LICENSES" / "7ZIP_EXTRA_README.txt").is_file() else ""
    sevenzip_license_path = ROOT / "LICENSES" / "7ZIP_EXTRA_LICENSE.txt"
    sevenzip_identity_ok = (
        "Version: 26.06" in sevenzip_metadata
        and "Release date: 2026-11-06" in sevenzip_metadata
        and "Architecture: Windows x64 (PE32+ / AMD64)" in sevenzip_metadata
        and "Source package SHA-256 (received archive):" in sevenzip_metadata
        and "7-Zip Extra 26.06" in sevenzip_readme
        and (SOURCE_ONLY_MODE or b"7-Zip (a) 26.06 (x64)" in (ROOT / "tools/7z/7za.exe").read_bytes())
    )
    check(sevenzip_identity_ok, "7-Zip Extra release identity / version marker", "26.06, 2026-11-06, x64")
    sevenzip_hash_errors = []
    for relpath, expected in EXPECTED_7ZIP_HASHES.items():
        path = ROOT / relpath
        if not SOURCE_ONLY_MODE and (not path.is_file() or sha256(path) != expected):
            sevenzip_hash_errors.append(f"{relpath}: file hash mismatch")
        if not re.search(r"(?m)^SHA-256 \(" + re.escape(relpath) + r"\): " + re.escape(expected) + r"$", sevenzip_metadata):
            sevenzip_hash_errors.append(f"{relpath}: metadata mismatch")
    sevenzip_hash_errors.extend(
        name for name, path, expected in [
            ("upstream License.txt", sevenzip_license_path, EXPECTED_7ZIP_LICENSE_SHA256),
            ("upstream readme.txt", ROOT / "LICENSES/7ZIP_EXTRA_README.txt", EXPECTED_7ZIP_README_SHA256),
            ("upstream history.txt", ROOT / "LICENSES/7ZIP_EXTRA_HISTORY.txt", EXPECTED_7ZIP_HISTORY_SHA256),
        ] if not path.is_file() or sha256(path) != expected
    )
    for relpath, expected in [("LICENSES/7ZIP_EXTRA_LICENSE.txt", EXPECTED_7ZIP_LICENSE_SHA256), ("LICENSES/7ZIP_EXTRA_README.txt", EXPECTED_7ZIP_README_SHA256), ("LICENSES/7ZIP_EXTRA_HISTORY.txt", EXPECTED_7ZIP_HISTORY_SHA256)]:
        if not re.search(r"(?m)^SHA-256 \(" + re.escape(relpath) + r"\): " + re.escape(expected) + r"$", sevenzip_metadata):
            sevenzip_hash_errors.append(f"{relpath}: metadata mismatch")
    check(not sevenzip_hash_errors, "7-Zip Extra 26.06 provenance / official text SHA-256", "; ".join(sevenzip_hash_errors) if sevenzip_hash_errors else ("upstream metadata and license/readme/history digests match; native payload is locally provisioned" if SOURCE_ONLY_MODE else "three native files plus upstream License.txt/readme.txt match metadata"))

    bridge = (ROOT / "bridge.c").read_text(encoding="utf-8-sig", errors="replace") if (ROOT / "bridge.c").is_file() else ""
    declared_export_names = re.findall(r"__declspec\s*\(\s*dllexport\s*\)[\s\S]{0,160}?\b([A-Za-z_]\w*)\s*\(", bridge)
    check(len(declared_export_names) == EXPECTED_BRIDGE_EXPORTS, "Native bridge export declarations", f"{len(declared_export_names)}/{EXPECTED_BRIDGE_EXPORTS}")
    audio_page_source = (ROOT / "gui/settings_pages.py").read_text(encoding="utf-8-sig", errors="replace") if (ROOT / "gui/settings_pages.py").is_file() else ""
    audio_panel_source = (ROOT / "gui/settings_panel.py").read_text(encoding="utf-8-sig", errors="replace") if (ROOT / "gui/settings_panel.py").is_file() else ""
    audio_frontend_source = (ROOT / "gui/bridge.py").read_text(encoding="utf-8-sig", errors="replace") if (ROOT / "gui/bridge.py").is_file() else ""
    check(
        '"Устройство воспроизведения"' in audio_page_source
        and "AudioOutputDeviceCombo" in audio_page_source
        and "AudioOutputRefreshButton" in audio_page_source
        and "get_audio_output_devices" in audio_panel_source
        and '"audio_output_device"' in audio_panel_source
        and "set_audio_output_device" in audio_frontend_source
        and '"SDL_GetNumAudioDevices"' in bridge
        and '"SDL_GetAudioDeviceName"' in bridge,
        "Playback device selector wired from SDL enumeration through Settings",
        "label is Playback device; selection is persisted and reaches the native audio endpoint",
    )
    check(
        "static int current_pixel_format = RETRO_PIXEL_FORMAT_RGB565;" in bridge
        and "const size_t bytes_per_pixel = (current_pixel_format == RETRO_PIXEL_FORMAT_XRGB8888)" in bridge
        and "pitch < (size_t)width * bytes_per_pixel" in bridge
        and "pitch > ((size_t)-1 / (size_t)(h - 1))" in bridge
        and "frame_pixel_format = RETRO_PIXEL_FORMAT_XRGB8888;" not in bridge,
        "Native video format and pitch guards", "default RGB565 is preserved; row-byte and row-offset arithmetic are validated for the negotiated 2- or 4-byte format; no global format override"
    )
    audio_cb_start = bridge.find("static size_t audio_cb(")
    audio_cb_end = bridge.find("/* -------------------- Libretro environment/input", audio_cb_start)
    audio_cb_text = bridge[audio_cb_start:audio_cb_end] if audio_cb_start >= 0 and audio_cb_end > audio_cb_start else ""
    flush_start = audio_cb_text.find("if (produced >= audio_buffer_frames)")
    flush_end = audio_cb_text.find("audio_resample_scratch[produced * 2 + 0]", flush_start) if flush_start >= 0 else -1
    full_chunk_flush = audio_cb_text[flush_start:flush_end] if flush_start >= 0 and flush_end > flush_start else ""
    check(
        "audio_fm_psg_balance_buffer(audio_resample_scratch, produced);" in full_chunk_flush
        and "audio_filter_buffer(audio_resample_scratch, produced);" in full_chunk_flush
        and full_chunk_flush.find("audio_filter_buffer") < full_chunk_flush.find("memcpy(audio_data[slot], audio_resample_scratch"),
        "Resampler processes every full chunk before queue flush",
        "FM/PSG balance and audio filtering apply to intermediate and final chunks"
    )
    video_frontend = (MAIN_WINDOW_SOURCE
                      + "\n" + (ROOT / "gui" / "main_window_input.py").read_text(encoding="utf-8-sig", errors="replace")
                      + "\n" + (ROOT / "gui" / "main_window_video.py").read_text(encoding="utf-8-sig", errors="replace")
                      + "\n" + (ROOT / "gui" / "video_widgets.py").read_text(encoding="utf-8-sig", errors="replace"))
    bridge_frontend = (ROOT / "gui" / "bridge.py").read_text(encoding="utf-8-sig", errors="replace")
    check(
        "def _stick_axis_active(self, value, direction, was_active=False):" in video_frontend
        and "threshold = max(1, min(32767, round(deadzone * 100.0 / sensitivity)))" in video_frontend
        and "_stick_trigger_threshold_cache_key" in video_frontend
        and "return self._stick_trigger_threshold_cache_value" in video_frontend
        and "if val <= -dead: return {'RSTICK_LEFT'}" not in video_frontend,
        "Stick deadzone boundaries",
        "SDL signed range is bounded, thresholds are memoized by effective settings, and inclusive symmetric hysteresis is used"
    )
    check(
        "except (TypeError, ValueError, OverflowError):" in settings_panel_text
        and "if not isinstance(value, str):" in settings_panel_text,
        "Damaged settings normalization",
        "overflowing numbers and unhashable JSON option values fall back safely"
    )
    check(
        ".setToolTip(" not in settings_panel_text,
        "Settings hover tooltips removed",
        "settings controls use inline captions/status labels; SettingsPanel assigns no hover popups"
    )
    shader_setup = video_frontend.split("def _ensure_shader_program(self, candidate_program=None):", 1)[1].split("def _update_shader_texture(self, image):", 1)[0]
    check(
        "program = candidate_program" in shader_setup and "if program is None:" in shader_setup
        and "program.removeAllShaders()" in shader_setup and "program.deleteLater()" in shader_setup,
        "OpenGL shader failure cleanup",
        "uncommitted local or promoted candidate programs are cleaned up when setup fails"
    )
    check(
        'if __name__ == "__main__":\n    raise SystemExit(main())' in (ROOT / "tools" / "test_nestopia_style_restore.py").read_text(encoding="utf-8-sig"),
        "Tests are safe to import",
        "style regression checks run only when the script is invoked directly"
    )

    check(
        video_frontend.count('elif self.use_core_aspect_ratio and self.aspect_mode in ("Исходное", "Native"):') == 2
        and "def _fit_rect_to_aspect(area, aspect_ratio):" in video_frontend
        and 'is_nestopia = token[0] == "nestopia"' in video_frontend
        and 'use_core_aspect = token[0] in ("bsnes", "nestopia", "mgba")' in video_frontend
        and "set_use_core_aspect_ratio(use_core_aspect)" in video_frontend
        and "get_runtime_geometry_revision()" in video_frontend
        and '"nestopia_aspect"' in bridge_frontend
        and 'option_aspect == "4:3"' in bridge_frontend
        and '"nestopia_overscan_v_top": mask_v' in bridge_frontend
        and "self.RETRO_ENVIRONMENT_SET_GEOMETRY" in bridge_frontend
        and "def get_runtime_aspect_ratio(self):" in bridge_frontend,
        "Engine-scoped aspect handling", "bsnes, Nestopia and mGBA use the reported core aspect in Native/Original mode; Genesis retains its legacy path"
    )
    check(
        '"nestopia_blargg_ntsc_filter": "disabled"' in bridge_frontend
        and 'key == "nestopia_blargg_ntsc_filter"' in bridge_frontend
        and 'source=frontend_override' in bridge_frontend,
        "Nestopia composite NTSC filter disabled explicitly",
        "prevents composite chroma bleed; effective option is logged when queried by the core",
    )
    actual_export_names = pe_export_names(ROOT / "cores/bridge_wrapper.dll") if (ROOT / "cores/bridge_wrapper.dll").is_file() else None
    declared_export_set = set(declared_export_names)
    actual_export_set = set(actual_export_names or [])
    exact_exports_match = actual_export_names is not None and actual_export_set == declared_export_set
    # The supplied source-package bridge DLL is intentionally the prebuild
    # 49-export control point. Audio, lifecycle, input and Cheat API exports
    # are already part of this baseline (get_audio_output_device_count,
    # get_audio_output_device_name, set_audio_output_device,
    # get_runtime_aspect_ratio, get_runtime_geometry_revision,
    # mark_special_subsystem_loaded, unload_game_for_special_subsystem,
    # populate_core_log_interface). This source adds wide-path loading and
    # disk-interface synchronization; the Windows rebuild validates all 51
    # source-declared exports before use.
    expected_prebuild_present = {
        "get_audio_output_device_count",
        "get_audio_output_device_name",
        "set_audio_output_device",
        "get_runtime_aspect_ratio",
        "get_runtime_geometry_revision",
        "mark_special_subsystem_loaded",
        "unload_game_for_special_subsystem",
        "populate_core_log_interface",
        "set_core_controller_port_device",
        "set_mouse_state_player",
        "set_pointer_state_player",
        "set_lightgun_state_player",
        "set_analog_state_player",
        "core_cheat_api_available",
        "core_cheat_reset",
        "core_cheat_set",
    }
    expected_prebuild_missing = {
        "init_core_w",
        "sync_disk_control_interface",
    }
    documented_prebuild_bridge = (
        actual_export_names is not None
        and actual_export_set.issubset(declared_export_set)
        and expected_prebuild_present.issubset(actual_export_set)
        and declared_export_set - actual_export_set == expected_prebuild_missing
        and len(actual_export_set) == 49
    )
    if SOURCE_ONLY_MODE:
        skip("Native bridge PE export table", "bridge_wrapper.dll is generated locally from bridge.c and is not committed")
    else:
        check(
            exact_exports_match or documented_prebuild_bridge,
            "Native bridge PE export table / documented rebuild state",
            (f"{len(actual_export_set)}/{len(declared_export_set)} bootstrap DLL exports; build_blackbox_exe.bat automatically rebuilds bridge.c, verifies all 51 exports and refreshes hashes before packaging" if documented_prebuild_bridge else
             f"{len(actual_export_set)}/{len(declared_export_set)} exports match" if exact_exports_match else
             "PE export names unavailable or differ unexpectedly from bridge.c"),
        )

    shaders = sorted(list((ROOT / "shaders").glob("*.glsl")) + list((ROOT / "shaders").glob("*.frag")))
    shader_params = sum(1 for f in shaders for line in f.read_text(encoding="utf-8-sig", errors="replace").splitlines() if re.search(r"//\s*#pragma\s+parameter\b", line))
    check(len(shaders) == EXPECTED_SHADERS, "Shader resource inventory", f"{len(shaders)}/{EXPECTED_SHADERS}")
    check(shader_params == EXPECTED_SHADER_PARAMETERS, "Shader parameter metadata inventory", f"{shader_params}/{EXPECTED_SHADER_PARAMETERS}")

    check((ROOT / "release" / "BINARY_SHA256_2026-12-01.txt").is_file()
          and (ROOT / "release" / "SOURCE_ACCESS_2026-12-01_RU.txt").is_file()
          and not (ROOT / "build" / "release").exists(),
          "Static release manifests live outside generated build workspace",
          "release/ stores versioned sidecars; build/ is created only for logs and temporary work")
    # Generated per-file hash dumps are intentionally not shipped in the clean source package.
    check(not (ROOT / "RELEASE_FILE_SHA256.txt").exists() and not (ROOT / "RELEASE_COMPONENT_SHA256.txt").exists(), "Generated checksum dumps excluded from project root", "the canonical native-core hashes remain in config/core_manifest.json")
    check(not (ROOT / "docs").exists() and not (ROOT / "BlackBoxEmu_PASSPORT_V1.1.3_RELEASE_RU.pdf").exists() and not (ROOT / "RELEASE_NOTES_V1.1.3_RU.md").exists(), "Internal reports and standalone audit documents excluded", "no audit report folder, passport PDF or extra release-note MD in the share package")
    root_docs = {p.name for p in ROOT.iterdir() if p.is_file() and p.suffix.lower() in {".txt", ".md", ".pdf"}}
    expected_root_docs = {"README_RU.txt", "START_HERE_RU.txt", "requirements-build.txt", "version_info.txt", "README.md"}
    markdown_files = list(ROOT.rglob("*.md"))
    legal_source_absent = not (ROOT / "LEGAL_SOURCE").exists()
    check(legal_source_absent, "Legal source sidecar consolidated into LICENSES", "no separate LEGAL_SOURCE folder remains")
    legal_texts = [p for p in (ROOT / "LICENSES").glob("*") if p.is_file()]
    stale_legal_refs = []
    for _p in [ROOT / "README_RU.txt", ROOT / "START_HERE_RU.txt", *legal_texts]:
        try:
            if "LEGAL_SOURCE/" in _p.read_text(encoding="utf-8-sig", errors="replace") or "LEGAL_SOURCE\\" in _p.read_text(encoding="utf-8-sig", errors="replace"):
                stale_legal_refs.append(_p.relative_to(ROOT).as_posix())
        except OSError:
            stale_legal_refs.append(_p.relative_to(ROOT).as_posix())
    check(not stale_legal_refs, "No stale LEGAL_SOURCE path references", ", ".join(stale_legal_refs) if stale_legal_refs else "all legal references point to LICENSES/")
    check(root_docs == expected_root_docs and not (ROOT / ".github").exists() and markdown_files == [ROOT / "README.md"],
          "Project tree contains approved release documentation plus the public GitHub README",
          f"root docs={sorted(root_docs)}; Markdown files={[p.relative_to(ROOT).as_posix() for p in markdown_files]}; .github exists={(ROOT / '.github').exists()}")
    check(not (ROOT / "PROJECT_PASSPORT_RU.txt").exists(), "Internal project passport excluded from public source tree")
    about_ui_source = (ROOT / "gui/main_window_ui.py").read_text(encoding="utf-8", errors="replace") if (ROOT / "gui/main_window_ui.py").is_file() else ""
    about_start = about_ui_source.find("    def _build_about_page(self):")
    about_create = about_ui_source.find('self.about_version = QLabel("Версия 2.0', about_start)
    about_attach = about_ui_source.find("about_text.addWidget(self.about_version)", about_create + 1)
    about_before_parent = about_ui_source[about_create:about_attach] if about_create >= 0 and about_attach > about_create else ""
    about_contract_ok = (about_start >= 0 and about_create >= 0 and about_attach > about_create
                         and "setVisible(True)" not in about_before_parent and ".show()" not in about_before_parent
                         and 'self.about_version.setObjectName("AboutVersion")' in about_before_parent)
    check(about_contract_ok, "AboutVersion startup visibility invariant is enforced by source structure",
          "the version label is attached to its parent layout before it can be shown")
    release_batch = (ROOT / "build_blackbox_exe.bat").read_text(encoding="ascii", errors="replace") if (ROOT / "build_blackbox_exe.bat").is_file() else ""
    version_info_text = (ROOT / "version_info.txt").read_text(encoding="utf-8-sig", errors="replace") if (ROOT / "version_info.txt").is_file() else ""
    release_metadata_ok = ("RELEASE_VERSION=2.0" in release_batch and "RELEASE_DATE=2026-12-01" in release_batch
                           and "2026-12-01" in version_info_text and r"dist\BlackBoxEmu.exe" in release_batch)
    check(release_metadata_ok, "Build release metadata", "Windows ONEFILE builder and VERSIONINFO target V2.0 for 2026-12-01")
    build_date_dynamic_ok = (
        'set "build_date="' in release_batch.lower()
        and 'get-date -format yyyy-mm-dd' in release_batch.lower()
        and 'if not defined build_date' in release_batch.lower()
    )
    check(build_date_dynamic_ok, "Build execution date is generated at runtime", "RELEASE_DATE remains 2026-12-01 while BUILD_DATE reflects the actual BAT launch date")
    bridge_rebuild_batch = (ROOT / "rebuild_video_bridge.bat").read_text(encoding="ascii", errors="replace") if (ROOT / "rebuild_video_bridge.bat").is_file() else ""
    bridge_rebuild_reliability_ok = (
        'bridge_rebuild_latest.log' in bridge_rebuild_batch.lower()
        and 'call :find_python' in bridge_rebuild_batch.lower()
        and 'tools\\check_project_location.py' in bridge_rebuild_batch.lower()
        and '"%py_exec%" %py_args% tools\\check_project_location.py' in bridge_rebuild_batch.lower()
        and ':project_location_failed' in bridge_rebuild_batch.lower()
        and 'pause >nul' in bridge_rebuild_batch.lower()
        and 'set "blackbox_cc=mingw"' not in bridge_rebuild_batch.lower()
        and 'tools\\check_native_bridge_exports.py' in bridge_rebuild_batch.lower()
        and 'tools\\update_release_hashes.py' in bridge_rebuild_batch.lower()
    )
    check(bridge_rebuild_reliability_ok, "Native bridge rebuild launcher remains visible and diagnoses early failures", "selects supported Python before path checks, logs to a stable file, auto-detects Clang/MinGW, pauses on each result and only refreshes hashes after export validation")
    startup_guard_built_in = (r"tools\test_startup_flicker_fix.py" in release_batch.lower()
                             and r"for %%f in (tools\test_*.py)" in release_batch.lower()
                             and "project_passport_ru.txt" not in release_batch.lower()
                             and (ROOT / "tools" / "test_startup_transient_windows.py").is_file())
    check(startup_guard_built_in, "ONEFILE builder requires the startup no-flash and transient-window regression gates",
          "the builder runs every source test, including the construction-time top-level window guard")

    spec_text = (ROOT / "build_blackbox_exe.spec").read_text(encoding="utf-8", errors="replace") if (ROOT / "build_blackbox_exe.spec").is_file() else ""
    try:
        compile(spec_text, str(ROOT / "build_blackbox_exe.spec"), "exec")
        spec_syntax_ok = bool(spec_text.strip())
    except SyntaxError:
        spec_syntax_ok = False
    check(spec_syntax_ok, "PyInstaller spec syntax", "build_blackbox_exe.spec parses as Python")
    runtime_license_discovery_ok = (
        "metadata.distribution(_package)" in spec_text
        and "for _license_dir in (_python_root / 'LICENSES', _python_root / 'licenses')" in spec_text
        and "_python_license_sources.update(p for p in _license_dir.rglob('*') if p.is_file())" in spec_text
        and "_pyqt_license_sources" in spec_text
        and "No license/copying/notice files found in the pinned PyQt5 distributions" in spec_text
        and "if not _qt_license_files:" in spec_text
        and "_qt_declares_lgpl3" in spec_text
        and "canonical project LGPLv3 text and Qt notice" in spec_text
        and "sys.base_prefix" in spec_text
        and "'LGPL-3.0.txt'" in spec_text
        and "'PSF-2.0.txt'" in spec_text
        and "'APACHE-2.0.txt'" in spec_text
        and "'PYINSTALLER_LICENSE_NOTICE.txt'" in spec_text
        and "_runtime_manifest.write_text" in spec_text
    )
    try:
        spec_tree = ast.parse(spec_text)
        runtime_assign = next(n for n in spec_tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'RUNTIME_LICENSE_FILES' for t in n.targets))
        runtime_names = ast.literal_eval(runtime_assign.value)
        runtime_license_set_ok = len(runtime_names) == len(set(runtime_names)) and all((ROOT / 'LICENSES' / name).is_file() for name in runtime_names)
    except (StopIteration, SyntaxError, ValueError, TypeError):
        runtime_names, runtime_license_set_ok = (), False
    check("(str(ROOT / 'LICENSES' / 'BLACKBOXEMU_LICENSE_AND_COMPONENTS.txt'), 'LICENSES')," in spec_text and "RUNTIME_LICENSE_FILES" in spec_text and "missing_license_files" in spec_text and "LICENSE_AUDIT_V1.1.3_RU.txt" not in spec_text and runtime_license_discovery_ok and runtime_license_set_ok, "PyInstaller legal payload", f"static notices={len(runtime_names)} unique/existing; spec requires Python/PyQt inputs and either Qt license files or explicit LGPLv3 metadata plus canonical texts; records runtime versions")
    onefile_spec_ok = (
        "version=str(ROOT / 'version_info.txt')" in spec_text
        and "console=False" in spec_text
        and "a.binaries, a.datas" in spec_text
        and "COLLECT(" not in spec_text
        and "exclude_binaries=True" not in spec_text
        and all(name in spec_text for name in ("genesis_plus_gx_libretro.dll", "bsnes_libretro.dll", "nestopia_libretro.dll", "mgba_libretro.dll", "bridge_wrapper.dll", "SDL2.dll", "SDL2_RUNTIME_README.txt", "SDL2_RELEASE_METADATA.txt", "7ZIP_EXTRA_README.txt", "7ZIP_EXTRA_METADATA.txt", "7ZIP_EXTRA_HISTORY.txt", "7ZIP_EXTRA_SOURCE_OFFER.txt"))
        and "core_manifest.json" in spec_text
        and "settings.json" in spec_text
        and "controller_layout_lock.json" not in spec_text
        and "libretro_contracts.json" not in spec_text
    )
    check(onefile_spec_ok, "PyInstaller ONEFILE GUI target and runtime payload", "one EXE embeds all four cores, bridge, SDL2, data and version resource; no COLLECT stage")
    build_bat_bytes = (ROOT / "build_blackbox_exe.bat").read_bytes() if (ROOT / "build_blackbox_exe.bat").is_file() else b""
    check(bool(build_bat_bytes) and not build_bat_bytes.startswith(b"\xef\xbb\xbf") and all(b < 128 for b in build_bat_bytes), "Windows batch encoding", "ASCII-compatible build script without UTF-8 BOM")
    build_bat = build_bat_bytes.decode("ascii", errors="replace").lower()
    build_inventory_start = build_bat.find("for %%f in (")
    build_inventory_end = build_bat.find(") do (", build_inventory_start)
    build_inventory = build_bat[build_inventory_start:build_inventory_end] if build_inventory_start >= 0 and build_inventory_end > build_inventory_start else ""
    status_bar_build_gate = (
        "tools\\test_context_status_bar.py" in build_inventory
        and 'tools\\test_context_status_bar.py >>"%log_file%"' in build_bat
        and "status-bar/svg regression tests failed" in build_bat
    )
    check(status_bar_build_gate, "ONEFILE build gates on status-bar/SVG regressions", "required test is inventoried and runs before PyInstaller")
    inline_progress_build_gate = (
        "tools\\test_statusbar_inline_progress.py" in build_inventory
        and 'tools\\test_statusbar_inline_progress.py >>"%log_file%"' in build_bat
        and "status-bar inline progress regression tests failed" in build_bat
    )
    check(inline_progress_build_gate, "ONEFILE build gates on temporary status-bar progress regressions",
          "archive/library progress stays on the left status bar and restores the normal context afterward")
    comprehensive_audit_build_gate = (
        "tools\\test_deep_audit_regressions_2026.py" in build_inventory
        and 'tools\\test_deep_audit_regressions_2026.py >>"%log_file%"' in build_bat
        and "comprehensive deep-audit regression tests failed" in build_bat
    )
    check(comprehensive_audit_build_gate, "ONEFILE build gates on launcher/region/state/shader audit regressions",
          "the new regression suite is inventoried and must pass before Windows packaging")
    xbox_guide_build_gate = (
        "tools\\test_xbox_one_guide_menu_fix.py" in build_inventory
        and 'tools\\test_xbox_one_guide_menu_fix.py >>"%log_file%"' in build_bat
        and "xbox guide menu regression tests failed" in build_bat
    )
    check(xbox_guide_build_gate, "ONEFILE build gates on Xbox One S GUIDE/menu regressions",
          "targeted GUIDE event/poll edge tests are inventoried and packaging aborts on failure")
    archive_badge_build_gate = (
        "tools\\test_archive_badges_worker.py" in build_inventory
        and 'tools\\test_archive_badges_worker.py >>"%log_file%"' in build_bat
        and "archive badge worker regression tests failed" in build_bat
    )
    check(archive_badge_build_gate, "ONEFILE build gates on archive-badge worker/cache regressions", "worker/cache tests are inventoried and run before PyInstaller")
    core_matrix_build_gate = (
        "tools\\test_rom_core_matrix.py" in build_inventory
        and 'tools\\test_rom_core_matrix.py >>"%log_file%"' in build_bat
        and "rom/core matrix regression tests failed" in build_bat
    )
    check(core_matrix_build_gate, "ONEFILE build gates on the four-core console/ROM matrix", "every declared system, supported extension and bundled native core is checked before packaging")
    bios_policy_build_gate = (
        "tools\\test_bios_content_detection.py" in build_inventory
        and 'tools\\test_bios_content_detection.py >>"%log_file%"' in build_bat
        and "bios detection/policy regression tests failed" in build_bat
    )
    check(bios_policy_build_gate, "ONEFILE build gates on filename-independent BIOS detection and control-point status policy", "known Genesis/bsnes/Nestopia/mGBA BIOS fingerprints are recognized under arbitrary filenames; the aggregate status-bar rule remains identical to STARTUP_PARITY_V1.1.1")
    library_latency_build_gate = (
        "tools\\test_library_ui_latency.py" in build_inventory
        and 'tools\\test_library_ui_latency.py >>"%log_file%"' in build_bat
        and "library ui latency regression tests failed" in build_bat
    )
    check(library_latency_build_gate, "ONEFILE build gates on Library UI latency regressions", "batched filter rendering and background config writes are tested before packaging")
    runtime_settings_ui_build_gate = (
        "tools\\test_runtime_settings_diff.py" in build_inventory
        and 'tools\\test_runtime_settings_diff.py >>"%log_file%"' in build_bat
        and "runtime-settings ui regression tests failed" in build_bat
    )
    check(
        "tools\\test_shader_presentation_perf.py" in build_inventory
        and 'tools\\test_shader_presentation_perf.py >>"%log_file%"' in build_bat,
        "shader presentation performance regression test runs before build",
    )
    wasapi_runtime_failover_gate = (
        "tools\\test_wasapi_shared_audio.py" in build_inventory
        and 'tools\\test_wasapi_shared_audio.py >>"%log_file%"' in build_bat
        and "wasapi shared audio failover tests failed" in build_bat
    )
    check(wasapi_runtime_failover_gate, "ONEFILE build gates on WASAPI runtime-failover regressions", "runtime status and SDL queue-error paths are checked before packaging")
    check(runtime_settings_ui_build_gate, "ONEFILE build gates on incremental runtime-settings UI regressions", "shader-only edits must not restage VSync/core/input subsystems or repaint unchanged tab labels")
    drag_hover_build_gate = (
        "tools\\test_drag_hover_fastpath.py" in build_inventory
        and 'tools\\test_drag_hover_fastpath.py >>"%log_file%"' in build_bat
        and "drag-hover responsiveness tests failed" in build_bat
    )
    check(drag_hover_build_gate, "ONEFILE build gates on low-latency drag-hover regressions", "URL MIME is accepted cheaply; local paths are validated after drop")
    async_dialog_build_gate = (
        "tools\\test_async_directory_dialogs.py" in build_inventory
        and 'tools\\test_async_directory_dialogs.py >>"%log_file%"' in build_bat
        and "async directory-dialog tests failed" in build_bat
    )
    check(async_dialog_build_gate, "ONEFILE build gates on non-blocking directory pickers", "BIOS, settings-path and Library folder browsing return to the Qt event loop")
    v116_library_build_gate = (
        "tools\\test_v116_library_features.py" in build_inventory
        and 'tools\\test_v116_library_features.py >>"%log_file%"' in build_bat
        and "v1.1.7 library feature regression tests failed" in build_bat
    )
    check(v116_library_build_gate, "ONEFILE build gates on V1.1.7 Library search/sort/scope and recent-launch tests", "search clear, all/favorites/recent, three sort modes and successful-launch timestamp persistence are tested")
    v116_paths_hud_build_gate = (
        "tools\\test_v116_paths_hud_status.py" in build_inventory
        and 'tools\\test_v116_paths_hud_status.py >>"%log_file%"' in build_bat
        and "v1.1.7 paths/hud/status regression tests failed" in build_bat
    )
    check(v116_paths_hud_build_gate, "ONEFILE build gates on V1.1.7 Paths/HUD/status regressions", "ROM path roundtrip, opt-in HUD telemetry and status indicators are tested before packaging")
    fullscreen_statusbar_build_gate = (
        "tools\\test_fullscreen_statusbar_reuse.py" in build_inventory
        and 'tools\\test_fullscreen_statusbar_reuse.py >>"%log_file%"' in build_bat
        and "fullscreen status-bar overlay regression tests failed" in build_bat
    )
    check(fullscreen_statusbar_build_gate, "ONEFILE build gates on immersive fullscreen status-bar widget reuse", "the exact Player 1, Player 2 and FPS QLabel widgets must move to fullscreen and return to the status bar")
    connected_controller_status_gate = (
        "tools\\test_connected_controller_status_visibility.py" in build_inventory
        and 'tools\\test_connected_controller_status_visibility.py >>"%log_file%"' in build_bat
        and "connected controller status visibility tests failed" in build_bat
        and (ROOT / "tools" / "test_connected_controller_status_visibility.py").is_file()
    )
    check(connected_controller_status_gate, "ONEFILE build gates on connected-controller status visibility", "only physically connected player slots show badges in windowed mode and the reused fullscreen overlay")
    fullscreen_status_notification_gate = (
        "tools\\test_fullscreen_status_notification_logic.py" in build_inventory
        and 'tools\\test_fullscreen_status_notification_logic.py >>"%log_file%"' in build_bat
        and "fullscreen status notification logic tests failed" in build_bat
    )
    check(fullscreen_status_notification_gate, "ONEFILE build gates on full-width status notifications and top-aligned controller HUD", "transient messages replace the context field temporarily, then restore the persistent game/core line")
    requested_ui_build_gate = (
        "tools\\test_requested_ui_regressions.py" in build_inventory
        and 'tools\\test_requested_ui_regressions.py >>"%log_file%"' in build_bat
        and (ROOT / "tools" / "test_requested_ui_regressions.py").is_file()
    )
    check(requested_ui_build_gate, "ONEFILE build gates on Paths fill/labels, dual controller status and V1.1.5 FPS rollback", "the targeted regression suite runs before packaging")
    settings_navigation_cache_gate = (
        "tools\\test_ui_navigation_hotpath.py" in build_inventory
        and 'tools\\test_ui_navigation_hotpath.py >>"%log_file%"' in build_bat
        and "settings tab-navigation cache tests failed" in build_bat
    )
    check(settings_navigation_cache_gate, "ONEFILE build gates on Settings navigation-cache regressions", "cached page chains are preserved between tabs and structural invalidations remain tested")
    runtime_temp_build_gate = (
        "tools\\test_runtime_safety_regressions.py" in build_inventory
        and 'tools\\test_runtime_safety_regressions.py >>"%log_file%"' in build_bat
        and "strict project-owned temporary cleanup regressions" in build_bat
    )
    check(runtime_temp_build_gate, "ONEFILE build gates on runtime-temp cleanup regressions", "current-process archive staging and project-owned runtime scratch cleanup are tested before PyInstaller")
    bridge_auto_rebuild_contract = (
        "if errorlevel 1 goto :bridge_auto_rebuild" in build_bat
        and "tools\\rebuild_native_bridge.py" in build_bat
        and "bridge.c" in build_bat
        and "cores\\bridge_wrapper.dll is intentionally not required here" in build_bat
        and "native bridge is rebuilt unconditionally" in build_bat
        and "if errorlevel 1 goto :bridge_recheck_failed" in build_bat
        and "native bridge rebuild failed" in build_bat
    )
    check(build_bat.count("pause") >= 2 and "goto :build_failed" in build_bat and "build_%build_date%.log" in build_bat and "blackbox_build_only=1" in build_bat and "build\\temp" in build_bat and "build\\logs" in build_bat and "runtime_tmp" not in build_bat and "dist\\blackboxemu.exe" in build_bat and "dist\\blackboxemu\\blackboxemu.exe" not in build_bat and "call build_bridge.bat" not in build_bat and "licenses\\sdl2_runtime_readme.txt" in build_bat and "licenses\\sdl2_release_metadata.txt" in build_bat and "tools\\check_native_bridge_exports.py" in build_bat and "native bridge is stale or missing required exports" not in build_bat and bridge_auto_rebuild_contract and "native guards in bridge.c are inactive until rebuild_video_bridge.bat succeeds" not in build_bat, "Build-window retention, project-local temp/log paths, ONEFILE target and SDL notices", "one EXE output; stale bridge is rebuilt from source, all exports are rechecked, and packaging still hard-stops on failure")
    sdl_project_path_contract = (
        'set "pysdl2_dll_path=%cd%"' in build_bat
        and 'BUNDLED_SDL2_DLL = PROJECT_ROOT / "SDL2.dll"' in (ROOT / "tools/check_build_environment.py").read_text(encoding="utf-8-sig")
        and 'os.environ["PYSDL2_DLL_PATH"] = str(PROJECT_ROOT)' in (ROOT / "tools/check_build_environment.py").read_text(encoding="utf-8-sig")
    )
    check(sdl_project_path_contract, "PySDL2 build validation uses the project-local SDL2.dll", "builder sets PYSDL2_DLL_PATH to the project root and the checker refuses missing local runtime")
    cache_cleanup_marker = "rem clean stale python bytecode before preflight"
    cache_cleanup_pos = build_bat.find(cache_cleanup_marker)
    preflight_call_pos = build_bat.find("tools\\release_preflight.py")
    check(cache_cleanup_pos >= 0 and cache_cleanup_pos < preflight_call_pos and "for /d /r \"%cd%\" %%d in (__pycache__)" in build_bat and "for /r \"%cd%\" %%f in (*.pyc)" in build_bat, "Build removes stale Python caches before preflight", "old bytecode from an interrupted or earlier build cannot block the next build; cache hygiene check remains enforced")
    complete_regression_build_gate = (
        "for %%f in (tools\\test_*.py) do (" in build_bat
        and '\"%py_exec%\" %py_args% \"%%f\" >>\"%log_file%\" 2>&1' in build_bat
        and "complete source regression suite failed at %%f; no exe was packaged" in build_bat
    )
    check(complete_regression_build_gate, "ONEFILE build gates on the complete source regression suite",
          "each tools/test_*.py script runs in a separate process before PyInstaller; any failure aborts packaging")
    no_auto_package_install = not any(token in build_bat for token in ("-m pip install", "pip install", "-m venv"))
    check(no_auto_package_install, "Builder has no automatic package installation", "BAT checks a prepared environment only; no pip/venv installation commands")
    bridge_bat_bytes = (ROOT / "rebuild_video_bridge.bat").read_bytes() if (ROOT / "rebuild_video_bridge.bat").is_file() else b""
    bridge_bat = bridge_bat_bytes.decode("ascii", errors="replace").lower()
    bridge_helper = (ROOT / "tools" / "rebuild_native_bridge.py").read_text(encoding="utf-8-sig", errors="replace") if (ROOT / "tools" / "rebuild_native_bridge.py").is_file() else ""
    bridge_bat_ok = (
        bool(bridge_bat_bytes)
        and not bridge_bat_bytes.startswith(b"\xef\xbb\xbf")
        and all(b < 128 for b in bridge_bat_bytes)
        and "pause" in bridge_bat
        and "call :find_python" in bridge_bat
        and "chcp 65001" in bridge_bat
        and "tools\\rebuild_native_bridge.py" in bridge_bat
        and "call build_bridge.bat" not in bridge_bat
        and "bridge.c -lwinmm" not in bridge_bat
    )
    bridge_helper_ok = all(token in bridge_helper for token in (
        "_make_ascii_stage", "_windows_short_path", "subprocess.run(",
        "shutil.copy2(source, staged_source)", "os.replace(temporary_target, output)",
    ))
    bridge_stage_picker = bridge_helper.split("def _candidate_stage_parents", 1)[-1].split("def _make_ascii_stage", 1)[0]
    bridge_temp_policy_ok = (
        'root / "build" / "temp"' in bridge_stage_picker
        and "tempfile.gettempdir()" not in bridge_stage_picker
        and "for fallback in" not in bridge_stage_picker
        and "os.path.commonpath" in bridge_stage_picker
        and 'set "temp=%project_build_temp%"' in bridge_bat
        and 'set "tmp=%project_build_temp%"' in bridge_bat
        and 'set "tmpdir=%project_build_temp%"' in bridge_bat
    )
    check(bridge_bat_ok and bridge_helper_ok and bridge_temp_policy_ok, "Native bridge rebuild launcher reliability", "remaining rebuild_video_bridge.bat calls the shared helper; ASCII-only staging stays in project build\\temp with no system/user Temp fallback")
    about_source = MAIN_WINDOW_SOURCE
    about_ui_source = (ROOT / "gui" / "main_window_ui.py").read_text(encoding="utf-8-sig", errors="replace")
    saves_module_source = (ROOT / "gui" / "main_window_saves.py").read_text(encoding="utf-8-sig", errors="replace")
    about_release_ok = ("Версия 2.0 · выпуск 01.12.2026" in about_source
                        and "Version 2.0 · released 01.12.2026" in about_source
                        and 'QLabel("Версия 2.0 · выпуск 01.12.2026")' in about_ui_source)
    about_core_lines = (
        "Genesis Plus GX — Mega Drive / Genesis, Sega CD, Master System, Game Gear",
        "bsnes — SNES / Super Famicom, Super Game Boy, BS-X, Sufami Turbo",
        "Nestopia — NES / Famicom, FDS, NSF",
        "mGBA — Game Boy, Game Boy Color, Game Boy Advance",
    )
    about_has_four_cores = (
        all(about_source.count(line) >= 2 for line in about_core_lines)
        and all(line in about_ui_source for line in about_core_lines)
        and "Поддерживаемые ядра · 4" in about_source
        and "Supported cores · 4" in about_source
        and "Поддерживаемые ядра · 4" in about_ui_source
    )
    about_has_bsnes_systems = about_source.count("Super Game Boy") >= 2
    about_description_ok = (
        "Windows-фронтенд для запуска классических" in about_source
        and "Windows frontend for classic games powered" in about_source
        and "игровых состояний" in about_source
        and "save-state management" in about_source
        and "Windows-фронтенд для запуска классических" in about_ui_source
        and "игровых состояний" in about_ui_source
    )
    about_audio_priority_ok = (
        about_source.count("WASAPI Shared (основной) · waveOut (резерв)") >= 2
        and about_source.count("WASAPI Shared (primary) · waveOut (fallback)") == 1
        and "waveOut · GLSL" not in about_source
        and "WASAPI Shared (основной) · waveOut (резерв)" in about_ui_source
    )
    about_tech_inventory_ok = all(token in about_source for token in (
        "Python · PyQt5 / Qt · SDL2 · libretro API", "C Native Bridge · SDL2 GameController",
        "QOpenGLWidget / QPainter · GLSL"))
    about_visible_layout_ok = (
        "AboutTextScroll" in about_ui_source
        and "about_scroll.setWidgetResizable(True)" in about_ui_source
        and "about_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)" in about_ui_source
        and "about_top.addWidget(about_scroll, 1)" in about_ui_source
        and "mGBA — Game Boy, Game Boy Color, Game Boy Advance" in about_ui_source
        and "mGBA — Game Boy, Game Boy Color, Game Boy Advance" in about_source
    )
    check(about_release_ok and about_has_four_cores and about_has_bsnes_systems and about_description_ok and about_visible_layout_ok,
          "About page has the full 01.12.2026 date, four named cores and a clipping-safe information column in RU/EN",
          "Genesis Plus GX, bsnes, Nestopia and mGBA remain in the existing cards; the right column scrolls rather than hiding the fourth entry")
    check(about_audio_priority_ok and about_tech_inventory_ok,
          "About page technology inventory matches the current architecture",
          "Python/PyQt5/Qt, SDL2, libretro, native C bridge, GameController, WASAPI Shared primary and waveOut fallback, QOpenGLWidget/QPainter and GLSL")
    nav_icon_contract_ok = all(token in about_source for token in ("🌍 Язык: RU", "🌍 Lang: EN", "🚀 О программе", "🚀 About"))
    check(nav_icon_contract_ok, "Language/About navigation icons match V1.1.7 in RU/EN", "🌍 language and 🚀 About in all themes")
    window_size_contract_ok = "self.resize(900, 550)" in about_source and "self.setMinimumSize(900, 550)" in about_source
    style_coordinator_source = (ROOT / "gui" / "main_window_styles.py").read_text(encoding="utf-8-sig", errors="replace")
    window_menu_contract_ok = (
        "GAME_MENU_WINDOWED_QSS" in style_coordinator_source
        and "compact_windowed = not fullscreen" in about_source
        and "w = 238 if compact_windowed else 264" in about_source
        and "min_h = 270 if compact_windowed else 300" in about_source
    )
    check(window_size_contract_ok and window_menu_contract_ok,
          "Original window size restored; only windowed game menu compacted",
          "900x550 application window preserved; pause menu uses ~90% of original width/height only outside fullscreen")
    styles_source = read_styles_source(ROOT, encoding="utf-8-sig")
    about_info_style = "#AboutPage QLabel#SettingsInfo" in styles_source and "padding: 7px 10px;" in styles_source and "font-size: 12px;" in styles_source
    about_info_layout = all(token in about_source for token in ("self.about_tech.setWordWrap(True)", "QSizePolicy.Expanding, QSizePolicy.Preferred", "адаптивный viewport"))
    check(about_info_style and about_info_layout, "About technology text layout", "wrapped compact info cards use reduced padding and an expanding height-for-width layout")
    # The public settings group headings become Semibold (700 -> 600); field/control typography stays separate.
    final_heading_rules = styles_source.rsplit("/* Section/group headings: 17px Semibold (600). */", 1)[-1]
    check("#AudioSettingsPage QGroupBox::title" in final_heading_rules and "font-weight: 600;" in final_heading_rules, "Settings group heading weight", "Shader/Systems/Audio group titles are one weight step lighter")
    style_restore_ok = (
        all(f"#{page_id} #{scroll_id} QScrollBar:vertical" in styles_source for page_id, scroll_id in (
            ("VideoSettingsPage", "VideoSettingsScroll"),
            ("AudioSettingsPage", "AudioSettingsScroll"),
            ("SystemsSettingsPage", "SystemsSettingsScroll"),
        ))
        and "#SystemsSettingsPage #SystemsSettingsContent" in styles_source
        and all(box_id not in styles_source and box_id not in settings_panel_text for box_id in (
            "NestopiaVideoOptionsBox", "NestopiaAudioOptionsBox", "NestopiaSystemOptionsBox"
        ))
        and "Для ядра Nestopia" in settings_panel_text
        and "font-size: 10px; color: #A7B7C2; font-weight: normal;" in settings_panel_text
    )
    check(style_restore_ok, "Nestopia inline option styling", "page-scoped rounded scrollbars, transparent content, no large Nestopia headings and small per-option notes")
    # Keep the V1.1.0 pause-menu design and Escape/GUIDE input paths from regressing.
    game_menu_style_ok = (
        "background-color: rgba(3, 131, 135, 237)" in styles_source
        and "background-color: rgba(44, 44, 46, 239)" in styles_source
        and "background-color: rgba(42, 58, 78, 239)" in styles_source
        and styles_source.count("border-radius: 7px;") >= 3
        and all(accent in styles_source for accent in (
            "border: 2px solid #00F2FE;", "border: 2px solid #0A84FF;", "border: 2px solid #56C4DC;"
        ))
        and "menu_layout.setContentsMargins(14, 14, 14, 14); menu_layout.setSpacing(6)" in about_source
    )
    input_source = (ROOT / "gui" / "main_window_input.py").read_text(encoding="utf-8-sig", errors="replace")
    menu_poll_start = input_source.find("    def poll_sdl2_events(self):")
    menu_poll_end = input_source.find("    def _poll_controller_live_input_state(self):", menu_poll_start)
    menu_poll = input_source[menu_poll_start:menu_poll_end] if menu_poll_start >= 0 and menu_poll_end > menu_poll_start else ""
    guide_before_slot = (
        "if btn == getattr(sdl2, 'SDL_CONTROLLER_BUTTON_GUIDE', -1):" in menu_poll
        and menu_poll.find("if btn == getattr(sdl2, 'SDL_CONTROLLER_BUTTON_GUIDE', -1):") < menu_poll.find("player_index = self._controller_player_index_for_event(instance_id)")
    )
    menu_filter_start = about_source.find("    def eventFilter(self, obj, event):")
    menu_filter_end = about_source.find("    def focusOutEvent(self, event):", menu_filter_start)
    menu_filter = about_source[menu_filter_start:menu_filter_end] if menu_filter_start >= 0 and menu_filter_end > menu_filter_start else ""
    escape_filter_ok = "event.key() == Qt.Key_Escape" in menu_filter and "obj.window() is self" in menu_filter and "self.toggle_game_menu()" in menu_filter
    check(game_menu_style_ok and guide_before_slot and escape_filter_ok and (ROOT / "tools" / "test_game_menu_restore.py").is_file(), "V1.1.0 pause-menu design and input routing restored", "theme cards and selection outlines match reference; Escape and central GUIDE reach the menu")
    library_save_test_path = ROOT / "tools" / "test_library_favorites_saves20.py"
    library_save_test_source = library_save_test_path.read_text(encoding="utf-8-sig", errors="replace") if library_save_test_path.is_file() else ""
    library_favorites_ok = (
        "self.library_favorite_button.clicked.connect(self.toggle_selected_library_favorite)" in about_source
        and "self.library_favorites_filter_button.clicked.connect(self.toggle_library_favorites_filter)" in about_source
        and '"favorites": sorted(self._library_favorites)' in about_source
        and "_library_favorites_only" in about_source
        and "★ " in about_source
    )
    saves_styles_source = read_styles_source(ROOT, encoding="utf-8-sig")
    windowed_saves_qss = saves_styles_source.split('#SavesPage[saveLayoutMode="windowed"] #StateSlotButton {', 1)[1].split('}', 1)[0] if '#SavesPage[saveLayoutMode="windowed"] #StateSlotButton {' in saves_styles_source else ""
    fullscreen_saves_qss = saves_styles_source.split('#SavesPage[saveLayoutMode="fullscreen"] #StateSlotButton {', 1)[1].split('}', 1)[0] if '#SavesPage[saveLayoutMode="fullscreen"] #StateSlotButton {' in saves_styles_source else ""
    saves_qss_metrics_ok = (
        "min-height: 28px;" in windowed_saves_qss and "max-height: 28px;" in windowed_saves_qss
        and "min-height: 25px;" in fullscreen_saves_qss and "max-height: 26px;" in fullscreen_saves_qss
    )
    twenty_save_slots_ok = (
        saves_qss_metrics_ok
        and "SAVE_SLOT_COUNT = 20" in saves_module_source
        and "for slot in range(1, SAVE_SLOT_COUNT + 1):" in about_source
        and "QScrollArea()" in about_source
        and "def _apply_saves_page_presentation(self, force=False):" in about_source
        and "self.saves_info.setVisible(fullscreen)" in about_source
        and "height = CARD_ROW_HEIGHT_FULLSCREEN if fullscreen else CARD_ROW_HEIGHT_WINDOWED" in about_source
        and "CARD_ROW_HEIGHT_FULLSCREEN = 26" in (ROOT / "gui" / "ui_metrics.py").read_text(encoding="utf-8")
        and "CARD_ROW_HEIGHT_WINDOWED = 28" in (ROOT / "gui" / "ui_metrics.py").read_text(encoding="utf-8")
        and "Qt.ScrollBarAsNeeded if fullscreen else Qt.ScrollBarAlwaysOff" in about_source
        and "saves_layout.setContentsMargins(14, 8, 14, 8)" in about_source
        and "saves_layout.setContentsMargins(18, 18, 18, 18)" in about_source
        and "self.state_slots_grid.setContentsMargins(2, 0, 2, 0)" in about_source
        and "self.state_slots_grid.setVerticalSpacing(1)" in about_source
        and "self.state_slots_grid.setVerticalSpacing(4)" in about_source
        and 'saveLayoutMode="windowed"' in read_styles_source(ROOT, encoding="utf-8-sig")
        and 'saveLayoutMode="fullscreen"' in read_styles_source(ROOT, encoding="utf-8-sig")
        and "self.state_slots_scroll.ensureWidgetVisible(new_button, 0, 0)" in about_source
        and "and self._saves_page_is_fullscreen()" in about_source
        and "SAVE_SLOT_COUNT = 20" in bridge_source
        and "for slot in range(1, SAVE_SLOT_COUNT + 1):" in bridge_source
        and r"\.state(?:[1-9]|1[0-9]|20)$" in bridge_source
    )
    check(library_favorites_ok and twenty_save_slots_ok and library_save_test_path.is_file()
          and "Library favourites / 20-slot save regression checks" in library_save_test_source,
          "Persistent Library favourites and twenty mode-aware save slots", "favourites stored in library.json; windowed mode hides the legend and scrollbar with 28px two-line rows; fullscreen keeps the original scrollbar policy, 25/26px rows and help")
    library_count_layout_ok = (
        "library_title_bar.addWidget(self.library_count_label)" in about_source
        and "library_toolbar.addWidget(self.library_count_label)" not in about_source
        and "metrics.horizontalAdvance(sample) for sample in counter_samples" in about_source
        and "Qt.AlignRight | Qt.AlignVCenter" in about_source
    )
    check(library_count_layout_ok, "Library count label no longer clipped", "full games/favourites counter has its own title-row space and a font/DPI-aware minimum width")
    library_card_test = ROOT / "tools" / "test_library_card_presentation.py"
    library_card_test_source = library_card_test.read_text(encoding="utf-8-sig", errors="replace") if library_card_test.is_file() else ""
    library_card_ui_ok = (
        library_card_test.is_file()
        and (ROOT / "gui" / "ui_metrics.py").is_file()
        and "class LibraryGameDelegate" in (ROOT / "gui" / "main_window_library.py").read_text(encoding="utf-8-sig", errors="replace")
        and "drawRoundedRect" in (ROOT / "gui" / "main_window_library.py").read_text(encoding="utf-8-sig", errors="replace")
        and "def show_system_information(self):" in about_source
        and "SystemInformationDialog" in about_source
        and '("archive", "Архивы")' not in about_source
        and "LibraryCardPresentationTests" in library_card_test_source
    )
    check(library_card_ui_ok, "Library themed cards and About system-info dialog", "shared card metrics, painted selection card, no archive-only filter entry and themed copyable diagnostics")
    bridge_source = (ROOT / "gui" / "bridge.py").read_text(encoding="utf-8-sig", errors="replace") if (ROOT / "gui" / "bridge.py").is_file() else ""
    check('engine == "nestopia"' in bridge_source and 'pixel_format_setter(self.RETRO_PIXEL_FORMAT_XRGB8888)' in bridge_source and 'effective=XRGB8888(1)' in bridge_source, "Nestopia native pixel format forced at runtime", "Python configures the existing native setter before retro_load_game; does not depend on bridge DLL rebuild")
    check('option_aspect == "4:3"' in bridge_source and '"nestopia_aspect": aspect' in bridge_source and "1.15 <= ratio <= 1.50" in bridge_source, "Nestopia core aspect follows shared Aspect selection", "4:3 stays stable; Native uses guarded core-reported ratio; frontend still controls 16:9 viewport")
    # Keep factual core/ROM/save/error logs; remove the settings dump and per-frame probe spam.
    operational_log_ok = ("_log_settings_runtime_audit" not in about_source
                          and "[SETTINGS][AUDIT]" not in about_source
                          and "[AUDIO][PROBE]" not in bridge_source
                          and "_audio_probe_frames" not in bridge_source
                          and "GET_VARIABLE {key}" not in bridge_source
                          and "callback armed" not in bridge_source
                          and "[AUDIO][FM_PSG]" not in bridge_source)
    main_source_for_logs = (ROOT / "main.py").read_text(encoding="utf-8-sig", errors="replace")
    optional_diagnostics_ok = ("_write_diagnostic_details" in main_source_for_logs
                               and 'BLACKBOXEMU_DIAGNOSTICS' in main_source_for_logs
                               and 'BLACKBOXEMU_FRAME_PROFILE' in main_source_for_logs)
    check(operational_log_ok and "_DiscardTextStream" in main_source_for_logs and "_global_exception_hook" in main_source_for_logs and optional_diagnostics_ok, "Quiet runtime and opt-in diagnostic logging", "default launch remains quiet; diagnostics/profile can be opted into with environment variables without extra root BAT wrappers")
    py_source_text = "\n".join(path.read_text(encoding="utf-8-sig", errors="replace") for path in python_files)
    py311_bad_fstring = bool(re.search(r'f"[^"\n]*\{[^}\n]*\.get\("', py_source_text))
    check(not py311_bad_fstring, "Python 3.11 f-string compatibility", "no same-quote nested dict.get f-string expressions in source")
    legal_summary = ROOT / "LICENSES" / "BLACKBOXEMU_LICENSE_AND_COMPONENTS.txt"
    legal_date_ok = legal_summary.is_file() and "Notice/source metadata review: 01.12.2026" in legal_summary.read_text(encoding="utf-8-sig", errors="replace")
    check(legal_date_ok, "Historical legal-audit date", "current notice metadata is dated 01.12.2026; previous full audit date is retained separately")
    license_dir = ROOT / "LICENSES"
    license_files = sorted(p.name for p in license_dir.glob("*.txt")) if license_dir.is_dir() else []
    license_date_check = (
        len(license_files) == 37
        and len(license_files) == len(set(license_files))
        and all(not re.search(r"V1\.1\.[12]|2026-10-11", (license_dir / name).read_text(encoding="utf-8", errors="replace")) for name in license_files)
        and "Release date: 2026-12-01" in (license_dir / "THIRD_PARTY_NOTICES.txt").read_text(encoding="utf-8", errors="replace")
        and "Previous full audit: 2026-10-26" in (license_dir / "THIRD_PARTY_NOTICES.txt").read_text(encoding="utf-8", errors="replace")
        and "Notice/source metadata review: 2026-12-01" in (license_dir / "THIRD_PARTY_NOTICES.txt").read_text(encoding="utf-8", errors="replace")
    )
    check(license_date_check, "Flat consolidated license set and dates", f"{len(license_files)} unique license/notice TXT files; release target 2026-12-01 and metadata review 2026-12-01; historical upstream dates preserved")
    genesis_notice = (license_dir / "GENESIS_PLUS_GX_UPSTREAM_CORE_LICENSE.txt").read_text(encoding="utf-8", errors="replace") if (license_dir / "GENESIS_PLUS_GX_UPSTREAM_CORE_LICENSE.txt").is_file() else ""
    third_party_notice = (license_dir / "THIRD_PARTY_NOTICES.txt").read_text(encoding="utf-8", errors="replace") if (license_dir / "THIRD_PARTY_NOTICES.txt").is_file() else ""
    concise_genesis_notice_ok = (
        "may not be sold" in genesis_notice
        and "WINDOWS x64 / LIBRETRO THIRD-PARTY NOTICES" in genesis_notice
        and "Nuked OPN2" in genesis_notice
        and "MAME CHD interface" in genesis_notice
        and "LGPL-2.1.txt" in genesis_notice
        and "CC0-1.0.txt" in genesis_notice
        and "b7e79b3641eb2e322c5ba29903352e115887e83c" in genesis_notice
        and "non-commercial" in third_party_notice
        and "https://github.com/libretro/bsnes-libretro" in third_party_notice
        and "https://github.com/libretro/nestopia" in third_party_notice
        and "exact build provenance is not independently" in third_party_notice
    )
    check(concise_genesis_notice_ok, "Compact Windows x64 core notices and distribution terms", "required Genesis terms, relevant third-party notices, pinned source reference and component identities are present")

    # Audit source-level path redirection; comments may mention AppData/TEMP, but code must not query profile env vars or default temp APIs.
    runtime_sources = [ROOT / "main.py", ROOT / "gui" / "bridge.py", ROOT / "gui" / "main_window.py", ROOT / "gui" / "main_window_archive.py", ROOT / "gui" / "main_window_library.py", ROOT / "gui" / "main_window_input.py", ROOT / "gui" / "video_widgets.py", ROOT / "gui" / "settings_panel.py", ROOT / "gui" / "settings_pages.py", ROOT / "gui" / "settings_store.py", ROOT / "gui" / "settings_widgets.py", ROOT / "gui" / "settings_constants.py", ROOT / "gui" / "settings_shader_dialogs.py", ROOT / "gui" / "style_themes.py", ROOT / "gui" / "style_settings.py", ROOT / "gui" / "style_saves.py", ROOT / "gui" / "style_library.py", ROOT / "gui" / "style_game_menu.py", ROOT / "gui" / "bios_catalog.py"]
    runtime_text = "\n".join(p.read_text(encoding="utf-8-sig", errors="replace") for p in runtime_sources if p.is_file())
    forbidden_access_patterns = [
        r"os\.getenv\(\s*['\"](?:APPDATA|LOCALAPPDATA|USERPROFILE|TEMP|TMP)['\"]",
        r"os\.environ\.get\(\s*['\"](?:APPDATA|LOCALAPPDATA|USERPROFILE|TEMP|TMP)['\"]",
        r"os\.environ\[\s*['\"](?:APPDATA|LOCALAPPDATA|USERPROFILE|TEMP|TMP)['\"]\s*\]",
        r"tempfile\.(?:gettempdir|mkstemp)\s*\(", r"Path\.home\s*\(", r"expanduser\s*\("
    ]
    forbidden_matches = [pat for pat in forbidden_access_patterns if re.search(pat, runtime_text, flags=re.IGNORECASE)]
    build_path_ok = all(token in build_bat for token in ("set \"tmp=%cd%\\build\\temp\"", "set \"temp=%cd%\\build\\temp\"", "set \"tmpdir=%cd%\\build\\temp\""))
    main_source = (ROOT / "main.py").read_text(encoding="utf-8-sig", errors="replace")
    project_fences_ok = (
        "os.path.realpath" in (ROOT / "gui" / "settings_store.py").read_text(encoding="utf-8-sig", errors="replace")
        and "def _ensure_project_directory" in bridge_source
        and '".bb_runtime"' in bridge_source
        and "def _remove_empty_runtime_temp_dir" in bridge_source
        and "RotatingFileHandler" not in main_source
        and "log_dir.mkdir" not in main_source
        and ":unsafe_project_paths" in build_bat
        and not any(token in build_bat for token in ("%localappdata%", "%appdata%", "%temp%\\blackboxemubuild"))
    )
    check(not forbidden_matches and build_path_ok and project_fences_ok and "tempfile.mkdtemp" in runtime_text and "dir=runtime_temp_dir" in (ROOT / "gui" / "main_window_archive.py").read_text(encoding="utf-8-sig", errors="replace"), "Portable storage path audit", "project-local data; hidden runtime staging is removed on exit; normal launch has no runtime log, optional diagnostics stay under build/logs; no OS TEMP fallback" if not forbidden_matches and build_path_ok and project_fences_ok else f"forbidden={forbidden_matches}; builder_project_temp={build_path_ok}; realpath_fences={project_fences_ok}")

    pycache = [p for p in ROOT.rglob("__pycache__")]
    pyc = [p for p in ROOT.rglob("*.pyc")]
    check(not pycache and not pyc, "Release tree cache hygiene", "no __pycache__ or .pyc" if not pycache and not pyc else f"pycache={len(pycache)} pyc={len(pyc)}")

    mode_label = "SOURCE-ONLY AUDIT (native binaries excluded)" if SOURCE_ONLY_MODE else ("BUILD (hash equality skipped)" if BUILD_MODE else "RELEASE AUDIT (hash equality enabled)")
    print(f"\nMode: {mode_label}")
    print(f"Summary: {len(PASSES)} passed, {len(ERRORS)} failed.")
    if ERRORS:
        print("This is a static preflight only; it does not certify Windows GUI/audio/video runtime.")
        return 1
    print("Static preflight PASSED. Windows runtime validation remains a separate release step.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
