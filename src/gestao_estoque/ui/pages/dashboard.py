"""Tela inicial (painel): faixa de atualização, onze indicadores, gráficos e alertas.

O painel apresenta **exclusivamente os onze indicadores** definidos para a
operação. Cada cartão mostra **uma única métrica** (título, valor, unidade e
descrição contextual) e é clicável: abre uma **janela dedicada** com o valor
consolidado, os critérios do cálculo e a tabela dos registros reais que
originaram o número (ver ``ui/pages/detalhe.py``).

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
from dataclasses import dataclass
from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget,
)

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure

from gestao_estoque import config
from gestao_estoque.repositories import (
    config_repo, giro_repo, historico_repo, produto_repo,
)
from gestao_estoque.services import estoque_service
from gestao_estoque.ui import tema
from gestao_estoque.ui.contexto import Contexto
from gestao_estoque.ui.pages.base import PaginaBase
from gestao_estoque.ui.pages.detalhe import (
    JanelaCategoriaABC, JanelaDetalheIndicador, especificacao, nome_produto,
)
from gestao_estoque.ui.widgets import (
    BarraResumo, Cartao, FaixaAtualizacao, Indicador, ItemAlerta, fmt_num, fmt_pct,
)

logger = logging.getLogger(__name__)

# Largura máxima do nome do produto exibido no valor do cartão de destaque.
_LARGURA_NOME_CARTAO = 24


@dataclass(frozen=True)
class _Alerta:
    """Inconsistência/aviso já estruturado para exibição hierárquica."""

    gravidade: str                 # "critico" | "aviso" | "info"
    titulo: str
    descricao: str
    quantidade: object = None
    unidade: str = ""
    detalhe: str | None = None     # chave de drill-down (opcional)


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
    subtitulo_pagina = "Onze indicadores essenciais, gráficos e alertas do estoque"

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

        # --- Onze indicadores (cada cartão mostra UM único dado) ---
        # Ordem definida para a operação; unidade explícita em cada cartão.
        self.indicadores = BarraResumo()
        self.ind_produtos = Indicador(
            "Produtos cadastrados", "0", unidade="produtos",
            legenda="Total no cadastro", cor=tema.MARCA,
            dica="Total de produtos que entram nas contas do estoque. "
                 "Produtos sem saldo no galpão e sem venda registrada são "
                 "desconsiderados.",
            ao_clicar=lambda: self._detalhar("produtos"))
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
            self.ind_produtos, self.ind_ocupacao, self.ind_ocupacao_proj,
            self.ind_paletes_ocupados, self.ind_paletes_disp, self.ind_venda,
            self.ind_excedente, self.ind_negativo, self.ind_ocupacao_fisica,
            self.ind_mais_vendido, self.ind_menos_vendido,
        )
        for indicador in self._na_ordem:
            indicador.setMinimumWidth(210)
            indicador.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
            self.indicadores.adicionar(indicador)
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

        # --- Alertas: somente situações que exigem atenção, por gravidade ---
        self.cartao_alertas = Cartao(
            "Alertas",
            "Situações que merecem atenção operacional, agrupadas por gravidade")
        self.alertas_container = QWidget()
        self.alertas_layout = QVBoxLayout(self.alertas_container)
        self.alertas_layout.setContentsMargins(0, 0, 0, 0)
        self.alertas_layout.setSpacing(8)
        self.cartao_alertas.adicionar(self.alertas_container)
        self.root.addWidget(self.cartao_alertas)
        self.root.addStretch(1)

    # ------------------------------------------------------------------
    def atualizar(self) -> None:
        ind = estoque_service.indicadores_dashboard(self.ctx.conn)
        self._ind = ind

        self._atualizar_faixa()

        self.ind_produtos.definir(fmt_num(ind.total_produtos))
        self.ind_ocupacao.definir(fmt_pct(ind.ocupacao, 1))
        self.ind_ocupacao_proj.definir(fmt_pct(ind.ocupacao_projetada, 1))
        self.ind_paletes_ocupados.definir(str(int(math.ceil(ind.paletes_ocupados))))
        self.ind_paletes_disp.definir(str(int(math.ceil(ind.paletes_disponiveis))))
        self.ind_venda.definir(fmt_num(ind.total_venda_mes, 2))
        self.ind_excedente.definir(fmt_num(ind.com_excedente_demanda))
        self.ind_negativo.definir(fmt_num(ind.disponibilidade_negativa))
        self.ind_ocupacao_fisica.definir(fmt_pct(ind.ocupacao_fisica, 1))
        self._atualizar_destaques()
        self._desenhar_abc()
        self._desenhar_top()
        self._renderizar_alertas(self._alertas(ind))

    # ------------------------------------------------------------------
    def _atualizar_destaques(self) -> None:
        """Preenche os cartões de maior/menor venda média mensal (aba 'Giro').

        O valor do cartão é o **nome** do produto (não um número); a legenda traz
        a venda média/mês que o destacou. Se o giro não puder ser lido, os dois
        cartões ficam explicitamente sem dados (nada de falha silenciosa).
        """
        try:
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
    def _alertas(self, ind) -> list[_Alerta]:
        """Monta os alertas acionáveis a partir dos indicadores (sem inventar dados)."""
        alertas: list[_Alerta] = []
        if ind.disponibilidade_negativa:
            alertas.append(_Alerta(
                "critico", "Disponibilidade negativa",
                "Produtos com estoque virtual abaixo de zero: a demanda supera o disponível.",
                ind.disponibilidade_negativa, "produto(s)", "negativa"))
        if ind.ocupacao > 1:
            alertas.append(_Alerta(
                "critico", "Ocupação das posições acima da capacidade",
                "A ocupação total das posições ultrapassa a capacidade calculada "
                "(em unidades de produto).",
                fmt_pct(ind.ocupacao, 1), "ocupação", "ocupacao"))
        if ind.ocupacao_fisica > 1:
            alertas.append(_Alerta(
                "critico", "Capacidade física excedida",
                "Os paletes ocupados ultrapassam a capacidade física do armazém "
                "(piso + gôndolas).",
                fmt_num(ind.paletes_ocupados, 2), "paletes", "pallets_ocupados"))
        return alertas

    # ------------------------------------------------------------------
    def _renderizar_alertas(self, alertas: list[_Alerta]) -> None:
        self._limpar_layout(self.alertas_layout)

        if not alertas:
            vazio = QLabel("Nenhuma inconsistência relevante encontrada.")
            vazio.setObjectName("AlertaVazio")
            self.alertas_layout.addWidget(vazio)
            return

        for gravidade, rotulo in (("critico", "Críticos"), ("aviso", "Atenção")):
            do_grupo = [a for a in alertas if a.gravidade == gravidade]
            if not do_grupo:
                continue
            self.alertas_layout.addWidget(
                self._cabecalho_grupo(rotulo, gravidade, len(do_grupo)))
            for alerta in do_grupo:
                self.alertas_layout.addWidget(self._criar_item(alerta))

    def _cabecalho_grupo(self, rotulo: str, gravidade: str, total: int) -> QLabel:
        lbl = QLabel(f"{rotulo} ({total})")
        lbl.setObjectName("GrupoAlerta")
        lbl.setProperty("gravidade", gravidade)
        return lbl

    def _criar_item(self, alerta: _Alerta) -> ItemAlerta:
        ao_clicar = None
        if alerta.detalhe:
            chave = alerta.detalhe
            ao_clicar = lambda c=chave: self._detalhar(c)
        return ItemAlerta(
            alerta.gravidade, alerta.titulo, alerta.descricao,
            alerta.quantidade, alerta.unidade, ao_clicar=ao_clicar)

    @staticmethod
    def _limpar_layout(layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    # ------------------------------------------------------------------
    def _detalhar(self, chave: str) -> JanelaDetalheIndicador:
        """Abre a janela dedicada do indicador/alerta ``chave`` (modeless)."""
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
        abc = estoque_service.classificacao_abc_por_produto(self.ctx.conn)
        contagem = {"A": 0, "B": 0, "C": 0}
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
        abc = estoque_service.classificacao_abc_por_produto(self.ctx.conn)
        produtos = {p.codigo: p for p in produto_repo.listar(self.ctx.conn, limite=100000)}
        nomes = []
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
