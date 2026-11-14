"""Inicialização do aplicativo: banco, configuração e carga inicial.

Na primeira execução, se o banco estiver vazio, procura a planilha original e
importa os dados automaticamente (sem executar macros). Também disponibiliza
``carregar_bases_2026`` para importar o Cadastro de Produtos 2026 e o
Faturamento 2026 quando presentes em ``data/samples/``.
"""
from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path
from typing import Optional

from gestao_estoque import config
from gestao_estoque.database import schema
from gestao_estoque.repositories import config_repo, faturamento_repo, produto_repo
from gestao_estoque.services import import_service


def _dir_recursos() -> Optional[Path]:
    """Diretório de recursos embutidos (sys._MEIPASS no executável PyInstaller)."""
    base = getattr(sys, "_MEIPASS", None)
    return Path(base) if base else None


def _dir_samples() -> Path:
    return Path(__file__).resolve().parents[3] / "data" / "samples"


# Locais onde procurar a planilha inicial. A lista de nomes vem de
# ``config.EXCEL_PADRAO_NOMES`` (fonte única de verdade, compartilhada com os
# testes e o empacotador).
_CANDIDATOS_EMBUTIDOS = (
    [str(_dir_recursos() / "data" / "samples" / config.EXCEL_PADRAO_NOMES[0])]
    if _dir_recursos() else []
)


def _candidatos_amostras() -> list[str]:
    """Caminhos no layout atual (subpastas) e no antigo (plano)."""
    caminhos: list[str] = []
    for nome in config.EXCEL_PADRAO_NOMES:
        encontrado = config.localizar_amostra(nome)
        if encontrado is not None:
            caminhos.append(str(encontrado))
        caminhos.append(str(_dir_samples() / nome))
    return caminhos


CANDIDATOS = (
    [os.environ.get("ESTOQUE_EXCEL_INICIAL", "")] +
    _CANDIDATOS_EMBUTIDOS +
    _candidatos_amostras() +
    [str(Path.home() / "Desktop" / n) for n in config.EXCEL_PADRAO_NOMES]
)


def localizar_planilha() -> Optional[str]:
    for c in CANDIDATOS:
        if c and os.path.exists(c):
            return c
    return None


def localizar_base_2026(nome_arquivo: str) -> Optional[str]:
    candidatos = []
    if _dir_recursos():
        candidatos.append(str(_dir_recursos() / "data" / "samples" / nome_arquivo))
    encontrado = config.localizar_amostra(nome_arquivo)
    if encontrado is not None:
        candidatos.append(str(encontrado))
    candidatos.append(str(_dir_samples() / nome_arquivo))
    candidatos.append(str(Path.home() / "Downloads" / "BASES_VAN_MG" / nome_arquivo))
    for c in candidatos:
        if c and os.path.exists(c):
            return c
    return None


def carregar_bases_2026(conn: sqlite3.Connection, estrategia: str = "preservar_manual") -> dict:
    """Importa Cadastro Produtos 2026 e Faturamento 2026 se disponíveis."""
    resumo = {"cadastro": None, "faturamento": None}
    cam_cad = localizar_base_2026(config.CADASTRO_PRODUTOS_2026_NOME)
    if cam_cad:
        prev_cad = import_service.analisar(cam_cad, conn)
        if prev_cad.valido:
            resumo["cadastro"] = import_service.aplicar(prev_cad, conn, estrategia=estrategia)

    cam_fat = localizar_base_2026(config.FATURAMENTO_2026_NOME)
    if cam_fat:
        prev_fat = import_service.analisar(cam_fat, conn)
        if prev_fat.valido:
            resumo["faturamento"] = import_service.aplicar(prev_fat, conn, estrategia=estrategia)
    return resumo


def inicializar_aplicacao(
    conn: Optional[sqlite3.Connection] = None,
    carregar_2026_automatico: bool = True,
) -> sqlite3.Connection:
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

    if carregar_2026_automatico and not faturamento_repo.tem_demanda_2026(conn):
        try:
            carregar_bases_2026(conn, estrategia="preservar_manual")
        except Exception as e:
            config_repo.registrar_log(conn, "ERRO", "Falha na carga 2026", str(e))
            conn.commit()
    return conn
