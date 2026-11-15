"""Testes da ocupação física do galpão (donut do painel).

Os cenários cobrem os quatro casos pedidos: sem dados, galpão vazio,
parcialmente ocupado, cheio e dados inconsistentes (acima da capacidade).
"""
from __future__ import annotations

import pytest

from gestao_estoque.api.fachada import Fachada
from gestao_estoque.services import estoque_service


def _ind(**kwargs) -> estoque_service.Indicadores:
    base = {
        "n_posicoes": 10,
        "paletes_ocupados": 0.0,
        "paletes_capacidade_fisica": 648.0,
    }
    base.update(kwargs)
    return estoque_service.Indicadores(**base)


def test_sem_dados_e_diferente_de_galpao_vazio():
    sem = estoque_service.resumo_ocupacao_galpao(
        _ind(n_posicoes=0, paletes_ocupados=0.0))
    assert sem["ativo"] is False
    assert sem["sem_dados"] is True
    assert sem["percentual_ocupado"] == 0.0
    assert sem["disponivel"] == 0.0

    vazio = estoque_service.resumo_ocupacao_galpao(
        _ind(n_posicoes=12, paletes_ocupados=0.0))
    assert vazio["ativo"] is True
    assert vazio["sem_dados"] is False
    assert vazio["percentual_ocupado"] == 0.0
    assert vazio["disponivel"] == pytest.approx(648.0)
    assert vazio["inconsistente"] is False


def test_parcialmente_ocupado_e_cheio():
    parcial = estoque_service.resumo_ocupacao_galpao(
        _ind(paletes_ocupados=324.0))
    assert parcial["percentual_ocupado"] == pytest.approx(50.0)
    assert parcial["percentual_disponivel"] == pytest.approx(50.0)
    assert parcial["disponivel"] == pytest.approx(324.0)
    assert parcial["ocupado_grafico"] == pytest.approx(324.0)
    assert parcial["inconsistente"] is False

    cheio = estoque_service.resumo_ocupacao_galpao(
        _ind(paletes_ocupados=648.0))
    assert cheio["percentual_ocupado"] == pytest.approx(100.0)
    assert cheio["disponivel"] == 0.0
    assert cheio["ocupado_grafico"] == pytest.approx(648.0)
    assert cheio["disponivel_grafico"] == 0.0
    assert cheio["inconsistente"] is False


def test_acima_da_capacidade_sinaliza_e_limita_o_arco():
    resumo = estoque_service.resumo_ocupacao_galpao(
        _ind(paletes_ocupados=700.0))
    assert resumo["excedente"] == pytest.approx(52.0)
    assert resumo["inconsistente"] is True
    assert resumo["negativo"] is False
    assert resumo["disponivel"] == 0.0
    # O arco não passa de uma volta completa; o bruto continua exposto.
    assert resumo["ocupado_grafico"] == pytest.approx(648.0)
    assert resumo["disponivel_grafico"] == 0.0
    assert resumo["percentual_ocupado"] == pytest.approx(700.0 / 648.0 * 100.0)

    com_mensagem = Fachada._ocupacao_galpao_dict(_ind(paletes_ocupados=700.0))
    assert "acima da capacidade" in com_mensagem["mensagem"]
    assert "52" in com_mensagem["mensagem"]


def test_ocupacao_negativa_nao_gera_arco_negativo():
    resumo = estoque_service.resumo_ocupacao_galpao(
        _ind(paletes_ocupados=-10.0))
    assert resumo["negativo"] is True
    assert resumo["inconsistente"] is True
    assert resumo["percentual_ocupado"] == 0.0
    assert resumo["ocupado_grafico"] == 0.0
    assert resumo["disponivel"] == pytest.approx(648.0)
    assert resumo["disponivel_grafico"] == pytest.approx(648.0)

    com_mensagem = Fachada._ocupacao_galpao_dict(_ind(paletes_ocupados=-10.0))
    assert "negativo" in com_mensagem["mensagem"].lower()


def test_painel_inclui_donut_e_remove_cartoes_de_ocupacao(conexao):
    dados = Fachada(conexao).painel()
    ind = estoque_service.indicadores_dashboard(conexao)
    oc = dados["ocupacao_galpao"]

    assert oc["capacidade_total"] == pytest.approx(648.0)
    assert oc["capacidade_piso"] == pytest.approx(90.0)
    assert oc["capacidade_gondolas"] == pytest.approx(558.0)
    assert oc["ocupado"] == pytest.approx(ind.paletes_ocupados)
    assert oc["disponivel"] == pytest.approx(ind.paletes_disponiveis)
    assert oc["ativo"] is True

    chaves = {i["chave"] for i in dados["indicadores"]}
    assert not chaves & {"ocupacao", "pallets_ocupados", "pallets_disponiveis"}
    assert dados["layout"]["fileiras"] == [
        ["venda", "excedente", "negativa"],
        ["itens_deficit", "volumes_compra"],
    ]


def test_fachada_ocupacao_galpao_sem_dados(conexao_vazia):
    f = Fachada(conexao_vazia)
    oc = f.ocupacao_galpao()
    assert oc["ativo"] is False
    assert oc["sem_dados"] is True
    assert oc["percentual_ocupado"] == 0.0

    painel = f.painel()
    assert painel["ocupacao_galpao"]["ativo"] is False
    assert painel["ocupacao_galpao"]["capacidade_total"] == pytest.approx(648.0)
