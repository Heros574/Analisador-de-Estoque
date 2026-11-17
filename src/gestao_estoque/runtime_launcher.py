"""Auxiliares para iniciar o aplicativo e verificar atualizacoes.

Este modulo NAO importa PySide6 e pode ser usado por launchers leves
(PyInstaller onefile) e por scripts de desenvolvimento.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from gestao_estoque import config
from gestao_estoque.atualizacao import canal, versao as v


def aplicar_env() -> None:
    """Delega para config.aplicar_ambiente_qt() (fonte unica dos flags do Qt)."""
    config.aplicar_ambiente_qt()


def origem_atualizacao() -> str:
    """URL do manifesto de atualizacao (env override ou padrao do config)."""
    return os.environ.get("ESTOQUE_ATUALIZACAO_URL") or config.ATUALIZACAO_URL_PADRAO


def localizar_exe_app(raiz: Path) -> Optional[Path]:
    """Procura ``GestaoEstoque.exe`` em ``raiz`` e em ``raiz/dist/GestaoEstoque``."""
    raiz = Path(raiz)
    candidatos = [
        raiz / "GestaoEstoque.exe",
        raiz / "dist" / "GestaoEstoque" / "GestaoEstoque.exe",
    ]
    for cand in candidatos:
        if cand.is_file():
            return cand
    return None


def ler_status_atualizacao(timeout: float = 5.0) -> Dict[str, Any]:
    """Consulta o manifesto padrao e devolve um dicionario amigavel.

    Nunca propaga excecao de rede: em caso de falha, retorna ``ok=False`` com
    a mensagem em ``erro``.
    """
    resultado: Dict[str, Any] = {
        "ok": False,
        "versao_local": config.APP_VERSAO,
        "versao_remota": None,
        "mais_nova": False,
        "notas": "",
        "erro": None,
    }
    try:
        manifesto = canal.ler_manifesto(origem_atualizacao(), timeout=timeout)
    except Exception as exc:  # noqa: BLE001 - nunca propagar
        resultado["erro"] = str(exc)
        return resultado
    resultado["ok"] = True
    resultado["versao_remota"] = manifesto.versao
    resultado["notas"] = manifesto.notas
    try:
        resultado["mais_nova"] = v.eh_mais_nova(manifesto.versao, config.APP_VERSAO)
    except v.VersaoInvalida:
        resultado["mais_nova"] = False
    return resultado


def iniciar_app(exe: Path, args: Optional[List[str]] = None) -> subprocess.Popen:
    """Inicia o executavel do app sem console extra."""
    exe = Path(exe)
    comando = [str(exe)] + list(args or [])
    kwargs: Dict[str, Any] = {
        "cwd": str(exe.parent),
    }
    if sys.platform.startswith("win"):
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.Popen(comando, **kwargs)
