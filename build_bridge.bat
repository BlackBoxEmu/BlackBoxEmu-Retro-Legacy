@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul 2>&1
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8:backslashreplace"
set "PYTHONUNBUFFERED=1"
cd /d "%~dp0" || exit /b 1
set "PYTHONDONTWRITEBYTECODE=1"
call :check_project_location
if errorlevel 1 exit /b 2

rem STRICT PORTABLE POLICY: never stage compiler work in Windows/user TEMP.
set "PROJECT_BUILD_TEMP=%CD%\build\temp"
if not exist "%PROJECT_BUILD_TEMP%" mkdir "%PROJECT_BUILD_TEMP%" >nul 2>&1
if not exist "%PROJECT_BUILD_TEMP%" (
    echo [ERROR] Cannot create project-local build\temp; no external TEMP fallback is allowed.
    exit /b 1
)
set "TEMP=%PROJECT_BUILD_TEMP%"
set "TMP=%PROJECT_BUILD_TEMP%"
set "TMPDIR=%PROJECT_BUILD_TEMP%"

echo ============================================================
echo BlackBoxEmu native bridge builder
echo This builds bridge_wrapper.dll only, NOT the ONEFILE application EXE.
echo For the complete EXE, run build_blackbox_exe.bat.
echo The compiler runs from an ASCII-only staging path for Unicode folder compatibility.
echo ============================================================
call :run_build
set "BUILD_RC=%ERRORLEVEL%"
if /I not "%BLACKBOX_KEEP_PROJECT_TEMP%"=="1" if exist "%PROJECT_BUILD_TEMP%" rmdir /s /q "%PROJECT_BUILD_TEMP%" >nul 2>&1
if "%BUILD_RC%"=="0" (
    echo [PASS] Native bridge build completed.
) else (
    echo [ERROR] Native bridge build failed with code %BUILD_RC%.
)
if /I "%BLACKBOX_NO_PAUSE%"=="1" exit /b %BUILD_RC%
echo.
echo The window will stay open until you press a key.
pause >nul
exit /b %BUILD_RC%

:run_build
rem The Python helper copies bridge.c to an ASCII-only temporary directory,
rem compiles there, then copies the resulting DLL back using Unicode-safe file APIs.
rem Compiler selection contract is unchanged: default clang; BLACKBOX_CC=mingw selects GCC.
set "PY_EXEC="
set "PY_ARGS="
where py >nul 2>&1
if not errorlevel 1 (
    for %%V in (3.13 3.14 3.12 3.11) do call :try_launcher %%V
)
if not defined PY_EXEC (
    for /f "delims=" %%P in ('where python 2^>nul') do call :try_python "%%P"
)
if not defined PY_EXEC (
    echo [ERROR] No supported 64-bit Python 3.11-3.14 was found.
    echo [ERROR] Install or prepare a supported Python environment, then retry.
    exit /b 1
)
if /I "%PY_EXEC%"=="py" (
    py %PY_ARGS% "%~dp0tools\rebuild_native_bridge.py"
) else (
    "%PY_EXEC%" "%~dp0tools\rebuild_native_bridge.py"
)
exit /b %ERRORLEVEL%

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
