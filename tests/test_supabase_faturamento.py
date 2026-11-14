"""Testes do repositório de faturamento Supabase — sem rede."""
from __future__ import annotations

import json
from typing import Any, Mapping
from urllib.parse import parse_qs, urlparse

from gestao_estoque import config
from gestao_estoque.repositories.supabase_faturamento import RepositorioFaturamento
from gestao_estoque.supabase import ClienteSupabase, ConfigSupabase, Resposta

CHAVE = "sb_publishable_teste"


def config_cliente() -> ConfigSupabase:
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


def resposta(dados: Any, total: int | None = None) -> Resposta:
    cabecalhos = {"Content-Range": f"0-{len(dados)}/{total}"} if total is not None else {}
    return Resposta(status=200, cabecalhos=cabecalhos, corpo=json.dumps(dados).encode("utf-8"))


def linha(**kwargs: Any) -> dict[str, Any]:
    base = {
        "id": 1,
        "data_faturamento": "2026-08-03",
        "produto_sku": 12025,
        "quantidade": 10,
        "valor_total_com_imposto": 500.5,
        "triangular": False,
        "numero_unico": 1971688,
        "sequencia": 1,
        "empresa_id": 15,
    }
    base.update(kwargs)
    return base


def repo(*linhas: Mapping[str, Any], empresa_id: int | None = 15, pagina: int = 1000):
    transporte = TransporteFalso([resposta(list(linhas))])
    cliente = ClienteSupabase(config_cliente(), transporte=transporte)
    return RepositorioFaturamento(cliente, empresa_id=empresa_id), transporte


INICIO = config.PERIODO_ESTATISTICO_INICIO
FIM = config.PERIODO_ESTATISTICO_FIM


def test_intervalo_e_filtros_na_query():
    r, transporte = repo()
    r.periodo(INICIO, FIM)

    params = parse_qs(urlparse(transporte.chamadas[0]["url"]).query)
    assert params["and"] == [
        f"(data_faturamento.gte.{INICIO},data_faturamento.lte.{FIM})"
    ]
    assert params["triangular"] == ["eq.false"]
    assert params["empresa_id"] == ["eq.15"]
    assert params["order"] == ["id.asc"]


def test_incluir_triangulares_nao_aplica_filtro():
    r, transporte = repo()
    r.periodo(INICIO, FIM, incluir_triangulares=True)
    params = parse_qs(urlparse(transporte.chamadas[0]["url"]).query)
    assert "triangular" not in params


def test_converte_venda():
    r, _ = repo(linha(quantidade="10.000", valor_total_com_imposto="500.50"))
    (venda,) = r.periodo(INICIO, FIM)

    assert venda.sku == "12025"
    assert venda.data == "2026-08-03"
    assert venda.dia == "2026-08-03"
    assert venda.quantidade == 10.0
    assert venda.valor == 500.5
    assert venda.triangular is False


def test_triangular_nao_entra_mesmo_se_o_servidor_devolver():
    r, _ = repo(linha(triangular=True))
    assert r.periodo(INICIO, FIM) == []

    r2, _ = repo(linha(triangular=True))
    assert len(r2.periodo(INICIO, FIM, incluir_triangulares=True)) == 1


def test_data_fora_do_intervalo_e_descartada():
    r, _ = repo(linha(data_faturamento="2026-11-01"))
    assert r.periodo(INICIO, FIM) == []


def test_paginacao_encadeia_offset():
    transporte = TransporteFalso(
        [resposta([linha(id=1), linha(id=2)]), resposta([linha(id=3)])]
    )
    cliente = ClienteSupabase(config_cliente(), transporte=transporte)
    r = RepositorioFaturamento(cliente, empresa_id=15)

    vendas = r.periodo(INICIO, FIM, pagina=2)

    assert [v.quantidade for v in vendas] == [10.0, 10.0, 10.0]
    offsets = [
        parse_qs(urlparse(c["url"]).query).get("offset") for c in transporte.chamadas
    ]
    assert offsets == [None, ["2"]]


def test_trimestre_e_ano_usam_datas_do_config():
    r, transporte = repo()
    r.trimestre_2026()
    params = parse_qs(urlparse(transporte.chamadas[0]["url"]).query)
    assert params["and"] == [
        f"(data_faturamento.gte.{config.PERIODO_ESTATISTICO_INICIO},"
        f"data_faturamento.lte.{config.PERIODO_ESTATISTICO_FIM})"
    ]

    r2, transporte2 = repo()
    r2.ano_2026()
    params2 = parse_qs(urlparse(transporte2.chamadas[0]["url"]).query)
    assert params2["and"] == [
        f"(data_faturamento.gte.{config.ANO_OPERACIONAL}-01-01,"
        f"data_faturamento.lte.{config.ANO_OPERACIONAL}-12-31)"
    ]


def test_contar_usa_content_range():
    base = ClienteSupabase(config_cliente(), transporte=TransporteFalso([resposta([], total=9266)]))
    assert RepositorioFaturamento(base, empresa_id=15).contar(INICIO, FIM) == 9266


def test_agrupar_por_sku_e_por_dia():
    r, _ = repo(
        linha(id=1, produto_sku=1, data_faturamento="2026-08-01", quantidade=5),
        linha(id=2, produto_sku=1, data_faturamento="2026-08-01", quantidade=3),
        linha(id=3, produto_sku=2, data_faturamento="2026-08-02", quantidade=7),
    )
    vendas = r.periodo(INICIO, FIM)

    por_sku = RepositorioFaturamento.agrupar_por_sku(vendas)
    assert {sku: len(itens) for sku, itens in por_sku.items()} == {"1": 2, "2": 1}

    por_dia = RepositorioFaturamento.agrupar_por_dia(vendas)
    assert por_dia == {"2026-08-01": 8.0, "2026-08-02": 7.0}
