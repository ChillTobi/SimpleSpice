@echo off
rem Sets up SimpleSpice in this folder: .venv with everything it needs, and shortcuts in the start
rem menu and on the desktop. Double-click it.
setlocal
cd /d "%~dp0"
set "PYTHON="
for %%P in ("py -3" "python" "python3") do (
    if not defined PYTHON (
        %%~P -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>&1 && set "PYTHON=%%~P"
    )
)
if not defined PYTHON (
    echo Python 3.11 or newer is missing. Get it from https://www.python.org/downloads/
    goto failed
)
%PYTHON% build.py --venv --shortcut || goto failed
echo.
echo Done. Start SimpleSpice from the start menu, the desktop, or with run.bat
if not defined CI pause
exit /b 0

:failed
echo.
echo SimpleSpice was not set up. See the message above.
if not defined CI pause
exit /b 1
