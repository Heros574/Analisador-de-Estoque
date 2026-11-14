"""Repositório de faturamento oficial 2026 e agregação estatística (``demanda_2026``)."""
from __future__ import annotations

from datetime import datetime
import sqlite3
from typing import Optional, Sequence

from gestao_estoque import config
from gestao_estoque.domain import rules
from gestao_estoque.domain.models import DemandaProduto2026, RegistroFaturamento


def tem_demanda_2026(conn: sqlite3.Connection) -> bool:
    """Indica se há dados operacionais de demanda 2026 carregados no banco."""
    try:
        row = conn.execute("SELECT 1 FROM demanda_2026 LIMIT 1").fetchone()
        return row is not None
    except sqlite3.OperationalError:
        return False


def contar_registros_faturamento(conn: sqlite3.Connection) -> int:
    try:
        return int(conn.execute("SELECT COUNT(*) FROM faturamento_registros").fetchone()[0])
    except sqlite3.OperationalError:
        return 0


def substituir_registros_faturamento(
    conn: sqlite3.Connection,
    registros: Sequence[RegistroFaturamento],
    arquivo_origem: str = "",
) -> int:
    """Grava os registros brutos de faturamento preservando todos para auditoria.

    Se ``arquivo_origem`` for informado, substitui os registros anteriores desse
    mesmo arquivo (ou limpa a tabela caso seja uma recarga completa da base anual).
    """
    conn.execute("DELETE FROM faturamento_registros")
    sql = """
        INSERT INTO faturamento_registros (
            linha_planilha, mes_rotulo, ano, mes, data_faturamento,
            empresa_cod, empresa_nome, nro_unico, nro_nota,
            codigo_parceiro, parceiro, codigo_top, tipo_operacao,
            ordem_carga, codigo_grupo, grupo, sequencia,
            codigo_produto, descricao_produto, unidade_volume,
            quantidade, valor_total_c_imposto, valor_ipi, valor_icms,
            valor_st, valor_total_s_imposto, triangular, duplicado,
            periodo_valido_2026, arquivo_origem, importado_em
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """
    agora = datetime.now().isoformat(timespec="seconds")
    valores = [
        (
            r.linha_planilha,
            r.mes_rotulo,
            int(r.ano),
            int(r.mes),
            r.data_faturamento,
            r.empresa_cod,
            r.empresa_nome,
            r.nro_unico,
            r.nro_nota,
            r.codigo_parceiro,
            r.parceiro,
            r.codigo_top,
            r.tipo_operacao,
            r.ordem_carga,
            r.codigo_grupo,
            r.grupo,
            int(r.sequencia),
            str(r.codigo_produto),
            r.descricao_produto,
            r.unidade_volume,
            float(r.quantidade),
            float(r.valor_total_c_imposto),
            float(r.valor_ipi),
            float(r.valor_icms),
            float(r.valor_st),
            float(r.valor_total_s_imposto),
            int(bool(r.triangular)),
            int(bool(r.duplicado)),
            int(bool(r.periodo_valido_2026)),
            r.arquivo_origem or arquivo_origem,
            r.importado_em or agora,
        )
        for r in registros
    ]
    conn.executemany(sql, valores)
    return len(valores)


def reconstruir_demanda_2026(conn: sqlite3.Connection) -> list[DemandaProduto2026]:
    """Reconstrói a tabela ``demanda_2026`` exclusivamente a partir de ``faturamento_registros`` (ano 2026).

    - Exclui duplicidades exatas (``duplicado = 0``).
    - Exclui operações triangulares (``triangular = 0``).
    - Isola apenas registros válidos de 2026 (``ano = 2026 AND periodo_valido_2026 = 1``).
    - Janela estatística dos últimos 3 meses completos: ``2026-08-01`` a ``2026-10-31`` (92 dias).
    - Calcula simultaneamente e de forma independente a Curva ABC por Volume e por Valor.
    """
    conn.execute("DELETE FROM demanda_2026")
    total_fat = contar_registros_faturamento(conn)
    if total_fat == 0:
        return []

    dt_ini = config.PERIODO_ESTATISTICO_INICIO
    dt_fim = config.PERIODO_ESTATISTICO_FIM
    dias_trim = config.DIAS_TRIMESTRE_2026
    meses_trim = config.MESES_TRIMESTRE_2026

    # 1. Totais anuais operacionais por SKU (2026)
    anual_rows = conn.execute(
        """
        SELECT codigo_produto,
               COALESCE(SUM(quantidade), 0) AS qtd_anual,
               COALESCE(SUM(valor_total_c_imposto), 0) AS valor_anual
          FROM faturamento_registros
         WHERE ano = ?
           AND periodo_valido_2026 = 1
           AND duplicado = 0
           AND triangular = 0
         GROUP BY codigo_produto
        """,
        (config.ANO_OPERACIONAL,),
    ).fetchall()
    mapa_anual = {
        str(r["codigo_produto"]): (float(r["qtd_anual"]), float(r["valor_anual"]))
        for r in anual_rows
    }

    # 2. Vendas diárias operacionais no trimestre (01/08/2026 a 31/10/2026)
    diario_rows = conn.execute(
        """
        SELECT codigo_produto,
               data_faturamento,
               COALESCE(SUM(quantidade), 0) AS qtd_dia,
               COALESCE(SUM(valor_total_c_imposto), 0) AS valor_dia
          FROM faturamento_registros
         WHERE ano = ?
           AND periodo_valido_2026 = 1
           AND duplicado = 0
           AND triangular = 0
           AND data_faturamento >= ?
           AND data_faturamento <= ?
         GROUP BY codigo_produto, data_faturamento
        """,
        (config.ANO_OPERACIONAL, dt_ini, dt_fim),
    ).fetchall()

    vendas_dia_por_sku: dict[str, dict[str, float]] = {}
    qtd_trim_por_sku: dict[str, float] = {}
    val_trim_por_sku: dict[str, float] = {}

    for r in diario_rows:
        cod = str(r["codigo_produto"])
        dt_str = str(r["data_faturamento"])
        q_dia = float(r["qtd_dia"] or 0.0)
        v_dia = float(r["valor_dia"] or 0.0)
        if q_dia > 0:
            vendas_dia_por_sku.setdefault(cod, {})[dt_str] = q_dia
        qtd_trim_por_sku[cod] = qtd_trim_por_sku.get(cod, 0.0) + q_dia
        val_trim_por_sku[cod] = val_trim_por_sku.get(cod, 0.0) + v_dia

    # Inclui todos os SKUs presentes no cadastro de produtos ou com faturamento em 2026
    codigos_produtos = {
        str(r[0]) for r in conn.execute("SELECT codigo FROM produtos").fetchall()
    }
    todos_skus = sorted(codigos_produtos | set(mapa_anual.keys()) | set(qtd_trim_por_sku.keys()))

    # 3. Curva ABC independente por Volume e por Valor (sobre os SKUs com venda no trimestre)
    abc_vol = rules.calcular_curva_abc_2026(
        {cod: qtd_trim_por_sku.get(cod, 0.0) for cod in todos_skus}
    )
    abc_val = rules.calcular_curva_abc_2026(
        {cod: val_trim_por_sku.get(cod, 0.0) for cod in todos_skus}
    )

    agora = datetime.now().isoformat(timespec="seconds")
    demandas: list[DemandaProduto2026] = []

    for cod in todos_skus:
        qtd_anual, val_anual = mapa_anual.get(cod, (0.0, 0.0))
        qtd_trim = qtd_trim_por_sku.get(cod, 0.0)
        val_trim = val_trim_por_sku.get(cod, 0.0)

        mapa_dias = vendas_dia_por_sku.get(cod, {})
        dias_c_venda = sum(1 for v in mapa_dias.values() if v > 0)

        media_dia = rules.demanda_media_diaria(qtd_trim, dias_considerados=dias_trim)
        # Desvio padrão amostral (n-1) sobre os dias da janela, dias sem
        # venda valendo 0.0 (decisão de 14/11/2026). Janela com menos de dois
        # dias não tem desvio definido; o modelo persistido é REAL, então o
        # valor indefinido fica explicitamente em 0.0.
        sigma_dia = rules.desvio_padrao_diario(
            list(mapa_dias.values()),
            dias_considerados=dias_trim,
            populacional=False,
        )
        if sigma_dia is None:
            sigma_dia = 0.0
        dias_s_venda, adi, cv_dia, eh_intermitente = rules.indicadores_intermitencia(
            dias_com_venda=dias_c_venda,
            dias_considerados=dias_trim,
            media_diaria=media_dia,
            sigma_diario=sigma_dia,
        )

        pct_v, acum_v, cls_v, rnk_v = abc_vol.get(cod, (0.0, 1.0, "C", len(todos_skus)))
        pct_fin, acum_fin, cls_fin, rnk_fin = abc_val.get(cod, (0.0, 1.0, "C", len(todos_skus)))

        demandas.append(
            DemandaProduto2026(
                codigo=cod,
                qtd_anual=qtd_anual,
                valor_anual=val_anual,
                qtd_trimestre=qtd_trim,
                valor_trimestre=val_trim,
                venda_media_mes_qtd=qtd_trim / float(meses_trim),
                venda_media_mes_valor=val_trim / float(meses_trim),
                demanda_media_diaria=media_dia,
                desvio_padrao_diario=sigma_dia,
                dias_considerados=dias_trim,
                dias_com_venda=dias_c_venda,
                dias_sem_venda=dias_s_venda,
                adi=adi,
                cv_diario=cv_dia,
                demanda_intermitente=eh_intermitente,
                pct_volume=pct_v,
                acum_volume=acum_v,
                classe_abc_volume=cls_v,
                ranking_volume=rnk_v,
                pct_valor=pct_fin,
                acum_valor=acum_fin,
                classe_abc_valor=cls_fin,
                ranking_valor=rnk_fin,
                atualizado_em=agora,
            )
        )

    sql_ins = """
        INSERT INTO demanda_2026 (
            codigo, qtd_anual, valor_anual, qtd_trimestre, valor_trimestre,
            venda_media_mes_qtd, venda_media_mes_valor,
            demanda_media_diaria, desvio_padrao_diario,
            dias_considerados, dias_com_venda, dias_sem_venda,
            adi, cv_diario, demanda_intermitente,
            pct_volume, acum_volume, classe_abc_volume, ranking_volume,
            pct_valor, acum_valor, classe_abc_valor, ranking_valor,
            atualizado_em
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """
    conn.executemany(
        sql_ins,
        [
            (
                d.codigo, d.qtd_anual, d.valor_anual, d.qtd_trimestre, d.valor_trimestre,
                d.venda_media_mes_qtd, d.venda_media_mes_valor,
                d.demanda_media_diaria, d.desvio_padrao_diario,
                d.dias_considerados, d.dias_com_venda, d.dias_sem_venda,
                d.adi, d.cv_diario, int(bool(d.demanda_intermitente)),
                d.pct_volume, d.acum_volume, d.classe_abc_volume, d.ranking_volume,
                d.pct_valor, d.acum_valor, d.classe_abc_valor, d.ranking_valor,
                d.atualizado_em,
            )
            for d in demandas
        ],
    )
    return demandas


def _row_para_demanda(r: sqlite3.Row) -> DemandaProduto2026:
    return DemandaProduto2026(
        codigo=str(r["codigo"]),
        qtd_anual=float(r["qtd_anual"] or 0.0),
        valor_anual=float(r["valor_anual"] or 0.0),
        qtd_trimestre=float(r["qtd_trimestre"] or 0.0),
        valor_trimestre=float(r["valor_trimestre"] or 0.0),
        venda_media_mes_qtd=float(r["venda_media_mes_qtd"] or 0.0),
        venda_media_mes_valor=float(r["venda_media_mes_valor"] or 0.0),
        demanda_media_diaria=float(r["demanda_media_diaria"] or 0.0),
        desvio_padrao_diario=float(r["desvio_padrao_diario"] or 0.0),
        dias_considerados=int(r["dias_considerados"] or config.DIAS_TRIMESTRE_2026),
        dias_com_venda=int(r["dias_com_venda"] or 0),
        dias_sem_venda=int(r["dias_sem_venda"] or config.DIAS_TRIMESTRE_2026),
        adi=float(r["adi"] or 0.0),
        cv_diario=float(r["cv_diario"] or 0.0),
        demanda_intermitente=bool(r["demanda_intermitente"]),
        pct_volume=float(r["pct_volume"] or 0.0),
        acum_volume=float(r["acum_volume"] or 0.0),
        classe_abc_volume=str(r["classe_abc_volume"] or "C"),
        ranking_volume=int(r["ranking_volume"] or 0),
        pct_valor=float(r["pct_valor"] or 0.0),
        acum_valor=float(r["acum_valor"] or 0.0),
        classe_abc_valor=str(r["classe_abc_valor"] or "C"),
        ranking_valor=int(r["ranking_valor"] or 0),
        atualizado_em=str(r["atualizado_em"] or ""),
    )


def obter(conn: sqlite3.Connection, codigo: str) -> Optional[DemandaProduto2026]:
    r = conn.execute("SELECT * FROM demanda_2026 WHERE codigo=?", (str(codigo),)).fetchone()
    return _row_para_demanda(r) if r else None


def mapa(conn: sqlite3.Connection) -> dict[str, DemandaProduto2026]:
    rows = conn.execute("SELECT * FROM demanda_2026").fetchall()
    return {str(r["codigo"]): _row_para_demanda(r) for r in rows}


def resumo_auditoria(conn: sqlite3.Connection) -> dict[str, float | int | str]:
    """Retorna os números de auditoria do Faturamento 2026 e Cadastro (§14)."""
    if not tem_demanda_2026(conn):
        return {"ativo": False}

    dt_ini = config.PERIODO_ESTATISTICO_INICIO
    dt_fim = config.PERIODO_ESTATISTICO_FIM

    tot_linhas = int(conn.execute("SELECT COUNT(*) FROM faturamento_registros").fetchone()[0])
    tot_duplicados = int(
        conn.execute("SELECT COUNT(*) FROM faturamento_registros WHERE duplicado = 1").fetchone()[0]
    )
    tri_trim = conn.execute(
        """
        SELECT COUNT(*) AS n_linhas, COALESCE(SUM(quantidade), 0) AS vol
          FROM faturamento_registros
         WHERE triangular = 1
           AND data_faturamento >= ?
           AND data_faturamento <= ?
        """,
        (dt_ini, dt_fim),
    ).fetchone()

    op_trim = conn.execute(
        """
        SELECT COUNT(*) AS n_linhas,
               COALESCE(SUM(quantidade), 0) AS vol,
               COALESCE(SUM(valor_total_c_imposto), 0) AS val,
               COUNT(DISTINCT CASE WHEN quantidade > 0 OR valor_total_c_imposto > 0 THEN codigo_produto END) AS n_skus
          FROM faturamento_registros
         WHERE ano = ?
           AND periodo_valido_2026 = 1
           AND duplicado = 0
           AND triangular = 0
           AND data_faturamento >= ?
           AND data_faturamento <= ?
        """,
        (config.ANO_OPERACIONAL, dt_ini, dt_fim),
    ).fetchone()

    ativos_com_venda = int(
        conn.execute(
            """
            SELECT COUNT(*)
              FROM demanda_2026 d
              JOIN produtos p ON p.codigo = d.codigo
             WHERE (d.qtd_trimestre > 0 OR d.valor_trimestre > 0)
               AND COALESCE(UPPER(p.status_cadastro), 'ATIVO') = 'ATIVO'
            """
        ).fetchone()[0]
    )

    return {
        "ativo": True,
        "ano_operacional": config.ANO_OPERACIONAL,
        "periodo_inicio": dt_ini,
        "periodo_fim": dt_fim,
        "dias_considerados": config.DIAS_TRIMESTRE_2026,
        "total_registros_faturamento": tot_linhas,
        "duplicidades_exatas": tot_duplicados,
        "triangulares_trimestre_linhas": int(tri_trim["n_linhas"] or 0),
        "triangulares_trimestre_volumes": float(tri_trim["vol"] or 0.0),
        "operacionais_trimestre_linhas": int(op_trim["n_linhas"] or 0),
        "volumes_operacionais_trimestre": float(op_trim["vol"] or 0.0),
        "valor_operacional_trimestre": float(op_trim["val"] or 0.0),
        "skus_com_venda_trimestre": int(op_trim["n_skus"] or 0),
        "skus_ativos_com_venda_trimestre": ativos_com_venda,
    }
