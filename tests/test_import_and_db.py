"""Testes de importação, persistência e integridade do banco."""
import os
from pathlib import Path

import openpyxl
import pytest

from gestao_estoque.database import schema
from gestao_estoque.database.connection import connect
from gestao_estoque.domain.models import Produto
from gestao_estoque.repositories import produto_repo
from gestao_estoque.services import import_service


def test_importacao_planilha_valida(excel_path, conexao_vazia):
    previa = import_service.analisar(str(excel_path), conexao_vazia)
    assert previa.problemas == [], previa.problemas
    assert previa.total_produtos > 700
    assert previa.total_posicoes > 280
    assert previa.total_normas > 250
    assert previa.total_giros > 250
    assert previa.novos, "deveria haver produtos novos"
    resumo = import_service.aplicar(previa, conexao_vazia, estrategia="atualizar")
    assert resumo["novos"] > 700
    assert produto_repo.contar(conexao_vazia) > 700


def test_arquivo_invalido(tmp_path, conexao_vazia):
    ruim = tmp_path / "arquivo.txt"
    ruim.write_text("não é excel", encoding="utf-8")
    previa = import_service.analisar(str(ruim), conexao_vazia)
    assert previa.problemas
    assert not previa.valido

    inexistente = tmp_path / "nao_existe.xlsx"
    previa2 = import_service.analisar(str(inexistente), conexao_vazia)
    assert previa2.problemas


def _wb_minimo() -> openpyxl.Workbook:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Entrada de Produtos"
    # Cabeçalho na 3ª linha, com o código do produto na coluna C (como no real)
    ws["A3"] = "Cód. Emp."
    ws["B3"] = "Empresa"
    ws["C3"] = "Cód. Prod."
    ws["D3"] = "Produto"
    ws["E3"] = "Estoque"
    # códigos duplicados + um sem descrição (inválido)
    ws.append([4, "EMP", 2100, "PRODUTO A", 10])
    ws.append([4, "EMP", 2100, "PRODUTO A DUPLICADO", 12])
    ws.append([4, "EMP", 2200, None, 5])
    ws.append([4, "EMP", 2300, "PRODUTO C", 7])
    return wb


def test_deteccao_duplicados_e_invalidos(tmp_path, conexao_vazia):
    caminho = tmp_path / "mini.xlsx"
    _wb_minimo().save(caminho)
    previa = import_service.analisar(str(caminho), conexao_vazia)
    assert "2100" in previa.duplicados
    assert "2200" in previa.invalidos
    assert "2300" in previa.novos


def test_rollback_em_erro_critico(tmp_path, conexao_vazia, monkeypatch):
    caminho = tmp_path / "mini.xlsx"
    _wb_minimo().save(caminho)
    previa = import_service.analisar(str(caminho), conexao_vazia)

    contador = {"n": 0}
    original = produto_repo.upsert

    def upsert_com_falha(conn, p, marcar_manual=()):
        contador["n"] += 1
        if contador["n"] >= 2:
            raise RuntimeError("falha simulada")
        return original(conn, p, marcar_manual)

    monkeypatch.setattr(import_service.produto_repo, "upsert", upsert_com_falha)
    with pytest.raises(RuntimeError):
        import_service.aplicar(previa, conexao_vazia)
    # rollback: nada foi persistido
    assert produto_repo.contar(conexao_vazia) == 0


def test_criar_editar_e_persistir(tmp_path, conexao):
    produto_repo.upsert(conexao, Produto(codigo="TESTE1", descricao="Produto Teste",
                                         estoque=10, disponivel=4))
    conexao.commit()
    p = produto_repo.obter(conexao, "TESTE1")
    assert p is not None and p.descricao == "Produto Teste"

    # edição manual: valor + marcação de campo manual
    p.estoque = 25
    produto_repo.upsert(conexao, p, marcar_manual=["estoque"])
    conexao.commit()

    db = tmp_path / "estoque.db"  # não é o caminho; usamos o próprio arquivo da conexão
    # reabrir a partir do arquivo real da fixture
    caminho = Path(conexao.execute("PRAGMA database_list").fetchone()[2])
    conexao.close()
    conn2 = connect(caminho)
    p2 = produto_repo.obter(conn2, "TESTE1")
    assert p2.estoque == 25
    assert p2.marcado_manual("estoque")
    conn2.close()


def test_importacao_preserva_manual(excel_path, conexao):
    # Marca um campo como manual e reimporta com estratégia padrão.
    alvo = "32902"
    p = produto_repo.obter(conexao, alvo)
    if p is None:
        pytest.skip("produto alvo ausente")
    p.estoque = 99999
    produto_repo.upsert(conexao, p, marcar_manual=["estoque"])
    conexao.commit()

    previa = import_service.analisar(str(excel_path), conexao)
    import_service.aplicar(previa, conexao, estrategia="preservar_manual")
    p2 = produto_repo.obter(conexao, alvo)
    assert p2.estoque == 99999, "campo manual não deveria ser sobrescrito"
    assert p2.marcado_manual("estoque")


def test_duplicidade_de_codigo_no_banco(conexao):
    # upsert idempotente: não deve criar duplicados
    produto_repo.upsert(conexao, Produto(codigo="ZZ1", descricao="A"))
    produto_repo.upsert(conexao, Produto(codigo="ZZ1", descricao="B"))
    conexao.commit()
    n = conexao.execute("SELECT COUNT(*) FROM produtos WHERE codigo='ZZ1'").fetchone()[0]
    assert n == 1
    assert produto_repo.obter(conexao, "ZZ1").descricao == "B"
