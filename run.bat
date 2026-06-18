@echo off
REM ============================================================
REM  Arby-Cut launcher
REM  Runs main.py inside the project's .venv.
REM  On first run (no .venv yet) it creates the venv and
REM  installs requirements automatically.
REM
REM  Usage:  run.bat              (launch the GUI)
REM          run.bat path\to.img  (extra args are forwarded)
REM ============================================================
setlocal
set "HERE=%~dp0"
set "VENV_PY=%HERE%.venv\Scripts\python.exe"

if not exist "%VENV_PY%" (
    echo [Arby-Cut] No .venv found - creating it and installing requirements...
    python -m venv "%HERE%.venv" || goto :error
    "%VENV_PY%" -m pip install --upgrade pip || goto :error
    "%VENV_PY%" -m pip install -r "%HERE%requirements.txt" || goto :error
)

"%VENV_PY%" "%HERE%main.py" %*
goto :eof

:error
echo [Arby-Cut] Setup failed. See the messages above.
exit /b 1
