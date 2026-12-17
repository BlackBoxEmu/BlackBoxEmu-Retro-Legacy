#!/usr/bin/env python3
"""Release guardrails for the bundled third-party license/notice set."""
from __future__ import annotations
import ast
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
errors: list[str] = []
passed = 0

def check(ok: bool, label: str, detail: str = "") -> None:
    global passed
    if ok:
        passed += 1
        print(f"[PASS] {label}" + (f": {detail}" if detail else ""))
    else:
        errors.append(label + (f": {detail}" if detail else ""))
        print(f"[FAIL] {label}" + (f": {detail}" if detail else ""))


def synthetic_x64_pe(tag: bytes, mgba_version: str | None = None) -> bytes:
    """Small structurally valid PE32+ fixture for updater unit tests."""
    import struct
    data = bytearray(0xA0)
    data[:2] = b"MZ"
    struct.pack_into("<I", data, 0x3C, 0x80)
    data[0x80:0x84] = b"PE\0\0"
    struct.pack_into("<H", data, 0x84, 0x8664)  # AMD64
    struct.pack_into("<H", data, 0x98, 0x20B)   # PE32+
    data.extend(tag)
    if mgba_version:
        data.extend(b"VERSION\0\0\0" + mgba_version.encode("ascii") + b"\0")
    return bytes(data)

license_dir = ROOT / "LICENSES"
license_paths = sorted(license_dir.glob("*.txt")) if license_dir.is_dir() else []
license_names = [p.name for p in license_paths]
check(len(license_names) == 36, "Flat license inventory", f"actual={len(license_names)}, expected=36")
check(len(license_names) == len(set(license_names)), "No duplicate license basenames")

required = {
    "7ZIP_EXTRA_README.txt", "7ZIP_EXTRA_METADATA.txt", "7ZIP_EXTRA_HISTORY.txt", "7ZIP_EXTRA_SOURCE_OFFER.txt", "SDL2_RUNTIME_README.txt", "SDL2_RELEASE_METADATA.txt",
    "7ZIP_EXTRA_LICENSE.txt", "APACHE-2.0.txt", "BLACKBOXEMU_LICENSE_AND_COMPONENTS.txt", "BLACKBOXEMU_COPYRIGHT_NOTICE.txt",
    "BLACKBOXEMU_SOURCE_LICENSE.txt", "BSNES_BLARGG_NTSC_NOTICE.txt", "BSNES_UPSTREAM_LICENSE.txt",
    "CC0-1.0.txt", "GENESIS_PLUS_GX_UPSTREAM_CORE_LICENSE.txt", "GPL-2.0.txt", "GPL-3.0.txt",
    "LEGAL_README_RU.txt", "LGPL-2.1.txt", "LGPL-3.0.txt", "LIBRETRO_API_MIT_LICENSE.txt",
    "MIT_HYLLIAN_XBR.txt", "PSF-2.0.txt", "PYINSTALLER_LICENSE_NOTICE.txt", "PYQT5_LICENSE_NOTICE.txt",
    "QT_LICENSE_NOTICE.txt", "SAMEBOY_EXPAT_LICENSE.txt", "SDL2_ZLIB_LICENSE.txt",
    "SEGA_TRADEMARK_NOTICE.txt", "SHADERS_XBRZ_NOTICE.txt", "THIRD_PARTY_NOTICES.txt", "UNRAR_LICENSE.txt",
    "MPL-2.0.txt", "MGBA_UPSTREAM_CORE_NOTICE.txt", "ONEFILE_QT_RELINK_GUIDE_RU.txt", "SOURCE_REVISION_REGISTER_RU.txt",
}
check(set(license_names) == required, "Exact flat LICENSES file list", f"missing={sorted(required-set(license_names))}; unexpected={sorted(set(license_names)-required)}")
check(all(p.stat().st_size > 80 for p in license_paths), "No empty/truncated license or notice files")

sdl_metadata = (ROOT / "LICENSES/SDL2_RELEASE_METADATA.txt").read_text(encoding="utf-8", errors="replace") if (ROOT / "LICENSES/SDL2_RELEASE_METADATA.txt").is_file() else ""
sdl_readme = (ROOT / "LICENSES/SDL2_RUNTIME_README.txt").read_text(encoding="utf-8", errors="replace") if (ROOT / "LICENSES/SDL2_RUNTIME_README.txt").is_file() else ""
check("Version: 2.32.10" in sdl_metadata and "Upstream source commit: 5d249570393f7a37e037abf22cd6012a4cc56a71" in sdl_metadata and "SHA-256 (SDL2.dll): b37740a72a7a9706216df9f0134894bb7a850b356fd149398c67d874cbcfacb4" in sdl_metadata and "SHA-256 (input archive SDL2.zip): 6db03f53638174815e2b2424be69a302a94718d3a2c0da8772e463be0ce16547" in sdl_metadata, "SDL2 2.32.10 runtime release identity and input provenance are recorded")
check((ROOT / "SDL2.dll").is_file() and hashlib.sha256((ROOT / "SDL2.dll").read_bytes()).hexdigest() == "b37740a72a7a9706216df9f0134894bb7a850b356fd149398c67d874cbcfacb4" and b"SDL2-2.32.10" in (ROOT / "SDL2.dll").read_bytes(), "SDL2 2.32.10 runtime hash and embedded version marker match release metadata")
check("distribute this file with the sdl runtime environment" in sdl_readme.casefold(), "Official SDL runtime README retained")

sevenzip_metadata_path = ROOT / "LICENSES/7ZIP_EXTRA_METADATA.txt"
sevenzip_metadata = sevenzip_metadata_path.read_text(encoding="utf-8", errors="replace") if sevenzip_metadata_path.is_file() else ""
sevenzip_readme = (ROOT / "LICENSES/7ZIP_EXTRA_README.txt").read_text(encoding="utf-8", errors="replace") if (ROOT / "LICENSES/7ZIP_EXTRA_README.txt").is_file() else ""
sevenzip_expected = {
    "tools/7z/7za.exe": "dd3757f31c97e33776f2590317d4fb12f2da075db3dbb1e3f94d0f2a01d84ffa",
    "tools/7z/7za.dll": "2fcf9cea76d55f16c8c9113b63ffb82c66e96bc679b22459436031c252916551",
    "tools/7z/7zxa.dll": "25b19512a0482bca7db4b3e000f41ebe25bed40225dee4ccb86417b7e35a4f57",
}
check("Version: 26.06" in sevenzip_metadata and "Release date: 2026-11-06" in sevenzip_metadata and "Architecture: Windows x64 (PE32+ / AMD64)" in sevenzip_metadata, "7-Zip Extra 26.06 release identity is recorded")
check("7-Zip Extra 26.06" in sevenzip_readme and "standalone console version" in sevenzip_readme, "Official 7-Zip Extra 26.06 upstream README retained")
check((ROOT / "LICENSES" / "7ZIP_EXTRA_LICENSE.txt").is_file() and hashlib.sha256((ROOT / "LICENSES" / "7ZIP_EXTRA_LICENSE.txt").read_bytes()).hexdigest() == "39d2187b942cc88818dd959e53c6b7dddd152097a42061467c4d56050168d646" and "SHA-256 (LICENSES/7ZIP_EXTRA_LICENSE.txt): 39d2187b942cc88818dd959e53c6b7dddd152097a42061467c4d56050168d646" in sevenzip_metadata, "Official 7-Zip Extra License.txt kept verbatim")
check(all((ROOT / rel).is_file() and hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() == expected and f"SHA-256 ({rel}): {expected}" in sevenzip_metadata for rel, expected in sevenzip_expected.items()), "7-Zip Extra x64 files match exact release SHA-256 values")
check("Source package SHA-256 (received archive): 396c180f12d2247c24b0b1fcd482c6fc2a2700f61211ffede1061dd971f5e104" in sevenzip_metadata and "7z2606-extra.7z" in sevenzip_metadata and "7-Zip Extra: 26.06" in sevenzip_metadata, "7-Zip source archive identity/hash is documented")
check("SHA-256 (LICENSES/7ZIP_EXTRA_README.txt): 2c4ff75bfd65fb994b51d68f579b8d64ba9199c72b4cd88af0103f8bea390d03" in sevenzip_metadata, "7-Zip README digest recorded in metadata")

critical_texts = {
    "GPL-2.0.txt": "GNU GENERAL PUBLIC LICENSE",
    "GPL-3.0.txt": "GNU GENERAL PUBLIC LICENSE",
    "LGPL-2.1.txt": "GNU LESSER GENERAL PUBLIC LICENSE",
    "LGPL-3.0.txt": "GNU LESSER GENERAL PUBLIC LICENSE",
    "PSF-2.0.txt": "PYTHON SOFTWARE FOUNDATION LICENSE VERSION 2",
    "APACHE-2.0.txt": "Apache License",
    "PYINSTALLER_LICENSE_NOTICE.txt": "Bootloader Exception",
    "GENESIS_PLUS_GX_UPSTREAM_CORE_LICENSE.txt": "may not be sold",
    "UNRAR_LICENSE.txt": "The UnRAR utility may be freely distributed. It is allowed to distribute UnRAR inside of other software packages.",
    "THIRD_PARTY_NOTICES.txt": "Release date: 2026-12-18",
    "MPL-2.0.txt": "Mozilla Public License Version 2.0",
    "MGBA_UPSTREAM_CORE_NOTICE.txt": "mGBA Libretro Core",
    "7ZIP_EXTRA_LICENSE.txt": "Copyright (C) 1999-2026 Igor Pavlov.",
    "7ZIP_EXTRA_HISTORY.txt": "26.06          2026-11-06",
    "7ZIP_EXTRA_SOURCE_OFFER.txt": "7z2606-src.7z",
}
for name, marker in critical_texts.items():
    content = (license_dir / name).read_text(encoding="utf-8", errors="replace") if (license_dir / name).is_file() else ""
    check(marker.casefold() in content.casefold(), f"License marker {name}", marker)

unrar_text = (license_dir / "UNRAR_LICENSE.txt").read_text(encoding="utf-8", errors="replace")
check("No person or company may charge a fee" not in unrar_text, "UnRAR notice no longer contains the obsolete fee clause")
check("cannot be used to develop RAR (WinRAR) compatible archiver" in unrar_text and "provenance has not been independently verified" in unrar_text, "UnRAR use restriction and provenance caveat are explicit")
genesis_text = (license_dir / "GENESIS_PLUS_GX_UPSTREAM_CORE_LICENSE.txt").read_text(encoding="utf-8", errors="replace")
third_party_text = (license_dir / "THIRD_PARTY_NOTICES.txt").read_text(encoding="utf-8", errors="replace")
check(all(token in genesis_text for token in ["Copyright (c) 1998-2003 Charles MacDonald", "2007-2026 Eke-Eke", "not be sold", "commercial", "Nuked OPN2", "Tremor", "minimp3", "MAME CHD interface", "dr_flac", "Zstandard", "LZMA SDK", "Blip Buffer", "b7e79b3641eb2e322c5ba29903352e115887e83c"]), "Compact Genesis Plus GX primary license and Windows/libretro notices are present")
check("non-commercial" in third_party_text and "may not be sold" in genesis_text and "commercial product or activity" in third_party_text, "Release classification reflects Genesis Plus GX conditions")
check(next(item for item in json.loads((ROOT / "LICENSES/SOURCE_REVISION_MANIFEST.json").read_text(encoding="utf-8"))["core_source_records"] if item["component"] == "Nestopia libretro core")["license"] == "GPL-2.0-or-later", "Pinned Nestopia README license option is recorded as GPL-2.0-or-later")
check("nes_ntsc" in third_party_text and "LGPL-2.1-or-later" in third_party_text and "2006-2007 Shay Green" in third_party_text, "Nestopia upstream README nested nes_ntsc LGPL notice is preserved")
check("https://github.com/libretro/bsnes-libretro" in third_party_text and "https://github.com/libretro/nestopia" in third_party_text and "config/core_manifest.json" in third_party_text, "Upstream source references and binary-hash scope are documented")
check("PySDL2 0.9.17" in third_party_text and "public-domain" in third_party_text and "https://pypi.org/project/PySDL2/0.9.17/" in third_party_text, "PySDL2 wrapper public-domain grant and pinned upstream release are documented separately from SDL2.dll")
check("SOURCE REFERENCES AND BINARY IDENTIFICATION" in third_party_text and "source-to-binary correspondence has not been independently verified" in third_party_text and "SHA-256 values identify the exact supplied binary bytes" in third_party_text, "GPL/LGPL source-to-binary verification limits are disclosed rather than overstated")
check("GameCube- and Wii-specific ports" in genesis_text and "LGPL-2.1.txt" in genesis_text and "CC0-1.0.txt" in genesis_text, "Platform-specific aggregate license text is summarized without removing relevant full licenses")

spec_path = ROOT / "build_blackbox_exe.spec"
spec_text = spec_path.read_text(encoding="utf-8", errors="replace")
try:
    spec_tree = ast.parse(spec_text)
    assignment = next(n for n in spec_tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "RUNTIME_LICENSE_FILES" for t in n.targets))
    runtime_names = ast.literal_eval(assignment.value)
except Exception as exc:
    runtime_names = []
    check(False, "Parse runtime license payload", repr(exc))
else:
    check(len(runtime_names) == len(set(runtime_names)), "ONEFILE runtime license list has no duplicates")
    runtime_required = required - {"7ZIP_EXTRA_README.txt", "7ZIP_EXTRA_METADATA.txt", "7ZIP_EXTRA_HISTORY.txt", "SDL2_RUNTIME_README.txt", "SDL2_RELEASE_METADATA.txt"}
    check(set(runtime_names) == runtime_required, "ONEFILE embeds all canonical legal notices", f"runtime count={len(runtime_names)}")
    check(all((license_dir / name).is_file() for name in runtime_names), "Every static ONEFILE notice exists")
check({"ONEFILE_QT_RELINK_GUIDE_RU.txt", "SOURCE_REVISION_REGISTER_RU.txt"}.issubset(set(runtime_names)) and (license_dir / "SOURCE_REVISION_MANIFEST.json").is_file(), "ONEFILE legal payload includes source/relink guide and provenance manifest")

check("No license/copying/notice files found in the pinned PyQt5 distributions" in spec_text, "Fail-closed check for PyQt5 license files")
check("if not _qt_license_files:" in spec_text and "_qt_declares_lgpl3" in spec_text and "canonical project LGPLv3 text and Qt notice" in spec_text, "Qt license discovery supports omitted wheel folder only with explicit LGPLv3 metadata and canonical texts")
check("if not _python_license_sources:" in spec_text, "Fail-closed check for Python license files")
check("_qt_version_tuple < (5, 15, 19)" not in spec_text and "QT_VERSION_STR" in spec_text and "RUNTIME_BUILD_MANIFEST.txt" in spec_text, "Windows EXE build records the selected Qt runtime without an artificial version-string gate")
qt_security_notice = (license_dir / "QT_LICENSE_NOTICE.txt").read_text(encoding="utf-8", errors="replace")
check("CVE-2025-4211" in qt_security_notice and "QDir::tempPath()" in qt_security_notice and "QTemporaryDir" in qt_security_notice and "QSvgRenderer" in qt_security_notice and "5.15.2" in qt_security_notice and "no direct" in qt_security_notice.casefold(), "Qt notice records CVE scope, tested runtime and direct application API review")
check("_runtime_manifest.write_text" in spec_text and "Target: Windows x64" in spec_text and "SDL2 upstream commit:" in spec_text and "SDL2.dll SHA-256:" in spec_text and "7-Zip Extra: 26.06\\n" in spec_text and "7-Zip Extra 26.06" in spec_text, "Runtime build manifest includes SDL2 and 7-Zip Extra identities")
check("ROOT / 'LICENSES' / '7ZIP_EXTRA_README.txt'" in spec_text and "ROOT / 'LICENSES' / '7ZIP_EXTRA_METADATA.txt'" in spec_text and "7ZIP_EXTRA_HISTORY.txt" in spec_text, "ONEFILE includes 7-Zip Extra README, history and metadata under LICENSES")
check("MPL-2.0.txt" in spec_text and "MGBA_UPSTREAM_CORE_NOTICE.txt" in spec_text, "ONEFILE carries the mGBA MPL-2.0 license and binary notice")
check("mgba_libretro.dll" in spec_text, "ONEFILE embeds the fourth mGBA core")
check(all(f"'{package}': '{version}'" in spec_text for package, version in [("PyQt5", "5.15.11"), ("PyQt5-Qt5", "5.15.2"), ("PySDL2", "0.9.17"), ("PyInstaller", "6.22.3")]), "Spec pins fixed direct dependencies")
check("PyQt5-sip>=12.15,<13" in spec_text and "_sip_version" in spec_text, "Spec accepts the PyQt5-declared SIP compatibility range")

requirements = (ROOT / "requirements-build.txt").read_text(encoding="utf-8", errors="replace")
bat = (ROOT / "build_blackbox_exe.bat").read_text(encoding="ascii", errors="replace")
check(all(line in requirements for line in ["PyQt5==5.15.11", "PyQt5-Qt5==5.15.2", "PySDL2==0.9.17", "PyInstaller==6.22.3"]) and "PyQt5-sip>=12.15,<13" in requirements, "requirements-build pins agree with the supported PyQt5 SIP range")
environment_checker_path = ROOT / "tools" / "check_build_environment.py"
environment_checker = environment_checker_path.read_text(encoding="utf-8", errors="replace") if environment_checker_path.is_file() else ""
check(all(f'"{p}": "{v}"' in environment_checker for p, v in [("PyQt5", "5.15.11"), ("PyQt5-Qt5", "5.15.2"), ("PySDL2", "0.9.17"), ("PyInstaller", "6.22.3")]) and "SIP_REQUIREMENT = \">=12.15,<13\"" in environment_checker, "Standalone environment checker enforces fixed pins plus SIP range")
import sys
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "tools"))
try:
    from check_build_environment import is_supported_pyqt5_sip
    sip_range_behavior_ok = all(is_supported_pyqt5_sip(v) for v in ("12.17.1", "12.19.0", "12.20.0")) and not any(
        is_supported_pyqt5_sip(v) for v in ("12.14.9", "13.0.0", "invalid")
    )
except Exception:
    sip_range_behavior_ok = False
check(sip_range_behavior_ok, "SIP version range accepts 3.13/3.14 installed releases and rejects out-of-range versions", "12.19.0 and 12.20.0 pass; <12.15 and >=13 fail")
check('tools\\check_build_environment.py' in bat and 'Pinned build dependencies OK:' not in bat and '-c "import sys,struct; from importlib.metadata import version;' not in bat, "BAT uses standalone checker, avoiding CMD percent-expansion corruption")
selection = bat.split("\n:main\n", 1)[-1].split("rem Required payload check.", 1)[0]
check("call :try_runtime 3.13" in selection and "call :try_runtime 3.14" in selection
      and selection.find("call :try_runtime 3.13") < selection.find("call :try_runtime 3.14"),
      "Build tries Python 3.13 x64 first and Python 3.14 x64 only as fallback")
check(":validate_build_candidate" in bat and 'tools\\check_build_environment.py' in bat
      and "SUPPORTED_PYTHON = {(3, 13), (3, 14)}" in environment_checker,
      "Each exact-version candidate must pass x64, exact-pin/range and import checks; only 3.13/3.14 are accepted")
check(":try_launcher_diagnostic" not in bat and ":try_python_diagnostic" not in bat
      and "for %%V in (3.13 3.14 3.12 3.11)" not in bat,
      "Builder has no diagnostic fallback to Python 3.12/3.11")
check("--distpath \"%CD%\\dist\" build_blackbox_exe.spec" in bat and "dist\\BlackBoxEmu.exe" in bat and "--onedir" not in bat.casefold(), "Builder targets exactly one EXE, not onedir")
check('if not exist "%cd%\\dist" mkdir "%cd%\\dist"' in bat.casefold()
      and 'if not exist "%build_root%" goto :no_build_root' in bat.casefold()
      and 'if not exist "%log_dir%" goto :no_build_root' in bat.casefold()
      and 'if not exist "%tmp%" goto :no_build_root' in bat.casefold()
      and 'existing dist\\blackboxemu.exe could not be removed' in bat.casefold(),
      "Builder creates project-local build/log/temp/dist folders and refuses to leave a stale EXE after a failed build")


# The completed ONEFILE EXE must carry a verifiable SHA-256 text file beside it.
try:
    import tempfile
    from write_exe_sha256 import SIDECAR_NAME, write_sha256_sidecar

    with tempfile.TemporaryDirectory(prefix="bbemu-exe-sha256-test-") as temp_dir:
        fake_exe = Path(temp_dir) / "BlackBoxEmu.exe"
        fake_payload = b"synthetic BlackBoxEmu release executable"
        fake_exe.write_bytes(fake_payload)
        sidecar_path, returned_digest = write_sha256_sidecar(fake_exe)
        expected_digest = hashlib.sha256(fake_payload).hexdigest()
        sidecar_lines = sidecar_path.read_text(encoding="ascii").splitlines()
        sidecar_ok = (
            sidecar_path.parent == fake_exe.parent
            and sidecar_path.name == SIDECAR_NAME == "BlackBoxEmu_SHA256.txt"
            and returned_digest == expected_digest
            and sidecar_lines[0] == f"{expected_digest}  BlackBoxEmu.exe"
            and "# Release date: 18.12.2026" in sidecar_lines
        )
        check(sidecar_ok, "Built EXE SHA-256 TXT is written beside the executable and is sha256sum-compatible")
except Exception as exc:
    check(False, "Built EXE SHA-256 TXT is written beside the executable and is sha256sum-compatible", repr(exc))

check(
    "tools\\write_exe_sha256.py" in bat
    and "dist\\BlackBoxEmu_SHA256.txt" in bat
    and "SHA-256 sidecar creation failed" in bat
    and bat.find(' -m PyInstaller') < bat.find('tools\\write_exe_sha256.py "'),
    "Windows ONEFILE builder writes and verifies the SHA-256 TXT only after a successful EXE build",
)
check(
    'blackboxemu_sha256.txt' in bat.casefold()
    and 'existing sha-256 sidecar could not be removed' in bat.casefold(),
    "Builder removes stale EXE checksum files before starting a new build",
)


# Ensure source-only diagnostics/tests and BAT wrappers remain in the ZIP but are not data payloads in the one-file EXE.
try:
    spec_tree_for_payload = ast.parse(spec_text)
    datas_assignment = next(n for n in spec_tree_for_payload.body if isinstance(n, ast.Assign) and any(isinstance(tgt, ast.Name) and tgt.id == "datas" for tgt in n.targets))
    data_string_literals = [node.value for node in ast.walk(datas_assignment) if isinstance(node, ast.Constant) and isinstance(node.value, str)]
    source_only_excluded = not any(
        marker.casefold() in value.replace("\\", "/").casefold()
        for value in data_string_literals
        for marker in ("tools/test_", "tools/project_audit.py", "tools/run_full_diagnostics.py", ".bat")
    )
except Exception:
    source_only_excluded = False
check(source_only_excluded, "Test scripts and BATs are source-archive-only and excluded from EXE datas", "spec only bundles required runtime assets, configs, shaders and license notices")
check("project_passport_ru.txt" not in bat.casefold() and all(name in bat for name in ["tools\\test_startup_flicker_fix.py", "tools\\test_rom_core_matrix.py", "tools\\test_bios_content_detection.py"]) and all(phrase in bat.casefold() for phrase in ["startup-flicker regression test failed", "rom/core matrix regression tests failed", "bios detection/policy regression tests failed"]), "Builder omits internal passport and gates startup, ROM/core and BIOS regressions")
check(not any(name in bat for name in ["FULL_DIAGNOSTICS_TEST_GUIDE_RU.md", "gui\\full_diagnostics.py", "tools\\PROJECT_GUIDE_RU.md", "tools\\FEATURE_PACK_NOTES_RU.md"]), "Builder no longer hard-fails on removed, unused documentation/diagnostics modules")
check("tools\\test_release_licenses.py" in bat, "Builder executes this license regression test")
check("tools\\test_core_update_workflow.py" in bat and "tools/test_core_update_workflow.py" in (ROOT / "tools/release_preflight.py").read_text(encoding="utf-8"), "Builder and preflight require the future core-update workflow regression test")
check("tools\\check_build_environment.py" in bat, "Builder requires standalone build-environment validator")
check("LICENSES\\7ZIP_EXTRA_README.txt" in bat and "LICENSES\\7ZIP_EXTRA_METADATA.txt" in bat and "LICENSES\\7ZIP_EXTRA_LICENSE.txt" in bat and "LICENSES\\7ZIP_EXTRA_HISTORY.txt" in bat and "LICENSES\\7ZIP_EXTRA_SOURCE_OFFER.txt" in bat, "Windows builder requires 7-Zip Extra README, metadata, license, history and source locator")

version_info = (ROOT / "version_info.txt").read_text(encoding="utf-8", errors="replace")
license_root = (ROOT / "LICENSES/BLACKBOXEMU_LICENSE_AND_COMPONENTS.txt").read_text(encoding="utf-8", errors="replace")
build_bat = (ROOT / "build_blackbox_exe.bat").read_text(encoding="ascii", errors="replace")
check("2026-12-18" in version_info and "RELEASE_DATE=2026-12-18" in build_bat and "Release: V2.0" in license_root and "Notice/source metadata review: 01.12.2026" in license_root and "Previous full license audit: 26.10.2026" in license_root, "V2.0 release target and prior full license-audit date are recorded separately")
check(not (ROOT / "RELEASE_NOTES_V1.1.3_RU.md").exists() and not (ROOT / "BlackBoxEmu_PASSPORT_V1.1.3_RELEASE_RU.pdf").exists(), "Non-runtime release note and passport are not shipped in source bundle")
check("LICENSE_AUDIT_V1.1.3_RU.txt" not in spec_text and "BSNES_PROVENANCE.txt" not in spec_text and "BSNES_HASH_AUDIT_2026-10-10.txt" not in spec_text, "Internal duplicate audit documents are not bundled in EXE")
check(not any((license_dir / name).exists() for name in ["BSNES_PROVENANCE.txt", "BSNES_HASH_AUDIT_2026-10-10.txt", "GENESIS_PLUS_GX_PROVENANCE.txt", "NESTOPIA_PROVENANCE.txt"]), "Redundant provenance copies removed")

# Verify native core/bridge hashes directly against the canonical config manifest.
try:
    manifest = json.loads((ROOT / "config/core_manifest.json").read_text(encoding="utf-8"))
    mapping = {"genesis": "cores/genesis_plus_gx_libretro.dll", "bsnes": "cores/bsnes_libretro.dll", "nestopia": "cores/nestopia_libretro.dll", "mgba": "cores/mgba_libretro.dll", "bridge": "cores/bridge_wrapper.dll"}
    component_ok = True
    for key, relpath in mapping.items():
        path = ROOT / relpath
        actual = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ""
        component_ok &= bool(actual) and actual == str(manifest.get(key, {}).get("sha256", "")).lower()
    check(component_ok, "Core/bridge hashes internally consistent", "all four cores plus the native bridge match config/core_manifest.json")
except (OSError, ValueError, json.JSONDecodeError) as exc:
    check(False, "Read core hash manifest", str(exc))

# Live core hashes must not be copied into license/provenance/contract documents.
core_hash_values = {str(item.get("sha256", "")).lower() for item in manifest.values() if isinstance(item, dict)}
text_documents = [
    p for p in (ROOT / "LICENSES").glob("*") if p.is_file() and p.suffix.lower() in {".txt", ".json"}
]
text_documents.extend([ROOT / "config/libretro_contracts.json", ROOT / "LICENSES/SOURCE_REVISION_REGISTER_RU.txt"])
duplicate_hashes = []
for doc in text_documents:
    content = doc.read_text(encoding="utf-8", errors="replace").lower()
    for digest in core_hash_values:
        if len(digest) == 64 and digest in content:
            duplicate_hashes.append(f"{doc.relative_to(ROOT)}:{digest[:12]}")
check(not duplicate_hashes, "No duplicated live core SHA values in license/provenance/contract documents",
      "only config/core_manifest.json and build/release/BINARY_SHA256.txt hold generated core hashes" if not duplicate_hashes else ", ".join(duplicate_hashes))

# The public source tree should not regress into a mixed root-level document pile.
root_docs = {p.name for p in ROOT.iterdir() if p.is_file() and p.suffix.lower() in {".txt", ".md", ".pdf"}}
check(root_docs == {"README.md", "README_RU.txt", "START_HERE_RU.txt", "requirements-build.txt", "version_info.txt"} and not (ROOT / ".github").exists(), "Root GitHub package contains bilingual READMEs and build-critical TXT files", f"present={sorted(root_docs)}")
check(not (ROOT / "docs").exists(), "Internal audit reports removed from public source package")

# Verify every packaged PE DLL/EXE against the consolidated release hash inventory.
pe_manifest = ROOT / "build/release/BINARY_SHA256.txt"
pe_expected: dict[str, str] = {}
if pe_manifest.is_file():
    for line in pe_manifest.read_text(encoding="utf-8", errors="replace").splitlines():
        match = re.match(r"^([0-9a-f]{64})\s+\d+\s+(.+)$", line)
        if match:
            pe_expected[match.group(2).strip()] = match.group(1)
pe_actual = {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
             for p in ROOT.rglob("*") if p.is_file() and p.suffix.lower() in {".dll", ".exe"}}
pe_missing = sorted(set(pe_expected) - set(pe_actual))
pe_extra = sorted(set(pe_actual) - set(pe_expected))
pe_mismatched = sorted(
    (name, pe_expected[name], pe_actual[name])
    for name in set(pe_expected) & set(pe_actual)
    if pe_expected[name] != pe_actual[name]
)
pe_detail = (
    f"expected={len(pe_expected)}, actual={len(pe_actual)}, "
    f"missing={pe_missing}, extra={pe_extra}, hash_mismatches={pe_mismatched}"
)
check(len(pe_expected) == 10 and pe_expected == pe_actual,
      "All packaged PE DLL/EXE files match the consolidated SHA-256 manifest", pe_detail)

# Exercise the exact post-rebuild update path in an isolated synthetic release tree.
try:
    import contextlib
    import importlib
    import io
    import tempfile

    updater = importlib.import_module("update_release_hashes")
    original_values = (updater.ROOT, updater.CORE_MANIFEST, updater.PE_MANIFEST, updater.COMPONENTS)
    with tempfile.TemporaryDirectory(prefix="bbemu-hash-refresh-test-") as temp_dir:
        fake_root = Path(temp_dir)
        fake_components = dict(updater.COMPONENTS)
        all_pe_paths = list(fake_components.values()) + [
            "SDL2.dll", "tools/7z/7za.dll", "tools/7z/7zxa.dll",
            "tools/7z/7za.exe", "tools/unrar/UnRAR64.dll",
        ]
        initial_pe = {}
        fake_core = {}
        for index, relpath in enumerate(all_pe_paths):
            path = fake_root / relpath
            path.parent.mkdir(parents=True, exist_ok=True)
            tag = (f"synthetic-pe-{index}-initial").encode("ascii")
            payload = synthetic_x64_pe(tag, "0.11-212-abcdef0" if relpath.endswith("mgba_libretro.dll") else None)
            path.write_bytes(payload)
            digest = hashlib.sha256(payload).hexdigest()
            initial_pe[relpath] = (digest, len(payload))
            key = next((name for name, component_path in fake_components.items() if component_path == relpath), None)
            if key:
                fake_core[key] = {"sha256": digest, "file": Path(relpath).name}
                if key == "mgba":
                    fake_core[key]["libretro_info"] = {"display_version": "0.11-212"}
        core_path = fake_root / "config/core_manifest.json"
        pe_path = fake_root / "build/release/BINARY_SHA256.txt"
        core_path.parent.mkdir(parents=True, exist_ok=True)
        pe_path.parent.mkdir(parents=True, exist_ok=True)
        core_path.write_text(json.dumps(fake_core), encoding="utf-8")
        header = ["SYNTHETIC PE INVENTORY", "SHA256                                                           SIZE_BYTES   FILE", "---"]
        rows = [f"{digest} {size:12d}   {relpath}" for relpath, (digest, size) in initial_pe.items()]
        pe_path.write_text("\n".join(header + rows) + "\n", encoding="utf-8")

        # Simulate the bridge compiler producing a new binary; protected files stay untouched.
        bridge_path = fake_root / updater.BRIDGE_RELPATH
        bridge_payload = synthetic_x64_pe(b"synthetic-rebuilt-bridge-binary")
        bridge_path.write_bytes(bridge_payload)
        updater.ROOT = fake_root
        updater.CORE_MANIFEST = core_path
        updater.PE_MANIFEST = pe_path
        updater.COMPONENTS = fake_components
        with contextlib.redirect_stdout(io.StringIO()):
            update_rc = updater.main()
        refreshed_core = json.loads(core_path.read_text(encoding="utf-8"))
        refreshed_rows = {}
        for line in pe_path.read_text(encoding="utf-8").splitlines():
            match = re.match(r"^([0-9a-f]{64})\s+(\d+)\s+(.+)$", line)
            if match:
                refreshed_rows[match.group(3).strip()] = (match.group(1), int(match.group(2)))
        bridge_digest = hashlib.sha256(bridge_payload).hexdigest()
        positive_ok = (
            update_rc == 0
            and refreshed_core["bridge"]["sha256"] == bridge_digest
            and refreshed_rows[updater.BRIDGE_RELPATH] == (bridge_digest, len(bridge_payload))
            and all(refreshed_rows[name] == value for name, value in initial_pe.items() if name != updater.BRIDGE_RELPATH)
        )
        check(positive_ok, "Native bridge rebuild refreshes both core and consolidated PE manifests")

        # Updated upstream core DLLs are refreshable build inputs: refresh their
        # hashes/sizes in both inventories, while keeping unrelated PE files pinned.
        core_payloads = {
            key: synthetic_x64_pe(
                (f"synthetic-updated-{key}-core-binary").encode("ascii"),
                "0.12-300-abcdef1" if key == "mgba" else None,
            )
            for key in ("genesis", "bsnes", "nestopia", "mgba")
        }
        for key, payload in core_payloads.items():
            (fake_root / fake_components[key]).write_bytes(payload)
        with contextlib.redirect_stdout(io.StringIO()):
            core_update_rc = updater.main()
        refreshed_core = json.loads(core_path.read_text(encoding="utf-8"))
        refreshed_rows = {}
        for line in pe_path.read_text(encoding="utf-8").splitlines():
            match = re.match(r"^([0-9a-f]{64})\s+(\d+)\s+(.+)$", line)
            if match:
                refreshed_rows[match.group(3).strip()] = (match.group(1), int(match.group(2)))
        core_updates_ok = core_update_rc == 0
        for key, payload in core_payloads.items():
            relpath = fake_components[key]
            digest = hashlib.sha256(payload).hexdigest()
            core_updates_ok &= refreshed_core[key]["sha256"] == digest
            core_updates_ok &= refreshed_rows[relpath] == (digest, len(payload))
        core_updates_ok &= all(
            refreshed_rows[name] == value
            for name, value in initial_pe.items()
            if name not in set(fake_components.values())
        )
        core_updates_ok &= refreshed_core["mgba"]["libretro_info"]["display_version"] == "0.12-300"
        check(core_updates_ok,
              "Updated Libretro core DLLs refresh both canonical hash inventories",
              "all four core hashes/sizes update; mGBA version metadata is auto-read; every unrelated PE entry remains unchanged")

        # Unrelated PE files remain protected and cannot be silently blessed.
        core_before = core_path.read_bytes()
        pe_before = pe_path.read_bytes()
        (fake_root / "SDL2.dll").write_bytes(b"unauthorized-sdl-change")
        with contextlib.redirect_stdout(io.StringIO()):
            protected_rc = updater.main()
        check(protected_rc != 0 and core_path.read_bytes() == core_before and pe_path.read_bytes() == pe_before,
              "Hash updater rejects non-core PE changes without modifying manifests")
finally:
    updater.ROOT, updater.CORE_MANIFEST, updater.PE_MANIFEST, updater.COMPONENTS = original_values

print(f"Release license regression: {passed} passed, {len(errors)} failed")
if errors:
    print("FAILURES:")
    for error in errors:
        print(" - " + error)
    raise SystemExit(1)
