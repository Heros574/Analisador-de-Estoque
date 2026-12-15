"""Testes de importação de planilhas de Produtos Faturados (.xls/.xlsx e payload Supabase)."""
from __future__ import annotations

import sqlite3
from unittest.mock import MagicMock

import pytest

from gestao_estoque.database.schema import inicializar
from gestao_estoque.importers import faturamento_reader
from gestao_estoque.services import import_service


def _conn_memoria() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    inicializar(conn)
    return conn


def test_ler_matriz_faturamento_sankhya_sem_coluna_mes_e_data_serial():
    """Exportação Sankhya sem coluna Mês e com data serial numérica (.xls)."""
    linhas = [
        ("arquivo",),
        ("Emissão:08/12/2026 16:25:18", "Total de registros:2"),
        (
            "Código Emp.", "Empresa", "Nro Unico", "Nro Nota", "Data",
            "Código Parc.", "Parceiro", "Código TOP", "Tipo de Operação",
            "Ordem Carga", "Grupo", "Código Grupo", "Sequencia",
            "Código Prod.", "Produto", "Volume", "Quantidade",
            "Vlr. Total C/ Imposto", "Vlr. IPI", "Vlr. ICMS", "Vlr. ST",
            "Vlr. Total S/ Imposto", "Triangular",
        ),
        (
            4.0, "VAN DISTRIBUIDORA", 2351003.0, 59111.0, 46330.0,
            30006440.0, "CEMA CENTRAL MINEIRA ATACADISTA LTDA", 3200.0, "VENDA",
            12564584.0, "PEDRA PERFUMADA", 204014191.0, 1.0,
            20231.0, "ODD PEDRA PERFUMADA LAVANDA 24X1", "CX", 2.0,
            182.72, 0.0, 0.0, 0.0, 182.72, "",
        ),
    ]
    res = faturamento_reader.ler_matriz(linhas, aba="new sheet", arquivo_origem="fat.xls")
    assert res.detectado is True
    assert res.total_linhas == 1
    reg = res.registros[0]
    assert reg.data_faturamento == "2026-11-04"
    assert reg.mes_rotulo == "NOV"
    assert reg.codigo_produto == "20231"
    assert reg.unidade_volume == "CX"
    assert reg.codigo_parceiro == "30006440"
    assert reg.parceiro == "CEMA CENTRAL MINEIRA ATACADISTA LTDA"
    assert reg.codigo_grupo == "204014191"
    assert reg.grupo == "PEDRA PERFUMADA"
    assert reg.periodo_valido_2026 is True


def test_analisar_xls_faturamento_auto_e_explicito(tmp_path, monkeypatch):
    """Arquivo .xls de faturamento deve ser aceito em 'auto' e 'faturamento', e rejeitado em 'estoque'."""
    arq = tmp_path / "faturados_nov.xls"
    arq.write_bytes(b"fake xls")

    linhas = [
        (
            "Código Emp.", "Empresa", "Nro Unico", "Nro Nota", "Data",
            "Código Parc.", "Parceiro", "Código TOP", "Tipo de Operação",
            "Ordem Carga", "Grupo", "Código Grupo", "Sequencia",
            "Código Prod.", "Produto", "Volume", "Quantidade",
            "Vlr. Total C/ Imposto", "Vlr. IPI", "Vlr. ICMS", "Vlr. ST",
            "Vlr. Total S/ Imposto", "Triangular",
        ),
        (
            4.0, "VAN", 2351003.0, 59111.0, 46330.0,
            30006440.0, "CLIENTE NOVO LTDA", 3200.0, "VENDA",
            12564584.0, "GRUPO A", 12345.0, 1.0,
            20231.0, "PRODUTO TESTE", "CX", 5.0,
            500.0, 0.0, 0.0, 0.0, 500.0, "",
        ),
    ]
    esperado = faturamento_reader.ler_matriz(linhas, aba="new sheet", arquivo_origem=arq.name)
    monkeypatch.setattr(faturamento_reader, "ler_xls", lambda caminho, arquivo_origem="", importado_em="": esperado)

    conn = _conn_memoria()
    try:
        prev_auto = import_service.analisar(str(arq), conn, tipo_importacao="auto")
        assert prev_auto.valido is True
        assert prev_auto.origem == "Faturamento2026"
        assert prev_auto.total_faturamento == 1

        prev_fat = import_service.analisar(str(arq), conn, tipo_importacao="faturamento")
        assert prev_fat.valido is True
        assert prev_fat.origem == "Faturamento2026"

        prev_est = import_service.analisar(str(arq), conn, tipo_importacao="estoque")
        assert prev_est.valido is False
        assert any("Produtos faturados" in p for p in prev_est.problemas)
    finally:
        conn.close()


def test_aplicar_supabase_payload_faturamento_inclui_volume_e_nomes(tmp_path, monkeypatch):
    """Payload enviado para rpc_importar_execucao deve conter volume real, parceiro_nome e grupo_faturamento_nome."""
    arq = tmp_path / "fat.xls"
    arq.write_bytes(b"conteudo")

    linhas = [
        (
            "Código Emp.", "Empresa", "Nro Unico", "Nro Nota", "Data",
            "Código Parc.", "Parceiro", "Código TOP", "Tipo de Operação",
            "Ordem Carga", "Grupo", "Código Grupo", "Sequencia",
            "Código Prod.", "Produto", "Volume", "Quantidade",
            "Vlr. Total C/ Imposto", "Vlr. IPI", "Vlr. ICMS", "Vlr. ST",
            "Vlr. Total S/ Imposto", "Triangular",
        ),
        (
            4.0, "VAN", 2351003.0, 59111.0, 46330.0,
            30006440.0, "CEMA CENTRAL MINEIRA", 3200.0, "VENDA",
            12564584.0, "PEDRA PERFUMADA", 204014191.0, 1.0,
            20231.0, "ODD PEDRA", "CX", 2.0,
            182.72, 0.0, 0.0, 0.0, 182.72, "",
        ),
    ]
    leitura = faturamento_reader.ler_matriz(linhas, aba="new sheet", arquivo_origem=arq.name)
    previa = import_service.PreviaImportacao(
        arquivo=arq.name,
        caminho=str(arq),
        origem="Faturamento2026",
        total_faturamento=1,
        _leitura_faturamento=leitura,
    )

    capturado = {}

    class _FakeCliente:
        def selecionar_tudo(self, *args, **kwargs):
            return iter([])

        def selecionar(self, *args, **kwargs):
            return []

        def rpc(self, funcao, payload, *, timeout=None):
            capturado["funcao"] = funcao
            capturado["payload"] = payload
            capturado["timeout"] = timeout
            return {"ok": True, "novos": 1, "atualizados": 0, "mantidos": 0, "faturamento_inseridos": 1}

    resumo = import_service.aplicar(previa, None, cliente_supabase=_FakeCliente(), usuario="tester")
    assert resumo["faturamento_inseridos"] == 1
    assert capturado["funcao"] == "rpc_importar_execucao"
    assert capturado["timeout"] == 120.0
    fat_item = capturado["payload"]["p_faturamento"][0]
    assert fat_item["volume"] == "CX"
    assert fat_item["parceiro_id"] == 30006440
    assert fat_item["parceiro_nome"] == "CEMA CENTRAL MINEIRA"
    assert fat_item["grupo_faturamento_id"] == 204014191
    assert fat_item["grupo_faturamento_nome"] == "PEDRA PERFUMADA"
    assert fat_item["mes_origem"] == "NOV"
    assert fat_item["sequencia"] == 1
