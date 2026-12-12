param([switch]$Development, [switch]$SkipJoern, [string]$Python = 'python')
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
Set-Location -LiteralPath $root
New-Item -ItemType Directory -Force .tools | Out-Null

function Invoke-Checked {
    param([string]$Executable, [string[]]$Arguments)
    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Executable exited with status $LASTEXITCODE" }
}

function Get-ToolArchive {
    param([string]$Uri, [string]$Archive, [string]$Sha256)
    if (-not (Test-Path -LiteralPath $Archive) -or (Get-FileHash -LiteralPath $Archive).Hash -ine $Sha256) {
        $partial = "$Archive.partial"
        Invoke-Checked 'curl.exe' @('-fsSL', '--retry', '2', '--max-time', '2400',
            '--continue-at', '-', '-o', $partial, $Uri)
        if ((Get-FileHash -LiteralPath $partial).Hash -ine $Sha256) { throw "SHA-256 verification failed for $partial" }
        Move-Item -LiteralPath $partial -Destination $Archive -Force
    }
}

if (-not (Test-Path .venv/Scripts/python.exe)) {
    Invoke-Checked $Python @('-m', 'venv', '.venv')
}
$venv = (Resolve-Path .venv/Scripts/python.exe).Path
Invoke-Checked $venv @('-m', 'pip', 'install', '--upgrade', 'pip==26.3.1', 'setuptools==84.2.1')
Invoke-Checked $venv @('-m', 'pip', 'install', 'torch==2.9.1', '--index-url', 'https://download.pytorch.org/whl/cpu')
$packageList = if ($Development) { 'requirements-dev.txt' } else { 'requirements.txt' }
Invoke-Checked $venv @('-m', 'pip', 'install', '-r', $packageList)
Invoke-Checked $venv @('-m', 'pip', 'install', '-e', '.', '--no-deps')

if ($SkipJoern) { return }
$jdk = '.tools/jdk-21.0.13.1+2'
if (-not (Test-Path "$jdk/bin/javac.exe")) {
    $jdkUri = 'https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.13.1%2B2/OpenJDK21U-jdk_x64_windows_hotspot_21.0.13.1_2.zip'
    Get-ToolArchive $jdkUri '.tools/jdk.zip' 'bbebea1469996b276683c9299c227b294f85c847039c82633218186a4ad4fbf2'
    Invoke-Checked 'tar.exe' @('-xf', '.tools/jdk.zip', '-C', '.tools')
}
$maven = '.tools/apache-maven-3.9.11/bin/mvn.cmd'
if (-not (Test-Path -LiteralPath $maven)) {
    $mavenUri = 'https://repo.maven.apache.org/maven2/org/apache/maven/apache-maven/3.9.11/apache-maven-3.9.11-bin.zip'
    Get-ToolArchive $mavenUri '.tools/maven.zip' '0d7125e8c91097b36edb990ea5934e6c68b4440eef4ea96510a0f6815e7eeadb'
    Invoke-Checked 'tar.exe' @('-xf', '.tools/maven.zip', '-C', '.tools')
}
$env:JAVA_HOME = (Resolve-Path -LiteralPath $jdk).Path
$cache = Join-Path $root '.tools/maven-repository'
Invoke-Checked $maven @('-B', '--no-transfer-progress', "-Dmaven.repo.local=$cache", '-f', 'joern/pom.xml', 'package')
