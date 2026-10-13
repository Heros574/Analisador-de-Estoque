"""Testes de exportação de relatórios e backup."""
import os
from pathlib import Path

import openpyxl

from gestao_estoque.exports import export_service
from gestao_estoque.services import backup_service, estoque_service
from gestao_estoque.repositories import produto_repo


def test_exportar_reposicao_xlsx_e_csv(conexao, tmp_path):
    linhas = estoque_service.calcular_reposicao(conexao)
    cab, dados = export_service.linhas_reposicao(linhas)

    xlsx = tmp_path / "reposicao.xlsx"
    export_service.exportar_tabela(str(xlsx), "Reposição", cab, dados)
    assert xlsx.exists() and xlsx.stat().st_size > 0
    wb = openpyxl.load_workbook(xlsx)
    ws = wb.active
    assert ws.cell(row=3, column=1).value == "Código"

    csv = tmp_path / "reposicao.csv"
    export_service.exportar_tabela(str(csv), "Reposição", cab, dados)
    conteudo = csv.read_text(encoding="utf-8-sig")
    assert "Código" in conteudo
    assert len(conteudo.splitlines()) >= 4


def test_exportar_produtos_e_consolidado(conexao, tmp_path):
    cab, dados = export_service.linhas_produtos(produto_repo.listar(conexao, limite=50))
    p = tmp_path / "produtos.xlsx"
    export_service.exportar_tabela(str(p), "Produtos", cab, dados)
    assert p.exists()

    cons = estoque_service.consolidar_posicoes(conexao)
    cab2, dados2 = export_service.linhas_consolidado(cons)
    p2 = tmp_path / "posicoes.csv"
    export_service.exportar_tabela(str(p2), "Posições", cab2, dados2)
    assert p2.exists()


def test_backup_do_banco(conexao, tmp_path):
    destino = tmp_path / "backups"
    arq = backup_service.criar_backup(conexao, destino)
    assert arq.exists() and arq.stat().st_size > 0
    lista = backup_service.listar_backups(destino)
    assert arq in lista
