"""Fallback de VLOOKUP quando o arquivo não traz valores cacheados de fórmulas.

Arquivos (re)gerados via openpyxl — como a cópia com endereçamento — chegam ao
leitor com as células de fórmula em None (modo data_only). Nesses casos o
leitor refaz o VLOOKUP em Python sobre a aba Entrada.
"""
from __future__ import annotations

from pathlib import Path

import openpyxl

from gestao_estoque.repositories import giro_repo
from gestao_estoque.services import import_service


def _planilha_sem_cache(caminho: Path) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Entrada de Produtos"
    ws.append(["arquivo"])
    ws.append(["Emissão:x", "Total de registros:2", "Usuário:y"])
    ws.append(["Cód. Emp.", "Empresa", "Cód. Prod.", "Produto", "Estoque",
               "ESTQFABALMGAL", "RESERVADO_OC", "RESERVADO", "Produzir",
               "Disponível", "FATURADO", "RESERVFABALMGAL"])
    ws.append([4, "VAN", 1, "PRODUTO A", 10, 0, 0, 1, 0, 9, 120, 0])
    ws.append([4, "VAN", 2, "PRODUTO B", 5, 0, 0, 0, 0, 5, 60, 0])

    wc = wb.create_sheet("Controle de Reposição")
    wc.append(["Código Produto", "Descrição", "Und", "Rua ", "Nivel", "Posiçao",
               "Capacidade", "Laço", "Altura"])
    wc.append([1, "=VLOOKUP(A2,'Entrada de Produtos'!$C$3:$D$1000,2,FALSE)",
                "UN", 1, 0, 7, 50, 5, 4])
    wc.append([2, "=VLOOKUP(A3,'Entrada de Produtos'!$C$3:$D$1000,2,FALSE)",
                "CX", 1, 0, 8, 60, 6, 5])

    wg = wb.create_sheet("Giro")
    wg.append(["Código Produto", "Descrição", "Dias estoque", "Estoque / dia",
               "Venda média/mês"])
    wg.append([1, "=VLOOKUP(A2,'Entrada de Produtos'!$C$3:$D$1000,2,FALSE)",
                20, "=E2/30",
                "=IFERROR(VLOOKUP(A2,'Entrada de Produtos'!$C$3:$K$1000,9,FALSE),0)"])
    wg.append([2, "=VLOOKUP(A3,'Entrada de Produtos'!$C$3:$D$1000,2,FALSE)",
                10, "=E3/30",
                "=IFERROR(VLOOKUP(A3,'Entrada de Produtos'!$C$3:$K$1000,9,FALSE),0)"])
    wb.save(caminho)
    # garante: openpyxl não gravou cache (simula arquivo sem passagem pelo Excel)
    wb2 = openpyxl.load_workbook(caminho, data_only=True)
    assert wb2["Giro"].cell(2, 5).value is None
    return caminho


def test_fallback_resolve_venda_e_descricao(conexao_vazia, tmp_path):
    xlsx = _planilha_sem_cache(tmp_path / "sem_cache.xlsx")
    previa = import_service.analisar(str(xlsx), conexao_vazia)
    assert previa.valido, previa.problemas
    import_service.aplicar(previa, conexao_vazia, estrategia="atualizar")
    mapa = giro_repo.mapa(conexao_vazia)
    assert mapa["1"].venda_media_mes == 120  # veio do FATURADO da Entrada
    assert mapa["2"].venda_media_mes == 60
    # descrições via fallback alimentam os produtos auxiliares
    pos = {p["codigo"]: p for p in previa._leitura.posicoes}
    assert pos["1"]["descricao"] == "PRODUTO A"
