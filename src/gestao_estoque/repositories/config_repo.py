"""Configurações do aplicativo (chave/valor) e log de operações."""
from __future__ import annotations

import sqlite3
from datetime import datetime
from typing import Optional

from gestao_estoque import config


def obter(conn: sqlite3.Connection, chave: str, padrao: Optional[str] = None) -> Optional[str]:
    r = conn.execute("SELECT valor FROM config WHERE chave=?", (chave,)).fetchone()
    return r["valor"] if r else padrao


def definir(conn: sqlite3.Connection, chave: str, valor: str) -> None:
    conn.execute(
        "INSERT INTO config (chave, valor) VALUES (?,?) "
        "ON CONFLICT(chave) DO UPDATE SET valor=excluded.valor",
        (chave, str(valor)),
    )


def todas(conn: sqlite3.Connection) -> dict[str, str]:
    return {r["chave"]: r["valor"] for r in conn.execute("SELECT * FROM config").fetchall()}


def instalar_banco(conn: sqlite3.Connection) -> None:
    agora = datetime.now().isoformat(timespec="seconds")
    if obter(conn, "base_instalada_em") is None:
        definir(conn, "base_instalada_em", agora)
    definir(conn, "versao_app", config.APP_VERSAO)


def registrar_log(conn: sqlite3.Connection, nivel: str, mensagem: str, detalhe: str = "") -> None:
    conn.execute(
        "INSERT INTO log_operacoes (data, nivel, mensagem, detalhe) VALUES (?,?,?,?)",
        (datetime.now().isoformat(timespec="seconds"), nivel, mensagem, detalhe),
    )
