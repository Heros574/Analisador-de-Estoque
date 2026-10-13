"""Repositório de posições de estoque (linhas de 'Controle de Reposição')."""
from __future__ import annotations

import sqlite3
from typing import Optional

from gestao_estoque.domain.models import PosicaoEstoque


def _row(row: sqlite3.Row) -> PosicaoEstoque:
    return PosicaoEstoque(
        id=row["id"], codigo=row["codigo"], und=row["und"] or "",
        rua=row["rua"], nivel=row["nivel"], posicao=row["posicao"],
        capacidade=row["capacidade"] or 0.0, laco=row["laco"] or 0.0,
        altura=row["altura"] or 0.0, uso_por_pallet=row["uso_por_pallet"] or 4.0,
        confirmacao_pedido_pallet=row["confirmacao_pedido_pallet"] or 0.0,
        estoque_seguranca_manual=row["estoque_seguranca_manual"],
        observacao=row["observacao"] or "",
    )


def upsert(conn: sqlite3.Connection, p: PosicaoEstoque) -> None:
    conn.execute(
        """INSERT INTO posicoes
           (codigo, und, rua, nivel, posicao, capacidade, laco, altura,
            uso_por_pallet, confirmacao_pedido_pallet, estoque_seguranca_manual,
            observacao)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(codigo, posicao) DO UPDATE SET
             und=excluded.und, rua=excluded.rua, nivel=excluded.nivel,
             capacidade=excluded.capacidade, laco=excluded.laco,
             altura=excluded.altura, uso_por_pallet=excluded.uso_por_pallet,
             confirmacao_pedido_pallet=excluded.confirmacao_pedido_pallet,
             estoque_seguranca_manual=excluded.estoque_seguranca_manual,
             observacao=excluded.observacao""",
        (p.codigo, p.und, p.rua, p.nivel, p.posicao, p.capacidade, p.laco,
         p.altura, p.uso_por_pallet, p.confirmacao_pedido_pallet,
         p.estoque_seguranca_manual, p.observacao),
    )


def obter_por_codigo(conn: sqlite3.Connection, codigo: str) -> Optional[PosicaoEstoque]:
    r = conn.execute("SELECT * FROM posicoes WHERE codigo=? LIMIT 1", (str(codigo),)).fetchone()
    return _row(r) if r else None


def listar(conn: sqlite3.Connection, busca: str = "", posicao: Optional[int] = None) -> list[PosicaoEstoque]:
    sql = "SELECT * FROM posicoes"
    where, params = [], []
    if busca:
        where.append("(codigo LIKE ? OR observacao LIKE ?)")
        params += [f"%{busca}%", f"%{busca}%"]
    if posicao is not None:
        where.append("posicao = ?")
        params.append(posicao)
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY posicao, codigo"
    return [_row(r) for r in conn.execute(sql, params).fetchall()]


def todos(conn: sqlite3.Connection) -> list[tuple]:
    """Retorna tuplas (codigo, posicao, capacidade, laco, altura, nivel) para cálculo em massa."""
    return conn.execute(
        "SELECT codigo, posicao, capacidade, laco, altura, nivel FROM posicoes"
    ).fetchall()


def atualizar_confirmacao(conn: sqlite3.Connection, codigo: str, valor: float) -> None:
    conn.execute("UPDATE posicoes SET confirmacao_pedido_pallet=? WHERE codigo=?", (valor, str(codigo)))


def excluir_por_codigo(conn: sqlite3.Connection, codigo: str) -> None:
    conn.execute("DELETE FROM posicoes WHERE codigo=?", (str(codigo),))
