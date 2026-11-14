"""Repositório Supabase de posições (endereco + paletização por SKU).

Modelo novo (R11/R12):
- ``localizacao`` carrega capacidade física e observação do endereço;
- ``produto_localizacao`` carrega o vínculo SKU x endereço (+ override opcional
  de capacidade, unidade, confirmação e estoque de segurança manual);
- ``configuracao_paletizacao`` carrega laço, altura, norma_palete, uso/pallet,
  norma de transferência e flag de personalização.

A reposição do app antigo assumia uma posição por produto. No modelo novo um
SKU pode ocupar vários endereços, então **agregamos por SKU** (R12): soma das
capacidades dos endereços vinculados e endereço representativo = menor
(rua, nivel, posicao).
"""
from __future__ import annotations

from collections import defaultdict

from gestao_estoque.domain.models import PosicaoEstoque
from gestao_estoque.supabase import ClienteSupabase


def _int_ou_none(v):
    if v is None:
        return None
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _float(v, padrao=0.0):
    if v is None:
        return padrao
    try:
        return float(v)
    except (TypeError, ValueError):
        return padrao


class RepositorioPosicoes:
    def __init__(self, cliente: ClienteSupabase):
        self.cliente = cliente

    def _carregar_localizacoes(self):
        linhas = self.cliente.selecionar_tudo(
            "localizacao", colunas=["id", "rua", "nivel", "posicao", "capacidade", "observacao"]
        )
        return {int(l["id"]): l for l in linhas}

    def _carregar_vinculos(self):
        return list(self.cliente.selecionar_tudo(
            "produto_localizacao",
            colunas=["produto_sku", "localizacao_id", "capacidade", "und",
                     "confirmacao_pedido_pallet", "estoque_seguranca_manual"],
        ))

    def _carregar_paletizacao(self):
        linhas = self.cliente.selecionar_tudo(
            "configuracao_paletizacao",
            colunas=["produto_sku", "unidade", "laco", "altura", "norma_palete",
                     "uso_por_pallet", "norma_transferencia", "usar_personalizada"],
        )
        return {str(int(l["produto_sku"])): l for l in linhas}

    def listar(self):
        locs = self._carregar_localizacoes()
        palet = self._carregar_paletizacao()

        grupos = defaultdict(list)
        for v in self._carregar_vinculos():
            grupos[str(int(v["produto_sku"]))].append(v)

        resultado = []
        for sku, vinculos in grupos.items():
            detalhes = []
            for v in vinculos:
                loc = locs.get(int(v["localizacao_id"]))
                if loc is None:
                    continue
                cap_override = v.get("capacidade")
                cap = _float(cap_override) if cap_override is not None else _float(loc.get("capacidade"))
                detalhes.append((loc, v, cap))
            if not detalhes:
                continue
            detalhes.sort(key=lambda t: (
                _int_ou_none(t[0].get("rua")) or 0,
                _int_ou_none(t[0].get("nivel")) or 0,
                _int_ou_none(t[0].get("posicao")) or 0,
            ))
            rep_loc, rep_vinc, _ = detalhes[0]
            capacidade_total = sum(t[2] for t in detalhes)

            p = palet.get(sku, {})
            und = (rep_vinc.get("und") or p.get("unidade") or "").strip()
            conf = _float(rep_vinc.get("confirmacao_pedido_pallet"))
            es = rep_vinc.get("estoque_seguranca_manual")
            es_val = None if es is None else _float(es)
            obs = (rep_loc.get("observacao") or "").strip()

            resultado.append(PosicaoEstoque(
                id=int(rep_loc["id"]),
                codigo=sku,
                und=und,
                rua=_int_ou_none(rep_loc.get("rua")),
                nivel=_int_ou_none(rep_loc.get("nivel")),
                posicao=_int_ou_none(rep_loc.get("posicao")),
                capacidade=capacidade_total,
                laco=_float(p.get("laco")),
                altura=_float(p.get("altura")),
                uso_por_pallet=_float(p.get("uso_por_pallet"), 4.0),
                confirmacao_pedido_pallet=conf,
                estoque_seguranca_manual=es_val,
                observacao=obs,
            ))
        return resultado

    def mapa(self):
        return {p.codigo: p for p in self.listar()}

    def obter(self, codigo):
        return self.mapa().get(str(codigo).strip())