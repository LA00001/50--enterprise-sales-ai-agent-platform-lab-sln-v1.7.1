@echo off
cd /d "%~dp0"
set PYTHONPATH=%~dp0src
python scripts\run_benchmark.py
pause
