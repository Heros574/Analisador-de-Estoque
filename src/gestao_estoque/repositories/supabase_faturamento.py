"""Leitura de ``faturamento`` para a demanda oficial 2026.

A agregação (σ amostral, dias com/sem venda, ABC) fica em ``domain/rules.py``
e nos serviços; aqui só se entrega venda a venda, sem triangular e sem
duplicatas (estas já foram descartadas pelo índice único no banco — R6).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from gestao_estoque import config
from gestao_estoque.supabase import ClienteSupabase
from gestao_estoque.supabase.conversao import numero

COLUNAS = [
    "id",
    "data_faturamento",
    "produto_sku",
    "quantidade",
    "valor_total_com_imposto",
    "triangular",
]


@dataclass(frozen=True)
class Venda:
    """Linha de faturamento já normalizada para o cálculo de demanda."""

    sku: str
    data: str
    quantidade: float
    valor: float
    triangular: bool = False

    @property
    def dia(self) -> str:
        return self.data[:10]


class RepositorioFaturamento:
    """Acesso somente-leitura à tabela ``faturamento``."""

    def __init__(self, cliente: ClienteSupabase, empresa_id: int | None = None) -> None:
        self._cliente = cliente
        self._empresa_id = empresa_id

    def _filtros(
        self, inicio: str, fim: str, incluir_triangulares: bool
    ) -> dict[str, Any]:
        filtros: dict[str, Any] = {
            # Intervalo fechado numa única expressão: o PostgREST não aceita a
            # mesma coluna duas vezes no mesmo dicionário.
            "and": (
                f"data_faturamento.gte.{inicio},"
                f"data_faturamento.lte.{fim}"
            )
        }
        if self._empresa_id is not None:
            filtros["empresa_id"] = self._empresa_id
        if not incluir_triangulares:
            filtros["triangular"] = False
        return filtros

    def periodo(
        self,
        inicio: str,
        fim: str,
        *,
        incluir_triangulares: bool = False,
        pagina: int = 1000,
    ) -> list[Venda]:
        """Vendas no intervalo fechado ``[inicio, fim]`` (datas ISO)."""
        filtros = self._filtros(inicio, fim, incluir_triangulares)

        # Tenta paginação paralela quando o transporte suporta contagem exata
        # (reduz drasticamente a latência de 30+ páginas sequenciais).
        try:
            primeira, total = self._cliente.selecionar(
                "faturamento",
                colunas=COLUNAS,
                filtros=filtros,
                ordem="id.asc",
                limite=pagina,
                deslocamento=0,
                contar=True,
            )
            assert isinstance(primeira, list)
            if total is not None and total > len(primeira) and len(primeira) >= pagina:
                from concurrent.futures import ThreadPoolExecutor

                offsets = list(range(pagina, total, pagina))

                def _buscar_pagina(off: int) -> list[dict[str, Any]]:
                    res = self._cliente.selecionar(
                        "faturamento",
                        colunas=COLUNAS,
                        filtros=filtros,
                        ordem="id.asc",
                        limite=pagina,
                        deslocamento=off,
                    )
                    assert isinstance(res, list)
                    return res

                todas_linhas: list[Mapping[str, Any]] = list(primeira)
                with ThreadPoolExecutor(max_workers=min(4, len(offsets))) as pool:
                    for lote in pool.map(_buscar_pagina, offsets):
                        todas_linhas.extend(lote)
            elif len(primeira) < pagina:
                todas_linhas = list(primeira)
            else:
                # Total desconhecido (ex.: transporte fake sem Content-Range):
                # segue a iteração sequencial clássica a partir da página 2.
                todas_linhas = list(primeira)
                off = pagina
                while True:
                    lote = self._cliente.selecionar(
                        "faturamento",
                        colunas=COLUNAS,
                        filtros=filtros,
                        ordem="id.asc",
                        limite=pagina,
                        deslocamento=off,
                    )
                    assert isinstance(lote, list)
                    todas_linhas.extend(lote)
                    if len(lote) < pagina:
                        break
                    off += pagina
        except TypeError:
            todas_linhas = list(
                self._cliente.selecionar_tudo(
                    "faturamento",
                    colunas=COLUNAS,
                    filtros=filtros,
                    ordem="id.asc",
                    pagina=pagina,
                )
            )

        vendas: list[Venda] = []
        for linha in todas_linhas:
            venda = self._converter(linha)
            if venda.dia < inicio or venda.dia > fim:
                continue
            if venda.triangular and not incluir_triangulares:
                continue
            vendas.append(venda)
        return vendas

    def trimestre_2026(self, *, incluir_triangulares: bool = False) -> list[Venda]:
        return self.periodo(
            config.PERIODO_ESTATISTICO_INICIO,
            config.PERIODO_ESTATISTICO_FIM,
            incluir_triangulares=incluir_triangulares,
        )

    def ano_2026(self, *, incluir_triangulares: bool = False) -> list[Venda]:
        return self.periodo(
            f"{config.ANO_OPERACIONAL}-01-01",
            f"{config.ANO_OPERACIONAL}-12-31",
            incluir_triangulares=incluir_triangulares,
        )

    def contar(
        self, inicio: str, fim: str, *, incluir_triangulares: bool = False
    ) -> int:
        _, total = self._cliente.selecionar(
            "faturamento",
            colunas="id",
            filtros=self._filtros(inicio, fim, incluir_triangulares),
            limite=1,
            contar=True,
        )
        return int(total or 0)

    @staticmethod
    def _converter(linha: Mapping[str, Any]) -> Venda:
        return Venda(
            sku=str(linha.get("produto_sku")),
            data=str(linha.get("data_faturamento") or "")[:10],
            quantidade=numero(linha.get("quantidade")),
            valor=numero(linha.get("valor_total_com_imposto")),
            triangular=bool(linha.get("triangular")),
        )

    @staticmethod
    def agrupar_por_sku(vendas: Iterable[Venda]) -> dict[str, list[Venda]]:
        por_sku: dict[str, list[Venda]] = {}
        for venda in vendas:
            por_sku.setdefault(venda.sku, []).append(venda)
        return por_sku

    @staticmethod
    def agrupar_por_dia(vendas: Iterable[Venda]) -> dict[str, float]:
        """Quantidade total por data — base para os dias sem venda (σ com 92 dias)."""
        por_dia: dict[str, float] = {}
        for venda in vendas:
            por_dia[venda.dia] = por_dia.get(venda.dia, 0.0) + venda.quantidade
        return por_dia

    def buscar_ranking_vendas_categorias(self) -> list[dict[str, Any]]:
        from gestao_estoque.repositories.supabase_ranking_vendas import COLUNAS
        from gestao_estoque.supabase.conversao import numero, numero_opcional, texto

        linhas = self._cliente.selecionar(
            "vw_ranking_vendas_categorias",
            colunas=COLUNAS,
            ordem="classificacao.asc,posicao.asc",
        )
        assert isinstance(linhas, list)
        resultado: list[dict[str, Any]] = []
        for linha in linhas:
            posicao = numero_opcional(linha.get("posicao"))
            resultado.append(
                {
                    "classificacao": texto(linha.get("classificacao")).strip().lower(),
                    "posicao": int(posicao) if posicao is not None else None,
                    "nome": texto(linha.get("nome")).strip() or "Nao informado",
                    "quantidade_vendida": numero(linha.get("quantidade_vendida")),
                    "valor_total_vendido": numero(linha.get("valor_total_vendido")),
                }
            )
        return resultado

from .supabase_ranking_vendas import RepositorioRankingVendas, RepositorioRankingVendasCategorias, RepositorioRanking

