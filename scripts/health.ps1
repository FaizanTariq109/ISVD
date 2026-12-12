param([ValidateRange(1024,65535)][int]$Port = 8765)
$ErrorActionPreference = 'Stop'
$health = Invoke-RestMethod "http://127.0.0.1:$Port/api/health" -TimeoutSec 9
$health | ConvertTo-Json
if (-not $health.graph_ready -or -not $health.model_ready) { exit 1 }
