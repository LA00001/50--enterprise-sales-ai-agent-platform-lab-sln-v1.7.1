@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Enterprise Sales AI - Full Installer

if defined LOCALAPPDATA (
  set "LAB_HOME=%LOCALAPPDATA%\EnterpriseSalesAIAgentLab"
) else (
  set "LAB_HOME=%~dp0.runtime"
)
set "LAB_RUNTIME=%LAB_HOME%\runtime"
set "LAB_VENV=%LAB_RUNTIME%\python-venv"
set "ENTERPRISE_SALES_AGENT_HOME=%LAB_HOME%"
set "ENTERPRISE_SALES_RUNTIME_ROOT=%LAB_RUNTIME%"

echo [1/4] Checking Python 3.12+
set "PY="
where py >nul 2>&1 && set "PY=py -3"
if not defined PY (where python >nul 2>&1 && set "PY=python")
if not defined PY (
  echo Python not found. Trying Windows Package Manager...
  where winget >nul 2>&1 || goto :NO_PYTHON
  winget install --id Python.Python.3.12 -e --accept-package-agreements --accept-source-agreements --silent
  set "PY=py -3"
)

echo [2/4] Preparing one project-managed Python environment
if not exist "%LAB_VENV%\Scripts\python.exe" (
  if not exist "%LAB_RUNTIME%" mkdir "%LAB_RUNTIME%"
  %PY% -m venv "%LAB_VENV%"
  if errorlevel 1 goto :FAILED
)
set "LAB_PY=%LAB_VENV%\Scripts\python.exe"
if not exist "%LAB_PY%" goto :FAILED

echo [3/4] Managed root: %LAB_HOME%
echo       Python env:  %LAB_VENV%
echo       WSL/Ollama/LM Studio remain external and are recorded separately.

echo [4/4] Starting local control UI
set PYTHONPATH=%~dp0src
"%LAB_PY%" start_ui.py --host 127.0.0.1 --port 8144
if errorlevel 1 goto :FAILED
exit /b 0

:NO_PYTHON
echo.
echo Python and winget were not found. Install Python 3.12 from python.org, then run this file again.
pause
exit /b 2

:FAILED
echo.
echo The application stopped with an error. Review the message above.
pause
exit /b 1
