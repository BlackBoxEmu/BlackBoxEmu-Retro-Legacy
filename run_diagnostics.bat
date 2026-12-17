@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul 2>&1
cd /d "%~dp0" || exit /b 1
set "PYTHONDONTWRITEBYTECODE=1"
call :check_project_location
if errorlevel 1 exit /b 2

rem Optional full runtime log. Default application launch remains quiet.
if not exist "build\temp" mkdir "build\temp" >nul 2>&1
if not exist "build\logs" mkdir "build\logs" >nul 2>&1
set "TEMP=%CD%\build\temp"
set "TMP=%CD%\build\temp"
set "TMPDIR=%CD%\build\temp"
set "BLACKBOXEMU_FRAME_PROFILE=1"
set "BLACKBOXEMU_DIAGNOSTICS=1"
set "PYTHONUTF8=1"
set "PYTHONUNBUFFERED=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "LOG_FILE=%CD%\build\logs\runtime_diagnostics_latest.log"

>"%LOG_FILE%" echo BlackBoxEmu V2.0.1 runtime diagnostics
>>"%LOG_FILE%" echo Project: %CD%
>>"%LOG_FILE%" echo Started: %DATE% %TIME%
>>"%LOG_FILE%" echo Frame profile: enabled; opt-in exception details: enabled

echo ============================================================
echo BlackBoxEmu runtime diagnostic launch
echo Full output is being written to:
echo %LOG_FILE%
echo Close BlackBoxEmu normally to finish and display the diagnostic log.
echo ============================================================
where py >nul 2>&1
if not errorlevel 1 (
    py -3 main.py >>"%LOG_FILE%" 2>&1
) else (
    python main.py >>"%LOG_FILE%" 2>&1
)
set "APP_RC=%ERRORLEVEL%"
if exist "%CD%\build\temp" rmdir /s /q "%CD%\build\temp" >nul 2>&1
>>"%LOG_FILE%" echo.
>>"%LOG_FILE%" echo Ended: %DATE% %TIME%
>>"%LOG_FILE%" echo Exit code: %APP_RC%

echo.
echo Diagnostic session ended with code %APP_RC%.
echo Log: %LOG_FILE%
echo Review the log before sharing it; it may contain local ROM/BIOS paths.
echo.
type "%LOG_FILE%"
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
exit /b 2
