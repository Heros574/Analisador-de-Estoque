"""Tela inicial (painel): faixa de atualização, doze indicadores e gráficos.

O painel apresenta **exclusivamente os doze indicadores** definidos para a
operação. Cada cartão mostra **uma única métrica** (título, valor, unidade e
descrição contextual) e é clicável: abre uma **janela dedicada** com o valor
consolidado, os critérios do cálculo e a tabela dos registros reais que
originaram o número (ver ``ui/pages/detalhe.py``). O total de produtos
cadastrados, que não é mais um cartão, aparece como número compacto na faixa
de última atualização.

Interações dos gráficos:
- **ABC** (categorias A/B/C): clique abre um **modal interno** só com os nomes
  dos produtos da categoria — interação independente dos indicadores.
- **Top 10 vendas**: passar o mouse (ou tocar) sobre uma barra mostra o **nome
  completo** do produto e a quantidade vendida.
"""
from __future__ import annotations

import os
import math
import logging
from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure

from gestao_estoque import config
from gestao_estoque.repositories import (
    config_repo, faturamento_repo, giro_repo, historico_repo, produto_repo,
)
from gestao_estoque.services import estoque_service
from gestao_estoque.ui import tema
from gestao_estoque.ui.contexto import Contexto
from gestao_estoque.ui.pages.base import PaginaBase
from gestao_estoque.ui.pages.detalhe import (
    JanelaCategoriaABC, JanelaDetalheIndicador, especificacao, nome_produto,
)
from gestao_estoque.ui.widgets import (
    Cartao, FaixaAtualizacao, Indicador, fmt_moeda, fmt_num, fmt_pct,
)

logger = logging.getLogger(__name__)

# Largura máxima do nome do produto exibido no valor do cartão de destaque.
_LARGURA_NOME_CARTAO = 24


def _formatar_data_hora(valor) -> str | None:
    """Converte um carimbo ISO (local) em texto amigável ``dd/mm/aaaa às hh:mm``."""
    if not valor:
        return None
    texto = str(valor)
    try:
        dt = datetime.fromisoformat(texto)
    except ValueError:
        return texto
    return dt.strftime("%d/%m/%Y às %H:%M")


class PaginaDashboard(PaginaBase):
    titulo_pagina = "Painel"
    subtitulo_pagina = "Doze indicadores essenciais e gráficos do estoque"

    def __init__(self, ctx: Contexto, parent=None):
        super().__init__(ctx, parent)
        self._ind = None
        # Referências às janelas modeless abertas (evita coleta pelo GC).
        self._janelas_detalhe: list[JanelaDetalheIndicador] = []
        self._abc_barras: list = []
        self._abc_modal: JanelaCategoriaABC | None = None
        self._top_barras: list = []
        self._top_info: list[tuple[str, float]] = []
        self._top_anot = None

        # --- Faixa discreta: última atualização dos dados (timestamp real) ---
        self.faixa_atualizacao = FaixaAtualizacao()
        self.root.addWidget(self.faixa_atualizacao)

        # Contagem de produtos ativos: número compacto na própria faixa,
        # no lugar de um cartão inteiro.
        self.caixa_produtos = QWidget()
        coluna_produtos = QVBoxLayout(self.caixa_produtos)
        coluna_produtos.setContentsMargins(0, 0, 0, 0)
        coluna_produtos.setSpacing(1)
        rotulo_produtos = QLabel("Produtos ativos")
        rotulo_produtos.setObjectName("FaixaRotulo")
        self.faixa_produtos = QLabel("—")
        self.faixa_produtos.setObjectName("FaixaValor")
        coluna_produtos.addWidget(rotulo_produtos)
        coluna_produtos.addWidget(self.faixa_produtos)
        self.caixa_produtos.setToolTip(
            "Total de produtos que entram nas contas do estoque. Produtos sem "
            "saldo no galpão e sem venda registrada são desconsiderados.")
        # Entre o carimbo da atualização e o detalhe da importação.
        self.faixa_atualizacao.layout().insertWidget(2, self.caixa_produtos)

        # Seletor ABC (Volume / Valor) discreto na faixa
        self.btn_abc_volume = QPushButton("ABC Volume")
        self.btn_abc_valor = QPushButton("ABC Valor")
        self.btn_abc_volume.clicked.connect(lambda: self.selecionar_criterio_abc("volume"))
        self.btn_abc_valor.clicked.connect(lambda: self.selecionar_criterio_abc("valor"))
        self.faixa_atualizacao.layout().addWidget(self.btn_abc_volume)
        self.faixa_atualizacao.layout().addWidget(self.btn_abc_valor)

        # --- Doze indicadores (cada cartão mostra UM único dado) ---
        # Ordem definida para a operação; unidade explícita em cada cartão.
        self.indicadores = QWidget()
        self.indicadores.setObjectName("BarraResumo")
        coluna_indicadores = QVBoxLayout(self.indicadores)
        coluna_indicadores.setContentsMargins(0, 0, 0, 0)
        coluna_indicadores.setSpacing(12)
        self.ind_ocupacao = Indicador(
            "Ocupação atual", "0 %", unidade="%",
            legenda="Uso ÷ capacidade das posições", cor=tema.VERDE,
            dica="Uso total das posições dividido pela capacidade calculada das "
                 "posições (unidades). Diferente da ocupação física em paletes.",
            ao_clicar=lambda: self._detalhar("ocupacao"))
        self.ind_ocupacao_proj = Indicador(
            "Ocupação projetada", "0 %", unidade="%",
            legenda="Com os pedidos confirmados", cor=tema.MARCA_QUEIMADA,
            dica="Ocupação das posições (unidades) considerando a projeção de "
                 "estoque (pedidos confirmados). Não é a ocupação física.",
            ao_clicar=lambda: self._detalhar("ocupacao_projetada"))
        self.ind_paletes_ocupados = Indicador(
            "Pallets ocupados", "0", unidade="paletes",
            legenda="Paletes efetivamente usados", cor=tema.MARCA_QUEIMADA,
            dica="Soma dos paletes ocupados pelas posições (Controle!O, 'Pallets').",
            ao_clicar=lambda: self._detalhar("pallets_ocupados"))
        self.ind_paletes_disp = Indicador(
            "Pallets disponíveis", "0", unidade="paletes",
            legenda="Capacidade física − ocupado", cor=tema.VERDE,
            dica="Paletes ainda livres: capacidade física (648 = 90 piso + 558 "
                 "gôndolas) menos os paletes ocupados.",
            ao_clicar=lambda: self._detalhar("pallets_disponiveis"))
        self.ind_venda = Indicador(
            "Venda média / mês", "0", unidade="un./mês",
            legenda="Soma da venda média mensal", cor=tema.MARCA,
            dica="Somatório da venda média mensal dos produtos com giro.",
            ao_clicar=lambda: self._detalhar("venda"))
        self.ind_excedente = Indicador(
            "Estoque excedente", "0", unidade="produtos",
            legenda="Estoque acima da demanda", cor=tema.MARCA_AMBAR,
            dica="Produtos cujo estoque virtual ultrapassa a demanda de cobertura "
                 "(estoque de segurança = dias de estoque × giro diário).",
            ao_clicar=lambda: self._detalhar("excedente"))
        self.ind_negativo = Indicador(
            "Disponibilidade negativa", "0", unidade="produtos",
            legenda="Demanda maior que o disponível", cor=tema.VERMELHO,
            dica="Produtos com estoque virtual (disponível) abaixo de zero.",
            ao_clicar=lambda: self._detalhar("negativa"))
        self.ind_ocupacao_fisica = Indicador(
            "Ocupação física", "0 %", unidade="%",
            legenda="Ocupados ÷ capacidade física", cor=tema.MARCA_AMBAR,
            dica="Percentual da capacidade física do armazém (648 paletes) que "
                 "está ocupado.",
            ao_clicar=lambda: self._detalhar("ocupacao_fisica"))
        self.ind_deficit = Indicador(
            "Itens com déficit", "0", unidade="itens",
            legenda="Abaixo da segurança, com saldo positivo", cor=tema.VERMELHO,
            dica="Produtos com déficit de cobertura e disponibilidade >= 0. "
                 "Saldo negativo é contado em 'Disponibilidade negativa'.",
            ao_clicar=lambda: self._detalhar("itens_deficit"))
        self.ind_compra = Indicador(
            "Compra recomendada", "0", unidade="un",
            legenda="Volume sugerido de reposição", cor=tema.AMBAR,
            dica="Soma dos volumes de reposição sugeridos (unidades), "
                 "conforme a classe ABC e a norma de transferência.",
            ao_clicar=lambda: self._detalhar("volumes_compra"))
        self.ind_mais_vendido = Indicador(
            "Mais vendido (média/mês)", "—", unidade="",
            legenda="", cor=tema.VERDE,
            dica="Produto com maior venda média mensal",
            ao_clicar=lambda: self._detalhar("mais_vendido"))
        self.ind_menos_vendido = Indicador(
            "Menos vendido (média/mês)", "—", unidade="",
            legenda="", cor=tema.VERMELHO,
            dica="Produto com menor venda média mensal (entre os com giro)",
            ao_clicar=lambda: self._detalhar("menos_vendido"))

        self._na_ordem = (
            self.ind_ocupacao, self.ind_ocupacao_proj,
            self.ind_paletes_ocupados, self.ind_paletes_disp, self.ind_venda,
            self.ind_excedente, self.ind_negativo, self.ind_ocupacao_fisica,
            self.ind_deficit, self.ind_compra,
            self.ind_mais_vendido, self.ind_menos_vendido,
        )
        for indicador in self._na_ordem:
            # 230 px garante que o maior valor (venda média) caiba ao lado da
            # unidade mesmo com a janela no tamanho mínimo; títulos longos quebram
            # em duas linhas em vez de serem cortados.
            indicador.setMinimumWidth(230)
            indicador.titulo.setWordWrap(True)
            indicador.titulo.setMinimumHeight(26)
            indicador.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)

        # Destaques na parte de cima, dividindo a largura total.
        self._fileira(cartoes=(self.ind_mais_vendido, self.ind_menos_vendido))

        # Os outros 10 indicadores em exatamente 3 fileiras: 4 + 3 + 3.
        fileiras = (
            (self.ind_ocupacao, self.ind_ocupacao_proj,
             self.ind_paletes_ocupados, self.ind_paletes_disp),
            (self.ind_venda, self.ind_excedente, self.ind_negativo),
            (self.ind_ocupacao_fisica, self.ind_deficit, self.ind_compra),
        )
        for cartoes in fileiras:
            self._fileira(cartoes)

        self.root.addWidget(self.indicadores)

        # --- Gráficos ---
        linha_grafs = QHBoxLayout()
        linha_grafs.setSpacing(14)

        self.cartao_abc = Cartao(
            "Classificação ABC",
            "Clique em uma barra (A, B ou C) para ver os produtos da categoria")
        self.fig_abc = Figure(figsize=(4, 3), dpi=90)
        self.canvas_abc = FigureCanvas(self.fig_abc)
        self.canvas_abc.setMinimumHeight(240)
        self.canvas_abc.mpl_connect("button_press_event", self._clique_abc)
        self.cartao_abc.adicionar(self.canvas_abc)

        self.cartao_top = Cartao(
            "Maiores vendas médias/mês",
            "10 produtos com maior giro — passe o mouse na barra para ver o produto")
        self.fig_top = Figure(figsize=(4.6, 3), dpi=90)
        self.canvas_top = FigureCanvas(self.fig_top)
        self.canvas_top.setMinimumHeight(240)
        self.canvas_top.mpl_connect("motion_notify_event", self._hover_top)
        self.canvas_top.mpl_connect("button_press_event", self._hover_top)
        self.cartao_top.adicionar(self.canvas_top)

        linha_grafs.addWidget(self.cartao_abc, 1)
        linha_grafs.addWidget(self.cartao_top, 1)
        self.root.addLayout(linha_grafs)
        self.root.addStretch(1)

    def _fileira(self, cartoes) -> None:
        """Adiciona uma fileira de cartões com larguras iguais (preenche a linha)."""
        layout = QHBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        for cartao in cartoes:
            layout.addWidget(cartao, 1)
        self.indicadores.layout().addLayout(layout)

    def selecionar_criterio_abc(self, criterio: str) -> None:
        estoque_service.definir_criterio_abc(self.ctx.conn, criterio)
        self.atualizar()

    # ------------------------------------------------------------------
    def atualizar(self) -> None:
        ind = estoque_service.indicadores_dashboard(self.ctx.conn)
        self._ind = ind

        self._atualizar_faixa()
        self.faixa_produtos.setText(fmt_num(ind.total_produtos))

        self.ind_ocupacao.definir(fmt_pct(ind.ocupacao, 1))
        self.ind_ocupacao_proj.definir(fmt_pct(ind.ocupacao_projetada, 1))
        self.ind_paletes_ocupados.definir(str(int(math.ceil(ind.paletes_ocupados))))
        self.ind_paletes_disp.definir(str(int(math.ceil(ind.paletes_disponiveis))))
        if ind.modo_2026 and ind.criterio_abc == "valor":
            self.ind_venda.definir(fmt_moeda(ind.total_venda_mes))
        else:
            self.ind_venda.definir(fmt_num(ind.total_venda_mes, 2))
        self.ind_excedente.definir(fmt_num(ind.com_excedente_demanda))
        self.ind_negativo.definir(fmt_num(ind.disponibilidade_negativa))
        self.ind_ocupacao_fisica.definir(fmt_pct(ind.ocupacao_fisica, 1))
        self.ind_deficit.definir(fmt_num(ind.itens_com_deficit))
        self.ind_compra.definir(fmt_num(ind.volumes_compra))
        self._atualizar_destaques()
        self._desenhar_abc()
        self._desenhar_top()

    # ------------------------------------------------------------------
    def _atualizar_destaques(self) -> None:
        """Preenche os cartões de maior/menor venda média mensal.

        O valor do cartão é o **nome** do produto (não um número); a legenda traz
        a venda média/mês que o destacou. Se o giro não puder ser lido, os dois
        cartões ficam explicitamente sem dados (nada de falha silenciosa).
        """
        try:
            if faturamento_repo.tem_demanda_2026(self.ctx.conn):
                crit = estoque_service.obter_criterio_abc(self.ctx.conn)
                giros = estoque_service.listar_curva_abc(self.ctx.conn, criterio=crit, incluir_sem_venda=False)
            else:
                giros = sorted(
                    giro_repo.mapa(self.ctx.conn).values(),
                    key=lambda g: g.venda_media_mes, reverse=True)
            produtos = {
                p.codigo: p for p in produto_repo.listar(self.ctx.conn, limite=100000)
            }
            if not giros:
                self._definir_destaque(self.ind_mais_vendido, None)
                self._definir_destaque(self.ind_menos_vendido, None)
                return
            self._definir_destaque(self.ind_mais_vendido, giros[0], produtos)
            self._definir_destaque(self.ind_menos_vendido, giros[-1], produtos)
        except Exception:
            logger.warning("Falha ao ler giro para os cartões de destaque",
                           exc_info=True)
            self._definir_destaque(self.ind_mais_vendido, None)
            self._definir_destaque(self.ind_menos_vendido, None)

    @staticmethod
    def _definir_destaque(indicador, giro, produtos=None) -> None:
        """Aplica ``giro`` ao cartão; sem giro, exibe '—' e 'Sem dados de giro'."""
        if giro is None:
            indicador.definir("—", "Sem dados de giro")
            return
        produto = (produtos or {}).get(giro.codigo)
        nome = nome_produto(produto, giro.codigo)
        exibido = (nome if len(nome) <= _LARGURA_NOME_CARTAO
                   else nome[: _LARGURA_NOME_CARTAO - 1] + "…")
        indicador.definir(exibido, f"{fmt_num(giro.venda_media_mes, 2)} un./mês")
        # O nome completo fica disponível no hover (cartão e valor).
        indicador.setToolTip(nome)
        indicador.valor.setToolTip(nome)

    # ------------------------------------------------------------------
    def _atualizar_faixa(self) -> None:
        """Preenche a faixa com a data/hora real da última importação dos dados."""
        registro = historico_repo.ultima_importacao(self.ctx.conn)
        carimbo = None
        if registro is not None:
            carimbo = registro["data"]
        else:
            carimbo = produto_repo.ultima_atualizacao(self.ctx.conn)

        quando = _formatar_data_hora(carimbo)
        if quando is None:
            self.faixa_atualizacao.definir(
                "Nenhuma atualização registrada ainda.",
                "Importe uma planilha para começar")
            return

        partes = []
        if registro is not None:
            arquivo = registro["arquivo"] or ""
            if registro["novos"]:
                partes.append(f"+{registro['novos']} novos")
            if registro["atualizados"]:
                partes.append(f"{registro['atualizados']} atualizados")
            if arquivo:
                partes.append(os.path.basename(arquivo))
        # vintage: de quando é o extrato do ERP que originou os dados atuais
        vintage = config_repo.obter(self.ctx.conn, config.CHAVE_VINTAGE)
        quando_vintage = _formatar_data_hora(vintage) if vintage else None
        if quando_vintage:
            partes.append(f"extrato de {quando_vintage}")
        self.faixa_atualizacao.definir(quando, " • ".join(partes))

    # ------------------------------------------------------------------
    def _detalhar(self, chave: str) -> JanelaDetalheIndicador:
        """Abre a janela dedicada do indicador ``chave`` (modeless)."""
        self._janelas_detalhe = [j for j in self._janelas_detalhe if self._viva(j)]
        espec = especificacao(self.ctx, chave, self._ind)
        janela = JanelaDetalheIndicador(espec, self)
        janela.setAttribute(Qt.WA_DeleteOnClose, True)
        self._janelas_detalhe.append(janela)
        janela.show()
        janela.raise_()
        janela.activateWindow()
        return janela

    @staticmethod
    def _viva(janela) -> bool:
        """True se a janela ainda existe no lado C++ e está aberta."""
        try:
            return not janela.isHidden()
        except RuntimeError:
            return False

    # ------------------------------------------------------------------
    def _desenhar_abc(self) -> None:
        self.fig_abc.clear()
        ax = self.fig_abc.add_subplot(111)
        self._abc_barras = []
        contagem = {"A": 0, "B": 0, "C": 0}
        if faturamento_repo.tem_demanda_2026(self.ctx.conn):
            for g in estoque_service.listar_curva_abc(self.ctx.conn, incluir_sem_venda=False):
                if g.classificacao in contagem:
                    contagem[g.classificacao] += 1
        else:
            abc = estoque_service.classificacao_abc_por_produto(self.ctx.conn)
            for _, _, cls in abc.values():
                if cls in contagem:
                    contagem[cls] += 1
        classes = ["A", "B", "C"]
        valores = [contagem[c] for c in classes]
        cores = [tema.VERDE, tema.MARCA_AMBAR, tema.VERMELHO]
        if sum(valores) == 0:
            ax.text(0.5, 0.5, "Sem dados de giro", ha="center", va="center")
        else:
            barras = ax.bar(classes, valores, color=cores, width=0.55)
            ax.bar_label(barras, padding=2, fontsize=8)
            self._abc_barras = list(zip(classes, barras))
        ax.set_ylabel("Nº de produtos", fontsize=8)
        ax.tick_params(labelsize=8)
        ax.spines[["top", "right"]].set_visible(False)
        self.fig_abc.tight_layout()
        self.canvas_abc.draw_idle()

    def _clique_abc(self, event) -> None:
        """Clique numa barra do ABC abre o modal com os produtos da categoria."""
        if event.button is not None and event.button != 1:
            return
        for classe, patch in self._abc_barras:
            contido = patch.contains(event)
            if contido and contido[0]:
                self._abrir_categoria_abc(classe)
                return

    def _abrir_categoria_abc(self, classe: str) -> JanelaCategoriaABC:
        produtos = {p.codigo: p for p in produto_repo.listar(self.ctx.conn, limite=100000)}
        nomes = []
        if faturamento_repo.tem_demanda_2026(self.ctx.conn):
            for g in estoque_service.listar_curva_abc(self.ctx.conn, incluir_sem_venda=False):
                if g.classificacao != classe:
                    continue
                p = produtos.get(g.codigo)
                nomes.append((p.descricao if p and p.descricao else g.codigo))
        else:
            abc = estoque_service.classificacao_abc_por_produto(self.ctx.conn)
            for codigo, (_pct, _acc, cls) in abc.items():
                if cls != classe:
                    continue
                p = produtos.get(codigo)
                nomes.append((p.descricao if p and p.descricao else codigo))
        nomes.sort()
        janela = JanelaCategoriaABC(classe, nomes, self)
        self._abc_modal = janela
        janela.show()
        janela.raise_()
        return janela

    # ------------------------------------------------------------------
    def _desenhar_top(self) -> None:
        self.fig_top.clear()
        ax = self.fig_top.add_subplot(111)
        self._top_barras = []
        self._top_info = []
        self._top_anot = None

        if faturamento_repo.tem_demanda_2026(self.ctx.conn):
            giros = estoque_service.listar_curva_abc(self.ctx.conn, incluir_sem_venda=False)[:10]
        else:
            giros = sorted(giro_repo.mapa(self.ctx.conn).values(),
                           key=lambda g: g.venda_media_mes, reverse=True)[:10]
        if not giros:
            ax.text(0.5, 0.5, "Sem dados de giro", ha="center", va="center")
        else:
            produtos = {p.codigo: p for p in produto_repo.listar(self.ctx.conn, limite=100000)}
            giros_rev = list(reversed(giros))
            codigos = [g.codigo for g in giros_rev]
            vals = [g.venda_media_mes for g in giros_rev]
            barras = ax.barh(codigos, vals, color=tema.MARCA, height=0.6)
            ax.bar_label(barras, padding=2, fontsize=7, fmt="%.0f")
            # Nome completo (não truncado) por barra, na mesma ordem dos patches.
            for g in reversed(giros):
                p = produtos.get(g.codigo)
                nome = (p.descricao if p and p.descricao else g.codigo)
                self._top_info.append((nome, g.venda_media_mes))
            self._top_barras = list(barras)
            # Anotação reutilizada no hover/toque (tooltip do produto).
            self._top_anot = ax.annotate(
                "", xy=(0, 0), xytext=(14, 12), textcoords="offset points",
                bbox=dict(boxstyle="round,pad=0.45", fc=tema.GRAFITE,
                          ec=tema.MARCA, alpha=0.96),
                color=tema.BRANCO, fontsize=8, zorder=20, visible=False)
            ax.tick_params(labelsize=8)
            ax.margins(x=0.18)
        ax.set_xlabel("Venda média/mês", fontsize=8)
        ax.spines[["top", "right"]].set_visible(False)
        self.fig_top.tight_layout()
        self.canvas_top.draw_idle()

    def _hover_top(self, event) -> None:
        """Mostra/atualiza o tooltip (nome completo + quantidade) sobre a barra."""
        if self._top_anot is None:
            return
        mudou = False
        alvo = None
        for patch, info in zip(self._top_barras, self._top_info):
            contido = patch.contains(event)
            if contido and contido[0]:
                alvo = info
                break
        if alvo is not None:
            nome, valor = alvo
            pos = (event.xdata, event.ydata)
            if pos[0] is None:
                pos = (patch.get_bbox().x1, patch.get_y() + patch.get_height() / 2)
            self._top_anot.xy = pos
            self._top_anot.set_text(f"{nome}\nVenda média/mês: {fmt_num(valor, 2)}")
            if not self._top_anot.get_visible():
                self._top_anot.set_visible(True)
            mudou = True
        elif self._top_anot.get_visible():
            self._top_anot.set_visible(False)
            mudou = True
        if mudou:
            self.canvas_top.draw_idle()
