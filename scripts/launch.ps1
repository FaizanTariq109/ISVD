param(
    [ValidateRange(1024,65535)][int]$Port = 8765,
    [string]$Checkpoint,
    [string]$History
)
$ErrorActionPreference = 'Stop'
if ($Checkpoint) {
    $Checkpoint = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Checkpoint)
    foreach ($name in @('model.json', 'model.safetensors')) {
        if (-not (Test-Path -LiteralPath (Join-Path $Checkpoint $name) -PathType Leaf)) {
            throw "The checkpoint is missing $name."
        }
    }
    $env:ISVD_CHECKPOINT = $Checkpoint
}
if ($History) {
    $env:ISVD_HISTORY = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($History)
}
Set-Location -LiteralPath (Split-Path $PSScriptRoot -Parent)
if (-not (Test-Path .venv/Scripts/python.exe)) { throw 'Run scripts/setup.ps1 first.' }
& .venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port $Port --no-access-log
exit $LASTEXITCODE
