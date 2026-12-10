@echo off
rem Double-click to start the bridge. Extra arguments are passed through, e.g. run.bat --dry-run
cd /d "%~dp0"
if not exist .venv goto nosetup
.venv\Scripts\python bridge.py %*
pause
exit /b 0

:nosetup
echo Setup has not been run yet. Double-click setup.bat first.
pause
exit /b 1
