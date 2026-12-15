"""Unidade de Trabalho (UoW) da aplicação.

``DadosOperacionais`` é o agregado que a UI/serviços consomem. Ele pode ser
montado a partir do SQLite (``carregar_sqlite``) ou do Supabase
(``carregar_supabase``) — a partir daí o restante do código não precisa saber
de onde vieram os dados.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import datetime
from typing import Mapping, Optional

from gestao_estoque import config
from gestao_estoque.domain.models import (
    DemandaProduto2026, GiroProduto, NormaTransferencia, PosicaoEstoque, Produto,
)
from gestao_estoque.repositories import (
    faturamento_repo, giro_repo, norma_repo, posicao_repo, produto_repo,
)
from gestao_estoque.repositories import config_repo
from gestao_estoque.repositories.supabase_cadastro import RepositorioProdutos
from gestao_estoque.repositories.supabase_estoque import RepositorioEstoque
from gestao_estoque.repositories.supabase_faturamento import RepositorioFaturamento
from gestao_estoque.repositories.supabase_normas import RepositorioNormas
from gestao_estoque.repositories.supabase_posicoes import RepositorioPosicoes
from gestao_estoque.services import demanda_2026
from gestao_estoque.supabase import ClienteSupabase


@dataclass
class DadosOperacionais:
    produtos: Mapping[str, Produto] = field(default_factory=dict)
    posicoes: Mapping[str, PosicaoEstoque] = field(default_factory=dict)
    normas: Mapping[str, NormaTransferencia] = field(default_factory=dict)
    giro: Mapping[str, GiroProduto] = field(default_factory=dict)
    demandas: Mapping[str, DemandaProduto2026] = field(default_factory=dict)
    usa_demanda_2026: bool = False
    criterio_abc: str = config.CRITERIO_ABC_PADRAO
    resumo_auditoria: dict = field(default_factory=dict)
    carimbo: str = ""
    skus_compra_manual: set[str] = field(default_factory=set)
    skus_compra_excluidos: set[str] = field(default_factory=set)
    compras_confirmadas: list[dict] = field(default_factory=list)


def config_repo_obter(conn) -> str:
    salvo = config_repo.obter(conn, config.CHAVE_CRITERIO_ABC, config.CRITERIO_ABC_PADRAO)
    if salvo and salvo.strip().lower() in config.CRITERIOS_ABC_VALIDOS:
        return salvo.strip().lower()
    return config.CRITERIO_ABC_PADRAO


def _carregar_skus_sqlite(conn: sqlite3.Connection, chave: str) -> set[str]:
    import json
    bruto = config_repo.obter(conn, chave, "")
    if not bruto:
        return set()
    try:
        dados = json.loads(bruto)
        if isinstance(dados, list):
            return {str(x).strip() for x in dados if str(x).strip()}
    except Exception:
        pass
    return {s.strip() for s in bruto.split(",") if s.strip()}


def _carregar_skus_arquivo(arq) -> set[str]:
    import json
    if not arq.is_file():
        return set()
    try:
        dados = json.loads(arq.read_text(encoding="utf-8"))
        if isinstance(dados, list):
            return {str(x).strip() for x in dados if str(x).strip()}
    except Exception:
        pass
    return set()


def _carregar_lista_json_sqlite(conn: sqlite3.Connection, chave: str) -> list[dict]:
    import json
    bruto = config_repo.obter(conn, chave, "")
    if not bruto:
        return []
    try:
        dados = json.loads(bruto)
        if isinstance(dados, list):
            return [dict(item) for item in dados if isinstance(item, dict)]
    except Exception:
        pass
    return []


def _carregar_lista_json_arquivo(arq) -> list[dict]:
    import json
    if not arq.is_file():
        return []
    try:
        dados = json.loads(arq.read_text(encoding="utf-8"))
        if isinstance(dados, list):
            return [dict(item) for item in dados if isinstance(item, dict)]
    except Exception:
        pass
    return []


def carregar_sqlite(conn: sqlite3.Connection) -> DadosOperacionais:
    usa = faturamento_repo.tem_demanda_2026(conn)
    demandas = faturamento_repo.mapa(conn) if usa else {}
    return DadosOperacionais(
        produtos=produto_repo.mapa(conn),
        posicoes={p.codigo: p for p in posicao_repo.listar(conn)},
        normas=norma_repo.mapa(conn),
        giro=giro_repo.mapa(conn),
        demandas=demandas,
        usa_demanda_2026=usa,
        criterio_abc=config_repo_obter(conn),
        resumo_auditoria=faturamento_repo.resumo_auditoria(conn) if usa else {},
        carimbo=datetime.now().isoformat(timespec="seconds"),
        skus_compra_manual=_carregar_skus_sqlite(conn, config.CHAVE_SKUS_COMPRA_MANUAL),
        skus_compra_excluidos=_carregar_skus_sqlite(conn, config.CHAVE_SKUS_COMPRA_EXCLUIDOS),
        compras_confirmadas=_carregar_lista_json_sqlite(conn, config.CHAVE_COMPRAS_CONFIRMADAS),
    )


def carregar_supabase(
    cliente: ClienteSupabase,
    *,
    empresa_estoque: int = 15,
    empresa_faturamento: int = 15,
) -> DadosOperacionais:
    from concurrent.futures import ThreadPoolExecutor

    estoque_repo = RepositorioEstoque(cliente)
    fat_repo = RepositorioFaturamento(cliente, empresa_id=empresa_faturamento)

    with ThreadPoolExecutor(max_workers=4) as pool:
        fut_estoque = pool.submit(estoque_repo.mapa)
        fut_posicoes = pool.submit(RepositorioPosicoes(cliente).mapa)
        fut_normas = pool.submit(RepositorioNormas(cliente).mapa)
        fut_vendas_ano = pool.submit(fat_repo.ano_2026)

        estoque_mapa = fut_estoque.result()
        fut_produtos = pool.submit(
            RepositorioProdutos(cliente).carregar, estoque=estoque_mapa
        )
        posicoes = fut_posicoes.result()
        normas = fut_normas.result()
        vendas_ano = fut_vendas_ano.result()
        produtos = fut_produtos.result()

    # Deriva o trimestre diretamente das vendas anuais já carregadas (evita 10+ requisições duplicadas).
    dt_ini = config.PERIODO_ESTATISTICO_INICIO
    dt_fim = config.PERIODO_ESTATISTICO_FIM
    vendas_trim = [v for v in vendas_ano if dt_ini <= v.dia <= dt_fim]

    status = {sku: p.status_cadastro for sku, p in produtos.items()}
    demandas_lista = demanda_2026.calcular(
        vendas_ano, vendas_trim, status.keys(), status
    )
    demandas = {d.codigo: d for d in demandas_lista}

    skus_com_venda = len({v.sku for v in vendas_trim})
    ativos_com_venda = sum(
        1 for d in demandas_lista
        if (d.qtd_trimestre > 0 or d.valor_trimestre > 0)
        and status.get(d.codigo, "ATIVO").strip().upper() == "ATIVO"
    )
    resumo = {
        "ativo": True,
        "ano_operacional": config.ANO_OPERACIONAL,
        "periodo_inicio": config.PERIODO_ESTATISTICO_INICIO,
        "periodo_fim": config.PERIODO_ESTATISTICO_FIM,
        "dias_considerados": config.DIAS_TRIMESTRE_2026,
        "volumes_operacionais_trimestre": sum(v.quantidade for v in vendas_trim),
        "valor_operacional_trimestre": sum(v.valor for v in vendas_trim),
        "skus_com_venda_trimestre": skus_com_venda,
        "skus_ativos_com_venda_trimestre": ativos_com_venda,
    }

    return DadosOperacionais(
        produtos=produtos,
        posicoes=posicoes,
        normas=normas,
        giro={},
        demandas=demandas,
        usa_demanda_2026=True,
        criterio_abc=config.CRITERIO_ABC_PADRAO,
        resumo_auditoria=resumo,
        carimbo=datetime.now().isoformat(timespec="seconds"),
        skus_compra_manual=_carregar_skus_arquivo(config.ARQUIVO_SKUS_COMPRA_MANUAL),
        skus_compra_excluidos=_carregar_skus_arquivo(config.ARQUIVO_SKUS_COMPRA_EXCLUIDOS),
        compras_confirmadas=_carregar_lista_json_arquivo(config.ARQUIVO_COMPRAS_CONFIRMADAS),
    )


def normalizar(dados_ou_conn) -> DadosOperacionais:
    if isinstance(dados_ou_conn, DadosOperacionais):
        return dados_ou_conn
    if isinstance(dados_ou_conn, sqlite3.Connection):
        return carregar_sqlite(dados_ou_conn)
    raise TypeError(f"Tipo não suportado: {type(dados_ou_conn)!r}")