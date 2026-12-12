param([ValidateSet('Install','Serve','Pull')][string]$Action = 'Serve')
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
Set-Location -LiteralPath $root
$target = '.tools/ollama'
$binary = "$target/ollama.exe"
if ($Action -eq 'Install') {
    New-Item -ItemType Directory -Force $target | Out-Null
    $archive = '.tools/ollama.zip'
    $hash = '8c07d3b7cdc20d8d5a5e129b44f2001e1bd55a06623c448ddcfa91673103f0a8'
    if (-not (Test-Path $archive) -or (Get-FileHash $archive).Hash -ine $hash) {
        $partial = "$archive.partial"
        $uri = 'https://github.com/ollama/ollama/releases/download/v0.40.22/ollama-windows-amd64.zip'
        curl.exe -fsSL --retry 2 --max-time 10800 --continue-at - -o $partial $uri
        if ($LASTEXITCODE -ne 0) { throw 'The Ollama download did not complete.' }
        if ((Get-FileHash $partial).Hash -ine $hash) { throw 'Ollama archive checksum failed.' }
        Move-Item -LiteralPath $partial -Destination $archive -Force
    }
    tar.exe -xf $archive -C $target
    exit $LASTEXITCODE
}
if (-not (Test-Path $binary) -and (Test-Path .tools/ollama-cpu/ollama.exe)) {
    $binary = '.tools/ollama-cpu/ollama.exe'
}
if (-not (Test-Path $binary)) { throw 'Run scripts/ollama.ps1 Install first.' }
$env:OLLAMA_HOST = '127.0.0.1:11434'
$env:OLLAMA_NO_CLOUD = '1'
$env:OLLAMA_NUM_PARALLEL = '1'
$env:OLLAMA_MAX_LOADED_MODELS = '1'
$env:OLLAMA_MAX_QUEUE = '2'
$env:OLLAMA_MODELS = Join-Path $root '.tools/ollama-models'
if ($Action -eq 'Pull') {
    & $binary pull phi3:mini
} else {
    & $binary serve
}
exit $LASTEXITCODE
