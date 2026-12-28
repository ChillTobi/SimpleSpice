# Starts SimpleSpice from its .venv, without a console.   .\run.ps1 [circuit.asc]
$program = Join-Path $PSScriptRoot '.venv\Scripts\simplespice.exe'
if (-not (Test-Path $program)) {
    Write-Error 'SimpleSpice is not set up yet. First run install.bat'
    exit 1
}
# a program without a console does not hold up PowerShell
& $program @args
