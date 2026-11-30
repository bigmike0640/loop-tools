@echo off
rem Double-click to start the bridge. Extra arguments are passed through (e.g. --dry-run).
cd /d "%~dp0"
if not exist .venv (
  py -m venv .venv
  .venv\Scripts\pip install -r requirements.txt
)
.venv\Scripts\python bridge.py %*
pause
