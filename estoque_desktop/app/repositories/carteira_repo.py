"""Repositório da carteira de pedidos."""
from __future__ import annotations

import sqlite3
from typing import Optional


def upsert(conn: sqlite3.Connection, codigo: str, descricao: str, valor: float) -> None:
    conn.execute(
        """INSERT INTO carteira (codigo, descricao, valor) VALUES (?,?,?)
           ON CONFLICT(codigo) DO UPDATE SET
             descricao=excluded.descricao, valor=excluded.valor""",
        (str(codigo), descricao, valor),
    )


def obter_valor(conn: sqlite3.Connection, codigo: str) -> Optional[float]:
    r = conn.execute("SELECT valor FROM carteira WHERE codigo=?", (str(codigo),)).fetchone()
    return float(r["valor"] or 0.0) if r else None


def mapa(conn: sqlite3.Connection) -> dict[str, float]:
    return {str(r["codigo"]): float(r["valor"] or 0.0)
            for r in conn.execute("SELECT codigo, valor FROM carteira").fetchall()}
