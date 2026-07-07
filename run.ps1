<#
    Arby-Cut launcher (self-contained, PowerShell)

    Needs NOTHING preinstalled - not even Python. On first run it
    downloads "uv" (a small standalone tool), then uv fetches its own
    Python 3.13 and installs the requirements into .venv. Internet is
    required the first time only; later runs are fast and work offline.

    Usage:  .\run.ps1                 # launch the GUI
            .\run.ps1 path\to.img     # extra args are forwarded
#>
$ErrorActionPreference = 'Stop'
$here   = $PSScriptRoot
$tools  = Join-Path $here 'tools'
$uv     = Join-Path $tools 'uv.exe'
$venvPy = Join-Path $here '.venv\Scripts\python.exe'

# Pinned uv release (change tag to upgrade).
$uvVersion = '0.9.5'
$uvUrl = "https://github.com/astral-sh/uv/releases/download/$uvVersion/uv-x86_64-pc-windows-msvc.zip"

try {
    # --- 1. bootstrap uv into tools\ if missing ---
    if (-not (Test-Path $uv)) {
        Write-Host "[Arby-Cut] First-time setup: downloading uv $uvVersion ..."
        if (-not (Test-Path $tools)) { New-Item -ItemType Directory -Path $tools | Out-Null }
        $zip = Join-Path $tools 'uv.zip'
        Invoke-WebRequest -Uri $uvUrl -OutFile $zip
        Expand-Archive -LiteralPath $zip -DestinationPath $tools -Force
        Remove-Item $zip
        if (-not (Test-Path $uv)) { throw 'uv download did not produce uv.exe.' }
    }

    # --- 2. create the venv with a managed Python 3.13 (idempotent) ---
    if (-not (Test-Path $venvPy)) {
        Write-Host '[Arby-Cut] Setting up Python 3.13 environment ...'
        & $uv venv --python 3.13 --python-preference only-managed (Join-Path $here '.venv')
        if ($LASTEXITCODE -ne 0) { throw 'uv venv failed.' }
    }

    # --- 3. install / refresh dependencies (fast, cached) ---
    Write-Host '[Arby-Cut] Checking dependencies ...'
    & $uv pip install --python $venvPy -r (Join-Path $here 'requirements.txt')
    if ($LASTEXITCODE -ne 0) { throw 'dependency install failed.' }

    # --- 4. launch, forwarding any args ---
    & $venvPy (Join-Path $here 'main.py') @args
}
catch {
    Write-Host ''
    Write-Host "[Arby-Cut] Setup failed - $($_.Exception.Message)"
    Read-Host 'Press Enter to close'
    exit 1
}
