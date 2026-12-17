@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul 2>&1
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8:backslashreplace"
set "PYTHONUNBUFFERED=1"
cd /d "%~dp0" || exit /b 1
set "PYTHONDONTWRITEBYTECODE=1"
rem Always validate against the exact SDL2.dll shipped with this project.
set "PYSDL2_DLL_PATH=%CD%"
call :check_project_location
if errorlevel 1 exit /b 2

set "RELEASE_VERSION=2.0.1"
set "RELEASE_DATE=2026-12-18"
set "BUILD_DATE="
for /f "delims=" %%D in ('powershell.exe -NoProfile -NonInteractive -Command "Get-Date -Format yyyy-MM-dd" 2^>nul') do if not defined BUILD_DATE set "BUILD_DATE=%%D"
if not defined BUILD_DATE (
    echo [ERROR] Could not determine the actual build date using Windows PowerShell.
    echo [ERROR] Verify that powershell.exe is available, then retry.
    exit /b 3
)

rem Refuse output directories that are Windows junctions/symlinks to locations outside this project.
rem FOR /F captures DIR output so an empty link listing never prints localized "File Not Found" text.
for /f "delims=" %%L in ('dir /AL /B 2^>nul') do (
    for %%D in (build dist) do (
        if /I "%%L"=="%%D" goto :unsafe_project_paths
    )
)

rem Clean stale Python bytecode before preflight. An interrupted older build may have left it behind.
for /d /r "%CD%" %%D in (__pycache__) do @if exist "%%D" rmdir /s /q "%%D" >nul 2>&1
for /r "%CD%" %%F in (*.pyc) do @if exist "%%F" del /q "%%F" >nul 2>&1

set "BUILD_ROOT=%CD%\build"
set "LOG_DIR=%CD%\build\logs"
set "TMP=%CD%\build\temp"
set "TEMP=%CD%\build\temp"
set "TMPDIR=%CD%\build\temp"
if not exist "%BUILD_ROOT%" mkdir "%BUILD_ROOT%" >nul 2>&1
if not exist "%LOG_DIR%" mkdir "%LOG_DIR%" >nul 2>&1
if not exist "%TMP%" mkdir "%TMP%" >nul 2>&1
if not exist "%CD%\dist" mkdir "%CD%\dist" >nul 2>&1
if not exist "%BUILD_ROOT%" goto :no_build_root
if not exist "%LOG_DIR%" goto :no_build_root
if not exist "%TMP%" goto :no_build_root
if not exist "%CD%\dist" goto :no_build_root
rem Initialize the log before any operation that may fail, including stale-EXE cleanup.
set "LOG_FILE=%LOG_DIR%\build_%BUILD_DATE%.log"
>"%LOG_FILE%" echo BlackBoxEmu V%RELEASE_VERSION% ONEFILE build-prep - release %RELEASE_DATE% / build %BUILD_DATE%
>>"%LOG_FILE%" echo Project: %CD%
>>"%LOG_FILE%" echo Automatic package installation: DISABLED

rem Delete a prior EXE before building, so a failed build cannot leave a stale executable that looks current.
if exist "%CD%\dist\BlackBoxEmu.exe" del /q "%CD%\dist\BlackBoxEmu.exe" >nul 2>&1
if exist "%CD%\dist\BlackBoxEmu_SHA256.txt" del /q "%CD%\dist\BlackBoxEmu_SHA256.txt" >nul 2>&1
if exist "%CD%\dist\BlackBoxEmu.exe" (
    echo [ERROR] Cannot remove the previous dist\BlackBoxEmu.exe. Close any running instance and retry.
    >>"%LOG_FILE%" echo Existing dist\BlackBoxEmu.exe could not be removed; refusing to risk a stale release.
    exit /b 1
)
if exist "%CD%\dist\BlackBoxEmu_SHA256.txt" (
    echo [ERROR] Cannot remove the previous dist\BlackBoxEmu_SHA256.txt. Close any editor locking it and retry.
    >>"%LOG_FILE%" echo Existing SHA-256 sidecar could not be removed; refusing to risk a stale checksum.
    exit /b 1
)

echo ============================================================
echo BlackBoxEmu Retro Legacy V%RELEASE_VERSION% - ONEFILE EXE BUILD
echo Release date: %RELEASE_DATE%
echo Build-preparation date: %BUILD_DATE%
echo Target: Windows x64 single-file EXE with project-local writable data
echo Log: %LOG_FILE%
echo ============================================================
echo.
echo This script does not download or install software.
echo Python, PyInstaller, PyQt5, PySDL2 and MinGW-w64 GCC must already be available.
echo MinGW-w64 is required because each release build recompiles bridge_wrapper.dll from bridge.c.
echo The bundled project-local SDL2.dll is selected for PySDL2 validation.
echo.

call :main
set "BUILD_RC=%ERRORLEVEL%"
if "%BUILD_RC%"=="0" goto :build_success
goto :build_failed

:build_success
if exist "%TMP%" rmdir /s /q "%TMP%" >nul 2>&1
for %%A in ("dist\BlackBoxEmu.exe") do set "EXESIZE=%%~zA"
echo.
echo ============================================================
echo [PASS] BlackBoxEmu V%RELEASE_VERSION% ONEFILE build completed.
echo Output: %CD%\dist\BlackBoxEmu.exe
echo SHA-256: %CD%\dist\BlackBoxEmu_SHA256.txt
echo Size: %EXESIZE% bytes
echo Log: %LOG_FILE%
echo ============================================================
echo Test the EXE from a clean Windows x64 folder before release.
echo.
pause
endlocal & exit /b 0

:build_failed
if exist "%TMP%" rmdir /s /q "%TMP%" >nul 2>&1
echo.
echo [ERROR] Build failed. Full log follows:
echo ============================================================
if exist "%LOG_FILE%" type "%LOG_FILE%"
echo ============================================================
echo Check the first [ERROR] or [FAIL] entry above.
echo Log saved to: %LOG_FILE%
echo.
pause
endlocal & exit /b 1

:no_build_root
if exist "%TMP%" rmdir /s /q "%TMP%" >nul 2>&1
echo [ERROR] Could not create project-local build/log/temp/dist directories: %BUILD_ROOT% / %LOG_DIR% / %TMP% / %CD%\dist
echo.
pause
endlocal & exit /b 1


:unsafe_project_paths
echo [ERROR] A project output directory is a junction/symlink; portable build stopped for safety.
echo [ERROR] Move or remove the link and use ordinary folders inside the project.
pause
endlocal & exit /b 1

:main
rem Prefer Python 3.13 x64, then Python 3.14 x64. A candidate is selected only when
rem its interpreter identity, architecture, exact package pins, compatible ranges, and imports all pass.
rem No older/newer fallback and no package-manager commands are used.
echo [CHECK] Preferred build interpreter order: Python 3.13 x64, then Python 3.14 x64.
>>"%LOG_FILE%" echo Preferred build interpreter order: Python 3.13 x64, then Python 3.14 x64
set "PY_EXEC="
set "PY_ARGS="
set "PY_TAG="
call :try_runtime 3.13
if defined PY_EXEC goto :python_selected
call :try_runtime 3.14
if defined PY_EXEC goto :python_selected

echo [ERROR] No ready Python 3.13 or 3.14 x64 build environment was found.
echo [ERROR] The builder checked Python 3.13 first, then 3.14; each must satisfy every required build dependency version/range.
echo [ERROR] See the [FAIL] details for both candidates in the build log. Python 3.12 and other versions are not used.
>>"%LOG_FILE%" echo [ERROR] No ready Python 3.13 or 3.14 x64 environment; both preferred candidates were checked and rejected.
exit /b 1

:python_selected
set "PYTHON_LABEL=%PY_EXEC% %PY_ARGS% (Python %PY_TAG%, x64)"
echo [CHECK] Selected build interpreter: %PYTHON_LABEL%
>>"%LOG_FILE%" echo Selected build interpreter: %PYTHON_LABEL%
rem Required payload check. cores\bridge_wrapper.dll is intentionally not required here: the
rem build always recompiles it from the current bridge.c below. No source-file SHA-256 equality check is performed here.
echo [CHECK] Required release components...
echo [CHECK] Required GitHub source-only documentation and placeholders...
for %%G in (README.md README_RU.txt START_HERE_RU.txt .gitignore .gitattributes LICENSE cores\README.txt tools\7z\README.txt tools\unrar\README.txt tools\runtime_dependency_inventory.py tools\source_only_preflight.py verify_source_only.bat) do (
    if not exist "%%G" (
        echo [ERROR] Required repository file missing: %%G
        >>"%LOG_FILE%" echo Required repository file missing: %%G
        exit /b 1
    )
)
for %%F in (main.py build\release\CORE_UPDATE_WORKFLOW_RU.txt tools\check_project_location.py tools\run_full_diagnostics.py tools\test_startup_flicker_fix.py tools\test_rom_core_matrix.py tools\test_bios_content_detection.py tools\test_audio_output_device_selection.py tools\test_input_and_config_persistence_v11.py tools\test_audit_contract_regressions.py tools\test_deep_audit_regressions_2026.py tools\test_theme_switch_fps_fix.py tools\test_theme_switch_v116_visible_page.py gui\main_window.py gui\main_window_ui.py gui\main_window_styles.py gui\styles.py gui\style_themes.py gui\style_settings.py gui\style_saves.py gui\style_library.py gui\style_game_menu.py gui\settings_panel.py gui\settings_store.py gui\settings_widgets.py gui\settings_constants.py gui\settings_pages.py gui\settings_shader_dialogs.py gui\main_window_video.py gui\main_window_frame_loop.py gui\main_window_diagnostics.py gui\dialog_drag.py gui\main_window_library_controller.py gui\main_window_saves.py gui\main_window_libretro_tools.py gui\cht_cheats.py gui\runtime_settings.py gui\main_window_library.py gui\main_window_archive.py gui\main_window_input.py gui\video_widgets.py gui\status_bar.py gui\ui_metrics.py gui\video_modes.py gui\keyboard_profiles.py gui\controller_profiles.py gui\bios_catalog.py core_catalog.py BlackBoxEmu_Logo.ico BLACKBOXEMU_LOGO.png SDL2.dll LICENSES\BLACKBOXEMU_LICENSE_AND_COMPONENTS.txt LICENSES\SDL2_RUNTIME_README.txt LICENSES\SDL2_RELEASE_METADATA.txt LICENSES\7ZIP_EXTRA_README.txt LICENSES\7ZIP_EXTRA_METADATA.txt LICENSES\7ZIP_EXTRA_LICENSE.txt LICENSES\7ZIP_EXTRA_HISTORY.txt LICENSES\7ZIP_EXTRA_SOURCE_OFFER.txt LICENSES\GPL-3.0.txt LICENSES\GPL-2.0.txt LICENSES\LGPL-3.0.txt LICENSES\PSF-2.0.txt LICENSES\APACHE-2.0.txt LICENSES\PYINSTALLER_LICENSE_NOTICE.txt LICENSES\THIRD_PARTY_NOTICES.txt LICENSES\LEGAL_README_RU.txt LICENSES\MPL-2.0.txt LICENSES\MGBA_UPSTREAM_CORE_NOTICE.txt LICENSES\ONEFILE_QT_RELINK_GUIDE_RU.txt LICENSES\SOURCE_REVISION_REGISTER_RU.txt LICENSES\SOURCE_REVISION_MANIFEST.json tools\release_preflight.py tools\source_helpers.py tools\test_main_window_architecture.py tools\check_native_bridge_exports.py tools\test_runtime_regressions.py tools\test_runtime_settings_diff.py tools\test_shader_presentation_perf.py tools\test_runtime_safety_regressions.py tools\test_responsiveness_regressions.py tools\test_feature_pack_regressions.py tools\test_archive_badges_worker.py tools\test_library_card_presentation.py tools\project_audit.py tools\run_audit_test_pack.py run_audit_test_pack.bat tools\test_stage3_project_support.py tools\check_build_environment.py tools\rebuild_native_bridge.py bridge.c run_diagnostics.bat run_full_diagnostics.bat verify_project.bat tools\test_controller_profiles.py tools\test_controller_autodetect.py tools\test_controller_input_state_reconcile.py tools\test_xbox_one_guide_menu_fix.py tools\test_keyboard_profiles.py tools\test_video_fixes.py tools\test_region_support.py tools\test_nestopia_options.py tools\test_nestopia_style_restore.py tools\test_mgba_advanced_options.py tools\test_stick_controls.py tools\test_bios_external_paths.py tools\update_release_hashes.py tools\write_exe_sha256.py rebuild_video_bridge.bat tools\7z\7za.exe tools\7z\7za.dll tools\7z\7zxa.dll tools\unrar\UnRAR64.dll cores\genesis_plus_gx_libretro.dll cores\bsnes_libretro.dll cores\nestopia_libretro.dll cores\mgba_libretro.dll config\core_manifest.json config\libretro_contracts.json config\controller_layout_lock.json tools\test_core_catalog.py tools\test_context_status_bar.py tools\test_statusbar_inline_progress.py tools\test_stylesheet_scope_performance.py tools\test_settings_styles_lazy.py tools\test_ui_navigation_hotpath.py tools\test_library_tooltip_suppression.py tools\test_drag_hover_fastpath.py tools\test_async_directory_dialogs.py tools\test_release_preflight_json.py tools\test_game_menu_restore.py tools\test_settings_game_tools_migration.py tools\test_library_favorites_saves20.py tools\test_library_ui_latency.py tools\test_release_licenses.py tools\test_core_update_workflow.py tools\test_wasapi_shared_audio.py tools\test_first_frame_prewarm.py tools\test_v116_library_features.py tools\test_v116_paths_hud_status.py tools\test_fullscreen_statusbar_reuse.py tools\test_connected_controller_status_visibility.py tools\test_fullscreen_status_notification_logic.py tools\test_requested_ui_regressions.py tools\test_source_text_hygiene.py build_blackbox_exe.spec requirements-build.txt version_info.txt) do (
    if not exist "%%F" (
        echo [ERROR] Required release file missing: %%F
        >>"%LOG_FILE%" echo Required release file missing: %%F
        exit /b 1
    )
)

echo [CHECK] Verifying native bridge exports against the current source...
"%PY_EXEC%" %PY_ARGS% tools\check_native_bridge_exports.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 goto :bridge_auto_rebuild

rem The export set cannot detect implementation-only changes (for example runtime audio
rem failover), so every release build must recompile the bridge from the checked-in source.
goto :bridge_auto_rebuild

:bridge_auto_rebuild
echo [CHECK] Rebuilding native bridge from current bridge.c before packaging...
>>"%LOG_FILE%" echo Native bridge is rebuilt unconditionally so implementation changes are not hidden by an unchanged export set.
set "BLACKBOX_CC=mingw"
"%PY_EXEC%" %PY_ARGS% tools\rebuild_native_bridge.py >>"%LOG_FILE%" 2>&1
set "BRIDGE_REBUILD_RC=%ERRORLEVEL%"
set "BLACKBOX_CC="
if not "%BRIDGE_REBUILD_RC%"=="0" goto :bridge_rebuild_failed

echo [CHECK] Re-verifying native bridge exports after rebuild...
"%PY_EXEC%" %PY_ARGS% tools\check_native_bridge_exports.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 goto :bridge_recheck_failed
>>"%LOG_FILE%" echo Native bridge source rebuild and export verification passed.

goto :bridge_verified

:bridge_rebuild_failed
echo [ERROR] Automatic native bridge rebuild failed; packaging aborted.
>>"%LOG_FILE%" echo Native bridge rebuild failed with code %BRIDGE_REBUILD_RC%; inspect compiler output above. No EXE was packaged.
exit /b 1

:bridge_recheck_failed
echo [ERROR] Rebuilt native bridge still does not expose every required export; packaging aborted.
>>"%LOG_FILE%" echo Native bridge export verification failed after a fresh compile. No EXE was packaged.
exit /b 1

:bridge_verified
>>"%LOG_FILE%" echo Native bridge export verification passed.

echo [CHECK] Refreshing core and consolidated PE SHA-256 manifests after native bridge rebuild...
"%PY_EXEC%" %PY_ARGS% tools\update_release_hashes.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Component/file hash refresh failed. Packaging aborted.
    >>"%LOG_FILE%" echo Core/PE release hash refresh failed.
    exit /b 1
)

echo [CHECK] Testing release JSON inventory (runtime state must not block packaging)...
"%PY_EXEC%" %PY_ARGS% tools\test_release_preflight_json.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Release JSON inventory regression failed. Packaging aborted.
    >>"%LOG_FILE%" echo Release JSON inventory regression failed.
    exit /b 1
)

echo [CHECK] Running source/configuration preflight (hash equality is audit-only)...
set "BLACKBOX_BUILD_ONLY=1"
"%PY_EXEC%" %PY_ARGS% tools\release_preflight.py >>"%LOG_FILE%" 2>&1
set "PREFLIGHT_RC=%ERRORLEVEL%"
set "BLACKBOX_BUILD_ONLY="
if not "%PREFLIGHT_RC%"=="0" (
    echo [ERROR] Source/configuration preflight failed. Check the build log.
    >>"%LOG_FILE%" echo Source/configuration preflight failed with code %PREFLIGHT_RC%.
    exit /b 1
)

echo [CHECK] Compiling Python source files...
"%PY_EXEC%" %PY_ARGS% -m compileall -q main.py core_catalog.py gui tools >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Python source validation failed. Packaging aborted.
    >>"%LOG_FILE%" echo Python source validation failed.
    exit /b 1
)
rem Compileall intentionally creates .pyc files; remove them before running regressions.
for /d /r "%CD%" %%D in (__pycache__) do @if exist "%%D" rmdir /s /q "%%D" >nul 2>&1
for /r "%CD%" %%F in (*.pyc) do @if exist "%%F" del /q "%%F" >nul 2>&1


echo [CHECK] Running MainWindow architecture/decomposition regression tests...
"%PY_EXEC%" %PY_ARGS% tools\test_main_window_architecture.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] MainWindow architecture regression tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo MainWindow architecture regression tests failed.
    exit /b 1
)

echo [CHECK] Running AboutVersion startup-flicker regression test...
"%PY_EXEC%" %PY_ARGS% tools\test_startup_flicker_fix.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] AboutVersion startup-flicker regression test failed. Packaging aborted.
    >>"%LOG_FILE%" echo AboutVersion startup-flicker regression test failed.
    exit /b 1
)

echo [CHECK] Running core-catalog regression tests...
"%PY_EXEC%" %PY_ARGS% tools\test_core_catalog.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Core-catalog regression tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo Core-catalog regression tests failed.
    exit /b 1
)

echo [CHECK] Running four-core console/ROM matrix regression test...
"%PY_EXEC%" %PY_ARGS% tools\test_rom_core_matrix.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] ROM/core matrix regression tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo ROM/core matrix regression tests failed.
    exit /b 1
)

echo [CHECK] Running library favourites and 20-slot save-state tests...
"%PY_EXEC%" %PY_ARGS% tools\test_library_favorites_saves20.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Library favourites/save-slot regression tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo Library favourites/save-slot regression tests failed.
    exit /b 1
)

echo [CHECK] Running Library scan/filter responsiveness tests...
"%PY_EXEC%" %PY_ARGS% tools\test_library_ui_latency.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Library UI latency regression tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo Library UI latency regression tests failed.
    exit /b 1
)

echo [CHECK] Running locked Xbox controller profile and input-routing tests...
"%PY_EXEC%" %PY_ARGS% tools\test_controller_profiles.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 exit /b 1
"%PY_EXEC%" %PY_ARGS% tools\test_controller_autodetect.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Controller auto-detection regression tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo Controller auto-detection regression tests failed.
    exit /b 1
)
echo [CHECK] Running live controller input-state reconciliation regressions...
"%PY_EXEC%" %PY_ARGS% tools\test_controller_input_state_reconcile.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Controller input-state regression tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo Controller input-state regression tests failed.
    exit /b 1
)
echo [CHECK] Running core-specific keyboard profile tests...
"%PY_EXEC%" %PY_ARGS% tools\test_keyboard_profiles.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Core-specific keyboard profile tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo Core-specific keyboard profile tests failed.
    exit /b 1
)
echo [CHECK] Running Xbox One S GUIDE-to-menu regression tests...
"%PY_EXEC%" %PY_ARGS% tools\test_xbox_one_guide_menu_fix.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Xbox GUIDE menu regression tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo Xbox GUIDE menu regression tests failed.
    exit /b 1
)
echo [CHECK] Running V1.1.0 pause-menu design and Escape/GUIDE regression tests...
"%PY_EXEC%" %PY_ARGS% tools\test_game_menu_restore.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Game-menu regression tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo Game-menu regression tests failed.
    exit /b 1
)
"%PY_EXEC%" %PY_ARGS% tools\test_settings_game_tools_migration.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Settings relocation regression tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo Settings relocation regression tests failed.
    exit /b 1
)
"%PY_EXEC%" %PY_ARGS% tools\test_stick_controls.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Stick/d-pad input regression tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo Stick/d-pad input regression tests failed.
    exit /b 1
)
"%PY_EXEC%" %PY_ARGS% tools\test_bios_external_paths.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] BIOS path regression tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo BIOS path regression tests failed.
    exit /b 1
)

echo [CHECK] Running filename-independent BIOS detection/policy regression test...
"%PY_EXEC%" %PY_ARGS% tools\test_bios_content_detection.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] BIOS detection/policy regression tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo BIOS detection/policy regression tests failed.
    exit /b 1
)
"%PY_EXEC%" %PY_ARGS% tools\test_nestopia_style_restore.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Nestopia style regression tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo Nestopia style regression tests failed.
    exit /b 1
)

echo [CHECK] Running per-core region regression tests...
"%PY_EXEC%" %PY_ARGS% tools\test_region_support.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Region regression tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo Region regression tests failed.
    exit /b 1
)

echo [CHECK] Running video geometry/pixel-format regression tests...
"%PY_EXEC%" %PY_ARGS% tools\test_video_fixes.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Video regression tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo Video regression tests failed.
    exit /b 1
)

echo [CHECK] Running first-frame OpenGL prewarm regression tests...
"%PY_EXEC%" %PY_ARGS% tools\test_first_frame_prewarm.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] First-frame prewarm regression tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo First-frame prewarm regression tests failed.
    exit /b 1
)

echo [CHECK] Running WASAPI Shared runtime-failover regression tests...
"%PY_EXEC%" %PY_ARGS% tools\test_wasapi_shared_audio.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] WASAPI Shared audio failover tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo WASAPI Shared audio failover tests failed.
    exit /b 1
)

echo [CHECK] Running Nestopia option wiring regression tests...
"%PY_EXEC%" %PY_ARGS% tools\test_nestopia_options.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 goto :build_failed

echo [CHECK] Running focused Runtime safety regression tests...
"%PY_EXEC%" %PY_ARGS% tools\test_runtime_regressions.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Runtime safety regression tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo Runtime safety regression tests failed.
    exit /b 1
)

echo [CHECK] Running incremental runtime-settings UI regression tests...
"%PY_EXEC%" %PY_ARGS% tools\test_runtime_settings_diff.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Runtime-settings UI regression tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo Runtime-settings UI regression tests failed.
    exit /b 1
)

echo [CHECK] Running xBRZ shader presentation performance regression tests...
"%PY_EXEC%" %PY_ARGS% tools\test_shader_presentation_perf.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Shader presentation performance regression tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo Shader presentation performance regression tests failed.
    exit /b 1
)

echo [CHECK] Running strict project-owned temporary cleanup regressions...
"%PY_EXEC%" %PY_ARGS% tools\test_runtime_safety_regressions.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Runtime temporary cleanup regressions failed. Packaging aborted.
    >>"%LOG_FILE%" echo Runtime temporary cleanup regressions failed.
    exit /b 1
)

echo [CHECK] Running documentation-reviewed performance regressions...
"%PY_EXEC%" %PY_ARGS% tools\test_responsiveness_regressions.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Performance responsiveness regressions failed. Packaging aborted.
    >>"%LOG_FILE%" echo Performance responsiveness regression tests failed.
    exit /b 1
)

echo [CHECK] Running Feature-pack regression tests...
"%PY_EXEC%" %PY_ARGS% tools\test_feature_pack_regressions.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Feature-pack regression tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo Feature-pack regression tests failed.
    exit /b 1
)

echo [CHECK] Running archive-badge worker/cache regression tests...
"%PY_EXEC%" %PY_ARGS% tools\test_archive_badges_worker.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Archive badge worker regression tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo Archive badge worker regression tests failed.
    exit /b 1
)

echo [CHECK] Running Library card / About-page presentation regression tests...
"%PY_EXEC%" %PY_ARGS% tools\test_library_card_presentation.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Library card or About-page presentation tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo Library card or About-page presentation tests failed.
    exit /b 1
)

echo [CHECK] Running playback-device selection and audio-output regression tests...
"%PY_EXEC%" %PY_ARGS% tools\test_audio_output_device_selection.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Playback-device selection tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo Playback-device selection tests failed.
    exit /b 1
)

echo [CHECK] Running context status-bar / embedded SVG icon regression tests...
"%PY_EXEC%" %PY_ARGS% tools\test_context_status_bar.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Status-bar/SVG regression tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo Status-bar/SVG regression tests failed.
    exit /b 1
)

echo [CHECK] Running temporary status-bar progress regression tests...
"%PY_EXEC%" %PY_ARGS% tools\test_statusbar_inline_progress.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Status-bar inline progress regression tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo Status-bar inline progress regression tests failed.
    exit /b 1
)

echo [CHECK] Running page-scoped Settings QSS and no-restart hot-apply regressions...
"%PY_EXEC%" %PY_ARGS% tools\test_stylesheet_scope_performance.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Settings stylesheet scope/performance tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo Settings stylesheet scope/performance tests failed.
    exit /b 1
)

echo [CHECK] Running theme-switch FPS regression tests...
"%PY_EXEC%" %PY_ARGS% tools\test_theme_switch_fps_fix.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Theme-switch FPS regression tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo Theme-switch FPS regression tests failed.
    exit /b 1
)
echo [CHECK] Running input/config persistence and audit regression tests...
"%PY_EXEC%" %PY_ARGS% tools\test_input_and_config_persistence_v11.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Input/config persistence regression tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo Input/config persistence regression tests failed.
    exit /b 1
)
"%PY_EXEC%" %PY_ARGS% tools\test_audit_contract_regressions.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] audit-contract regression tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo audit-contract regression tests failed.
    exit /b 1
)
"%PY_EXEC%" %PY_ARGS% tools\test_deep_audit_regressions_2026.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Comprehensive deep-audit regression tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo Comprehensive deep-audit regression tests failed.
    exit /b 1
)
"%PY_EXEC%" %PY_ARGS% tools\test_settings_styles_lazy.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Settings lazy-style / OpenGL hot-apply tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo Settings lazy-style / OpenGL hot-apply tests failed.
    exit /b 1
)
echo [CHECK] Running Settings tab-navigation cache regressions...
"%PY_EXEC%" %PY_ARGS% tools\test_ui_navigation_hotpath.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Settings tab-navigation cache tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo Settings tab-navigation cache tests failed.
    exit /b 1
)
"%PY_EXEC%" %PY_ARGS% tools\test_library_tooltip_suppression.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Library tooltip suppression / drag-drop tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo Library tooltip suppression / drag-drop tests failed.
    exit /b 1
)
echo [CHECK] Running low-latency drag-hover regression tests...
"%PY_EXEC%" %PY_ARGS% tools\test_drag_hover_fastpath.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Drag-hover responsiveness tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo Drag-hover responsiveness tests failed.
    exit /b 1
)

echo [CHECK] Running non-blocking directory-dialog regression tests...
"%PY_EXEC%" %PY_ARGS% tools\test_async_directory_dialogs.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Async directory-dialog tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo Async directory-dialog tests failed.
    exit /b 1
)

echo [CHECK] Running V1.1.7 Library search/sort/scope regression tests...
"%PY_EXEC%" %PY_ARGS% tools\test_v116_library_features.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] V1.1.7 Library feature regression tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo V1.1.7 Library feature regression tests failed.
    exit /b 1
)

echo [CHECK] Running V1.1.7 Paths, performance HUD and status bar regression tests...
"%PY_EXEC%" %PY_ARGS% tools\test_v116_paths_hud_status.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] V1.1.7 Paths/HUD/status regression tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo V1.1.7 Paths/HUD/status regression tests failed.
    exit /b 1
)

echo [CHECK] Running immersive fullscreen status-bar widget reuse regressions...
"%PY_EXEC%" %PY_ARGS% tools\test_fullscreen_statusbar_reuse.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Fullscreen status-bar overlay regression tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo Fullscreen status-bar overlay regression tests failed.
    exit /b 1
)

echo [CHECK] Running connected-controller status visibility regressions...
"%PY_EXEC%" %PY_ARGS% tools\test_connected_controller_status_visibility.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Connected controller status visibility tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo Connected controller status visibility tests failed.
    exit /b 1
)

echo [CHECK] Running fullscreen status notification logic regressions...
"%PY_EXEC%" %PY_ARGS% tools\test_fullscreen_status_notification_logic.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Fullscreen status notification logic tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo Fullscreen status notification logic tests failed.
    exit /b 1
)

echo [CHECK] Running requested Paths, controller-status and V1.1.5 FPS rollback regressions...
"%PY_EXEC%" %PY_ARGS% tools\test_requested_ui_regressions.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Requested UI regression tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo Requested UI regression tests failed.
    exit /b 1
)

echo [CHECK] Running license inventory, dates, and ONEFILE payload tests...
"%PY_EXEC%" %PY_ARGS% tools\test_release_licenses.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Release license or legal-payload checks failed. Packaging aborted.
    >>"%LOG_FILE%" echo Release license checks failed.
    exit /b 1
)

echo [CHECK] Running future core-update workflow regression tests...
"%PY_EXEC%" %PY_ARGS% tools\test_core_update_workflow.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Future core-update workflow regression tests failed. Packaging aborted.
    >>"%LOG_FILE%" echo Core-update workflow regression tests failed.
    exit /b 1
)

echo [CHECK] Running every source regression test before ONEFILE packaging...
for %%F in (tools\test_*.py) do (
    echo [TEST] %%F
    "%PY_EXEC%" %PY_ARGS% "%%F" >>"%LOG_FILE%" 2>&1
    if errorlevel 1 (
        echo [ERROR] Source regression failed: %%F
        >>"%LOG_FILE%" echo Complete source regression suite failed at %%F; no EXE was packaged.
        exit /b 1
    )
)
rem Remove only generated Python cache files before packaging.
for /d /r "%CD%" %%D in (__pycache__) do @if exist "%%D" rmdir /s /q "%%D" >nul 2>&1
for /r "%CD%" %%F in (*.pyc) do @if exist "%%F" del /q "%%F" >nul 2>&1

if not exist "dist" mkdir "dist"
if exist "dist\BlackBoxEmu" rmdir /s /q "dist\BlackBoxEmu"
if exist "dist\BlackBoxEmu.exe" del /q "dist\BlackBoxEmu.exe"
if exist "dist\BlackBoxEmu_SHA256.txt" del /q "dist\BlackBoxEmu_SHA256.txt"
if exist "%BUILD_ROOT%\pyinstaller-work" rmdir /s /q "%BUILD_ROOT%\pyinstaller-work" >nul 2>&1

echo [BUILD] Running PyInstaller ONEFILE build...
"%PY_EXEC%" %PY_ARGS% -m PyInstaller --clean --noconfirm --log-level INFO --workpath "%BUILD_ROOT%\pyinstaller-work" --distpath "%CD%\dist" build_blackbox_exe.spec >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] PyInstaller failed. Check the build log.
    >>"%LOG_FILE%" echo PyInstaller failed.
    exit /b 1
)
if not exist "dist\BlackBoxEmu.exe" (
    echo [ERROR] PyInstaller returned success but BlackBoxEmu.exe is missing.
    >>"%LOG_FILE%" echo EXE missing after successful PyInstaller exit.
    exit /b 1
)

echo [CHECK] Writing SHA-256 TXT beside BlackBoxEmu.exe...
"%PY_EXEC%" %PY_ARGS% tools\write_exe_sha256.py "dist\BlackBoxEmu.exe" >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] EXE SHA-256 sidecar creation failed. Packaging is not complete.
    >>"%LOG_FILE%" echo Failed to create/verify dist\BlackBoxEmu_SHA256.txt.
    exit /b 1
)
if not exist "dist\BlackBoxEmu_SHA256.txt" (
    echo [ERROR] SHA-256 sidecar is missing beside the EXE.
    >>"%LOG_FILE%" echo Sidecar missing after successful writer exit.
    exit /b 1
)
>>"%LOG_FILE%" echo Build result: %CD%\dist\BlackBoxEmu.exe
>>"%LOG_FILE%" echo SHA-256 sidecar: %CD%\dist\BlackBoxEmu_SHA256.txt
exit /b 0

:try_runtime
rem Resolve and fully validate every 3.13 candidate before considering 3.14.
set "CANDIDATE_EXEC="
where py >nul 2>&1
if not errorlevel 1 (
    for /f "delims=" %%P in ('py -%~1 -c "import sys; print(sys.executable)" 2^>nul') do if not defined CANDIDATE_EXEC set "CANDIDATE_EXEC=%%P"
)
if defined CANDIDATE_EXEC (
    call :validate_build_candidate "%CANDIDATE_EXEC%" %~1 "Python Launcher"
    if defined PY_EXEC exit /b 0
)
rem If the launcher did not produce a usable candidate, inspect every Python on PATH
rem for this exact version before advancing to the next preferred version.
for /f "delims=" %%P in ('where python 2^>nul') do call :validate_build_candidate "%%P" %~1 "PATH"
if defined PY_EXEC exit /b 0
>>"%LOG_FILE%" echo [SKIP] No Python %~1 x64 candidate on the launcher/PATH passed interpreter and dependency validation.
exit /b 0

:validate_build_candidate
if defined PY_EXEC exit /b 0
set "CHECK_EXEC=%~1"
set "CHECK_VERSION=%~2"
set "CHECK_SOURCE=%~3"
"%CHECK_EXEC%" -c "import sys,struct; raise SystemExit(0 if sys.version_info[:2] == tuple(map(int, '%CHECK_VERSION%'.split('.'))) and struct.calcsize('P') == 8 else 1)" >nul 2>&1
if errorlevel 1 (
    >>"%LOG_FILE%" echo [SKIP] Candidate from %CHECK_SOURCE% is not Python %CHECK_VERSION% x64: %CHECK_EXEC%
    exit /b 0
)
echo [CHECK] Validating Python %CHECK_VERSION% x64 dependencies: %CHECK_EXEC%
>>"%LOG_FILE%" echo [CHECK] Candidate source: %CHECK_SOURCE% / Python %CHECK_VERSION% x64 / %CHECK_EXEC%
"%CHECK_EXEC%" tools\check_build_environment.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [WARN] Python %CHECK_VERSION% was found, but its required build environment is incomplete; checking the next candidate.
    >>"%LOG_FILE%" echo [SKIP] Python %CHECK_VERSION% candidate failed dependency-version/import checks; proceeding to the next preference.
    exit /b 0
)
set "PY_EXEC=%CHECK_EXEC%"
set "PY_ARGS="
set "PY_TAG=%CHECK_VERSION%"
>>"%LOG_FILE%" echo [PASS] Selected Python %CHECK_VERSION% x64; all required dependencies and imports passed.
exit /b 0

:check_project_location
where py >nul 2>&1
if not errorlevel 1 (
    py -3 "%~dp0tools\check_project_location.py" "%CD%" >nul 2>&1
    if errorlevel 1 goto :project_location_failed
    exit /b 0
)
where python >nul 2>&1
if errorlevel 1 goto :project_location_failed
python "%~dp0tools\check_project_location.py" "%CD%" >nul 2>&1
if errorlevel 1 goto :project_location_failed
exit /b 0

:project_location_failed
echo [ERROR] The project folder is temporary or could not be verified. Extract the ZIP to a permanent folder and retry.
exit /b 2
