@echo off
rem Starts SimpleSpice from its .venv, without a console.   run.bat [circuit.asc]
if not exist "%~dp0.venv\Scripts\simplespice.exe" (
    echo SimpleSpice is not set up yet. First run install.bat
    pause
    exit /b 1
)
start "" "%~dp0.venv\Scripts\simplespice.exe" %*
