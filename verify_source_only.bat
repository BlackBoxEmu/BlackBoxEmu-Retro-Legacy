@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul 2>&1
cd /d "%~dp0" || exit /b 1
set "PYTHONDONTWRITEBYTECODE=1"
set "PYTHONUTF8=1"
set "PYTHONUNBUFFERED=1"
where py >nul 2>&1
if not errorlevel 1 (
    py -3 tools\source_only_preflight.py
) else (
    where python >nul 2>&1
    if errorlevel 1 (
        echo [ERROR] Python 3 is required for the source-only preflight.
        pause
        exit /b 2
    )
    python tools\source_only_preflight.py
)
set "AUDIT_RC=%ERRORLEVEL%"
echo.
if "%AUDIT_RC%"=="0" (
    echo [PASS] GitHub source-only package is structurally valid.
) else (
    echo [FAIL] Source-only preflight found a problem.
)
echo.
pause
endlocal & exit /b %AUDIT_RC%
