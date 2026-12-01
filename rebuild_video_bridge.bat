@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul 2>&1
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8:backslashreplace"
set "PYTHONUNBUFFERED=1"
set "PYTHONDONTWRITEBYTECODE=1"
cd /d "%~dp0" || goto :fatal_cd

set "PROJECT_ROOT=%CD%"
set "LOG_DIR=%CD%\build\logs"
set "PROJECT_BUILD_TEMP=%CD%\build\temp"
set "LOG_FILE=%LOG_DIR%\bridge_rebuild_latest.log"

echo ============================================================
echo BlackBoxEmu V2.0 - REBUILD VIDEO BRIDGE
echo Project: %PROJECT_ROOT%
echo ============================================================
echo This rebuilds cores\bridge_wrapper.dll from bridge.c, including Unicode
echo core loading, disk-control synchronization and the Libretro input/Cheat API,
echo then refreshes hashes.
echo It does NOT build the application EXE.
echo.

call :find_python
if not defined PY_EXEC goto :python_missing

echo [CHECK] Python environment selected: %PY_EXEC% %PY_ARGS%
call :check_project_location
if errorlevel 1 goto :project_location_failed

rem No project files or directories are created until the permanent-path guard passes.
if not exist "%LOG_DIR%" mkdir "%LOG_DIR%" >nul 2>&1
if not exist "%LOG_DIR%" goto :fatal_log_dir
if not exist "%PROJECT_BUILD_TEMP%" mkdir "%PROJECT_BUILD_TEMP%" >nul 2>&1
if not exist "%PROJECT_BUILD_TEMP%" goto :fatal_temp_dir
>"%LOG_FILE%" echo BlackBoxEmu V2.0 native video bridge rebuild
>>"%LOG_FILE%" echo Project: %PROJECT_ROOT%
>>"%LOG_FILE%" echo Compiler policy: auto-detect Clang, then MinGW-w64
>>"%LOG_FILE%" echo Python: %PY_EXEC% %PY_ARGS%

rem Keep all temporary compiler work inside the extracted project.
set "TEMP=%PROJECT_BUILD_TEMP%"
set "TMP=%PROJECT_BUILD_TEMP%"
set "TMPDIR=%PROJECT_BUILD_TEMP%"
rem Call the shared native compiler helper directly; the extra build_bridge.bat wrapper is not needed.
if /I "%PY_EXEC%"=="py" (
    py %PY_ARGS% tools\rebuild_native_bridge.py >>"%LOG_FILE%" 2>&1
) else (
    "%PY_EXEC%" tools\rebuild_native_bridge.py >>"%LOG_FILE%" 2>&1
)
set "BRIDGE_RC=%ERRORLEVEL%"
if not "%BRIDGE_RC%"=="0" goto :bridge_failed

echo [CHECK] Verifying rebuilt native exports for audio, per-port input, Unicode paths, disk sync and Cheat API...
echo Required exports: get_audio_backend_name, init_core_w, sync_disk_control_interface, set_core_controller_port_device,
echo set_mouse_state_player, set_pointer_state_player, set_lightgun_state_player,
echo set_analog_state_player, core_cheat_api_available, core_cheat_reset, core_cheat_set
"%PY_EXEC%" %PY_ARGS% tools\check_native_bridge_exports.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 goto :export_failed

set "MISSING_RUNTIME=0"
for %%F in (SDL2.dll cores\genesis_plus_gx_libretro.dll cores\bsnes_libretro.dll cores\nestopia_libretro.dll cores\mgba_libretro.dll tools\unrar\UnRAR64.dll tools\7z\7za.exe tools\7z\7za.dll tools\7z\7zxa.dll) do if not exist "%%F" set "MISSING_RUNTIME=1"
if "%MISSING_RUNTIME%"=="1" goto :bridge_source_only_success

echo [CHECK] Refreshing component and release-file SHA-256 manifests...
"%PY_EXEC%" %PY_ARGS% tools\update_release_hashes.py >>"%LOG_FILE%" 2>&1
if errorlevel 1 goto :hash_failed

goto :bridge_full_success

:bridge_source_only_success
rmdir /s /q "%CD%\build\temp" >nul 2>&1
echo.
echo [PASS] Native bridge rebuilt successfully and all required exports verified.
echo [NOTE] Other runtime DLL/EXE files are not present in this source-only checkout.
echo [NOTE] Release hash manifests were left unchanged; build_blackbox_exe.bat requires the full local runtime payload.
echo Restart BlackBoxEmu to load the rebuilt bridge.
echo.
type "%LOG_FILE%"
echo.
echo Press any key to close this window.
pause >nul
endlocal & exit /b 0

:bridge_full_success
rmdir /s /q "%CD%\build\temp" >nul 2>&1
echo.
echo [PASS] Native video bridge rebuilt successfully.
echo [PASS] Required native exports verified.
echo [PASS] SHA-256 manifests refreshed.
echo Restart BlackBoxEmu to load the rebuilt bridge.
echo.
type "%LOG_FILE%"
echo.
echo Press any key to close this window.
pause >nul
endlocal & exit /b 0

:find_python
set "PY_EXEC="
set "PY_ARGS="
where py >nul 2>&1
if not errorlevel 1 (
    for %%V in (3.13 3.14 3.12 3.11) do call :try_launcher %%V
)
if not defined PY_EXEC (
    for /f "delims=" %%P in ('where python 2^>nul') do call :try_python "%%P"
)
exit /b 0

:try_launcher
if defined PY_EXEC exit /b 0
py -%~1 -c "import sys,struct; raise SystemExit(0 if sys.version_info[:2] == tuple(map(int, '%~1'.split('.'))) and struct.calcsize('P') == 8 else 1)" >nul 2>&1
if errorlevel 1 exit /b 0
set "PY_EXEC=py"
set "PY_ARGS=-%~1"
exit /b 0

:try_python
if defined PY_EXEC exit /b 0
"%~1" -c "import sys,struct; raise SystemExit(0 if sys.version_info[:2] in ((3,14),(3,13),(3,12),(3,11)) and struct.calcsize('P') == 8 else 1)" >nul 2>&1
if errorlevel 1 exit /b 0
set "PY_EXEC=%~1"
set "PY_ARGS="
exit /b 0

:check_project_location
"%PY_EXEC%" %PY_ARGS% tools\check_project_location.py "%PROJECT_ROOT%"
if errorlevel 1 exit /b 1
exit /b 0

:python_missing
echo [ERROR] Supported Python x64 3.11-3.14 was not found.
echo Install/select a supported Python and run this file again.
echo Press any key to close this window.
pause >nul
endlocal & exit /b 1

:project_location_failed
echo [ERROR] Project path validation failed. Extract the ZIP to a permanent folder, not Temp or a WinRAR Rar$ folder.
echo No build files or temporary folders were created. See the path-check message above.
echo Press any key to close this window.
pause >nul
endlocal & exit /b 2

:bridge_failed
if exist "%PROJECT_BUILD_TEMP%" rmdir /s /q "%PROJECT_BUILD_TEMP%" >nul 2>&1
echo [ERROR] Native bridge compilation failed. See the complete log below.
type "%LOG_FILE%"
echo.
echo Press any key to close this window.
pause >nul
endlocal & exit /b 1

:export_failed
if exist "%PROJECT_BUILD_TEMP%" rmdir /s /q "%PROJECT_BUILD_TEMP%" >nul 2>&1
echo [ERROR] The rebuilt DLL is missing required exports; hashes were NOT refreshed.
type "%LOG_FILE%"
echo.
echo Press any key to close this window.
pause >nul
endlocal & exit /b 1

:hash_failed
if exist "%PROJECT_BUILD_TEMP%" rmdir /s /q "%PROJECT_BUILD_TEMP%" >nul 2>&1
echo [ERROR] SHA-256 manifest refresh failed. See the complete log below.
type "%LOG_FILE%"
echo.
echo Press any key to close this window.
pause >nul
endlocal & exit /b 1

:fatal_cd
echo [ERROR] Cannot enter the project directory: %~dp0
echo Extract the complete ZIP to a writable permanent folder.
echo Press any key to close this window.
pause >nul
endlocal & exit /b 1

:fatal_log_dir
echo [ERROR] Cannot create project-local build\logs folder.
echo Check write permissions for: %CD%
echo Press any key to close this window.
pause >nul
endlocal & exit /b 1

:fatal_temp_dir
echo [ERROR] Cannot create project-local build\temp folder.
echo Check write permissions for: %CD%
echo Press any key to close this window.
pause >nul
endlocal & exit /b 1
