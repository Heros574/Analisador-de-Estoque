"""Testes da leitura de planilhas e da consistência com a inserção manual.

Cobrem os pontos revisados no processo de leitura: normalização de números
(BR/US), campos vazios, datas em metadados, duplicidades, dados inválidos e
sentinelas de erro do Excel (``#N/A`` etc.).
"""
from __future__ import annotations

from pathlib import Path

import openpyxl

from gestao_estoque.importers import numeros
from gestao_estoque.repositories import produto_repo
from gestao_estoque.services import import_service

CAB_ENTRADA = ["Cód. Emp.", "Empresa", "Cód. Prod.", "Produto", "Estoque",
               "ESTQFABALMGAL", "RESERVADO_OC", "RESERVADO", "Produzir",
               "Disponível", "FATURADO", "RESERVFABALMGAL"]


# ---------------------------------------------------------------------------
# Normalização de números / texto (módulo compartilhado pelos importadores)
# ---------------------------------------------------------------------------

def test_parse_numero_formatos():
    assert numeros.parse_numero(None) is None
    assert numeros.parse_numero("") is None
    assert numeros.parse_numero("   ") is None
    assert numeros.parse_numero(5) == 5.0
    assert numeros.parse_numero(5.5) == 5.5
    assert numeros.parse_numero(True) == 1.0
    # decimais BR e US simples
    assert numeros.parse_numero("2,5") == 2.5
    assert numeros.parse_numero("2.5") == 2.5
    # milhar BR (ponto) + decimal (vírgula)
    assert numeros.parse_numero("1.234,56") == 1234.56
    # sufixo (unidade) é ignorado
    assert numeros.parse_numero("0,00 UN") == 0.0
    assert numeros.parse_numero("12 CX") == 12.0
    # negativo
    assert numeros.parse_numero("-3,5") == -3.5
    # texto não numérico / erro -> None
    assert numeros.parse_numero("abc") is None
    assert numeros.parse_numero("#N/A") is None
    assert numeros.parse_numero("#DIV/0!") is None


def test_limpar_texto_sentinelas_de_erro():
    assert numeros.limpar_texto(None) == ""
    assert numeros.limpar_texto("  PRODUTO ") == "PRODUTO"
    for sentinela in ("#N/A", "#REF!", "#DIV/0!", "#VALUE!", "#NAME?",
                      "#NULL!", "#NUM!"):
        assert numeros.limpar_texto(sentinela) == ""


def test_insercao_manual_usa_a_mesma_normalizacao_da_importacao():
    """O campo opcional digitado à mão deve interpretar números como a importação."""
    from gestao_estoque.ui.pages.produtos import _opcional

    for valor in ("", "  ", "12.5", "12,5", "1.234,56", "0", "abc", "10 CX"):
        assert _opcional(valor) == numeros.parse_numero(valor)


# ---------------------------------------------------------------------------
# Helpers de construção de planilhas
# ---------------------------------------------------------------------------

def _entrada(caminho: Path, linhas: list[list], meta: bool = True) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Entrada de Produtos"
    if meta:
        ws.append(["arquivo"])
        ws.append(["Emissão:31/03/2022 17:02:53", "Total de registros:0"])
    ws.append(CAB_ENTRADA)
    for linha in linhas:
        ws.append(linha)
    wb.save(caminho)
    return caminho


def _adicionar_controle(caminho: Path, linhas: list[list]) -> None:
    wb = openpyxl.load_workbook(caminho)
    ws = wb.create_sheet("Controle de Reposição")
    ws.append(["Código Produto", "Descrição", "Und", "Rua", "Nivel",
               "Posiçao", "Capacidade", "Laço", "Altura"])
    for linha in linhas:
        ws.append(linha)
    wb.save(caminho)


# ---------------------------------------------------------------------------
# Leitura da planilha padrão
# ---------------------------------------------------------------------------

def test_numeros_em_texto_sao_lidos(tmp_path, conexao_vazia):
    caminho = _entrada(tmp_path / "n.xlsx", [
        ["", "EMP", 5001, "PRODUTO TEXTO", "1.234,56"],
        ["", "EMP", 5002, "PRODUTO VIRGULA", "2,5"],
    ])
    previa = import_service.analisar(str(caminho), conexao_vazia)
    import_service.aplicar(previa, conexao_vazia, estrategia="atualizar")
    assert produto_repo.obter(conexao_vazia, "5001").estoque == 1234.56
    assert produto_repo.obter(conexao_vazia, "5002").estoque == 2.5


def test_campos_vazios_viram_zero(tmp_path, conexao_vazia):
    caminho = _entrada(tmp_path / "v.xlsx", [
        ["", "EMP", 5100, "PRODUTO VAZIO", None, None, None, None],
    ])
    previa = import_service.analisar(str(caminho), conexao_vazia)
    import_service.aplicar(previa, conexao_vazia, estrategia="atualizar")
    p = produto_repo.obter(conexao_vazia, "5100")
    assert p.estoque == 0.0
    assert p.reservado == 0.0
    assert p.disponivel == 0.0


def test_cabecalho_ignora_linhas_de_metadados_com_data(tmp_path, conexao_vazia):
    # A linha 2 traz uma data ("Emissão:31/03/2022..."), que não é um dado de
    # produto: o cabeçalho real está na linha 3 e a leitura começa depois dele.
    caminho = _entrada(tmp_path / "meta.xlsx",
                       [["", "EMP", 5200, "PRODUTO DATA", 9]], meta=True)
    previa = import_service.analisar(str(caminho), conexao_vazia)
    import_service.aplicar(previa, conexao_vazia, estrategia="atualizar")
    p = produto_repo.obter(conexao_vazia, "5200")
    assert p.estoque == 9
    assert p.descricao == "PRODUTO DATA"


def test_codigo_duplicado_primeira_ocorrencia_vence(tmp_path, conexao_vazia):
    caminho = _entrada(tmp_path / "d.xlsx", [
        ["", "EMP", 5300, "PRODUTO ORIGINAL", 10],
        ["", "EMP", 5300, "PRODUTO DUPLICADO", 99],
    ])
    previa = import_service.analisar(str(caminho), conexao_vazia)
    assert "5300" in previa.duplicados
    import_service.aplicar(previa, conexao_vazia, estrategia="atualizar")
    p = produto_repo.obter(conexao_vazia, "5300")
    # a primeira linha do código é a que prevalece
    assert p.descricao == "PRODUTO ORIGINAL"
    assert p.estoque == 10


def test_linha_sem_descricao_nao_e_importada(tmp_path, conexao_vazia):
    caminho = _entrada(tmp_path / "i.xlsx", [
        ["", "EMP", 5400, None, 5],
        ["", "EMP", 5401, "PRODUTO OK", 7],
    ])
    previa = import_service.analisar(str(caminho), conexao_vazia)
    assert "5400" in previa.invalidos
    assert "5401" in previa.novos
    resumo = import_service.aplicar(previa, conexao_vazia, estrategia="atualizar")
    assert resumo["novos"] == 1
    assert produto_repo.obter(conexao_vazia, "5400") is None
    assert produto_repo.obter(conexao_vazia, "5401").descricao == "PRODUTO OK"


# ---------------------------------------------------------------------------
# Consistência com as abas auxiliares e sentinelas de erro
# ---------------------------------------------------------------------------

def test_descricao_recuperada_de_aba_auxiliar(tmp_path, conexao_vazia):
    caminho = _entrada(tmp_path / "r.xlsx", [
        ["", "EMP", 5500, None, 3],  # sem descrição na Entrada
    ])
    _adicionar_controle(caminho, [[5500, "DESCRICAO VIA CONTROLE", "UN"]])
    previa = import_service.analisar(str(caminho), conexao_vazia)
    # descrição recuperável => não é inválida
    assert "5500" not in previa.invalidos
    import_service.aplicar(previa, conexao_vazia, estrategia="atualizar")
    p = produto_repo.obter(conexao_vazia, "5500")
    assert p is not None
    assert p.descricao == "DESCRICAO VIA CONTROLE"


def test_produto_so_em_aba_auxiliar_e_criado(tmp_path, conexao_vazia):
    # "aux.xlsx" é nome de dispositivo reservado no Windows; use um nome comum.
    caminho = _entrada(tmp_path / "aba_auxiliar.xlsx", [
        ["", "EMP", 5600, "PRODUTO BASE", 1],
    ])
    _adicionar_controle(caminho, [[5601, "PRODUTO AUXILIAR", "UN"]])
    previa = import_service.analisar(str(caminho), conexao_vazia)
    assert "5601" in previa.novos
    import_service.aplicar(previa, conexao_vazia, estrategia="atualizar")
    assert produto_repo.obter(conexao_vazia, "5601").descricao == "PRODUTO AUXILIAR"


def test_sentinela_de_erro_nao_vira_descricao(tmp_path, conexao_vazia):
    # Código só na aba auxiliar, com descrição "#N/A" (VLOOKUP quebrado):
    # não há descrição real, então o produto não deve ser criado.
    caminho = _entrada(tmp_path / "err.xlsx", [
        ["", "EMP", 5700, "PRODUTO BASE", 1],
    ])
    _adicionar_controle(caminho, [[5701, "#N/A", "UN"]])
    previa = import_service.analisar(str(caminho), conexao_vazia)
    assert "5701" not in previa.novos
    import_service.aplicar(previa, conexao_vazia, estrategia="atualizar")
    assert produto_repo.obter(conexao_vazia, "5701") is None


def test_descricao_de_erro_na_entrada_e_invalida(tmp_path, conexao_vazia):
    caminho = _entrada(tmp_path / "err2.xlsx", [
        ["", "EMP", 5800, "#REF!", 5],
        ["", "EMP", 5801, "PRODUTO OK", 2],
    ])
    previa = import_service.analisar(str(caminho), conexao_vazia)
    assert "5800" in previa.invalidos
    import_service.aplicar(previa, conexao_vazia, estrategia="atualizar")
    assert produto_repo.obter(conexao_vazia, "5800") is None
