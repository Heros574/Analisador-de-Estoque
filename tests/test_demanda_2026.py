"""Testes da demanda 2026 (função pura) — D1 e R9."""
from __future__ import annotations

import math

import pytest

from gestao_estoque.domain import rules
from gestao_estoque.repositories.supabase_faturamento import Venda
from gestao_estoque.services import demanda_2026


def venda(sku: str, dia: str, qtd: float, valor: float = 0.0, triangular: bool = False) -> Venda:
    return Venda(sku=sku, data=dia, quantidade=qtd, valor=valor, triangular=triangular)


def test_abc_operacional_ignora_nao_ativos():
    vendas = [
        venda("1", "2026-08-01", 80),
        venda("2", "2026-08-01", 15),
        venda("3", "2026-08-01", 5),
        venda("4", "2026-08-01", 1000),  # INATIVO: não pode mexer na curva
    ]
    status = {"1": "ATIVO", "2": "ATIVO", "3": "ATIVO", "4": "INATIVO"}

    demandas = {d.codigo: d for d in demanda_2026.calcular(vendas, vendas, status, status)}

    assert demandas["1"].classe_abc_volume == "A"
    assert demandas["2"].classe_abc_volume == "B"
    assert demandas["3"].classe_abc_volume == "C"
    # fora da curva: classe C, acumulado 1.0 e sem ranking
    assert demandas["4"].classe_abc_volume == "C"
    assert demandas["4"].acum_volume == 1.0
    assert demandas["4"].ranking_volume == 0
    assert demandas["4"].pct_volume == 0.0


def test_contar_classes_so_ativos():
    vendas = [
        venda("1", "2026-08-01", 80),
        venda("2", "2026-08-01", 15),
        venda("3", "2026-08-01", 5),
        venda("4", "2026-08-01", 500),  # INATIVO
    ]
    status = {"1": "ATIVO", "2": "ATIVO", "3": "ATIVO", "4": "INATIVO"}
    demandas = demanda_2026.calcular(vendas, vendas, status, status)

    apenas_ativos = demanda_2026.contar_classes(demandas, status, somente_ativos=True)
    assert apenas_ativos["volume"] == {"A": 1, "B": 1, "C": 1}

    todos = demanda_2026.contar_classes(demandas, status, somente_ativos=False)
    assert todos["volume"] == {"A": 1, "B": 1, "C": 2}


def test_sigma_amostral_considera_dias_sem_venda():
    vendas = [venda("1", "2026-08-01", 10)]
    status = {"1": "ATIVO"}

    (demanda,) = demanda_2026.calcular(vendas, vendas, status, status)

    amostral = rules.desvio_padrao_diario(
        {"2026-08-01": 10}, dias_considerados=92, populacional=False
    )
    populacional = rules.desvio_padrao_diario(
        {"2026-08-01": 10}, dias_considerados=92, populacional=True
    )
    assert demanda.desvio_padrao_diario == pytest.approx(amostral)
    assert demanda.desvio_padrao_diario > populacional
    assert demanda.dias_com_venda == 1
    assert demanda.dias_sem_venda == 91
    # média sobre os 92 dias, não sobre 1 dia de venda
    assert demanda.demanda_media_diaria == pytest.approx(10 / 92)


def test_dois_dias_de_venda_ja_tem_sigma():
    vendas = [venda("1", "2026-08-01", 4), venda("1", "2026-09-10", 8)]
    status = {"1": "ATIVO"}
    (demanda,) = demanda_2026.calcular(vendas, vendas, status, status)

    esperado = math.sqrt(
        ((4 - 12 / 92) ** 2 + (8 - 12 / 92) ** 2 + 90 * (12 / 92) ** 2) / 91
    )
    assert demanda.desvio_padrao_diario == pytest.approx(esperado)
    assert demanda.dias_com_venda == 2


def test_totais_anuais_e_trimestrais():
    ano = [
        venda("1", "2026-03-01", 100, 1000.0),
        venda("1", "2026-09-01", 40, 400.0),
    ]
    trimestre = [venda("1", "2026-09-01", 40, 400.0)]
    status = {"1": "ATIVO"}

    (demanda,) = demanda_2026.calcular(ano, trimestre, status, status)

    assert demanda.qtd_anual == 140
    assert demanda.valor_anual == 1400.0
    assert demanda.qtd_trimestre == 40
    assert demanda.valor_trimestre == 400.0
    assert demanda.venda_media_mes_qtd == pytest.approx(40 / 3)
    assert demanda.venda_media_mes_valor == pytest.approx(400 / 3)


def test_sku_fora_do_cadastro_entra_como_ativo():
    vendas = [venda("999", "2026-08-01", 5)]
    demandas = {d.codigo: d for d in demanda_2026.calcular(vendas, vendas, [], {})}
    assert demandas["999"].classe_abc_volume == "A"


def test_universo_inclui_cadastro_sem_venda():
    status = {"1": "ATIVO", "2": "INATIVO"}
    demandas = {d.codigo: d for d in demanda_2026.calcular([], [], status.keys(), status)}

    assert set(demandas) == {"1", "2"}
    assert demandas["1"].qtd_trimestre == 0.0
    assert demandas["1"].classe_abc_volume == "C"
    assert demandas["1"].ranking_volume == 1


def test_sem_dados_nao_quebra():
    assert demanda_2026.calcular([], [], [], {}) == []
    assert demanda_2026.contar_classes([], {}) == {
        "volume": {"A": 0, "B": 0, "C": 0},
        "valor": {"A": 0, "B": 0, "C": 0},
    }
