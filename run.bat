@echo off
REM ============================================================
REM  ACIDD launcher (self-contained)
REM
REM  Needs NOTHING preinstalled - not even Python. On first run
REM  it downloads "uv" (a small standalone tool), then uv fetches
REM  its own Python 3.13 and installs the requirements into .venv.
REM  Internet is required the first time only; later runs are fast
REM  and work offline.
REM
REM  Usage:  run.bat              (launch the GUI)
REM          run.bat path\to.img  (extra args are forwarded)
REM ============================================================
setlocal
set "HERE=%~dp0"
set "TOOLS=%HERE%tools"
set "UV=%TOOLS%\uv.exe"
set "VENV_PY=%HERE%.venv\Scripts\python.exe"

REM Pinned uv release (change tag to upgrade; keep in sync with installer\WINDOWS-install-ACIDD.bat).
set "UV_VERSION=0.11.18"
set "UV_URL=https://github.com/astral-sh/uv/releases/download/%UV_VERSION%/uv-x86_64-pc-windows-msvc.zip"

REM --- 1. bootstrap uv into tools\ if missing ---------------------------------
if not exist "%UV%" (
    echo [ACIDD] First-time setup: downloading uv %UV_VERSION% ...
    if not exist "%TOOLS%" mkdir "%TOOLS%"
    powershell -NoProfile -ExecutionPolicy Bypass -Command ^
        "$ErrorActionPreference='Stop';" ^
        "$zip = Join-Path '%TOOLS%' 'uv.zip';" ^
        "Invoke-WebRequest -Uri '%UV_URL%' -OutFile $zip;" ^
        "Expand-Archive -LiteralPath $zip -DestinationPath '%TOOLS%' -Force;" ^
        "Remove-Item $zip" || goto :error
    if not exist "%UV%" (
        echo [ACIDD] uv download did not produce uv.exe.
        goto :error
    )
)

REM --- 2. create the venv with a managed Python 3.13 (idempotent) -------------
if not exist "%VENV_PY%" (
    echo [ACIDD] Setting up Python 3.13 environment ...
    "%UV%" venv --python 3.13 --python-preference only-managed "%HERE%.venv" || goto :error
)

REM --- 3. install / refresh dependencies (fast, cached) -----------------------
echo [ACIDD] Checking dependencies ...
"%UV%" pip install --python "%VENV_PY%" -r "%HERE%requirements.lock.txt" || goto :error

REM --- 4. launch, forwarding any args ----------------------------------------
"%VENV_PY%" "%HERE%main.py" %*
goto :eof

:error
echo.
echo [ACIDD] Setup failed - see the messages above.
echo             (Window kept open so you can read the error.)
pause
exit /b 1
