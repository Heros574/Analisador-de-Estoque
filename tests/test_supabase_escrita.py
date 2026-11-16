"""Testes da escrita via RPC no Supabase."""
from __future__ import annotations

import json
from typing import Any, Mapping
import pytest

from gestao_estoque.repositories.supabase_escrita import RepositorioEscrita
from gestao_estoque.supabase import ClienteSupabase, ConfigSupabase, Resposta

CHAVE = "sb_publishable_teste"


def resposta(dados: Any) -> Resposta:
    return Resposta(
        status=200,
        corpo=json.dumps(dados).encode("utf-8"),
    )


class TransporteFalso:
    def __init__(self, respostas: list[Resposta]) -> None:
        self.respostas = list(respostas)
        self.chamadas: list[dict[str, Any]] = []

    def enviar(self, metodo: str, url: str, cabecalhos: Mapping[str, str],
               corpo: bytes | None, timeout: float) -> Resposta:
        self.chamadas.append({"metodo": metodo, "url": url, "corpo": corpo})
        return self.respostas.pop(0)


def config_cliente() -> ConfigSupabase:
    return ConfigSupabase(url="https://projeto.supabase.co", chave=CHAVE)


def repo(*respostas: Resposta) -> tuple[RepositorioEscrita, TransporteFalso]:
    transporte = TransporteFalso(list(respostas))
    cliente = ClienteSupabase(config_cliente(), transporte=transporte)
    return RepositorioEscrita(cliente), transporte


def test_importar_execucao_ok_false_vira_excecao():
    r, transporte = repo(resposta({"ok": False, "erro": "Arquivo ja importado."}))

    with pytest.raises(ValueError, match="Arquivo ja importado"):
        r.importar_execucao({"p_hash": "abc"})

    assert "rpc/rpc_importar_execucao" in transporte.chamadas[0]["url"]
    assert json.loads(transporte.chamadas[0]["corpo"])["p_hash"] == "abc"


def test_importar_execucao_ok_true_retorna_dict():
    r, _ = repo(resposta({"ok": True, "novos": 3, "atualizados": 0}))

    res = r.importar_execucao({"p_hash": "abc"})

    assert res == {"ok": True, "novos": 3, "atualizados": 0}


def test_importar_estoque_lote_retorna_contagem():
    r, transporte = repo(resposta(7))

    total = r.importar_estoque_lote([{"produto_sku": 1, "estoque": 0.0}])

    assert total == 7
    assert "rpc/rpc_importar_estoque_lote" in transporte.chamadas[0]["url"]
