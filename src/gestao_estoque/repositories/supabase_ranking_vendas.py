"""Leitura de ``public.vw_ranking_vendas_categorias``.

A view ja entrega as agregacoes por classificacao (linha/grupo), posicao,
nome, quantidade vendida e valor total vendido. Aqui apenas normalizamos a
resposta do PostgREST e aplicamos as conversoes de tipo; nenhuma agregacao e
recalculada.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Mapping

from gestao_estoque.supabase import ClienteSupabase
from gestao_estoque.supabase.conversao import numero, numero_opcional, texto

COLUNAS = [
    "classificacao",
    "posicao",
    "nome",
    "quantidade_vendida",
    "valor_total_vendido",
]


@dataclass(frozen=True)
class RankingVendaCategoria:
    """Linha normalizada da view de ranking de vendas."""

    classificacao: str
    posicao: int | None
    nome: str
    quantidade_vendida: float
    valor_total_vendido: float


class RepositorioRankingVendas:
    """Acesso somente-leitura a view ``vw_ranking_vendas_categorias``."""

    def __init__(self, cliente: ClienteSupabase) -> None:
        self._cliente = cliente

    def buscar_ranking_vendas_categorias(self) -> list[RankingVendaCategoria]:
        """Retorna todas as linhas da view, ja normalizadas."""
        linhas = self._cliente.selecionar(
            "vw_ranking_vendas_categorias",
            colunas=COLUNAS,
            ordem="classificacao.asc,posicao.asc",
        )
        assert isinstance(linhas, list)
        return [self._converter(linha) for linha in linhas]

    @staticmethod
    def _converter(linha: Mapping[str, Any]) -> RankingVendaCategoria:
        posicao = numero_opcional(linha.get("posicao"))
        return RankingVendaCategoria(
            classificacao=texto(linha.get("classificacao")).strip().lower(),
            posicao=int(posicao) if posicao is not None else None,
            nome=texto(linha.get("nome")).strip() or "Nao informado",
            quantidade_vendida=numero(linha.get("quantidade_vendida")),
            valor_total_vendido=numero(linha.get("valor_total_vendido")),
        )

    def buscar_ranking_vendas_categorias_dict(self) -> list[dict[str, Any]]:
        """Variante em dicionarios, util para testes e serializacao."""
        return [asdict(item) for item in self.buscar_ranking_vendas_categorias()]
RepositorioRankingVendasCategorias = RepositorioRankingVendas
RepositorioRanking = RepositorioRankingVendas

