"""Leitura do cadastro de produtos no Supabase, cruzada com ``estoque_atual``.

O vínculo entre cadastro e estoque é **por SKU**: o cadastro é da empresa 13
(LIMPPANO) e o estoque é da empresa 15 (VAN). Filtrar por ``empresa_id`` no
cruzamento retornaria zero linhas.
"""
from __future__ import annotations

from typing import Any, Mapping

from gestao_estoque.domain.models import Produto
from gestao_estoque.repositories.supabase_estoque import EstoqueSku
from gestao_estoque.supabase import ClienteSupabase
from gestao_estoque.supabase.conversao import booleano, inteiro, numero_opcional

COLUNAS = [
    "sku",
    "descricao",
    "unidade",
    "pecas",
    "status",
    "tipo",
    "terceirizado",
    "cubagem",
    "peso",
    "palete",
    "empresa_id",
    "grupo_produto_id",
]

ORDENS = {
    "sku": "sku.asc",
    "codigo": "sku.asc",
    "descricao": "descricao.asc",
    "status": "status.asc",
}


def _dimensionar(cliente: ClienteSupabase, tabela: str) -> dict[int, str]:
    return {
        int(linha["id"]): str(linha.get("nome") or "")
        for linha in cliente.selecionar_tudo(tabela, colunas=["id", "nome"], ordem="id.asc")
    }


def _texto(valor: Any) -> str:
    return "" if valor is None else str(valor)


class RepositorioProdutos:
    """Cadastro oficial (``produtos``) com dimensões resolvidas."""

    def __init__(self, cliente: ClienteSupabase, empresa_id: int | None = None) -> None:
        self._cliente = cliente
        self._empresa_id = empresa_id
        self._empresas: dict[int, str] | None = None
        self._grupos: dict[int, str] | None = None

    # ------------------------------------------------------------------
    # Dimensões
    # ------------------------------------------------------------------
    def _nomes_empresa(self) -> dict[int, str]:
        if self._empresas is None:
            self._empresas = _dimensionar(self._cliente, "empresa")
        return self._empresas

    def _nomes_grupo(self) -> dict[int, str]:
        if self._grupos is None:
            self._grupos = _dimensionar(self._cliente, "grupo_produto")
        return self._grupos

    # ------------------------------------------------------------------
    # Conversão
    # ------------------------------------------------------------------
    def _converter(
        self, linha: Mapping[str, Any], estoque: EstoqueSku | None = None
    ) -> Produto:
        empresas = self._nomes_empresa()
        grupos = self._nomes_grupo()
        sku = str(linha.get("sku"))
        empresa_id = inteiro(linha.get("empresa_id"))
        grupo_id = inteiro(linha.get("grupo_produto_id"))
        palete = numero_opcional(linha.get("palete"))
        sem_saldo = estoque.sem_saldo if estoque is not None else True
        return Produto(
            codigo=sku,
            descricao=_texto(linha.get("descricao")),
            unidade=_texto(linha.get("unidade")),
            empresa=empresas.get(empresa_id, ""),
            estoque=estoque.fisico if estoque is not None else 0.0,
            reservado=estoque.reservado if estoque is not None else 0.0,
            disponivel=estoque.posicao if estoque is not None else 0.0,
            carteira=estoque.reservado if estoque is not None else 0.0,
            faturado=estoque.faturado_periodo if estoque is not None else 0.0,
            sem_saldo=sem_saldo,
            origem="Supabase",
            atualizado_em=(estoque.data_referencia or "") if estoque is not None else "",
            status_cadastro=_texto(linha.get("status")) or "ATIVO",
            tipo_produto=_texto(linha.get("tipo")),
            tercerizado="SIM" if booleano(linha.get("terceirizado")) else "",
            pecas_por_unidade=float(numero_opcional(linha.get("pecas")) or 0.0),
            peso_unitario=numero_opcional(linha.get("peso")),
            palete_cadastro=palete if palete else None,
            cubagem_unitaria=numero_opcional(linha.get("cubagem")),
            grupo_produto=grupos.get(grupo_id, ""),
            # Não existem no Supabase: L e R são parâmetros globais (L = 3) e
            # o múltiplo de compra é 1 (D5).
            pacote=0.0,
            lead_time_dias=None,
        )

    # ------------------------------------------------------------------
    # Leitura
    # ------------------------------------------------------------------
    def _filtros_base(self) -> dict[str, Any]:
        return {"empresa_id": self._empresa_id} if self._empresa_id is not None else {}

    def carregar(self, estoque: Mapping[str, EstoqueSku] | None = None) -> dict[str, Produto]:
        """Carrega o cadastro inteiro, indexado por SKU (texto)."""
        mapa_estoque: Mapping[str, EstoqueSku] = estoque or {}
        # Carrega as dimensões antes do laço para a ordem das requisições ser
        # previsível (e o cache valer para todas as linhas).
        self._nomes_empresa()
        self._nomes_grupo()
        por_sku: dict[str, Produto] = {}
        for linha in self._cliente.selecionar_tudo(
            "produtos", colunas=COLUNAS, filtros=self._filtros_base(), ordem="sku.asc"
        ):
            sku = str(linha.get("sku"))
            por_sku[sku] = self._converter(linha, mapa_estoque.get(sku))
        return por_sku

    def obter(self, sku: str, estoque: EstoqueSku | None = None) -> Produto | None:
        filtros = {**self._filtros_base(), "sku": str(sku)}
        linhas = self._cliente.selecionar(
            "produtos", colunas=COLUNAS, filtros=filtros, limite=1
        )
        assert isinstance(linhas, list)
        return self._converter(linhas[0], estoque) if linhas else None

    def contar(self) -> int:
        _, total = self._cliente.selecionar(
            "produtos", colunas="sku", filtros=self._filtros_base(), limite=1, contar=True
        )
        return int(total or 0)

    def listar(
        self,
        *,
        sku: str | None = None,
        descricao: str = "",
        status: str = "",
        ordem: str = "sku",
        limite: int = 500,
        deslocamento: int = 0,
        estoque: Mapping[str, EstoqueSku] | None = None,
    ) -> list[Produto]:
        """Lista paginada no servidor (filtros simples)."""
        filtros: dict[str, Any] = dict(self._filtros_base())
        if sku:
            filtros["sku"] = str(sku)
        if descricao:
            filtros["descricao"] = ("ilike", f"*{descricao}*")
        if status:
            filtros["status"] = status
        linhas = self._cliente.selecionar(
            "produtos",
            colunas=COLUNAS,
            filtros=filtros or None,
            ordem=ORDENS.get(ordem, ORDENS["sku"]),
            limite=limite,
            deslocamento=deslocamento or None,
        )
        assert isinstance(linhas, list)
        mapa_estoque = estoque or {}
        return [
            self._converter(linha, mapa_estoque.get(str(linha.get("sku"))))
            for linha in linhas
        ]
