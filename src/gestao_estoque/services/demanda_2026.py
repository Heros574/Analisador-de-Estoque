"""Cálculo da demanda oficial 2026 a partir de vendas já carregadas.

Função pura: não acessa banco nem rede. A mesma entrada (vendas válidas do
trimestre e do ano + cadastro) produz sempre a mesma saída — é o que permite
comparar SQLite e Supabase lado a lado.

Decisões aplicadas (ver ``docs/MIGRACAO_SUPABASE.md``):

- D1: σ **amostral** (``n−1``) sobre os 92 dias da janela, dias sem venda = 0;
- R9: a Curva ABC operacional considera **somente SKUs ATIVO**; produtos
  inativos/exportação/racionalização ficam fora da curva (classe C, sem
  ranking), mas continuam na lista para a tela de auditoria.
"""
from __future__ import annotations

from datetime import datetime
from typing import Iterable, Mapping, Sequence

from gestao_estoque import config
from gestao_estoque.domain import rules
from gestao_estoque.domain.models import DemandaProduto2026
from gestao_estoque.repositories.supabase_faturamento import Venda

# Classe padrão de quem está fora da curva operacional (não-ATIVO).
FORA_DA_CURVA = (0.0, 1.0, "C", 0)


def _normalizar_status(valor: str | None) -> str:
    return (valor or "ATIVO").strip().upper()


def _somar_por_sku(vendas: Iterable[Venda]) -> dict[str, tuple[float, float]]:
    totais: dict[str, tuple[float, float]] = {}
    for venda in vendas:
        qtd, valor = totais.get(venda.sku, (0.0, 0.0))
        totais[venda.sku] = (qtd + venda.quantidade, valor + venda.valor)
    return totais


def _por_dia(vendas: Iterable[Venda]) -> dict[str, dict[str, float]]:
    """``{sku: {dia: quantidade}}`` — dias sem venda não aparecem (valem 0)."""
    por_sku: dict[str, dict[str, float]] = {}
    for venda in vendas:
        dias = por_sku.setdefault(venda.sku, {})
        dias[venda.dia] = dias.get(venda.dia, 0.0) + venda.quantidade
    return por_sku


def calcular(
    vendas_ano: Sequence[Venda],
    vendas_trimestre: Sequence[Venda],
    skus_cadastro: Iterable[str],
    status_por_sku: Mapping[str, str],
    *,
    dias: int = config.DIAS_TRIMESTRE_2026,
    meses: int = config.MESES_TRIMESTRE_2026,
    agora: str | None = None,
) -> list[DemandaProduto2026]:
    """Gera a lista de ``DemandaProduto2026`` (um item por SKU do universo)."""
    anual = _somar_por_sku(vendas_ano)
    diario = _por_dia(vendas_trimestre)
    trimestral = {
        sku: (sum(dias_sku.values()), 0.0) for sku, dias_sku in diario.items()
    }
    # Valor do trimestre vem da soma direta das vendas (não só dos dias).
    valor_trim: dict[str, float] = {}
    for venda in vendas_trimestre:
        valor_trim[venda.sku] = valor_trim.get(venda.sku, 0.0) + venda.valor

    universo = (
        {str(sku) for sku in skus_cadastro} | set(anual) | set(trimestral)
    )
    ativos = {
        sku for sku in universo if _normalizar_status(status_por_sku.get(sku)) == "ATIVO"
    }

    abc_volume = rules.calcular_curva_abc_2026(
        {sku: trimestral.get(sku, (0.0, 0.0))[0] for sku in ativos}
    )
    abc_valor = rules.calcular_curva_abc_2026(
        {sku: valor_trim.get(sku, 0.0) for sku in ativos}
    )

    carimbo = agora or datetime.now().isoformat(timespec="seconds")
    demandas: list[DemandaProduto2026] = []

    for sku in sorted(universo):
        qtd_anual, valor_anual = anual.get(sku, (0.0, 0.0))
        qtd_trim = trimestral.get(sku, (0.0, 0.0))[0]
        val_trim = valor_trim.get(sku, 0.0)

        dias_venda = diario.get(sku, {})
        dias_com_venda = sum(1 for q in dias_venda.values() if q > 0)

        media_dia = rules.demanda_media_diaria(qtd_trim, dias_considerados=dias)
        sigma = rules.desvio_padrao_diario(
            dias_venda, dias_considerados=dias, populacional=False
        )
        sigma_dia = 0.0 if sigma is None else sigma

        dias_sem_venda, adi, cv, intermitente = rules.indicadores_intermitencia(
            dias_com_venda=dias_com_venda,
            dias_considerados=dias,
            media_diaria=media_dia,
            sigma_diario=sigma_dia,
        )

        if sku in ativos:
            pct_v, acum_v, cls_v, rnk_v = abc_volume[sku]
            pct_val, acum_val, cls_val, rnk_val = abc_valor[sku]
        else:
            pct_v, acum_v, cls_v, rnk_v = FORA_DA_CURVA
            pct_val, acum_val, cls_val, rnk_val = FORA_DA_CURVA

        demandas.append(
            DemandaProduto2026(
                codigo=sku,
                qtd_anual=qtd_anual,
                valor_anual=valor_anual,
                qtd_trimestre=qtd_trim,
                valor_trimestre=val_trim,
                venda_media_mes_qtd=qtd_trim / float(meses),
                venda_media_mes_valor=val_trim / float(meses),
                demanda_media_diaria=media_dia,
                desvio_padrao_diario=sigma_dia,
                dias_considerados=dias,
                dias_com_venda=dias_com_venda,
                dias_sem_venda=dias_sem_venda,
                adi=adi,
                cv_diario=cv,
                demanda_intermitente=intermitente,
                pct_volume=pct_v,
                acum_volume=acum_v,
                classe_abc_volume=cls_v,
                ranking_volume=rnk_v,
                pct_valor=pct_val,
                acum_valor=acum_val,
                classe_abc_valor=cls_val,
                ranking_valor=rnk_val,
                atualizado_em=carimbo,
            )
        )
    return demandas


def contar_classes(
    demandas: Iterable[DemandaProduto2026],
    status_por_sku: Mapping[str, str],
    *,
    somente_ativos: bool = True,
) -> dict[str, dict[str, int]]:
    """Conta ``{"volume": {...}, "valor": {...}}`` por classe — para auditoria."""
    volume = {"A": 0, "B": 0, "C": 0}
    valor = {"A": 0, "B": 0, "C": 0}
    for demanda in demandas:
        if somente_ativos and _normalizar_status(status_por_sku.get(demanda.codigo)) != "ATIVO":
            continue
        volume[demanda.classe_abc_volume] = volume.get(demanda.classe_abc_volume, 0) + 1
        valor[demanda.classe_abc_valor] = valor.get(demanda.classe_abc_valor, 0) + 1
    return {"volume": volume, "valor": valor}
