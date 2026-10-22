"""Testes da importação do estoque virtual Sankhya (.xlsx e .csv)."""
from __future__ import annotations

import re
import zipfile
from datetime import datetime
from pathlib import Path

import openpyxl

from gestao_estoque import config
from gestao_estoque.importers import sankhya_reader
from gestao_estoque.repositories import config_repo, historico_repo, produto_repo
from gestao_estoque.services import import_service

HEADER = ["CODEMP", "CODPROD", "DESCRPROD", "CODPARC", "NOMEPARC",
          "DESC_U_LOC_ESTOQUE", "DESC_LOC_ESTOQUE", "ATIVO_LOC_ESTOQUE",
          "ESTOQUE", "RESERVADO", "CODVOL", "SITUACAO"]

LINHAS = [
    # mesmo produto em duas empresas -> soma
    [1, 780, "MONITOR AOC 23.8 PRETO", 0, "<SEM PARCEIRO>",
     "Consumo", "0 <SEM LOCAL>", "S", 10, "2,00000", "UN", ""],
    [2, 780, "MONITOR AOC 23.8 PRETO", 0, "<SEM PARCEIRO>",
     "Consumo", "0 <SEM LOCAL>", "S", 5, 0, "UN", ""],
    [1, 101, "TECLADO USB PRETO", 0, "<SEM PARCEIRO>",
     "Consumo", "0 <SEM LOCAL>", "S", 7, 1, "PC", ""],
    # estoque de outra empresa -> ignorado
    [1, 102, "MOUSE OPTICO", 0, "<SEM PARCEIRO>",
     "Consumo", "0 <SEM LOCAL>", "S", 3, 0, "UN",
     "Local de Estoque não pertence a empresa"],
    # sem descrição -> inválido
    [1, 103, "", 0, "<SEM PARCEIRO>",
     "Consumo", "0 <SEM LOCAL>", "S", 4, 0, "UN", ""],
]


def _gravar_xlsx(caminho: Path,
                 emissao: str = "Emissao: 13/10/2026 Usuario: 663 - HEROS PEREIRA") -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "EstoqueVirtual"
    ws.append(["Relatorio de Estoque Virtual"])
    ws.append([emissao])
    ws.append(HEADER)
    for linha in LINHAS:
        ws.append(linha)
    ws.append([])  # linha vazia
    wb.save(caminho)
    return caminho


def _gravar_csv(caminho: Path) -> Path:
    import csv
    with open(caminho, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["Relatorio de Estoque Virtual"])
        w.writerow(HEADER)
        for linha in LINHAS[:3]:
            w.writerow(linha)
    return caminho


def test_detecta_padrao_sankhya(tmp_path):
    xlsx = _gravar_xlsx(tmp_path / "virtual.xlsx")
    assert sankhya_reader.detectar(str(xlsx))


def test_analisar_e_aplicar_soma_por_produto(conexao_vazia, tmp_path):
    xlsx = _gravar_xlsx(tmp_path / "virtual.xlsx")
    previa = import_service.analisar(str(xlsx), conexao_vazia)
    assert previa.origem == "Sankhya"
    assert previa.valido, previa.problemas
    assert previa.total_produtos == 3  # 780, 101 e 103 (102 ignorado)
    assert set(previa.novos) == {"780", "101"}
    assert "103" in previa.invalidos  # sem descrição

    resumo = import_service.aplicar(previa, conexao_vazia, estrategia="atualizar")
    assert resumo["novos"] == 2  # 103 (sem descrição) não é importado

    p = produto_repo.obter(conexao_vazia, "780")
    assert p.estoque == 15  # 10 + 5 somados
    assert p.reservado == 2  # "2,00000" em PT-BR
    assert p.descricao == "MONITOR AOC 23.8 PRETO"
    assert p.empresa == "1"
    assert p.unidade == "UN"
    assert p.origem == "Sankhya"

    p101 = produto_repo.obter(conexao_vazia, "101")
    assert (p101.estoque, p101.reservado, p101.unidade) == (7, 1, "PC")

    assert produto_repo.obter(conexao_vazia, "102") is None  # SITUACAO ignorada
    assert produto_repo.obter(conexao_vazia, "103") is None  # sem descrição
    assert any("não pertence" in a for a in previa.avisos)


def test_csv_com_delimitador_ponto_virgula(conexao_vazia, tmp_path):
    csv_path = _gravar_csv(tmp_path / "virtual.csv")
    previa = import_service.analisar(str(csv_path), conexao_vazia)
    assert previa.origem == "Sankhya"
    assert previa.valido, previa.problemas
    resumo = import_service.aplicar(previa, conexao_vazia, estrategia="atualizar")
    assert resumo["novos"] == 2
    assert produto_repo.obter(conexao_vazia, "780").estoque == 15


def test_csv_sem_padrao_sankhya_e_rejeitado(conexao_vazia, tmp_path):
    csv_path = tmp_path / "outro.csv"
    csv_path.write_text("a;b;c\n1;2;3\n", encoding="utf-8")
    previa = import_service.analisar(str(csv_path), conexao_vazia)
    assert not previa.valido
    assert previa.problemas


def _gravar_xls(caminho: Path) -> Path:
    """Gera um .xls BIFF (como a exportação real do Sankhya) via xlwt."""
    import pytest
    xlwt = pytest.importorskip("xlwt", reason="xlwt é dependência opcional só de teste")
    wb = xlwt.Workbook()
    ws = wb.add_sheet("new sheet")
    ws.write(0, 0, "arquivo")
    ws.write(1, 0, "Emissão:13/10/2026 10:47:55")
    for c, h in enumerate(HEADER):
        ws.write(2, c, h)
    for r, linha in enumerate(LINHAS, start=3):
        for c, valor in enumerate(linha):
            ws.write(r, c, valor)
    wb.save(str(caminho))
    return caminho


def test_xls_biff_com_layout_real(conexao_vazia, tmp_path):
    xls = _gravar_xls(tmp_path / "virtual.xls")
    assert sankhya_reader.detectar(str(xls))
    previa = import_service.analisar(str(xls), conexao_vazia)
    assert previa.origem == "Sankhya"
    assert previa.valido, previa.problemas
    resumo = import_service.aplicar(previa, conexao_vazia, estrategia="atualizar")
    assert resumo["novos"] == 2  # 103 (sem descrição) não é importado
    p = produto_repo.obter(conexao_vazia, "780")
    assert (p.estoque, p.reservado, p.unidade) == (15, 2, "UN")
    assert produto_repo.obter(conexao_vazia, "102") is None


def test_planilha_padrao_continua_excel(conexao_vazia, excel_path):
    previa = import_service.analisar(str(excel_path), conexao_vazia)
    assert previa.origem == "Excel"


# ---------------------------------------------------------------------------
# P1 — relatório do ERP com <dimension ref="A1"/> (dimensão incorreta)
# ---------------------------------------------------------------------------


def _quebrar_dimensao(caminho: Path) -> Path:
    """Reescreve o .xlsx com ``<dimension ref="A1"/>``, como o ERP exporta."""
    destino = caminho.with_name(caminho.stem + "_dim_quebrada.xlsx")
    with zipfile.ZipFile(caminho) as zin, \
            zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            dados = zin.read(item.filename)
            if item.filename.startswith("xl/worksheets/sheet"):
                dados = re.sub(rb'<dimension ref="[^"]*"/>', b'<dimension ref="A1"/>', dados)
            zout.writestr(item, dados)
    return destino


def test_detecta_xlsx_com_dimensao_quebrada_do_erp(tmp_path):
    """O <dimension ref="A1"/> do ERP não pode esconder o cabeçalho."""
    xlsx = _quebrar_dimensao(_gravar_xlsx(tmp_path / "virtual.xlsx"))
    assert sankhya_reader.detectar(str(xlsx))


def test_importa_xlsx_com_dimensao_quebrada_do_erp(conexao_vazia, tmp_path):
    xlsx = _quebrar_dimensao(_gravar_xlsx(tmp_path / "virtual.xlsx"))
    previa = import_service.analisar(str(xlsx), conexao_vazia)
    assert previa.origem == "Sankhya"
    assert previa.valido, previa.problemas
    resumo = import_service.aplicar(previa, conexao_vazia, estrategia="atualizar")
    assert resumo["novos"] == 2


# ---------------------------------------------------------------------------
# P1 — vintage (data/hora de emissão do extrato)
# ---------------------------------------------------------------------------


def test_extrai_data_de_emissao_do_relatorio(conexao_vazia, tmp_path):
    xlsx = _gravar_xlsx(tmp_path / "virtual.xlsx")
    previa = import_service.analisar(str(xlsx), conexao_vazia)
    assert previa.data_emissao == datetime(2026, 10, 13, 0, 0)


def test_extrai_data_de_emissao_com_hora(conexao_vazia, tmp_path):
    xlsx = _gravar_xlsx(tmp_path / "virtual.xlsx",
                        emissao="Emissão:20/10/2026 11:42:16")
    previa = import_service.analisar(str(xlsx), conexao_vazia)
    assert previa.data_emissao == datetime(2026, 10, 20, 11, 42, 16)


def test_vintage_e_registrado_no_historico_e_na_configuracao(conexao_vazia, tmp_path):
    xlsx = _gravar_xlsx(tmp_path / "virtual.xlsx",
                        emissao="Emissão:20/10/2026 11:42:16")
    previa = import_service.analisar(str(xlsx), conexao_vazia)
    import_service.aplicar(previa, conexao_vazia, estrategia="atualizar")

    registro = historico_repo.ultima_importacao(conexao_vazia)
    assert registro["data_emissao"] == "2026-10-20T11:42"
    assert config_repo.obter(conexao_vazia, config.CHAVE_VINTAGE) == "2026-10-20T11:42"


def test_planilha_padrao_nao_tem_vintage(conexao_vazia, excel_path):
    previa = import_service.analisar(str(excel_path), conexao_vazia)
    assert previa.data_emissao is None
    import_service.aplicar(previa, conexao_vazia, estrategia="atualizar")
    assert config_repo.obter(conexao_vazia, config.CHAVE_VINTAGE) is None


def test_avisa_quando_o_extrato_e_mais_antigo_que_os_dados_atuais(conexao_vazia, tmp_path):
    novo = _gravar_xlsx(tmp_path / "novo.xlsx", emissao="Emissão:20/10/2026 11:42:16")
    previa_novo = import_service.analisar(str(novo), conexao_vazia)
    import_service.aplicar(previa_novo, conexao_vazia, estrategia="atualizar")

    velho = _gravar_xlsx(tmp_path / "velho.xlsx", emissao="Emissão:13/10/2026 10:47:55")
    previa_velho = import_service.analisar(str(velho), conexao_vazia)
    assert previa_velho.data_emissao == datetime(2026, 10, 13, 10, 47, 55)
    assert any("mais antigos" in aviso for aviso in previa_velho.avisos)


def test_nao_avisa_quando_o_extrato_e_mais_novo(conexao_vazia, tmp_path):
    velho = _gravar_xlsx(tmp_path / "velho.xlsx", emissao="Emissão:13/10/2026 10:47:55")
    previa_velho = import_service.analisar(str(velho), conexao_vazia)
    import_service.aplicar(previa_velho, conexao_vazia, estrategia="atualizar")

    novo = _gravar_xlsx(tmp_path / "novo.xlsx", emissao="Emissão:20/10/2026 11:42:16")
    previa_novo = import_service.analisar(str(novo), conexao_vazia)
    assert not any("mais antigos" in aviso for aviso in previa_novo.avisos)
