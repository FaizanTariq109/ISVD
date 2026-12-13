param()
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path $PSScriptRoot -Parent)
$root = (Get-Location).Path
$tools = Join-Path $root '.tools'
$python = Join-Path $root '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) { throw 'Run scripts/setup.ps1 first.' }
New-Item -ItemType Directory -Force -Path $tools | Out-Null

function Get-CheckedAsset($Url, $Name, $Digest) {
    $path = Join-Path $tools $Name
    if (-not (Test-Path -LiteralPath $path) -or (Get-FileHash -LiteralPath $path).Hash -ine $Digest) {
        $partial = $path + '.download'
        & curl.exe --fail --location --continue-at - --retry 2 --max-time 300 $Url --output $partial
        if ($LASTEXITCODE) { throw "Download failed for $Name." }
        if ((Get-FileHash -LiteralPath $partial).Hash -ine $Digest) { throw "Checksum mismatch for $Name." }
        Move-Item -LiteralPath $partial -Destination $path -Force
    }
    return $path
}

$msi = Get-CheckedAsset 'https://github.com/cppcheck-opensource/cppcheck/releases/download/2.22.0/cppcheck-2.22.0-x64-Setup.msi' `
    'cppcheck-2.22.0.msi' '3929162bab7e71d1b9b18708ec054fb0188bfc8ea1660979ed95837f5a9f547b'
$cppDirectory = Join-Path $tools 'cppcheck-2.22.0'
$cpp = Join-Path $cppDirectory 'PFiles/Cppcheck/cppcheck.exe'
if (-not (Test-Path -LiteralPath $cpp)) {
    $arguments = @('/a', ('"' + $msi + '"'), ('TARGETDIR="' + $cppDirectory + '"'), '/qn', '/norestart')
    $package = Start-Process -FilePath msiexec.exe -ArgumentList $arguments -WindowStyle Hidden -PassThru -Wait
    if ($package.ExitCode -ne 0) { throw ('Cppcheck extraction exited ' + $package.ExitCode) }
}

$repository = 'https://conda.anaconda.org/conda-forge/win-64'
$archives = @(
    (Get-CheckedAsset "$repository/clang-21.1.8-default_nocfg_h5df8cfa_8.conda" 'clang-21.1.8.conda' `
        '1e1c304ad1e0fc4a0322a29970d32447200ef328f929f692dab93ec3dd439212'),
    (Get-CheckedAsset "$repository/libzlib-1.3.2-h6590445_4.conda" 'libzlib-1.3.2.conda' `
        '49fabae8c6e54e79121eebd0e627f564c6680ae7b7c8bf8c49a604f3002a8a42'),
    (Get-CheckedAsset "$repository/zstd-1.6.0-h49982e4_0.conda" 'zstd-1.6.0.conda' `
        '695ba7625e42c1daf7d8bc1182ffa323c3792c56bda054bf29a2a4536b40b039')
)
$clangDirectory = Join-Path $tools 'clang-21.1.8'
New-Item -ItemType Directory -Force -Path $clangDirectory | Out-Null
$extract = @'
import pathlib
import subprocess
import sys
import tempfile
import zipfile

destination = pathlib.Path(sys.argv[1])
with tempfile.TemporaryDirectory(dir=destination) as temporary:
    for path in sys.argv[2:]:
        with zipfile.ZipFile(path) as archive:
            member, = [name for name in archive.namelist()
                       if name.startswith('pkg-') and name.endswith('.tar.zst') and '/' not in name]
            inner = archive.extract(member, temporary)
            subprocess.run(['tar.exe', '-xf', inner, '-C', str(destination)], check=True)
'@
& $python -c $extract $clangDirectory @archives
if ($LASTEXITCODE) { throw 'Clang extraction failed.' }
& $cpp --version
if ($LASTEXITCODE) { throw 'Cppcheck version check failed.' }
& (Join-Path $clangDirectory 'Library/bin/clang.exe') --version
if ($LASTEXITCODE) { throw 'Clang version check failed.' }
