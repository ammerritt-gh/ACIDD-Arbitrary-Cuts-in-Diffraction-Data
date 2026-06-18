<#
    Arby-Cut launcher (PowerShell)
    Runs main.py inside the project's .venv, creating the venv and
    installing requirements on first run.

    Usage:  .\run.ps1                 # launch the GUI
            .\run.ps1 path\to.img     # extra args are forwarded
#>
$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot
$venvPy = Join-Path $here '.venv\Scripts\python.exe'

if (-not (Test-Path $venvPy)) {
    Write-Host '[Arby-Cut] No .venv found - creating it and installing requirements...'
    python -m venv (Join-Path $here '.venv')
    & $venvPy -m pip install --upgrade pip
    & $venvPy -m pip install -r (Join-Path $here 'requirements.txt')
}

& $venvPy (Join-Path $here 'main.py') @args
