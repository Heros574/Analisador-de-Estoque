"""Testes do cliente Supabase (sem rede, transporte falso)."""
from __future__ import annotations

import base64
import http.client
import json
import time
from typing import Any, Mapping
from urllib.parse import parse_qs, urlparse

import pytest

from gestao_estoque.supabase import (
    ArmazenamentoEmMemoria,
    AuthClient,
    ClienteSupabase,
    ConfigSupabase,
    ErroAutenticacao,
    ErroConflito,
    ErroPermissao,
    ErroRede,
    Resposta,
    Sessao,
    TransporteUrllib,
    mensagem_amigavel,
)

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
        self.chamadas.append(
            {
                "metodo": metodo,
                "url": url,
                "cabecalhos": dict(cabecalhos),
                "corpo": json.loads(corpo) if corpo else None,
            }
        )
        return self.respostas.pop(0)


def resposta(status: int = 200, dados: Any = None, cabecalhos: dict[str, str] | None = None) -> Resposta:
    corpo = b"" if dados is None else json.dumps(dados).encode("utf-8")
    return Resposta(status=status, cabecalhos=cabecalhos or {}, corpo=corpo)


def jwt_com_exp(exp: float) -> str:
    payload = base64.urlsafe_b64encode(
        json.dumps({"exp": exp}).encode("utf-8")
    ).decode("ascii").rstrip("=")
    return f"cab.{payload}.sig"


def query(url: str) -> dict[str, list[str]]:
    return parse_qs(urlparse(url).query)


def test_config_rejeita_service_role():
    with pytest.raises(ValueError):
        ConfigSupabase(url="https://x.supabase.co", chave="service_role_abcdef")


def test_selecionar_monta_filtros_e_ordem():
    tp = TransporteFalso([resposta(200, [{"sku": 1}])])
    cli = ClienteSupabase(config(), transporte=tp)

    cli.selecionar(
        "produtos",
        colunas=["sku", "descricao"],
        filtros={
            "status": "ATIVO",
            "empresa_id": 13,
            "data_faturamento": ("gte", "2026-08-01"),
            "sku": ("in", [1, 2, 3]),
            "codigo_referencia": None,
        },
        ordem=["sku.asc"],
        limite=10,
        deslocamento=20,
    )

    chamada = tp.chamadas[0]
    assert chamada["metodo"] == "GET"
    assert chamada["url"].startswith("https://projeto.supabase.co/rest/v1/produtos?")
    params = query(chamada["url"])
    assert params["select"] == ["sku,descricao"]
    assert params["status"] == ["eq.ATIVO"]
    assert params["empresa_id"] == ["eq.13"]
    assert params["data_faturamento"] == ["gte.2026-08-01"]
    assert params["sku"] == ["in.(1,2,3)"]
    assert params["codigo_referencia"] == ["is.null"]
    assert params["order"] == ["sku.asc"]
    assert params["limit"] == ["10"]
    assert params["offset"] == ["20"]


def test_selecionar_aceita_expressao_composta_and_or():
    tp = TransporteFalso([resposta(200, [])])
    cli = ClienteSupabase(config(), transporte=tp)

    cli.selecionar(
        "faturamento",
        filtros={
            "and": "data_faturamento.gte.2026-08-01,data_faturamento.lte.2026-10-31",
            "or": "sku.eq.1,sku.eq.2",
        },
    )

    params = query(tp.chamadas[0]["url"])
    assert params["and"] == [
        "(data_faturamento.gte.2026-08-01,data_faturamento.lte.2026-10-31)"
    ]
    assert params["or"] == ["(sku.eq.1,sku.eq.2)"]


def test_cabecalhos_usam_chave_publica_e_token_do_usuario():
    tp = TransporteFalso([resposta(200, []), resposta(200, [])])
    cli = ClienteSupabase(config(), transporte=tp)
    cli.selecionar("produtos")
    assert tp.chamadas[0]["cabecalhos"]["apikey"] == CHAVE
    assert tp.chamadas[0]["cabecalhos"]["Authorization"] == f"Bearer {CHAVE}"

    tp2 = TransporteFalso([resposta(200, [])])
    autenticado = ClienteSupabase(config(), transporte=tp2, token=lambda: "jwt-usuario")
    autenticado.selecionar("produtos")
    assert tp2.chamadas[0]["cabecalhos"]["Authorization"] == "Bearer jwt-usuario"


def test_selecionar_tudo_pagina_ate_o_fim():
    tp = TransporteFalso(
        [
            resposta(200, [{"sku": 1}, {"sku": 2}]),
            resposta(200, [{"sku": 3}]),
        ]
    )
    cli = ClienteSupabase(config(), transporte=tp)

    linhas = list(cli.selecionar_tudo("produtos", pagina=2))

    assert [linha["sku"] for linha in linhas] == [1, 2, 3]
    assert "offset" not in query(tp.chamadas[0]["url"])
    assert query(tp.chamadas[1]["url"])["offset"] == ["2"]
    assert len(tp.chamadas) == 2


def test_contar_le_content_range():
    tp = TransporteFalso(
        [resposta(200, [{"sku": 1}], {"Content-Range": "0-0/31946"})]
    )
    cli = ClienteSupabase(config(), transporte=tp)
    dados, total = cli.selecionar("faturamento", contar=True)
    assert dados == [{"sku": 1}]
    assert total == 31946
    assert tp.chamadas[0]["cabecalhos"]["Prefer"] == "count=exact"


def test_erros_sao_traduzidos():
    casos = [
        (resposta(401, {"message": "JWT expirado"}), ErroAutenticacao),
        (resposta(403, {"code": "42501", "message": "permission denied"}), ErroPermissao),
        (resposta(409, {"code": "23505", "message": "duplicado"}), ErroConflito),
    ]
    for resp, esperado in casos:
        cli = ClienteSupabase(config(), transporte=TransporteFalso([resp]))
        with pytest.raises(esperado):
            cli.selecionar("produtos")


def test_inserir_envia_prefer_e_corpo():
    tp = TransporteFalso([resposta(201, [{"skp": 1}])])
    cli = ClienteSupabase(config(), transporte=tp)

    cli.inserir("produtos", {"sku": 1}, upsert=True, conflito="sku")

    chamada = tp.chamadas[0]
    assert chamada["metodo"] == "POST"
    assert chamada["corpo"] == {"sku": 1}
    assert chamada["cabecalhos"]["Prefer"] == "return=representation,resolution=merge-duplicates"
    assert query(chamada["url"])["on_conflict"] == ["sku"]


def test_atualizar_e_remover_exigem_filtro():
    cli = ClienteSupabase(config(), transporte=TransporteFalso([]))
    with pytest.raises(ValueError):
        cli.atualizar("produtos", {"status": "X"}, {})
    with pytest.raises(ValueError):
        cli.remover("produtos", {})


def test_rpc():
    tp = TransporteFalso([resposta(200, {"ok": True})])
    cli = ClienteSupabase(config(), transporte=tp)
    assert cli.rpc("importar_faturamento", {"lote": 1}) == {"ok": True}
    chamada = tp.chamadas[0]
    assert chamada["url"].endswith("/rest/v1/rpc/importar_faturamento")
    assert chamada["corpo"] == {"lote": 1}


# ----------------------------------------------------------------------
# Autenticação
# ----------------------------------------------------------------------
def test_login_guarda_sessao_e_alimenta_o_cliente():
    agora = int(time.time())
    tp = TransporteFalso(
        [
            resposta(
                200,
                {
                    "access_token": "jwt-1",
                    "refresh_token": "refresh-1",
                    "expires_at": agora + 3600,
                    "user": {"id": "u1", "email": "a@b.com"},
                },
            )
        ]
    )
    armazenamento = ArmazenamentoEmMemoria()
    auth = AuthClient(config(), armazenamento=armazenamento, transporte=tp)

    sessao = auth.entrar("a@b.com", "senha")

    assert sessao.access_token == "jwt-1"
    assert sessao.email == "a@b.com"
    assert armazenamento.carregar() is not None
    assert auth.token() == "jwt-1"
    url = tp.chamadas[0]["url"]
    assert "/auth/v1/token" in url and "grant_type=password" in url


def test_token_expirado_renova_antes_de_entregar():
    tp = TransporteFalso(
        [
            resposta(
                200,
                {
                    "access_token": "jwt-2",
                    "refresh_token": "refresh-2",
                    "expires_in": 3600,
                },
            )
        ]
    )
    sessao = Sessao(
        access_token="velho",
        refresh_token="refresh-1",
        expira_em=time.time() - 10,
    )
    auth = AuthClient(
        config(),
        armazenamento=ArmazenamentoEmMemoria(sessao),
        transporte=tp,
    )

    assert auth.token() == "jwt-2"
    assert tp.chamadas[0]["corpo"] == {"refresh_token": "refresh-1"}


def test_senha_invalida_vira_erro_de_autenticacao():
    tp = TransporteFalso(
        [resposta(400, {"error_description": "Invalid login credentials"})]
    )
    auth = AuthClient(config(), transporte=tp)
    with pytest.raises(ErroAutenticacao):
        auth.entrar("a@b.com", "errada")


def test_sair_limpa_armazenamento():
    tp = TransporteFalso([resposta(204)])
    armazenamento = ArmazenamentoEmMemoria(
        Sessao(access_token="jwt", refresh_token="r", expira_em=time.time() + 999)
    )
    auth = AuthClient(config(), armazenamento=armazenamento, transporte=tp)

    auth.sair()

    assert auth.sessao is None
    assert armazenamento.carregar() is None
    assert tp.chamadas[0]["url"].endswith("/auth/v1/logout")


def test_selecionar_e_inserir_apos_login_usam_jwt(monkeypatch):
    """Integração: mesmo token usado por AuthClient e ClienteSupabase."""
    agora = int(time.time())
    tp = TransporteFalso(
        [
            resposta(
                200,
                {
                    "access_token": "jwt-login",
                    "refresh_token": "r",
                    "expires_at": agora + 3600,
                },
            ),
            resposta(200, [{"sku": 1}]),
        ]
    )
    auth = AuthClient(config(), transporte=tp)
    auth.entrar("a@b.com", "senha")
    cli = ClienteSupabase(config(), transporte=tp, token=auth.token)

    assert cli.selecionar("produtos") == [{"sku": 1}]
    assert tp.chamadas[1]["cabecalhos"]["Authorization"] == "Bearer jwt-login"


def test_expira_em_zerado_usa_claim_exp_do_jwt():
    sessao = Sessao(
        access_token=jwt_com_exp(time.time() - 10),
        refresh_token="r",
        expira_em=0.0,
    )
    assert sessao.expirada() is True
    tp = TransporteFalso(
        [
            resposta(
                200,
                {
                    "access_token": "jwt-novo",
                    "refresh_token": "r2",
                    "expires_in": 3600,
                },
            )
        ]
    )
    auth = AuthClient(
        config(),
        armazenamento=ArmazenamentoEmMemoria(sessao),
        transporte=tp,
    )
    assert auth.token() == "jwt-novo"


def test_expira_em_inconsistente_usa_o_menor_prazo():
    sessao = Sessao(
        access_token=jwt_com_exp(time.time() - 10),
        refresh_token="r",
        expira_em=time.time() + 3600,
    )
    assert sessao.expirada() is True


def test_401_jwt_expired_renova_e_repete():
    tp = TransporteFalso(
        [
            resposta(401, {"message": "JWT expired"}),
            resposta(
                200,
                {
                    "access_token": "jwt-novo",
                    "refresh_token": "r2",
                    "expires_in": 3600,
                },
            ),
            resposta(200, [{"sku": 1}]),
        ]
    )
    sessao = Sessao(
        access_token="opaco", refresh_token="r", expira_em=time.time() + 3600
    )
    auth = AuthClient(
        config(), armazenamento=ArmazenamentoEmMemoria(sessao), transporte=tp
    )
    cli = ClienteSupabase(
        config(), transporte=tp, token=auth.token, renovar_token=auth.renovar
    )

    assert cli.selecionar("produtos") == [{"sku": 1}]
    assert len(tp.chamadas) == 3
    segunda = tp.chamadas[1]
    assert "/auth/v1/token" in segunda["url"]
    assert segunda["corpo"] == {"refresh_token": "r"}
    assert query(segunda["url"])["grant_type"] == ["refresh_token"]
    assert tp.chamadas[2]["cabecalhos"]["Authorization"] == "Bearer jwt-novo"


def test_falha_no_refresh_limpa_sessao_e_pede_login():
    tp = TransporteFalso(
        [
            resposta(
                400,
                {
                    "error_description": (
                        "Invalid Refresh Token: Refresh Token Not Found"
                    )
                },
            )
        ]
    )
    armazenamento = ArmazenamentoEmMemoria(
        Sessao(access_token="velho", refresh_token="r", expira_em=time.time() - 10)
    )
    auth = AuthClient(
        config(), armazenamento=armazenamento, transporte=tp
    )

    with pytest.raises(ErroAutenticacao, match="Sua sessão expirou"):
        auth.renovar()
    assert auth.sessao is None
    assert armazenamento.carregar() is None


def test_401_nao_expirado_nao_renova():
    atualizacoes = []
    tp = TransporteFalso([resposta(401, {"message": "Invalid login credentials"})])
    auth = AuthClient(
        config(),
        armazenamento=ArmazenamentoEmMemoria(
            Sessao(access_token="opaco", refresh_token="r", expira_em=time.time() + 3600)
        ),
        transporte=tp,
    )
    cli = ClienteSupabase(
        config(), transporte=tp, token=auth.token,
        renovar_token=lambda: atualizacoes.append(1),
    )
    with pytest.raises(ErroAutenticacao):
        cli.selecionar("produtos")
    assert atualizacoes == []
    assert len(tp.chamadas) == 1


def test_segundo_401_expirado_nao_renova_duplo():
    atualizacoes = []
    tp = TransporteFalso([
        resposta(401, {"message": "JWT expired"}),
        resposta(200, {"access_token": "jwt-novo", "refresh_token": "r2", "expires_in": 3600}),
        resposta(401, {"message": "JWT expired"}),
    ])
    auth = AuthClient(
        config(),
        armazenamento=ArmazenamentoEmMemoria(
            Sessao(access_token="opaco", refresh_token="r", expira_em=time.time() + 3600)
        ),
        transporte=tp,
    )

    def renovar_uma_vez():
        atualizacoes.append(1)
        auth.renovar()

    cli = ClienteSupabase(
        config(), transporte=tp, token=auth.token, renovar_token=renovar_uma_vez
    )
    with pytest.raises(ErroAutenticacao):
        cli.selecionar("produtos")
    assert len(atualizacoes) == 1
    assert len(tp.chamadas) == 3


def test_500_posterior_401_expirado_renova_com_tentativa_extra():
    tp = TransporteFalso([
        resposta(500, {"message": "erro temporario"}),
        resposta(401, {"message": "JWT expired"}),
        resposta(200, {"access_token": "jwt-novo", "refresh_token": "r2", "expires_in": 3600}),
        resposta(200, [{"sku": 7}]),
    ])
    auth = AuthClient(
        config(),
        armazenamento=ArmazenamentoEmMemoria(
            Sessao(access_token="opaco", refresh_token="r", expira_em=time.time() + 3600)
        ),
        transporte=tp,
    )
    cli = ClienteSupabase(
        config(), transporte=tp, token=auth.token, renovar_token=auth.renovar
    )
    assert cli.selecionar("produtos") == [{"sku": 7}]
    assert len(tp.chamadas) == 4


def test_mensagem_amigavel_para_dns():
    msg = mensagem_amigavel(
        ErroRede(
            "Falha de rede ao acessar https://x: <urlopen error [Errno 11001] getaddrinfo failed>"
        )
    )
    assert "Supabase" in msg
    assert "projeto" in msg.lower()
    assert "getaddrinfo" not in msg


def test_mensagem_amigavel_preserva_erro_comum():
    assert mensagem_amigavel(ValueError("dado inválido")) == "dado inválido"


def test_transporte_urllib_embrulha_http_exception(monkeypatch):
    import urllib.request

    def falhar(*args, **kwargs):
        raise http.client.IncompleteRead(b"", 10)

    monkeypatch.setattr(urllib.request, "urlopen", falhar)
    with pytest.raises(ErroRede, match="Falha de rede"):
        TransporteUrllib().enviar("GET", "https://x", {}, None, 1)
