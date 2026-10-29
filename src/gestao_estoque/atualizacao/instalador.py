"""Instalação do pacote baixado: extração segura, script de troca e rollback.

A troca dos arquivos não pode ser feita pelo próprio executável em uso (o
Windows bloqueia arquivos abertos). Por isso geramos um script PowerShell que:

1. espera o processo do app encerrar;
2. renomeia a pasta atual para ``<pasta>.old`` (mesmo volume, operação atômica);
3. copia a nova versão para a pasta original e a inicia;
4. aguarda a nova versão gravar o *flag* de inicialização bem-sucedida
   (:func:`confirmar_inicializacao`), então apaga ``.old``;
5. se algo falhar, **reverte**: restaura ``.old`` e o backup do banco e reabre
   a versão anterior.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from gestao_estoque import config
from gestao_estoque.atualizacao.canal import ErroAtualizacao

TEMPO_CONFIRMACAO_S = 90


def dir_atualizacoes() -> Path:
    p = config.DATA_DIR / "atualizacoes"
    p.mkdir(parents=True, exist_ok=True)
    return p


def arquivo_pendente() -> Path:
    return dir_atualizacoes() / "pendente.json"


def flag_ok(versao: str) -> Path:
    return dir_atualizacoes() / f"ok_{versao}.flag"


def executando_empacotado() -> bool:
    """True quando rodando como executável do PyInstaller (instalável)."""
    return bool(getattr(sys, "frozen", False))


def extrair_pacote(zip_path: Path, destino: Path, exe_nome: str) -> Path:
    """Extrai o ``.zip`` com proteção contra *zip slip* e devolve a raiz do app.

    A raiz é a pasta que contém ``exe_nome`` (o zip pode ter ou não uma pasta
    de topo). Levanta :class:`ErroAtualizacao` se o executável não existir.
    """
    destino = Path(destino)
    if destino.exists():
        shutil.rmtree(destino)
    destino.mkdir(parents=True)
    base = destino.resolve()
    try:
        with zipfile.ZipFile(zip_path) as zf:
            for membro in zf.infolist():
                alvo = (destino / membro.filename).resolve()
                if base != alvo and base not in alvo.parents:
                    raise ErroAtualizacao(
                        f"Pacote inválido: caminho fora da pasta ({membro.filename}).")
            zf.extractall(destino)
    except zipfile.BadZipFile as e:
        raise ErroAtualizacao(f"Pacote de atualização corrompido: {e}") from e

    if (destino / exe_nome).exists():
        return destino
    subpastas = [p for p in destino.iterdir() if p.is_dir()]
    if len(subpastas) == 1 and (subpastas[0] / exe_nome).exists():
        return subpastas[0]
    raise ErroAtualizacao(f"Pacote inválido: '{exe_nome}' não encontrado no .zip.")


def _ps(texto) -> str:
    """Literal de string PowerShell (aspas simples, com escape)."""
    return "'" + str(texto).replace("'", "''") + "'"


@dataclass
class PlanoInstalacao:
    versao: str
    pid: int
    app_dir: Path
    exe_nome: str
    staging: Path
    backup_db: Optional[Path]
    db_path: Path
    flag_ok: Path
    log: Path


def gerar_script(plano: PlanoInstalacao, tempo_confirmacao: int = TEMPO_CONFIRMACAO_S) -> str:
    """Gera o script PowerShell de troca + rollback para o ``plano``."""
    return f"""# Gerado por GestaoEstoque — atualização para a versão {plano.versao}
$ErrorActionPreference = 'Stop'
Set-Location $env:TEMP
$pidApp   = {int(plano.pid)}
$appDir   = {_ps(plano.app_dir)}
$old      = {_ps(str(plano.app_dir) + '.old')}
$staging  = {_ps(plano.staging)}
$exe      = {_ps(plano.exe_nome)}
$flagOk   = {_ps(plano.flag_ok)}
$log      = {_ps(plano.log)}
$dbBackup = {_ps(plano.backup_db or '')}
$dbPath   = {_ps(plano.db_path)}
$etapa    = 0
function Log($m) {{ Add-Content -Path $log -Value ("[{{0}}] {{1}}" -f (Get-Date -Format s), $m) }}
try {{
    Log "Atualizando para {plano.versao}. Aguardando o aplicativo (PID $pidApp) encerrar..."
    for ($i = 0; $i -lt 120; $i++) {{
        if (-not (Get-Process -Id $pidApp -ErrorAction SilentlyContinue)) {{ break }}
        Start-Sleep -Milliseconds 500
    }}
    if (Get-Process -Id $pidApp -ErrorAction SilentlyContinue) {{ throw 'O aplicativo nao encerrou a tempo.' }}
    $etapa = 1
    if (Test-Path $old) {{ Remove-Item $old -Recurse -Force }}
    Move-Item -LiteralPath $appDir -Destination $old
    $etapa = 2
    New-Item -ItemType Directory -Path $appDir -Force | Out-Null
    Copy-Item -Path (Join-Path $staging '*') -Destination $appDir -Recurse -Force
    if (Test-Path $flagOk) {{ Remove-Item $flagOk -Force }}
    $etapa = 3
    Start-Process -FilePath (Join-Path $appDir $exe) -WorkingDirectory $appDir
    for ($i = 0; $i -lt {int(tempo_confirmacao)}; $i++) {{
        if (Test-Path $flagOk) {{ break }}
        Start-Sleep -Seconds 1
    }}
    if (-not (Test-Path $flagOk)) {{ throw 'A nova versao nao confirmou a inicializacao.' }}
    Log 'Nova versao confirmada. Limpando arquivos temporarios.'
    Remove-Item $old -Recurse -Force -ErrorAction SilentlyContinue
    Remove-Item $staging -Recurse -Force -ErrorAction SilentlyContinue
}} catch {{
    Log ("ERRO na etapa $etapa : " + $_.Exception.Message + ' - revertendo.')
    if ($etapa -ge 3) {{
        Get-Process | Where-Object {{ $_.Path -and $_.Path.StartsWith($appDir) }} | Stop-Process -Force -ErrorAction SilentlyContinue
        Start-Sleep -Seconds 2
        if ($dbBackup -and (Test-Path $dbBackup)) {{
            Copy-Item $dbBackup $dbPath -Force
            Remove-Item ($dbPath + '-wal'), ($dbPath + '-shm') -Force -ErrorAction SilentlyContinue
            Log 'Banco restaurado a partir do backup pre-atualizacao.'
        }}
    }}
    if ($etapa -ge 2 -and (Test-Path $old)) {{
        if (Test-Path $appDir) {{ Remove-Item $appDir -Recurse -Force -ErrorAction SilentlyContinue }}
        Move-Item -LiteralPath $old -Destination $appDir
        Log 'Versao anterior restaurada.'
    }}
    if ($etapa -ge 1) {{
        Start-Process -FilePath (Join-Path $appDir $exe) -WorkingDirectory $appDir
    }}
}}
"""


def preparar(versao: str, zip_path: Path, backup_db: Optional[Path],
             app_dir: Optional[Path] = None, exe_nome: Optional[str] = None,
             pid: Optional[int] = None) -> Path:
    """Extrai o pacote, grava o script e o marcador pendente; devolve o script."""
    app_dir = Path(app_dir or Path(sys.executable).parent)
    exe_nome = exe_nome or Path(sys.executable).name
    base = dir_atualizacoes()
    raiz = extrair_pacote(zip_path, base / "staging" / versao, exe_nome)
    plano = PlanoInstalacao(
        versao=versao, pid=pid or os.getpid(), app_dir=app_dir, exe_nome=exe_nome,
        staging=raiz, backup_db=backup_db, db_path=config.DB_PATH,
        flag_ok=flag_ok(versao), log=base / "atualizacao.log",
    )
    script = base / f"instalar_{versao}.ps1"
    # BOM UTF-8: o PowerShell 5 lê o script corretamente com acentos nos caminhos.
    script.write_text(gerar_script(plano), encoding="utf-8-sig")
    arquivo_pendente().write_text(
        json.dumps({"versao": versao, "flag": str(plano.flag_ok)}), encoding="utf-8")
    return script


def executar_script(script: Path) -> None:
    """Dispara o script de troca desacoplado do processo atual (Windows)."""
    flags = 0
    if sys.platform.startswith("win"):
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP  # type: ignore[attr-defined]
    subprocess.Popen(  # noqa: S603 - script gerado localmente pelo próprio app
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
         "-WindowStyle", "Hidden", "-File", str(script)],
        creationflags=flags, close_fds=True,
    )


def confirmar_inicializacao(versao_atual: str = config.APP_VERSAO) -> bool:
    """Chamado no boot: confirma ao script que a nova versão abriu com sucesso."""
    pendente = arquivo_pendente()
    if not pendente.exists():
        return False
    try:
        dados = json.loads(pendente.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pendente.unlink(missing_ok=True)
        return False
    if dados.get("versao") != versao_atual:
        return False
    Path(dados.get("flag") or flag_ok(versao_atual)).write_text("ok", encoding="utf-8")
    pendente.unlink(missing_ok=True)
    return True
