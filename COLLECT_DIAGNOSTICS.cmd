@echo off
setlocal
cd /d "%~dp0"
echo.
echo ============================================================
echo   Enterprise Sales AI - Diagnostics Collector v1.6.8
echo ============================================================
echo   Long stages show visible substeps and timings.
echo   Output: %%LOCALAPPDATA%%\EnterpriseSalesAIAgentLab\logs\diagnostics\v1.6.8
echo.
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0COLLECT_DIAGNOSTICS.ps1" -ProjectRoot "%CD%"
set "RC=%ERRORLEVEL%"
echo.
if "%RC%"=="0" (
  echo Diagnostics package created successfully.
) else (
  echo Collector finished with code %RC%. Partial diagnostics may still exist.
)
echo.
pause
exit /b %RC%
