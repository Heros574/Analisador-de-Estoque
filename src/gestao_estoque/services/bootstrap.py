"""Inicialização do aplicativo: banco, configuração e carga inicial.

Na primeira execução, se o banco estiver vazio, procura a planilha original e
importa os dados automaticamente (sem executar macros).
"""
from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path
from typing import Optional

from gestao_estoque import config
from gestao_estoque.database import schema
from gestao_estoque.repositories import config_repo, produto_repo
from gestao_estoque.services import import_service


def _dir_recursos() -> Optional[Path]:
    """Diretório de recursos embutidos (sys._MEIPASS no executável PyInstaller)."""
    base = getattr(sys, "_MEIPASS", None)
    return Path(base) if base else None


# Locais onde procurar a planilha inicial (cópia com endereçamento primeiro,
# original como fallback).
_CANDIDATOS_NOMES = [
    "PLANILHA ATUALIZADA - COM ENDERECAMENTO.xlsm",
    "PLANILHA ATUALIZADA - COM ENTRADA DE PRODUTOS MANUAL.xlsm",
]
_CANDIDATOS_EMBUTIDOS = (
    [str(_dir_recursos() / "data" / "samples" / _CANDIDATOS_NOMES[0])]
    if _dir_recursos() else []
)
CANDIDATOS = (
    [os.environ.get("ESTOQUE_EXCEL_INICIAL", "")] +
    _CANDIDATOS_EMBUTIDOS +
    [str(Path(__file__).resolve().parents[3] / "data" / "samples" / n)
     for n in _CANDIDATOS_NOMES] +
    [str(Path.home() / "Desktop" /
        "PLANILHA ATUALIZADA - COM ENTRADA DE PRODUTOS MANUAL.xlsm")]
)


def localizar_planilha() -> Optional[str]:
    for c in CANDIDATOS:
        if c and os.path.exists(c):
            return c
    return None


def inicializar_aplicacao(conn: Optional[sqlite3.Connection] = None) -> sqlite3.Connection:
    """Garante esquema criado, configuração instalada e dados iniciais carregados."""
    conn = schema.inicializar(conn)
    config_repo.instalar_banco(conn)
    conn.commit()

    if produto_repo.contar(conn) == 0:
        caminho = localizar_planilha()
        if caminho:
            try:
                previa = import_service.analisar(caminho, conn)
                if previa.valido:
                    import_service.aplicar(previa, conn, estrategia="atualizar")
            except Exception as e:  # não impedir a abertura do app
                config_repo.registrar_log(conn, "ERRO", "Falha na carga inicial", str(e))
                conn.commit()
    return conn
