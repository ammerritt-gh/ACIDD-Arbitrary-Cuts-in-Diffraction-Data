@echo off
setlocal
title ACIDD
cd /d "%~dp0"

REM Installed-copy launcher. Runs ACIDD from the bundled virtual environment.

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] ACIDD environment not found at "%~dp0.venv".
    echo         Run update-acidd.bat or re-run the ACIDD installer.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" main.py %*
if errorlevel 1 pause
endlocal
