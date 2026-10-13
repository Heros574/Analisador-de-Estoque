"""Inicialização do aplicativo: banco, configuração e carga inicial.

Na primeira execução, se o banco estiver vazio, procura a planilha original e
importa os dados automaticamente (sem executar macros).
"""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Optional

from gestao_estoque import config
from gestao_estoque.database import schema
from gestao_estoque.repositories import config_repo, produto_repo
from gestao_estoque.services import import_service

# Locais onde procurar a planilha inicial.
CANDIDATOS = [
    os.environ.get("ESTOQUE_EXCEL_INICIAL", ""),
    str(Path(__file__).resolve().parents[3] / "data" / "samples" /
        "PLANILHA ATUALIZADA - COM ENTRADA DE PRODUTOS MANUAL.xlsm"),
    str(Path.home() / "Desktop" /
        "PLANILHA ATUALIZADA - COM ENTRADA DE PRODUTOS MANUAL.xlsm"),
]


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
