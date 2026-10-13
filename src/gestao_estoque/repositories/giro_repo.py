"""Repositório de giro por produto."""
from __future__ import annotations

import sqlite3
from typing import Optional

from gestao_estoque.domain.models import GiroProduto


def upsert(conn: sqlite3.Connection, g: GiroProduto) -> None:
    conn.execute(
        """INSERT INTO giro (codigo, dias_estoque, venda_media_mes) VALUES (?,?,?)
           ON CONFLICT(codigo) DO UPDATE SET
             dias_estoque=excluded.dias_estoque,
             venda_media_mes=excluded.venda_media_mes""",
        (g.codigo, g.dias_estoque, g.venda_media_mes),
    )


def obter(conn: sqlite3.Connection, codigo: str) -> Optional[GiroProduto]:
    r = conn.execute("SELECT * FROM giro WHERE codigo=?", (str(codigo),)).fetchone()
    if not r:
        return None
    return GiroProduto(r["codigo"], r["dias_estoque"], r["venda_media_mes"])


def mapa(conn: sqlite3.Connection) -> dict[str, GiroProduto]:
    return {
        r["codigo"]: GiroProduto(r["codigo"], r["dias_estoque"] or 0.0, r["venda_media_mes"] or 0.0)
        for r in conn.execute("SELECT * FROM giro").fetchall()
    }


def total_venda_mes(conn: sqlite3.Connection) -> float:
    val = conn.execute("SELECT COALESCE(SUM(venda_media_mes),0) FROM giro").fetchone()[0]
    return float(val or 0)
