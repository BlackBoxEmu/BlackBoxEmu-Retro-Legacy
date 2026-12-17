@echo off
setlocal EnableExtensions
chcp 65001 >nul 2>&1
cd /d "%~dp0" || exit /b 1
set "PYTHONDONTWRITEBYTECODE=1"
call :check_project_location
if errorlevel 1 exit /b 2
if not exist "build\temp" mkdir "build\temp" >nul 2>&1
if not exist "build\temp" (
    echo [ERROR] Cannot create project-local build\temp; no external TEMP fallback is allowed.
    exit /b 1
)
set "TEMP=%CD%\build\temp"
set "TMP=%CD%\build\temp"
set "TMPDIR=%CD%\build\temp"
set "PYTHONDONTWRITEBYTECODE=1"
set "BLACKBOXEMU_FRAME_PROFILE=1"
set "PYTHONUTF8=1"
set "PYTHONUNBUFFERED=1"
echo BlackBoxEmu frame-loop profiling mode
echo Metrics print every 5 seconds while running; normal settings and files are not changed.
where py >nul 2>&1
if not errorlevel 1 (
    py -3 main.py
) else (
    python main.py
)
if exist "%CD%\build\temp" rmdir /s /q "%CD%\build\temp" >nul 2>&1
echo.
echo Profiling session ended.
pause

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
