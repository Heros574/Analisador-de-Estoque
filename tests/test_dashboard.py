"""Testes de interface do painel (offscreen) e das interações dos gráficos.

Cobrem as regras pedidas: painel com exatamente onze indicadores, janelas de
detalhe consistentes com o valor do painel, tooltip do top 10 (nome completo +
quantidade) e modal da classificação ABC (apenas nomes).
"""
from __future__ import annotations

import os

# Plataforma offscreen: deve ser definida antes de criar o QApplication.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from gestao_estoque.services import estoque_service  # noqa: E402
from gestao_estoque.ui.contexto import Contexto  # noqa: E402

TITULOS = [
    "Produtos cadastrados",
    "Ocupação atual",
    "Ocupação projetada",
    "Pallets ocupados",
    "Pallets disponíveis",
    "Venda média / mês",
    "Estoque excedente",
    "Disponibilidade negativa",
    "Ocupação física",
    "Mais vendido (média/mês)",
    "Menos vendido (média/mês)",
]


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


def _nova_dashboard(qapp, conn):
    from gestao_estoque.ui.pages.dashboard import PaginaDashboard
    pag = PaginaDashboard(Contexto(conn=conn))
    pag.atualizar()
    pag.resize(1100, 720)
    pag.show()
    qapp.processEvents()
    return pag


@pytest.fixture()
def dashboard(qapp, conexao):
    pag = _nova_dashboard(qapp, conexao)
    yield pag
    pag.close()


# ---------------------------------------------------------------------------
# 1) O painel apresenta exatamente os onze indicadores
# ---------------------------------------------------------------------------

def test_painel_tem_onze_indicadores_na_ordem(dashboard):
    titulos = [i.titulo.text() for i in dashboard._na_ordem]
    assert titulos == [t.upper() for t in TITULOS]
    assert len(dashboard._na_ordem) == 11


def test_painel_nao_tem_cartao_de_alertas(dashboard):
    """O painel termina nos gráficos: a seção/cartão 'Alertas' foi removida."""
    from PySide6.QtWidgets import QLabel

    assert not hasattr(dashboard, "cartao_alertas")
    # Nenhum rótulo visível do painel exibe o título do antigo cartão.
    titulos = [lbl.text().strip().upper() for lbl in dashboard.findChildren(QLabel)]
    assert "ALERTAS" not in titulos


def test_todos_os_indicadores_sao_clicaveis_e_tem_unidade(dashboard):
    for ind in dashboard._na_ordem:
        assert ind._ao_clicar is not None, ind.titulo.text()
    # Os 9 primeiros cartões têm unidade numérica explícita.
    for ind in dashboard._na_ordem[:9]:
        assert ind.unidade.text().strip() != "", ind.titulo.text()
    # Os 2 cartões de destaque mostram o NOME do produto (sem unidade
    # numérica): o contexto ali vem da legenda ("x un./mês").
    for ind in dashboard._na_ordem[9:]:
        assert ind.unidade.text().strip() == "", ind.titulo.text()
        assert ind.legenda.text().strip() != "", ind.titulo.text()


# ---------------------------------------------------------------------------
# 2) Cada indicador abre detalhe consistente com o valor do painel
# ---------------------------------------------------------------------------

def test_detalhe_produtos_igual_ao_valor(dashboard, conexao):
    ind = estoque_service.indicadores_dashboard(conexao)
    janela = dashboard._detalhar("produtos")
    assert len(janela.especificacao.linhas) == ind.total_produtos
    assert janela.tabela.rowCount() == ind.total_produtos


def test_detalhe_contagens_coerentes(dashboard, conexao):
    ind = estoque_service.indicadores_dashboard(conexao)
    casos = {
        "negativa": ind.disponibilidade_negativa,
        "excedente": ind.com_excedente_demanda,
    }
    for chave, valor in casos.items():
        janela = dashboard._detalhar(chave)
        assert len(janela.especificacao.linhas) == valor, chave
        assert janela.tabela.rowCount() == valor, chave


def test_detalhe_ocupacao_e_pallets_por_posicao(dashboard, conexao):
    cons = estoque_service.consolidar_posicoes(conexao)
    assert len(dashboard._detalhar("ocupacao").especificacao.linhas) == len(cons)
    com_pallets = [c for c in cons if c.pallets_uso > 0]
    assert (len(dashboard._detalhar("pallets_ocupados").especificacao.linhas)
            == len(com_pallets))


def test_todas_as_chaves_de_detalhe_montam(dashboard):
    chaves = ["produtos", "ocupacao", "ocupacao_projetada", "pallets_ocupados",
              "pallets_disponiveis", "venda", "excedente", "negativa",
              "ocupacao_fisica", "mais_vendido", "menos_vendido"]
    for chave in chaves:
        janela = dashboard._detalhar(chave)
        assert janela.especificacao.cabecalhos, chave
        assert janela.especificacao.criterio, chave


def test_cartoes_de_destaque_mostram_nome_e_legenda(dashboard, conexao):
    """Os 2 cartões exibem o produto real (maior/menor venda) e a legenda."""
    from gestao_estoque.repositories import giro_repo, produto_repo
    from gestao_estoque.ui.pages.detalhe import nome_produto

    giros = list(giro_repo.mapa(conexao).values())
    assert giros, "sem dados de giro no banco de teste"
    produtos = {p.codigo: p for p in produto_repo.listar(conexao, limite=100000)}

    def candidatos(valor: float) -> set[str]:
        # Pode haver empate (vários produtos com a mesma venda média).
        return {nome_produto(produtos.get(g.codigo), g.codigo)
                for g in giros if g.venda_media_mes == valor}

    casos = (
        (dashboard.ind_mais_vendido, max(g.venda_media_mes for g in giros)),
        (dashboard.ind_menos_vendido, min(g.venda_media_mes for g in giros)),
    )
    for ind, venda in casos:
        texto = ind.valor.text().strip()
        assert texto, ind.titulo.text()
        assert texto != "—", ind.titulo.text()
        # O nome completo fica no tooltip do cartão e do valor.
        completo = ind.toolTip()
        assert completo, ind.titulo.text()
        assert completo == ind.valor.toolTip(), ind.titulo.text()
        assert completo in candidatos(venda), ind.titulo.text()
        # O valor visível é o nome completo ou truncado em 24 caracteres.
        esperado = completo if len(completo) <= 24 else completo[:23] + "…"
        assert texto == esperado, ind.titulo.text()
        assert "un./mês" in ind.legenda.text(), ind.titulo.text()
        assert ind.unidade.text().strip() == "", ind.titulo.text()


def test_detalhe_mais_e_menos_vendido_ordenados(dashboard, conexao):
    """A primeira linha do detalhe tem a maior/menor venda média (aba 'Giro')."""
    from gestao_estoque.repositories import giro_repo

    giros = list(giro_repo.mapa(conexao).values())
    assert giros, "sem dados de giro no banco de teste"
    maior = max(g.venda_media_mes for g in giros)
    menor = min(g.venda_media_mes for g in giros)

    mais = dashboard._detalhar("mais_vendido").especificacao
    menos = dashboard._detalhar("menos_vendido").especificacao
    assert mais.linhas and menos.linhas
    assert mais.linhas[0][2][1] == pytest.approx(maior)
    assert menos.linhas[0][2][1] == pytest.approx(menor)
    assert mais.valor != "—" and menos.valor != "—"


# ---------------------------------------------------------------------------
# 3) Tooltip do top 10 (nome completo + quantidade)
# ---------------------------------------------------------------------------

def test_tooltip_top10_mostra_nome_e_quantidade(qapp, dashboard):
    from matplotlib.backend_bases import MouseEvent
    from gestao_estoque.ui.widgets import fmt_num

    assert dashboard._top_barras, "sem barras no top 10"
    patch = dashboard._top_barras[-1]
    nome, valor = dashboard._top_info[-1]
    assert nome and nome != ""

    ax = dashboard.fig_top.axes[0]
    dashboard.canvas_top.draw()
    x, y = ax.transData.transform((valor / 2, patch.get_y() + patch.get_height() / 2))
    evento = MouseEvent("motion_notify_event", dashboard.canvas_top, x, y)
    dashboard._hover_top(evento)

    texto = dashboard._top_anot.get_text()
    assert dashboard._top_anot.get_visible()
    assert nome in texto
    assert fmt_num(valor, 2) in texto


def test_tooltip_top_some_ao_sair_da_barra(qapp, dashboard):
    from matplotlib.backend_bases import MouseEvent

    ax = dashboard.fig_top.axes[0]
    dashboard.canvas_top.draw()
    # Longe de qualquer barra (fora dos eixos).
    evento = MouseEvent("motion_notify_event", dashboard.canvas_top, 0, 0)
    dashboard._hover_top(evento)
    assert not dashboard._top_anot.get_visible()


# ---------------------------------------------------------------------------
# 4) Modal da classificação ABC (apenas nomes)
# ---------------------------------------------------------------------------

def test_clique_abc_abre_modal_com_apenas_nomes(qapp, dashboard, conexao):
    from matplotlib.backend_bases import MouseEvent
    from gestao_estoque.repositories import produto_repo

    classe, patch = dashboard._abc_barras[0]
    ax = dashboard.fig_abc.axes[0]
    dashboard.canvas_abc.draw()
    x, y = ax.transData.transform((patch.get_x() + patch.get_width() / 2,
                                   patch.get_height() / 2))
    evento = MouseEvent("button_press_event", dashboard.canvas_abc, x, y, button=1)
    dashboard._clique_abc(evento)

    modal = dashboard._abc_modal
    assert modal is not None
    assert modal.categoria == classe
    # Uma única coluna, com nomes de produtos.
    assert modal.tabela.columnCount() == 1
    assert modal.tabela.rowCount() == len(modal.nomes)

    # Os nomes conferem com a classificação ABC calculada pelo sistema.
    abc = estoque_service.classificacao_abc_por_produto(conexao)
    produtos = {p.codigo: p for p in produto_repo.listar(conexao, limite=100000)}
    esperado = sorted(
        (produtos[c].descricao if produtos.get(c) and produtos[c].descricao else c)
        for c, (_p, _a, cls) in abc.items() if cls == classe)
    assert modal.nomes == esperado


def test_modal_categoria_vazia_trata_sem_dados(qapp):
    from gestao_estoque.ui.pages.detalhe import JanelaCategoriaABC
    modal = JanelaCategoriaABC("C", [])
    assert modal.tabela.isHidden()
    assert modal.tabela.rowCount() == 0


# ---------------------------------------------------------------------------
# 5) Estado sem dados
# ---------------------------------------------------------------------------

def test_painel_sem_dados_nao_quebra(qapp, conexao_vazia):
    from gestao_estoque.ui.pages.detalhe import especificacao
    pag = _nova_dashboard(qapp, conexao_vazia)
    assert len(pag._na_ordem) == 11
    for ind in pag._na_ordem:
        assert ind.valor.text()  # sempre exibe algo (0 / 0 % / —)
    # Os cartões de destaque também tratam a ausência de giro explicitamente.
    assert pag.ind_mais_vendido.valor.text() == "—"
    assert pag.ind_menos_vendido.valor.text() == "—"
    assert pag.ind_mais_vendido.legenda.text() == "Sem dados de giro"
    assert pag.ind_menos_vendido.legenda.text() == "Sem dados de giro"
    ctx = Contexto(conn=conexao_vazia)
    for chave in ["produtos", "ocupacao", "ocupacao_projetada", "pallets_ocupados",
                  "pallets_disponiveis", "venda", "excedente", "negativa",
                  "ocupacao_fisica", "mais_vendido", "menos_vendido"]:
        espec = especificacao(ctx, chave)
        assert espec.linhas == [], chave
    pag.close()
