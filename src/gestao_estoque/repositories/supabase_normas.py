"""Repositório Supabase de normas de transferência.

A norma personalizada (``usar_personalizada`` + ``norma_transferencia``) vive
agora em ``configuracao_paletizacao`` (R13).
"""
from __future__ import annotations

from gestao_estoque.domain.models import NormaTransferencia
from gestao_estoque.supabase import ClienteSupabase


class RepositorioNormas:
    def __init__(self, cliente: ClienteSupabase):
        self.cliente = cliente

    def mapa(self):
        linhas = self.cliente.selecionar_tudo(
            "configuracao_paletizacao",
            colunas=["produto_sku", "usar_personalizada", "norma_transferencia"],
        )
        resultado = {}
        for l in linhas:
            sku = str(int(l["produto_sku"]))
            usar = bool(l.get("usar_personalizada"))
            nt = l.get("norma_transferencia")
            resultado[sku] = NormaTransferencia(
                codigo=sku,
                norma_personalizada=None if nt is None else float(nt),
                usar_personalizada=usar,
            )
        return resultado

    def obter(self, codigo):
        return self.mapa().get(str(codigo).strip())
