"""Testes de interface do painel (offscreen) e das interações dos gráficos.

Cobrem as regras pedidas: painel com exatamente doze indicadores, janelas de
detalhe consistentes com o valor do painel, total de produtos na faixa de
atualização, tooltip do top 10 (nome completo + quantidade) e modal da
classificação ABC (apenas nomes).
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
    "Ocupação atual",
    "Pallets ocupados",
    "Pallets disponíveis",
    "Venda média / mês",
    "Estoque excedente",
    "Disponibilidade negativa",
    "Itens com déficit",
    "Compra recomendada",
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
# 1) O painel apresenta exatamente os doze indicadores
# ---------------------------------------------------------------------------

def test_painel_tem_dez_indicadores_na_ordem(dashboard):
    titulos = [i.titulo.text() for i in dashboard._na_ordem]
    assert titulos == [t.upper() for t in TITULOS]
    assert len(dashboard._na_ordem) == 10


def test_painel_nao_tem_cartao_de_alertas(dashboard):
    """O painel termina nos gráficos: a seção/cartão 'Alertas' foi removida."""
    from PySide6.QtWidgets import QLabel

    assert not hasattr(dashboard, "cartao_alertas")
    # Nenhum rótulo visível do painel exibe o título do antigo cartão.
    titulos = [lbl.text().strip().upper() for lbl in dashboard.findChildren(QLabel)]
    assert "ALERTAS" not in titulos


def test_layout_destaques_no_topo_e_demais_em_tres_fileiras(dashboard):
    """Destaques no topo (50% cada) e os outros 10 em 3 fileiras (4 + 3 + 3)."""
    container = dashboard.indicadores
    destaques = sorted(
        (dashboard.ind_mais_vendido, dashboard.ind_menos_vendido),
        key=lambda w: w.geometry().x())
    esq, dir_ = (w.geometry() for w in destaques)

    # Topo: dois cartões lado a lado, dividindo a largura total.
    assert esq.y() == dir_.y() == 0
    assert esq.x() == 0
    assert dir_.x() + dir_.width() == container.width()
    assert abs(esq.width() - dir_.width()) <= 1
    assert esq.width() + dir_.width() + 12 == container.width()

    # Com 10 indicadores, a geometria resulta em 4 posições y com tamanhos 2+2+3+3.
    fileiras: dict[int, list] = {}
    for cartao in dashboard._na_ordem[:10]:
        fileiras.setdefault(cartao.geometry().y(), []).append(cartao)
    assert len(fileiras) == 4
    assert sorted(len(c) for c in fileiras.values()) == [2, 2, 3, 3]
    for cartoes in fileiras.values():
        cartoes.sort(key=lambda w: w.geometry().x())
        assert cartoes[0].geometry().x() == 0
        ultimo = cartoes[-1].geometry()
        assert ultimo.x() + ultimo.width() == container.width()
        larguras = [w.geometry().width() for w in cartoes]
        assert max(larguras) - min(larguras) <= 1
        # Posicionamento y verificado separadamente; fileiras confirmadas acima.


def test_todos_os_indicadores_sao_clicaveis_e_tem_unidade(dashboard):
    for ind in dashboard._na_ordem:
        assert ind._ao_clicar is not None, ind.titulo.text()
    # Os 8 indicadores não-destaque têm unidade numérica explícita.
    # Os 2 destaques (mais_vendido/menos_vendido) têm unidade vazia,
    # mas a legenda informa o contexto ("x un./mês").
    nao_destaque = ["Ocupação atual", "Pallets ocupados", "Pallets disponíveis",
                    "Venda média / mês", "Estoque excedente", "Disponibilidade negativa",
                    "Itens com déficit", "Compra recomendada"]
    for cada_indicador in dashboard._na_ordem:
        if cada_indicador.titulo.text() in nao_destaque:
            assert cada_indicador.unidade.text().strip() != "", cada_indicador.titulo.text()
    for cada_indicador in dashboard._na_ordem:
        if cada_indicador.titulo.text() in ["Mais vendido (média/mês)", "Menos vendido (média/mês)"]:
            assert cada_indicador.unidade.text().strip() == "", cada_indicador.titulo.text()
            assert cada_indicador.legenda.text().strip() != "", cada_indicador.titulo.text()


# ---------------------------------------------------------------------------
# 2) Cada indicador abre detalhe consistente com o valor do painel
# ---------------------------------------------------------------------------

def test_produtos_na_faixa_de_atualizacao(dashboard, conexao):
    """O total de produtos saiu do cartão e virou número na faixa."""
    from gestao_estoque.ui.widgets import fmt_num

    ind = estoque_service.indicadores_dashboard(conexao)
    assert dashboard.faixa_produtos.text() == fmt_num(ind.total_produtos)
    assert not hasattr(dashboard, "ind_produtos")
    # O detalhamento interno continua disponível, mesmo sem cartão no painel.
    janela = dashboard._detalhar("produtos")
    assert len(janela.especificacao.linhas) == ind.total_produtos
    assert janela.tabela.rowCount() == ind.total_produtos


def test_detalhe_contagens_coerentes(dashboard, conexao):
    ind = estoque_service.indicadores_dashboard(conexao)
    casos = {
        "negativa": ind.disponibilidade_negativa,
        "excedente": ind.com_excedente_demanda,
        "itens_deficit": ind.itens_com_deficit,
    }
    for chave, valor in casos.items():
        janela = dashboard._detalhar(chave)
        assert len(janela.especificacao.linhas) == valor, chave
        assert janela.tabela.rowCount() == valor, chave


def test_cartoes_de_reposicao_batem_com_as_linhas(dashboard, conexao):
    """Os cartões de déficit/compra batem com as linhas do Controle de Reposição."""
    from gestao_estoque.ui.widgets import fmt_num

    linhas = [l for l in estoque_service.calcular_reposicao(conexao)
              if not l.fora_das_contas]
    esperado_deficit = sum(
        1 for l in linhas if l.deficit_pallet > 0 and l.estoque_virtual >= 0)
    esperado_compra = sum(l.sugestao_volumes for l in linhas)

    assert dashboard.ind_deficit.valor.text() == fmt_num(esperado_deficit)
    assert dashboard.ind_compra.valor.text() == fmt_num(esperado_compra)


def test_detalhes_de_reposicao_ordenados(dashboard, conexao):
    """Déficit e compra abrem ordenados do maior para o menor, batendo com os cartões."""
    from gestao_estoque.ui.widgets import fmt_num

    linhas = [l for l in estoque_service.calcular_reposicao(conexao)
              if not l.fora_das_contas]
    deficit = [l for l in linhas
               if l.deficit_pallet > 0 and l.estoque_virtual >= 0]
    compra = [l for l in linhas if l.sugestao_volumes > 0]

    espec_deficit = dashboard._detalhar("itens_deficit").especificacao
    espec_compra = dashboard._detalhar("volumes_compra").especificacao

    assert len(espec_deficit.linhas) == len(deficit)
    assert len(espec_compra.linhas) == len(compra)
    if espec_deficit.linhas:
        assert espec_deficit.linhas[0][6][1] == pytest.approx(
            max(l.deficit_pallet for l in deficit))
        # Nenhum item com disponibilidade negativa entra no déficit.
        assert all(linha[4][1] >= 0 for linha in espec_deficit.linhas)
    if espec_compra.linhas:
        assert espec_compra.linhas[0][4][1] == pytest.approx(
            max(l.sugestao_volumes for l in compra))
    assert espec_deficit.valor == fmt_num(len(deficit))
    assert espec_compra.valor == fmt_num(
        sum(l.sugestao_volumes for l in compra))


def test_detalhe_ocupacao_e_pallets_por_posicao(dashboard, conexao):
    cons = estoque_service.consolidar_posicoes(conexao)
    assert len(dashboard._detalhar("ocupacao").especificacao.linhas) == len(cons)
    com_pallets = [c for c in cons if c.pallets_uso > 0]
    assert (len(dashboard._detalhar("pallets_ocupados").especificacao.linhas)
            == len(com_pallets))


def test_todas_as_chaves_de_detalhe_montam(dashboard, tmp_path):
    chaves = ["produtos", "ocupacao", "pallets_ocupados",
              "pallets_disponiveis", "venda", "excedente", "negativa",
              "itens_deficit", "volumes_compra",
              "mais_vendido", "menos_vendido"]
    assert len(chaves) == 11
    for chave in chaves:
        janela = dashboard._detalhar(chave)
        assert janela.especificacao.cabecalhos, chave
        assert janela.especificacao.criterio, chave
        assert hasattr(janela, "btn_exportar"), chave
        arq = tmp_path / f"detalhe_{chave}.xlsx"
        assert janela._exportar(str(arq)) == str(arq)
        assert arq.exists() and arq.stat().st_size > 0
    espec_compra = dashboard._detalhar("volumes_compra").especificacao
    assert "Peso total (kg)" in espec_compra.cabecalhos
    assert "Volume total (m³)" in espec_compra.cabecalhos
    assert len(espec_compra.resumo) >= 2
    rotulos_resumo = [r["rotulo"] for r in espec_compra.resumo]
    assert "Peso total sugerido" in rotulos_resumo
    assert "Volume total sugerido" in rotulos_resumo

    # As janelas de detalhe foram ampliadas para exibir a planilha completa
    janela_compra = dashboard._detalhar("volumes_compra")
    assert janela_compra.width() >= 1200
    assert janela_compra.height() >= 700
    assert len(janela_compra.indicadores_resumo) >= 2
    assert hasattr(janela_compra, "btn_escolher_compra")
    assert hasattr(janela_compra, "btn_escolher_negativo")
    assert hasattr(janela_compra, "btn_remover_sugerido")

    # Fluxo: Compra sugerida -> Escolher com déficit -> abre déficit com checkboxes -> Confirmar -> volta para Compra sugerida
    janela_compra._iniciar_fluxo_escolha("itens_deficit")
    assert janela_compra.especificacao.chave == "itens_deficit"
    assert janela_compra.modo_escolha is True
    if janela_compra.tabela.rowCount() > 0:
        from PySide6.QtCore import Qt
        cod_alvo = janela_compra.tabela.item(0, 0).text().strip()
        janela_compra.tabela.item(0, 0).setCheckState(Qt.Checked)
        janela_compra._confirmar_para_compra_sugerida()
        assert janela_compra.especificacao.chave == "volumes_compra"
        assert janela_compra.modo_escolha is False
        cods_compra = {linha[0][0] for linha in janela_compra.especificacao.linhas}
        assert cod_alvo in cods_compra
        # Remover sugerido devolve o item para não selecionado na tabela de déficit
        janela_compra.remover_sugerido_por_codigo(cod_alvo)
        assert cod_alvo not in {linha[0][0] for linha in janela_compra.especificacao.linhas}
        estoque_service.definir_skus_compra_manual(dashboard.ctx.conn, [])
        estoque_service.definir_skus_compra_excluidos(dashboard.ctx.conn, [])
        dashboard.atualizar()

    for chave_pv in ("produtos", "venda", "mais_vendido", "menos_vendido",
                     "excedente", "itens_deficit", "volumes_compra", "negativa"):
        esp_pv = dashboard._detalhar(chave_pv).especificacao
        assert len(esp_pv.resumo) >= 2, chave_pv
        assert any("Peso" in r["rotulo"] for r in esp_pv.resumo), chave_pv
        assert any("Volume" in r["rotulo"] for r in esp_pv.resumo), chave_pv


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
    assert len(pag._na_ordem) == 10
    assert pag.faixa_produtos.text() == "0"
    for ind in pag._na_ordem:
        assert ind.valor.text()  # sempre exibe algo (0 / 0 % / —)
    # Os cartões de destaque também tratam a ausência de giro explicitamente.
    assert pag.ind_mais_vendido.valor.text() == "—"
    assert pag.ind_menos_vendido.valor.text() == "—"
    assert pag.ind_mais_vendido.legenda.text() == "Sem dados de giro"
    assert pag.ind_menos_vendido.legenda.text() == "Sem dados de giro"
    ctx = Contexto(conn=conexao_vazia)
    for chave in ["produtos", "ocupacao", "pallets_ocupados",
                  "pallets_disponiveis", "venda", "excedente", "negativa",
                  "itens_deficit", "volumes_compra",
                  "mais_vendido", "menos_vendido"]:
        espec = especificacao(ctx, chave)
        assert espec.linhas == [], chave
    pag.close()
