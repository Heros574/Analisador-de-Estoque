"""Repositório de normas de transferência personalizadas."""
from __future__ import annotations

import sqlite3
from typing import Optional

from gestao_estoque.domain.models import NormaTransferencia


def upsert(conn: sqlite3.Connection, n: NormaTransferencia) -> None:
    conn.execute(
        """INSERT INTO normas (codigo, norma_personalizada, usar_personalizada)
           VALUES (?,?,?)
           ON CONFLICT(codigo) DO UPDATE SET
             norma_personalizada=excluded.norma_personalizada,
             usar_personalizada=excluded.usar_personalizada""",
        (n.codigo, n.norma_personalizada, 1 if n.usar_personalizada else 0),
    )


def obter(conn: sqlite3.Connection, codigo: str) -> Optional[NormaTransferencia]:
    r = conn.execute("SELECT * FROM normas WHERE codigo=?", (str(codigo),)).fetchone()
    if not r:
        return None
    return NormaTransferencia(r["codigo"], r["norma_personalizada"], bool(r["usar_personalizada"]))


def listar(conn: sqlite3.Connection) -> list[NormaTransferencia]:
    return [
        NormaTransferencia(r["codigo"], r["norma_personalizada"], bool(r["usar_personalizada"]))
        for r in conn.execute("SELECT * FROM normas ORDER BY codigo").fetchall()
    ]


def mapa(conn: sqlite3.Connection) -> dict[str, NormaTransferencia]:
    return {n.codigo: n for n in listar(conn)}
