# Gera os launchers leves (IniciarGestao.exe e AtualizadorSetup.exe).
#
# Uso:
#   powershell -ExecutionPolicy Bypass -File scripts\build_launcher.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\build_launcher.ps1 -Saida dist\GestaoEstoque

[CmdletBinding()]
param(
    [string]$Saida = "dist\GestaoEstoque"
)

$ErrorActionPreference = 'Stop'
$raiz = Split-Path -Parent $PSScriptRoot
$specDir = Join-Path $raiz 'scripts'

Push-Location $raiz
try {
    New-Item -ItemType Directory -Force -Path $Saida | Out-Null
    $saidaAbs = (Resolve-Path $Saida).Path

    python -m PyInstaller --noconfirm --clean --distpath $saidaAbs (Join-Path $specDir 'launcher.spec')
    python -m PyInstaller --noconfirm --clean --distpath $saidaAbs (Join-Path $specDir 'atualizador.spec')

    $gerados = @(
        (Join-Path $saidaAbs 'IniciarGestao.exe'),
        (Join-Path $saidaAbs 'AtualizadorSetup.exe')
    )
    foreach ($p in $gerados) {
        if (Test-Path $p) {
            Get-Item $p | Select-Object FullName, Length, LastWriteTime
        } else {
            throw "Arquivo nao gerado: $p"
        }
    }
}
finally {
    Pop-Location
}
