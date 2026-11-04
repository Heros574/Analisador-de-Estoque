# Gera o executavel (PyInstaller, one-folder) e o instalador NSIS.
#
# Uso:
#   powershell -ExecutionPolicy Bypass -File scripts\build_instalador.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\build_instalador.ps1 -SkipFrontend
#   powershell -ExecutionPolicy Bypass -File scripts\build_instalador.ps1 -MakeZip
#
# Requisitos: Python + PyInstaller, Node/npm (quando o frontend for recompilado)
# e makensis.exe (NSIS 3.x). Defina MAKENSIS se ele nao estiver nos caminhos padrao.

[CmdletBinding()]
param(
    [switch]$SkipFrontend,
    [switch]$MakeZip,
    [string]$Makensis = $env:MAKENSIS
)

$ErrorActionPreference = 'Stop'
$raiz = Split-Path -Parent $PSScriptRoot

function Invoke-Externo {
    param(
        [Parameter(Mandatory = $true)][scriptblock]$Bloco,
        [Parameter(Mandatory = $true)][string]$Acao
    )
    $anterior = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & $Bloco
    }
    finally {
        $ErrorActionPreference = $anterior
    }
    if ($LASTEXITCODE -ne 0) {
        throw "$Acao falhou (codigo $LASTEXITCODE)."
    }
}

Push-Location $raiz
try {
    if (-not $SkipFrontend) {
        Push-Location (Join-Path $raiz 'frontend')
        try {
            if (-not (Test-Path 'node_modules')) {
                Invoke-Externo { npm install } "npm install"
            }
            Invoke-Externo { npm run build } "npm run build"
        }
        finally {
            Pop-Location
        }
    }

    Invoke-Externo { python -m PyInstaller --noconfirm --clean estoque.spec } "PyInstaller"

    if (-not $Makensis) {
        $candidatos = @(
            "$env:ProgramFiles\NSIS\makensis.exe",
            "${env:ProgramFiles(x86)}\NSIS\makensis.exe",
            "$env:LOCALAPPDATA\Temp\opencode\nsis-3.13\nsis-3.13\Bin\makensis.exe"
        )
        $Makensis = $candidatos | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
    }
    if (-not $Makensis -or -not (Test-Path $Makensis)) {
        throw "makensis.exe nao encontrado. Instale o NSIS 3.x ou defina a variavel MAKENSIS."
    }

    New-Item -ItemType Directory -Force -Path (Join-Path $raiz 'dist\Instalador') -ErrorAction Stop | Out-Null
    $nsi = Join-Path $raiz 'installer\GestaoEstoque.nsi'
    Invoke-Externo { & $Makensis /INPUTCHARSET UTF8 $nsi } "makensis"

    if ($MakeZip) {
        $publicar = Join-Path $raiz 'scripts\publicar_release.py'
        Invoke-Externo { python $publicar --versao 1.0.0 --notas "Versao 1.0.0" } "publicar_release"
    }

    Get-Item `
        (Join-Path $raiz 'dist\GestaoEstoque\GestaoEstoque.exe'), `
        (Join-Path $raiz 'dist\Instalador\GestaoEstoque-Setup-1.0.0.exe') |
        Select-Object FullName, Length, LastWriteTime
}
finally {
    Pop-Location
}
