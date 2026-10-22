"""Regressões dos P0 corrigidos: caminho do golden, FATURADO e estoque vazio."""

from __future__ import annotations

from pathlib import Path

import openpyxl

from gestao_estoque import config
from gestao_estoque.domain.models import GiroProduto, Produto
from gestao_estoque.repositories import giro_repo, produto_repo
from gestao_estoque.services import bootstrap, estoque_service, import_service

GOLDEN_ESPERADO = "PLANILHA ATUALIZADA - COM ENTRADA DE PRODUTOS MANUAL _Original.xlsm"


# ---------------------------------------------------------------------------
# P0-A — o app (e os testes) apontam para o golden que existe
# ---------------------------------------------------------------------------


def test_nome_do_golden_unico_e_existente():
    assert config.EXCEL_PADRAO_NOMES == [GOLDEN_ESPERADO]
    amostras = Path(__file__).resolve().parents[1] / "data" / "samples"
    assert (amostras / GOLDEN_ESPERADO).exists()


def test_bootstrap_localiza_o_golden_atual():
    caminho = bootstrap.localizar_planilha()
    assert caminho and caminho.endswith(GOLDEN_ESPERADO)


# ---------------------------------------------------------------------------
# P0-B — a coluna FATURADO do relatório Sankhya vira produtos.faturado
# ---------------------------------------------------------------------------

HEADER = [
    "CODEMP",
    "CODPROD",
    "DESCRPROD",
    "ESTOQUE",
    "RESERVADO",
    "CODVOL",
    "DISPONIVEL",
    "FATURADO",
]

LINHAS = [
    [4, 500, "PRODUTO COM VENDA", 10, 0, "UN", 10, 250.5],
    [4, 501, "PRODUTO SEM SALDO", None, 0, "UN", 0, 0],
    [4, 502, "PRODUTO COM ZERO", 0, 0, "UN", 0, 0],
]


def _arquivo_sankhya(caminho: Path) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "new sheet"
    ws.append(["arquivo"])
    ws.append(["Emissão:20/10/2026 11:42:16", "Total de registros:3"])
    ws.append(HEADER)
    for linha in LINHAS:
        ws.append(linha)
    wb.save(caminho)
    return caminho


def test_faturado_importado_do_relatorio(conexao_vazia, tmp_path):
    caminho = _arquivo_sankhya(tmp_path / "faturados.xlsx")
    previa = import_service.analisar(str(caminho), conexao_vazia)
    assert previa.origem == "Sankhya", previa.problemas
    import_service.aplicar(previa, conexao_vazia, estrategia="atualizar")

    p = produto_repo.obter(conexao_vazia, "500")
    assert p.faturado == 250.5
    assert p.estoque == 10
    assert p.sem_saldo is False


def test_estoque_vazio_marcado_e_zero_explicito_nao(conexao_vazia, tmp_path):
    caminho = _arquivo_sankhya(tmp_path / "faturados.xlsx")
    previa = import_service.analisar(str(caminho), conexao_vazia)
    import_service.aplicar(previa, conexao_vazia, estrategia="atualizar")

    sem_saldo = produto_repo.obter(conexao_vazia, "501")
    assert sem_saldo.sem_saldo is True
    assert sem_saldo.estoque == 0.0

    zero = produto_repo.obter(conexao_vazia, "502")
    assert zero.sem_saldo is False, "zero explícito não é 'sem saldo'"
    assert zero.estoque == 0.0


# ---------------------------------------------------------------------------
# P0-C — regra do estoque vazio
# ---------------------------------------------------------------------------


def _produto(conexao, codigo, **kwargs) -> Produto:
    p = Produto(codigo=codigo, descricao=f"Produto {codigo}", **kwargs)
    produto_repo.upsert(conexao, p)
    conexao.commit()
    return p


def test_sem_saldo_sem_venda_fica_fora_das_contas(conexao_vazia):
    _produto(conexao_vazia, "SEM-SALDO", estoque=0.0, sem_saldo=True)
    _produto(conexao_vazia, "COM-SALDO", estoque=12.0)

    linhas = {l.codigo: l for l in estoque_service.calcular_reposicao(conexao_vazia)}
    assert linhas["SEM-SALDO"].fora_das_contas is True
    assert linhas["COM-SALDO"].fora_das_contas is False

    contadas = estoque_service.calcular_reposicao(conexao_vazia, incluir_sem_saldo=False)
    assert "SEM-SALDO" not in {l.codigo for l in contadas}
    assert "COM-SALDO" in {l.codigo for l in contadas}

    ind = estoque_service.indicadores_dashboard(conexao_vazia)
    assert ind.total_produtos == 1
    assert ind.com_estoque == 1


def test_sem_saldo_com_venda_continua_nas_contas(conexao_vazia):
    _produto(conexao_vazia, "VENDIDO", estoque=0.0, sem_saldo=True, faturado=12.0)

    linhas = {l.codigo: l for l in estoque_service.calcular_reposicao(conexao_vazia)}
    assert linhas["VENDIDO"].fora_das_contas is False
    assert estoque_service.indicadores_dashboard(conexao_vazia).total_produtos == 1


def test_sem_saldo_com_giro_continua_nas_contas(conexao_vazia):
    _produto(conexao_vazia, "COM-GIRO", estoque=0.0, sem_saldo=True)
    giro_repo.upsert(conexao_vazia, GiroProduto("COM-GIRO", 30, 5.0))
    conexao_vazia.commit()

    linhas = {l.codigo: l for l in estoque_service.calcular_reposicao(conexao_vazia)}
    assert linhas["COM-GIRO"].fora_das_contas is False
    assert estoque_service.indicadores_dashboard(conexao_vazia).total_produtos == 1


def test_golden_marca_o_estoque_vazio(conexao):
    produtos = produto_repo.listar(conexao, limite=100000)
    sem_saldo = [p for p in produtos if p.sem_saldo]
    assert sem_saldo, "a planilha tem produtos sem saldo no galpão"
    assert all(p.estoque == 0 for p in sem_saldo)

    com_estoque = [p for p in produtos if p.estoque > 0]
    assert com_estoque
    assert all(not p.sem_saldo for p in com_estoque)


def test_indicadores_desconsideram_os_que_estao_fora_das_contas(conexao):
    ind = estoque_service.indicadores_dashboard(conexao)
    linhas = estoque_service.calcular_reposicao(conexao)
    fora = [l for l in linhas if l.fora_das_contas]
    assert fora, "a planilha tem produtos fora das contas"

    assert ind.total_produtos == produto_repo.contar(conexao) - len(fora)
    assert (
        len(estoque_service.produtos_que_entram_nas_contas(conexao))
        == ind.total_produtos
    )
