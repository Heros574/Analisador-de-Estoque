"""Testes do repositório de estoque Supabase (D3/D4/R10) — sem rede."""
from __future__ import annotations

import json
from typing import Any, Mapping
from urllib.parse import parse_qs, urlparse

import pytest

from gestao_estoque.repositories.supabase_estoque import RepositorioEstoque
from gestao_estoque.supabase import ClienteSupabase, ConfigSupabase, Resposta

CHAVE = "sb_publishable_teste"


def config() -> ConfigSupabase:
    return ConfigSupabase(url="https://projeto.supabase.co", chave=CHAVE)


class TransporteFalso:
    def __init__(self, respostas: list[Resposta]) -> None:
        self.respostas = list(respostas)
        self.chamadas: list[dict[str, Any]] = []

    def enviar(
        self,
        metodo: str,
        url: str,
        cabecalhos: Mapping[str, str],
        corpo: bytes | None,
        timeout: float,
    ) -> Resposta:
        self.chamadas.append({"metodo": metodo, "url": url, "corpo": corpo})
        return self.respostas.pop(0)


def resposta(dados: Any) -> Resposta:
    return Resposta(status=200, cabecalhos={}, corpo=json.dumps(dados).encode("utf-8"))


def linha(**kwargs: Any) -> dict[str, Any]:
    base = {
        "empresa_id": 15,
        "produto_sku": 12025,
        "estoque": 10,
        "reservado": 2,
        "em_transito": 0,
        "faturado_periodo": 0,
        "data_referencia": "2026-10-20",
        "fonte": "Setembro/2026",
    }
    base.update(kwargs)
    return base


def repo(*linhas: Mapping[str, Any], empresa_id: int | None = None) -> RepositorioEstoque:
    transporte = TransporteFalso([resposta(list(linhas))])
    cliente = ClienteSupabase(config(), transporte=transporte)
    return RepositorioEstoque(cliente, empresa_id=empresa_id)


def test_posicao_e_fisico_menos_reservado():
    estoque = repo(linha(estoque=10, reservado=3)).mapa()
    assert estoque["12025"].posicao == 7.0


def test_posicao_ignora_coluna_disponivel():
    """A coluna `disponivel` pode estar errada; a regra sempre recalcula (D4)."""
    dados = linha(estoque=10, reservado=3, disponivel=-999, em_transito=4)
    estoque = repo(dados).mapa()
    assert estoque["12025"].posicao == 11.0


def test_estoque_nulo_e_sem_saldo_nao_zero():
    estoque = repo(linha(estoque=None, reservado=0)).mapa()
    item = estoque["12025"]
    assert item.sem_saldo is True
    assert item.fisico == 0.0
    assert item.posicao == 0.0


def test_estoque_zero_nao_e_sem_saldo():
    estoque = repo(linha(estoque=0, reservado=0)).mapa()
    assert estoque["12025"].sem_saldo is False


def test_reserva_negativa_vira_zero_e_gera_inconsistencia():
    r = repo(linha(produto_sku=90220, estoque=1, reservado=-620))
    estoque = r.mapa()
    item = estoque["90220"]
    assert item.reservado == 0.0
    assert item.posicao == 1.0
    assert item.reserva_negativa is True

    (inconsistencia,) = r.inconsistencias
    assert inconsistencia["tipo"] == "reservado_negativo"
    assert inconsistencia["sku_origem"] == 90220
    assert inconsistencia["severidade"] == "aviso"
    assert inconsistencia["detalhes"]["reservado_original"] == -620.0


def test_numericos_em_texto_sao_convertidos():
    estoque = repo(
        linha(estoque="1268.000", reservado="0.000", em_transito="12.500")
    ).mapa()
    item = estoque["12025"]
    assert item.fisico == 1268.0
    assert item.transito == 12.5
    assert item.posicao == 1280.5


def test_filtra_estoque_por_empresa():
    transporte = TransporteFalso([resposta([])])
    cliente = ClienteSupabase(config(), transporte=transporte)
    RepositorioEstoque(cliente, empresa_id=15).mapa()

    params = parse_qs(urlparse(transporte.chamadas[0]["url"]).query)
    assert params["empresa_id"] == ["eq.15"]
    assert params["select"] == [
        "empresa_id,produto_sku,estoque,reservado,em_transito,faturado_periodo,data_referencia,fonte"
    ]


def test_duplicidade_entre_empresas_exige_filtro():
    r = repo(
        linha(empresa_id=15, produto_sku=12025),
        linha(empresa_id=14, produto_sku=12025),
    )
    with pytest.raises(ValueError, match="mais de uma empresa"):
        r.mapa()


def test_carimbo_e_fonte():
    r = repo(
        linha(produto_sku=1, data_referencia="2026-10-20", fonte="Set/2026"),
        linha(produto_sku=2, data_referencia="2026-09-30", fonte="Set/2026"),
    )
    mapa = r.mapa()
    assert r.carimbo_referencia() == "2026-10-20"
    assert r.fonte_predominante(mapa) == "Set/2026"
