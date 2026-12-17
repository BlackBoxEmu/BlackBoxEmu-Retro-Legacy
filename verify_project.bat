@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul 2>&1
cd /d "%~dp0" || exit /b 1
set "PYTHONDONTWRITEBYTECODE=1"
call :check_project_location
if errorlevel 1 exit /b 2
if not exist "build\temp" mkdir "build\temp" >nul 2>&1
if not exist "build\logs" mkdir "build\logs" >nul 2>&1
set "TEMP=%CD%\build\temp"
set "TMP=%CD%\build\temp"
set "TMPDIR=%CD%\build\temp"
set "PYTHONUTF8=1"
set "PYTHONUNBUFFERED=1"

echo ============================================================
echo BlackBoxEmu V2.0.1 - project audit and regression suite
echo This runs every tools\test_*.py script plus release preflight.
echo Rebuild the native bridge first: rebuild_video_bridge.bat
echo Report: build\logs\project_audit_latest.log
echo ============================================================
where py >nul 2>&1
if not errorlevel 1 (
    py -3 tools\project_audit.py
) else (
    python tools\project_audit.py
)
set "AUDIT_RC=%ERRORLEVEL%"
if exist "%CD%\build\temp" rmdir /s /q "%CD%\build\temp" >nul 2>&1
echo.
if "%AUDIT_RC%"=="0" (
    echo [PASS] Project audit complete.
) else (
    echo [FAIL] Project audit reported a problem. Read build\logs\project_audit_latest.log.
)
echo.
pause
endlocal & exit /b %AUDIT_RC%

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
