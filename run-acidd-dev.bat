@echo off
setlocal
title ACIDD (dev)
cd /d "%~dp0"

REM Developer launcher: builds/uses a local .venv from the pinned lock file and runs ACIDD.
REM Uses uv from PATH if available, otherwise the copy installed by WINDOWS-install-ACIDD.bat,
REM otherwise the bootstrapped copy under tools\.

set "UV=uv"
where uv >nul 2>nul
if errorlevel 1 set "UV=%LOCALAPPDATA%\ACIDD\uv\uv.exe"
if not exist "%UV%" set "UV=%~dp0tools\uv.exe"

if exist ".venv\Scripts\python.exe" goto run

if not exist "%UV%" (
    echo [ERROR] uv was not found on PATH, at "%LOCALAPPDATA%\ACIDD\uv\uv.exe", or under tools\.
    echo         Install uv from https://docs.astral.sh/uv/ or run installer\WINDOWS-install-ACIDD.bat.
    pause
    exit /b 1
)

echo [INFO] Creating .venv with Python 3.13 ...
"%UV%" venv .venv --python 3.13
if errorlevel 1 (
    echo [ERROR] Failed to create .venv.
    pause
    exit /b 1
)

echo [INFO] Installing pinned dependencies ...
"%UV%" pip install --python ".venv\Scripts\python.exe" -r requirements.lock.txt
if errorlevel 1 (
    echo [ERROR] Failed to install dependencies.
    pause
    exit /b 1
)

:run
".venv\Scripts\python.exe" main.py %*
if errorlevel 1 pause
endlocal
