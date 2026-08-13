@echo off
cd /d "%~dp0"
if defined LOCALAPPDATA (
  set "LAB_HOME=%LOCALAPPDATA%\EnterpriseSalesAIAgentLab"
) else (
  set "LAB_HOME=%~dp0.runtime"
)
set "ENTERPRISE_SALES_AGENT_HOME=%LAB_HOME%"
set "LAB_PY=%LAB_HOME%\runtime\python-venv\Scripts\python.exe"
set PYTHONPATH=%~dp0src
if exist "%LAB_PY%" (
  "%LAB_PY%" start_ui.py --host 127.0.0.1 --port 8144
) else (
  python start_ui.py --host 127.0.0.1 --port 8144
)
