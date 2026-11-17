# Gera o executavel (PyInstaller, one-folder) e o instalador NSIS.
#
# A versao vem de um unico lugar: src/gestao_estoque/versao.py (VERSAO).
# Este script le essa versao, regenera installer/version_info.txt, passa
# /DAPP_VERSION=<versao> para o makensis e usa a versao nos nomes de saida.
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

$pythonPathAnterior = $env:PYTHONPATH
Push-Location $raiz
try {
    # Le a versao canonica (src/gestao_estoque/versao.py) com PYTHONPATH=src.
    $env:PYTHONPATH = (Join-Path $raiz 'src')
    $versao = (python -c "from gestao_estoque.versao import VERSAO; print(VERSAO)").Trim()
    if (-not $versao -or $versao -notmatch '^\d+\.\d+\.\d+$') {
        throw "Nao foi possivel ler a versao canonica em src\gestao_estoque\versao.py (lido: '$versao')."
    }
    Write-Host "Versao canonica: $versao"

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

    # Metadados do .exe (filevers/prodvers) derivados da versao canonica.
    Invoke-Externo { python (Join-Path $raiz 'scripts\gerar_version_info.py') } "gerar_version_info"

    Invoke-Externo { python -m PyInstaller --noconfirm --clean estoque.spec } "PyInstaller"

    # Launchers leves (IniciarGestao.exe aplica as variaveis de ambiente do
    # INICIAR_WINDOWS.bat). Opcional: so roda se o script existir.
    $buildLauncher = Join-Path $raiz 'scripts\build_launcher.ps1'
    if (Test-Path $buildLauncher) {
        Invoke-Externo { & $buildLauncher } "build_launcher"
    }
    foreach ($nome in @('IniciarGestao.exe', 'AtualizadorSetup.exe')) {
        $caminho = Join-Path $raiz "dist\GestaoEstoque\$nome"
        if (-not (Test-Path $caminho)) {
            throw "Executavel auxiliar nao encontrado: $caminho"
        }
    }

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

    $pastaInstalador = Join-Path $raiz 'dist\Instalador'
    New-Item -ItemType Directory -Force -Path $pastaInstalador -ErrorAction Stop | Out-Null
    $nsi = Join-Path $raiz 'installer\GestaoEstoque.nsi'

    $defines = @("/DAPP_VERSION=$versao")

    Invoke-Externo { & $Makensis /INPUTCHARSET UTF8 @defines $nsi } "makensis"

    $setup = Join-Path $pastaInstalador "GestaoEstoque-Setup-$versao.exe"
    if (-not (Test-Path $setup)) {
        throw "Instalador nao gerado: $setup"
    }

    if ($MakeZip) {
        $publicar = Join-Path $raiz 'scripts\publicar_release.py'
        Invoke-Externo { python $publicar --notas "Versao $versao" --instalador $setup } "publicar_release"
    }

    Get-Item `
        (Join-Path $raiz 'dist\GestaoEstoque\GestaoEstoque.exe'), `
        $setup |
        Select-Object FullName, Length, LastWriteTime
}
finally {
    $env:PYTHONPATH = $pythonPathAnterior
    Pop-Location
}
