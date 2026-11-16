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


def test_aplicar_supabase_fallback_quando_rpc_tem_coluna_empresa(tmp_path):
    import openpyxl
    from gestao_estoque.services import import_service

    # Cria planilha Sankhya mínima com 1 produto já existente (12026) e 1 novo (254)
    arq = tmp_path / "sankhya_teste.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "EstoqueVirtual"
    ws.append(["Emissão:16/11/2026 09:09:48"])
    ws.append(["CODEMP", "CODPROD", "DESCRPROD", "ESTOQUE", "RESERVADO", "ESTOQUE VIRTUAL"])
    ws.append([4, 254, "VALVULA MONOSTAVEL 18", None, 0.0, 0.0])
    ws.append([4, 12026, "ESFREGAO FELICITY", 11.0, 0.0, 11.0])
    wb.save(arq)

    # Sequência de respostas HTTP simuladas do ClienteSupabase:
    # 1) selecionar("produtos") em analisar() -> retorna 12026 como existente
    # 2) selecionar("produtos") em _aplicar_supabase() -> retorna 12026 como existente
    # 3) rpc("rpc_importar_execucao") -> falha com erro de coluna "empresa"
    # 4) rpc("rpc_salvar_produto") para o SKU novo 254 -> ok (None)
    # 5) rpc("rpc_importar_execucao") com p_produtos=[] -> sucesso
    # 6) rpc("rpc_importar_estoque_lote") -> 2 linhas gravadas em estoque_atual
    prod_existente = [{
        "sku": 12026,
        "descricao": "ESFREGAO FELICITY",
        "unidade": "CX",
        "status": "ATIVO",
        "manual_fields": "",
    }]
    empresas = [{"id": 15, "nome": "VAN DISTRIBUIDORA"}]
    grupos = [{"id": 1, "nome": "ESFREGAO"}]
    transporte = TransporteFalso([
        # 1) carregar({}) em analisar(): empresa, grupo_produto, produtos
        resposta(empresas),
        resposta(grupos),
        resposta(prod_existente),
        # 2) carregar({}) em _aplicar_supabase(): empresa, grupo_produto, produtos
        resposta(empresas),
        resposta(grupos),
        resposta(prod_existente),
        # 3) rpc("rpc_importar_execucao") -> falha com erro de coluna "empresa"
        resposta({"ok": False, "erro": 'column "empresa" of relation "produtos" does not exist'}),
        # 4) rpc("rpc_salvar_produto") para o SKU novo 254 -> ok (None)
        resposta(None),
        # 5) rpc("rpc_importar_execucao") com p_produtos=[] -> sucesso
        resposta({"ok": True, "novos": 0, "atualizados": 0, "mantidos": 0}),
        # 6) rpc("rpc_importar_estoque_lote") -> 2 linhas gravadas em estoque_atual
        resposta(2),
    ])
    cliente = ClienteSupabase(config_cliente(), transporte=transporte)

    previa = import_service.analisar(str(arq), conn=None, cliente_supabase=cliente, tipo_importacao="estoque")
    assert previa.valido
    assert previa.origem == "Sankhya"
    assert previa.novos == ["254"]
    assert previa.existentes == ["12026"]

    resumo = import_service.aplicar(previa, conn=None, estrategia="preservar_manual", usuario="heros", cliente_supabase=cliente)
    assert resumo["novos"] == 1
    assert resumo["atualizados"] == 1
    urls = [c["url"] for c in transporte.chamadas]
    assert any("rpc/rpc_salvar_produto" in u for u in urls)
    assert any("rpc/rpc_importar_estoque_lote" in u for u in urls)
