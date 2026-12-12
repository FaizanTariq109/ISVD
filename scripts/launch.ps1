param([ValidateRange(1024,65535)][int]$Port = 8765)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path $PSScriptRoot -Parent)
if (-not (Test-Path .venv/Scripts/python.exe)) { throw 'Run scripts/setup.ps1 first.' }
& .venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port $Port --no-access-log
exit $LASTEXITCODE
