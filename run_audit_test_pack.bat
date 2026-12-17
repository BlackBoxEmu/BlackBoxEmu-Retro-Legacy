@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
where py >nul 2>nul
if not errorlevel 1 (
    py -3 tools\run_audit_test_pack.py %*
) else (
    python tools\run_audit_test_pack.py %*
)
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" (
    echo.
    echo Audit test pack reported failures. See build\logs\audit_test_pack_latest.log
)
exit /b %RESULT%
