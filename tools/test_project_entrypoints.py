#!/usr/bin/env python3
"""Guard root Windows entrypoints against working-directory and mode regressions."""
from __future__ import annotations

from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
ROOT_BATS = (
    "build_blackbox_exe.bat",
    "build_bridge.bat",
    "rebuild_video_bridge.bat",
    "verify_project.bat",
    "run_diagnostics.bat",
    "run_frame_profile.bat",
    "run_full_diagnostics.bat",
)


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def read_bat(name: str) -> str:
    path = ROOT / name
    check(path.is_file(), f"root entrypoint is present: {name}")
    return path.read_text(encoding="utf-8-sig", errors="replace").lower()


def main() -> int:
    for name in ROOT_BATS:
        source = read_bat(name)
        raw = (ROOT / name).read_bytes()
        check("setlocal" in source, f"{name} scopes environment changes to the launcher")
        check('cd /d "%~dp0"' in source,
              f"{name} switches to its own project root instead of trusting the caller's cwd")
        check("chcp 65001" in source,
              f"{name} sets UTF-8 code page before handling project paths or output")
        check(not raw.startswith(b"\xef\xbb\xbf") and all(byte < 128 for byte in raw),
              f"{name} remains ASCII batch source without a UTF-8 BOM")
        guard_at = source.find("call :check_project_location")
        check_location_helper = source.find(r"tools\check_project_location.py")
        first_write_positions = [i for i in (
            source.find("mkdir"), source.find("for /d /r"),
            source.find('>"%log_file%"'), source.find('>>"%log_file%"'),
        ) if i >= 0]
        check(guard_at >= 0 and check_location_helper >= 0
              and all(guard_at < i for i in first_write_positions),
              f"{name} rejects Temp/WinRAR roots before any project file writes")

    verify = read_bat("verify_project.bat")
    check(r"tools\project_audit.py" in verify and '"%audit_rc%"' in verify,
          "project verification runs the audit and preserves its exit status")

    rebuild = read_bat("rebuild_video_bridge.bat")
    check("call build_bridge.bat" in rebuild
          and r"tools\update_release_hashes.py" in rebuild,
          "native bridge rebuild refreshes manifests only after compiling")
    check('if not "%bridge_rc%"=="0" goto :bridge_failed' in rebuild,
          "native bridge rebuild stops on compilation errors")

    bridge_bat = read_bat("build_bridge.bat")
    bridge_helper_path = ROOT / "tools" / "rebuild_native_bridge.py"
    check(bridge_helper_path.is_file()
          and r"tools\rebuild_native_bridge.py" in bridge_bat
          and "chcp 65001" in bridge_bat
          and "bridge.c -lwinmm" not in bridge_bat,
          "bridge BAT delegates native compilation instead of passing a Unicode source path directly to the compiler")
    bridge_helper = bridge_helper_path.read_text(encoding="utf-8")
    check(all(token in bridge_helper for token in (
        "_make_ascii_stage", "_windows_short_path", "shutil.copy2(source, staged_source)",
        "subprocess.run(", "os.replace(temporary_target, output)",
    )), "native bridge helper stages source in an ASCII-only directory and installs output with Unicode-safe APIs")
    stage_picker = bridge_helper.split("def _candidate_stage_parents", 1)[1].split("def _make_ascii_stage", 1)[0]
    check('root / "build" / "temp"' in stage_picker
          and "tempfile.gettempdir()" not in stage_picker
          and "for fallback in" not in stage_picker
          and "os.path.commonpath" in stage_picker,
          "native bridge staging is fenced to project build\\temp with no Windows/user Temp fallback")
    check('set "temp=%project_build_temp%"' in bridge_bat
          and 'set "tmp=%project_build_temp%"' in bridge_bat
          and 'set "tmpdir=%project_build_temp%"' in bridge_bat,
          "direct bridge builder redirects subprocess scratch files to project build\\temp")
    check("blackbox_keep_project_temp" in bridge_bat
          and r'rmdir /s /q "%project_build_temp%"' in bridge_bat,
          "standalone bridge build removes its reserved scratch tree after the helper returns")
    check(r'set "blackbox_keep_project_temp=1"' in rebuild
          and r'set "blackbox_keep_project_temp="' in rebuild
          and r'rmdir /s /q "%cd%\build\temp"' in rebuild,
          "bridge rebuild keeps scratch only through hash refresh, then removes it")
    check(r'rmdir /s /q "%cd%\build\temp"' in verify,
          "project audit removes its dedicated scratch tree after completion")
    spec_source = (ROOT / "build_blackbox_exe.spec").read_text(encoding="utf-8", errors="replace")
    check(all((ROOT / name).is_file() for name in (
              "run_diagnostics.bat", "run_frame_profile.bat", "run_full_diagnostics.bat"))
          and all(name not in spec_source for name in (
              "run_diagnostics.bat", "run_frame_profile.bat", "run_full_diagnostics.bat"))
          and "tools/test_" not in spec_source
          and "tools\\project_audit.py" not in spec_source,
          "diagnostic/test BATs and Python tests remain in source archive but are excluded from the EXE payload")

    guard_helper = ROOT / "tools" / "check_project_location.py"
    guard_source = guard_helper.read_text(encoding="utf-8")
    check(guard_helper.is_file() and "tempfile" not in guard_source
          and "mkdir(" not in guard_source and "open(" not in guard_source,
          "batch location guard only inspects paths and creates no temporary files")

    sys.path.insert(0, str(ROOT))
    import main as app_entry
    check(app_entry._is_project_root_in_temp(
        "/tmp/BlackBoxEmu-Temp/Rar$DRa0.498/BlackBoxEmu", ["/tmp/BlackBoxEmu-Temp"]
    ), "launcher refuses to start from WinRAR/OS Temp before writing portable data")
    check(not app_entry._is_project_root_in_temp(str(ROOT), ["/tmp/BlackBoxEmu-Temp"]),
          "launcher allows a normal permanent project directory")
    reported_temp_rar = "/opt/Temp-rar$dRa0.311-blackboxemu-tools-7z/BlackBoxEmu/game.rar"
    check(not app_entry._is_project_root_in_temp(reported_temp_rar, []),
          "a dropped archive path containing Temp-rar$ is not confused with the application project root")
    from tools.check_project_location import is_temporary_project_root
    check(not is_temporary_project_root(reported_temp_rar),
          "batch project-root guard does not blanket-reject archive-source path names")

    # Exercise the copy/compile/install pipeline under a Cyrillic project path. The
    # compiler call is mocked so this smoke test is portable and never replaces the
    # real bundled DLL; it verifies every argv path passed to the compiler is ASCII.
    sys.path.insert(0, str(ROOT))
    from tools import rebuild_native_bridge
    with tempfile.TemporaryDirectory(prefix="BlackBoxEmu-проверка-пути-") as tmp_root:
        unicode_root = Path(tmp_root) / "Проект BlackBoxEmu Fix 13"
        unicode_cores = unicode_root / "cores"
        unicode_cores.mkdir(parents=True)
        unicode_source = unicode_root / "bridge.c"
        unicode_source.write_bytes((ROOT / "bridge.c").read_bytes())
        stage = rebuild_native_bridge._make_ascii_stage()
        try:
            def fake_compiler(args, cwd, stdout, stderr, text, encoding, errors, check):
                check_fn = globals()["check"]
                check_fn(str(cwd).isascii(), "compiler working directory is ASCII-only")
                check_fn(all(str(arg).isascii() for arg in args[1:]),
                         "compiler arguments use ASCII staging paths even when project root is Cyrillic")
                output_arg = Path(args[args.index("-o") + 1])
                output_arg.write_bytes(b"MZ" + (b"test-bridge" * 512))
                return subprocess.CompletedProcess(args, 0, stdout="mock compiler success")

            with patch.object(rebuild_native_bridge.subprocess, "run", side_effect=fake_compiler):
                staged_dll = rebuild_native_bridge._compile(
                    stage, unicode_source, "mingw", "mock-gcc", ["-O2", "-std=c11", "-shared"]
                )
            destination = unicode_cores / "bridge_wrapper.dll"
            pending = unicode_cores / "bridge_wrapper.pending.dll"
            shutil.copy2(staged_dll, pending)
            os.replace(pending, destination)
            check(destination.is_file() and destination.read_bytes().startswith(b"MZ"),
                  "mock bridge artifact installs correctly into a Cyrillic-named project folder")
        finally:
            shutil.rmtree(stage, ignore_errors=True)

    build = read_bat("build_blackbox_exe.bat")
    log_init = build.find('set "log_file=%log_dir%\\build_%build_date%.log"')
    stale_exe_cleanup = build.find('if exist "%cd%\\dist\\blackboxemu.exe" del')
    stale_exe_log = build.find('existing dist\\blackboxemu.exe could not be removed')
    check(log_init >= 0 and stale_exe_cleanup >= 0 and stale_exe_log >= 0
          and log_init < stale_exe_cleanup < stale_exe_log,
          "release build initializes its log before stale-EXE cleanup can fail")
    check("automatic package installation: disabled" in build
          and "pip install" not in build,
          "release build does not silently install Python dependencies")
    check(r"tools\test_runtime_safety_regressions.py" in build
          and r'tools\test_runtime_safety_regressions.py >>"%log_file%"' in build,
          "release build blocks packaging when project-owned runtime temp cleanup regressions fail")
    separated_components = (
        r"gui\main_window_styles.py", r"gui\styles.py", r"gui\style_themes.py",
        r"gui\style_settings.py", r"gui\style_saves.py", r"gui\style_library.py",
        r"gui\style_game_menu.py", r"gui\settings_panel.py", r"gui\settings_store.py",
        r"gui\settings_widgets.py", r"gui\settings_constants.py", r"gui\settings_pages.py",
        r"gui\settings_shader_dialogs.py",
    )
    check(all(component in build for component in separated_components),
          "release build checks every separated settings/style module before invoking PyInstaller")

    print("PASS: build/test entrypoint paths, exit codes and build boundaries")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
