"""Testes da limpeza total das importações (com backup automático)."""
from __future__ import annotations

from pathlib import Path

import openpyxl

from gestao_estoque.domain.models import GiroProduto, PosicaoEstoque
from gestao_estoque.repositories import (
    giro_repo, historico_repo, posicao_repo, produto_repo,
)
from gestao_estoque.services import import_service


def _sankhya_minimo(caminho: Path) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Relatorio de Estoque Virtual"])
    ws.append(["CODEMP", "CODPROD", "DESCRPROD", "ESTOQUE", "RESERVADO", "CODVOL"])
    ws.append([4, 1, "PRODUTO A", 10, 2, "UN"])
    ws.append([4, 2, "PRODUTO B", 5, 0, "CX"])
    wb.save(caminho)
    return caminho


def test_apagar_tudo_limpa_e_garante_backup(conexao_vazia, tmp_path):
    previa = import_service.analisar(str(_sankhya_minimo(tmp_path / "v.xlsx")), conexao_vazia)
    assert previa.valido
    import_service.aplicar(previa, conexao_vazia, estrategia="atualizar")
    # dados auxiliares vinculados aos produtos importados
    posicao_repo.upsert(conexao_vazia, PosicaoEstoque(
        id=None, codigo="1", und="UN", capacidade=100, laco=10, altura=2))
    giro_repo.upsert(conexao_vazia, GiroProduto("1", 30, 50))
    assert produto_repo.contar(conexao_vazia) == 2
    assert len(historico_repo.listar_importacoes(conexao_vazia)) == 1

    contagens = import_service.apagar_todas_importacoes(conexao_vazia, usuario="teste")

    assert contagens["produtos"] == 2
    assert produto_repo.contar(conexao_vazia) == 0
    assert posicao_repo.listar(conexao_vazia) == []
    assert giro_repo.mapa(conexao_vazia) == {}
    assert historico_repo.listar_importacoes(conexao_vazia) == []
    assert Path(contagens["backup"]).exists()
    logs = conexao_vazia.execute(
        "SELECT mensagem FROM log_operacoes WHERE nivel = 'ALERTA'").fetchall()
    assert any("apagadas" in (r[0] or "") for r in logs)


def test_apagar_tudo_em_banco_vazio_nao_falha(conexao_vazia):
    contagens = import_service.apagar_todas_importacoes(conexao_vazia)
    assert contagens["produtos"] == 0
    assert Path(contagens["backup"]).exists()
