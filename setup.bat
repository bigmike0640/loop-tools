@echo off
rem One-time setup. Double-click this file.
cd /d "%~dp0"

where py >nul 2>nul
if errorlevel 1 goto nopython
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)"
if errorlevel 1 goto oldpython

if not exist .venv py -3 -m venv .venv
if errorlevel 1 goto fail

echo.
echo Step 1 of 2: installing the Bluetooth library...
.venv\Scripts\python -m pip install -r requirements.txt
if errorlevel 1 goto fail

echo.
echo Step 2 of 2: installing the virtual controller.
echo A "ViGEmBus" driver installer window will open. Click through it and accept.
echo If Windows asks for permission to make changes, choose Yes.
echo.
pause
.venv\Scripts\python -m pip install vgamepad
if errorlevel 1 goto fail

echo.
echo Setup finished. Turn the wheel on and double-click run.bat
pause
exit /b 0

:nopython
echo Python is not installed.
echo Install Python 3 from https://www.python.org/downloads/ then run setup.bat again.
pause
exit /b 1

:oldpython
echo Python 3.11 or newer is needed.
echo Install the latest Python 3 from https://www.python.org/downloads/ then run setup.bat again.
pause
exit /b 1

:fail
echo.
echo Setup did not finish. Scroll up to see the error, and see INSTRUCTIONS.md.
pause
exit /b 1
