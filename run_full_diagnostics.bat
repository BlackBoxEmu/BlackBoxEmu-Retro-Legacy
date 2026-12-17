@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul 2>&1
cd /d "%~dp0" || exit /b 1
set "PYTHONDONTWRITEBYTECODE=1"
call :check_project_location
if errorlevel 1 exit /b 2
set "PYTHONUTF8=1"
set "PYTHONUNBUFFERED=1"
echo ============================================================
echo BlackBoxEmu V2.0.1 - RUNTIME / FRAME DIAGNOSTICS
echo This launches the source build with opt-in exception and UI/frame profiling.
echo Exercise the game and menus, then close the window normally.
echo The timestamped report is saved in build\logs.
echo ============================================================
where py >nul 2>&1
if not errorlevel 1 (
    py -3 tools\run_full_diagnostics.py %*
) else (
    python tools\run_full_diagnostics.py %*
)
set "APP_RC=%ERRORLEVEL%"
echo.
echo Diagnostic run ended with code %APP_RC%.
echo Review the timestamped report in build\logs before sharing it; logs can contain local paths.
echo.
pause
endlocal & exit /b %APP_RC%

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
echo [ERROR] No diagnostic logs were created. Extract the ZIP into a permanent project folder first.
exit /b 2
