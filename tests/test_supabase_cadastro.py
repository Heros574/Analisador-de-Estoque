"""Testes do repositório de cadastro Supabase — sem rede."""
from __future__ import annotations

import json
from typing import Any, Mapping
from urllib.parse import parse_qs, urlparse

from gestao_estoque.repositories.supabase_cadastro import RepositorioProdutos
from gestao_estoque.repositories.supabase_estoque import EstoqueSku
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


def resposta(dados: Any, total: int | None = None) -> Resposta:
    cabecalhos = {"Content-Range": f"0-{len(dados)}/{total}"} if total is not None else {}
    return Resposta(status=200, cabecalhos=cabecalhos, corpo=json.dumps(dados).encode("utf-8"))


EMPRESAS = [
    {"id": 13, "nome": "LIMPPANO"},
    {"id": 14, "nome": "BURN"},
    {"id": 15, "nome": "VAN DISTRIBUIDORA DE PRODUTOS LTDA"},
]
GRUPOS = [{"id": 232, "nome": "ESFREGÃO"}, {"id": 267, "nome": "OUTROS"}]

PRODUTO = {
    "sku": 12025,
    "descricao": "ESFREGAO EMBALAGEM ECONOMICA 8X6X3",
    "unidade": "FD",
    "pecas": 144,
    "status": "ATIVO",
    "tipo": "PRODUTO ACABADO",
    "terceirizado": False,
    "cubagem": 0.099696,
    "peso": 9.35,
    "palete": 20,
    "empresa_id": 13,
    "grupo_produto_id": 232,
}

PRODUTO2 = {
    **PRODUTO,
    "sku": 12037,
    "status": "INATIVO",
    "terceirizado": True,
    "pecas": 0,
    "palete": None,
    "grupo_produto_id": 267,
}


def cliente(respostas: list[Resposta]) -> tuple[ClienteSupabase, TransporteFalso]:
    transporte = TransporteFalso(respostas)
    return ClienteSupabase(config(), transporte=transporte), transporte


def repo(*produtos: Mapping[str, Any]) -> tuple[RepositorioProdutos, TransporteFalso]:
    base, transporte = cliente(
        [resposta(EMPRESAS), resposta(GRUPOS), resposta(list(produtos))]
    )
    return RepositorioProdutos(base), transporte


def posicao(**kwargs: Any) -> EstoqueSku:
    base = dict(
        sku="12025",
        empresa_id=15,
        fisico=10.0,
        reservado=3.0,
        transito=2.0,
        faturado_periodo=7.0,
        sem_saldo=False,
        data_referencia="2026-10-20",
        fonte="Setembro/2026",
    )
    base.update(kwargs)
    return EstoqueSku(**base)


def test_carrega_cadastro_com_dimensoes_e_estoque():
    r, _ = repo(PRODUTO, PRODUTO2)
    produtos = r.carregar({"12025": posicao()})

    p = produtos["12025"]
    assert p.codigo == "12025"
    assert p.descricao.startswith("ESFREGAO")
    assert p.unidade == "FD"
    assert p.empresa == "LIMPPANO"
    assert p.grupo_produto == "ESFREGÃO"
    assert p.status_cadastro == "ATIVO"
    assert p.tipo_produto == "PRODUTO ACABADO"
    assert p.tercerizado == ""
    assert p.pecas_por_unidade == 144.0
    assert p.peso_unitario == 9.35
    assert p.palete_cadastro == 20.0
    assert p.origem == "Supabase"
    assert p.atualizado_em == "2026-10-20"


def test_estoque_entra_na_posicao_sem_dupla_subtracao():
    r, _ = repo(PRODUTO)
    p = r.carregar({"12025": posicao(fisico=10, reservado=3, transito=2)})["12025"]

    assert p.estoque == 10.0
    assert p.reservado == 3.0
    assert p.carteira == 3.0
    assert p.faturado == 7.0
    # V = físico − reservado + trânsito = 9
    assert p.disponivel == 9.0
    assert p.sem_saldo is False


def test_produto_sem_estoque_informado_fica_sem_saldo():
    r, _ = repo(PRODUTO)
    p = r.carregar({})["12025"]

    assert p.sem_saldo is True
    assert p.estoque == 0.0
    assert p.disponivel == 0.0


def test_produto_sem_linha_de_estoque_tambem_fica_sem_saldo():
    r, _ = repo(PRODUTO, PRODUTO2)
    produtos = r.carregar({"12025": posicao()})
    assert produtos["12037"].sem_saldo is True


def test_nulos_do_cadastro_viram_padroes():
    r, _ = repo({**PRODUTO, "pecas": None, "peso": None, "cubagem": None, "palete": 0})
    p = r.carregar({})["12025"]

    assert p.pecas_por_unidade == 0.0
    assert p.peso_unitario is None
    assert p.cubagem_unitaria is None
    assert p.palete_cadastro is None


def test_terceirizado_vira_sim():
    r, _ = repo(PRODUTO2)
    assert r.carregar({})["12037"].tercerizado == "SIM"


def test_carregar_pede_dimensoes_antes_dos_produtos():
    r, transporte = repo(PRODUTO)
    r.carregar({})
    caminhos = [urlparse(c["url"]).path.rsplit("/", 1)[-1] for c in transporte.chamadas]
    assert caminhos == ["empresa", "grupo_produto", "produtos"]


def test_contar_usa_content_range():
    base, _ = cliente([resposta([], total=976)])
    assert RepositorioProdutos(base).contar() == 976


def test_listar_monta_filtros_e_ordem():
    base, transporte = cliente([resposta([PRODUTO]), resposta(EMPRESAS), resposta(GRUPOS)])
    RepositorioProdutos(base).listar(descricao="ODD", status="ATIVO", limite=10, deslocamento=20)

    params = parse_qs(urlparse(transporte.chamadas[0]["url"]).query)
    assert params["descricao"] == ["ilike.*ODD*"]
    assert params["status"] == ["eq.ATIVO"]
    assert params["order"] == ["sku.asc"]
    assert params["limit"] == ["10"]
    assert params["offset"] == ["20"]


def test_listar_ordem_desconhecida_cai_no_padrao():
    base, transporte = cliente([resposta([])])
    RepositorioProdutos(base).listar(ordem="drop table")
    params = parse_qs(urlparse(transporte.chamadas[0]["url"]).query)
    assert params["order"] == ["sku.asc"]


def test_obter_inexistente_retorna_none():
    base, _ = cliente([resposta([])])
    assert RepositorioProdutos(base).obter("999") is None


def test_obter_com_estoque():
    base, _ = cliente([resposta([PRODUTO]), resposta(EMPRESAS), resposta(GRUPOS)])
    p = RepositorioProdutos(base).obter("12025", posicao())
    assert p is not None
    assert p.disponivel == 9.0
