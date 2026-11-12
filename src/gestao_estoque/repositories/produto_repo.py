"""Repositório de produtos."""
from __future__ import annotations

import sqlite3
from typing import Optional, Sequence

from gestao_estoque.domain.models import Produto

CAMPOS = [
    "codigo", "descricao", "unidade", "empresa", "estoque", "reservado_oc",
    "reservado", "produzir", "disponivel", "faturado", "estoque_fabalmgal",
    "reservfabalmgal", "carteira", "valor_unitario", "cubagem_unitaria",
    "dias_estoque", "manual_fields", "origem", "atualizado_em", "sem_saldo",
    "status_cadastro", "fabrica", "tipo_produto", "tercerizado",
    "pecas_por_unidade", "pacote", "peso_unitario", "palete_cadastro",
    "grupo_produto", "lead_time_dias",
]


def _col(row: sqlite3.Row, chave: str, default=None):
    return row[chave] if chave in row.keys() and row[chave] is not None else default


def _row_para_produto(row: sqlite3.Row) -> Produto:
    return Produto(
        codigo=row["codigo"],
        descricao=row["descricao"] or "",
        unidade=row["unidade"] or "",
        empresa=row["empresa"] or "",
        estoque=row["estoque"] or 0.0,
        reservado_oc=row["reservado_oc"] or 0.0,
        reservado=row["reservado"] or 0.0,
        produzir=row["produzir"] or 0.0,
        disponivel=row["disponivel"] or 0.0,
        faturado=row["faturado"] or 0.0,
        estoque_fabalmgal=row["estoque_fabalmgal"] or 0.0,
        reservfabalmgal=row["reservfabalmgal"] or 0.0,
        carteira=row["carteira"] or 0.0,
        valor_unitario=row["valor_unitario"],
        cubagem_unitaria=row["cubagem_unitaria"],
        dias_estoque=row["dias_estoque"] or 0.0,
        manual_fields=row["manual_fields"] or "",
        origem=row["origem"] or "",
        atualizado_em=row["atualizado_em"] or "",
        sem_saldo=bool(row["sem_saldo"]) if "sem_saldo" in row.keys() else False,
        status_cadastro=str(_col(row, "status_cadastro", "ATIVO") or "ATIVO"),
        fabrica=str(_col(row, "fabrica", "") or ""),
        tipo_produto=str(_col(row, "tipo_produto", "") or ""),
        tercerizado=str(_col(row, "tercerizado", "") or ""),
        pecas_por_unidade=float(_col(row, "pecas_por_unidade", 0.0) or 0.0),
        pacote=float(_col(row, "pacote", 0.0) or 0.0),
        peso_unitario=_col(row, "peso_unitario", None),
        palete_cadastro=_col(row, "palete_cadastro", None),
        grupo_produto=str(_col(row, "grupo_produto", "") or ""),
        lead_time_dias=_col(row, "lead_time_dias", None),
    )


def obter(conn: sqlite3.Connection, codigo: str) -> Optional[Produto]:
    row = conn.execute("SELECT * FROM produtos WHERE codigo=?", (str(codigo),)).fetchone()
    return _row_para_produto(row) if row else None


def mapa(conn: sqlite3.Connection) -> dict[str, Produto]:
    """Carrega todos os produtos indexados por ``codigo`` em uma única consulta."""
    rows = conn.execute("SELECT * FROM produtos").fetchall()
    return {r["codigo"]: _row_para_produto(r) for r in rows}


def existe(conn: sqlite3.Connection, codigo: str) -> bool:
    return conn.execute("SELECT 1 FROM produtos WHERE codigo=?", (str(codigo),)).fetchone() is not None


def listar(conn: sqlite3.Connection, busca: str = "", classificacao: str = "",
           apenas_disponivel: bool = False, apenas_negativo: bool = False,
           ordem: str = "codigo", limite: int = 500, offset: int = 0) -> list[Produto]:
    sql = ["SELECT p.* FROM produtos p"]
    if classificacao:
        sql.append("LEFT JOIN giro g ON g.codigo=p.codigo")
    where, params = [], []
    if busca:
        if busca.isdigit():
            where.append("(p.codigo LIKE ? OR p.descricao LIKE ?)")
            params += [f"%{busca}%", f"%{busca}%"]
        else:
            where.append("p.descricao LIKE ?")
            params.append(f"%{busca}%")
    if apenas_disponivel:
        where.append("p.disponivel > 0")
    if apenas_negativo:
        where.append("p.disponivel < 0")
    if classificacao:
        where.append("g.classificacao = ?")
        params.append(classificacao)
    if where:
        sql.append("WHERE " + " AND ".join(where))
    ordem_segura = ordem if ordem in {
        "codigo", "descricao", "estoque", "disponivel", "dias_estoque", "carteira"
    } else "codigo"
    sql.append(f"ORDER BY p.{ordem_segura} LIMIT ? OFFSET ?")
    params += [limite, offset]
    rows = conn.execute("\n".join(sql), params).fetchall()
    return [_row_para_produto(r) for r in rows]


def contar(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT COUNT(*) FROM produtos").fetchone()[0]


def ultima_atualizacao(conn: sqlite3.Connection) -> Optional[str]:
    """Retorna o carimbo de tempo mais recente em ``produtos.atualizado_em``."""
    row = conn.execute("SELECT MAX(atualizado_em) FROM produtos").fetchone()
    return (row[0] or None) if row else None


def upsert(conn: sqlite3.Connection, p: Produto, marcar_manual: Sequence[str] = ()) -> None:
    campos = list(CAMPOS)
    manual = set(p.manual_set) | set(marcar_manual)
    p.manual_fields = ",".join(sorted(manual))
    valores = [
        p.codigo, p.descricao, p.unidade, p.empresa, p.estoque, p.reservado_oc,
        p.reservado, p.produzir, p.disponivel, p.faturado, p.estoque_fabalmgal,
        p.reservfabalmgal, p.carteira, p.valor_unitario, p.cubagem_unitaria,
        p.dias_estoque, p.manual_fields, p.origem, p.atualizado_em,
        int(bool(p.sem_saldo)),
        p.status_cadastro or "ATIVO", p.fabrica or "", p.tipo_produto or "",
        p.tercerizado or "", p.pecas_por_unidade or 0.0, p.pacote or 0.0,
        p.peso_unitario, p.palete_cadastro, p.grupo_produto or "", p.lead_time_dias,
    ]
    placeholders = ",".join("?" * len(campos))
    update = ",".join(f"{c}=excluded.{c}" for c in campos if c != "codigo")
    conn.execute(
        f"INSERT INTO produtos ({','.join(campos)}) VALUES ({placeholders}) "
        f"ON CONFLICT(codigo) DO UPDATE SET {update}",
        valores,
    )


def excluir(conn: sqlite3.Connection, codigo: str) -> None:
    conn.execute("DELETE FROM produtos WHERE codigo=?", (str(codigo),))


def atualizar_campo(conn: sqlite3.Connection, codigo: str, campo: str, valor) -> None:
    if campo not in CAMPOS:
        raise ValueError(f"Campo inválido: {campo}")
    conn.execute(f"UPDATE produtos SET {campo}=? WHERE codigo=?", (valor, str(codigo)))
