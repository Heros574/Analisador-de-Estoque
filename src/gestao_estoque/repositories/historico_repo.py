"""Repositório de histórico (importações e reposições confirmadas)."""
from __future__ import annotations

import sqlite3
from datetime import datetime
from typing import Optional


def registrar_importacao(conn: sqlite3.Connection, arquivo: str, novos: int,
                         atualizados: int, ignorados: int, invalidos: int,
                         resumo: str, data_emissao: Optional[str] = None) -> int:
    """Registra uma importação. ``data_emissao`` é a data/hora de emissão do
    extrato do ERP (vintage); fica vazia para a planilha padrão."""
    cur = conn.execute(
        """INSERT INTO historico_importacoes
           (data, arquivo, novos, atualizados, ignorados, invalidos, resumo,
            data_emissao)
           VALUES (?,?,?,?,?,?,?,?)""",
        (datetime.now().isoformat(timespec="seconds"), arquivo, novos, atualizados,
         ignorados, invalidos, resumo, data_emissao),
    )
    return cur.lastrowid


def listar_importacoes(conn: sqlite3.Connection, limite: int = 50) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM historico_importacoes ORDER BY id DESC LIMIT ?", (limite,)
    ).fetchall()


def ultima_importacao(conn: sqlite3.Connection) -> Optional[sqlite3.Row]:
    """Retorna o registro da importação mais recente, ou ``None`` se não houver."""
    return conn.execute(
        "SELECT * FROM historico_importacoes ORDER BY id DESC LIMIT 1"
    ).fetchone()


def registrar_reposicao(conn: sqlite3.Connection, codigo: str, descricao: str,
                        quantidade_pallet: float, quantidade_volumes: float,
                        cubagem_m3: float, valor: float, usuario: str = "") -> int:
    cur = conn.execute(
        """INSERT INTO historico_reposicoes
           (data, codigo, descricao, quantidade_pallet, quantidade_volumes,
            cubagem_m3, valor, usuario)
           VALUES (?,?,?,?,?,?,?,?)""",
        (datetime.now().isoformat(timespec="seconds"), codigo, descricao,
         quantidade_pallet, quantidade_volumes, cubagem_m3, valor, usuario),
    )
    return cur.lastrowid


def listar_reposicoes(conn: sqlite3.Connection, limite: int = 200) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM historico_reposicoes ORDER BY id DESC LIMIT ?", (limite,)
    ).fetchall()
