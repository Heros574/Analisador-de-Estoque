"""Tela inicial: indicadores gerais, gráficos e alertas de inconsistência."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QGridLayout, QHBoxLayout, QLabel, QListWidget, QSizePolicy, QVBoxLayout,
)

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure

from gestao_estoque.repositories import historico_repo, produto_repo
from gestao_estoque.services import estoque_service
from gestao_estoque.ui import tema
from gestao_estoque.ui.contexto import Contexto
from gestao_estoque.ui.pages.base import PaginaBase
from gestao_estoque.ui.widgets import (
    BarraResumo, Cartao, DialogoLista, Indicador, fmt_num, fmt_pct,
)


class PaginaDashboard(PaginaBase):
    titulo_pagina = "Painel"
    subtitulo_pagina = "Visão geral do estoque, reposição e ocupação das posições"

    def __init__(self, ctx: Contexto, parent=None):
        super().__init__(ctx, parent)

        # --- Linha de KPIs (hover explica; clique abre o detalhamento) ---
        self.indicadores = BarraResumo()
        self.ind_produtos = Indicador(
            "Produtos cadastrados", "0", cor=tema.AZUL,
            dica="Total de produtos no banco. O detalhe mostra quantos têm estoque positivo.",
            ao_clicar=lambda: self._detalhar("produtos"))
        self.ind_repor = Indicador(
            "Necessitam reposição", "0", cor=tema.LARANJA,
            dica="Produtos com déficit de estoque ou sugestão de pallet maior que zero. "
                 "O detalhe mostra quantos têm estoque excedente.",
            ao_clicar=lambda: self._detalhar("reposicao"))
        self.ind_negativo = Indicador(
            "Disponibilidade negativa", "0", cor=tema.VERMELHO,
            dica="Produtos com estoque virtual (disponível) abaixo de zero: a demanda supera o que há.",
            ao_clicar=lambda: self._detalhar("negativa"))
        self.ind_sem_norma = Indicador(
            "Sem norma válida", "0", cor=tema.ROXO,
            dica="Produtos cuja norma de transferência é zero ou inválida (sem laço × altura nem personalizada). "
                 "O detalhe mostra também quem está sem localização.",
            ao_clicar=lambda: self._detalhar("norma"))
        self.ind_ocupacao = Indicador(
            "Ocupação das posições", "0 %", cor=tema.VERDE,
            dica="Uso total ÷ capacidade total das posições (e a projeção com os pedidos confirmados).",
            ao_clicar=lambda: self._detalhar("ocupacao"))
        for i in (self.ind_produtos, self.ind_repor, self.ind_negativo,
                  self.ind_sem_norma, self.ind_ocupacao):
            i.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            self.indicadores.adicionar(i)
        self.root.addWidget(self.indicadores)

        # --- Gráficos ---
        linha_grafs = QHBoxLayout()
        linha_grafs.setSpacing(14)

        self.cartao_abc = Cartao("Classificação ABC", "Distribuição de produtos por classe")
        self.fig_abc = Figure(figsize=(4, 3), dpi=90)
        self.canvas_abc = FigureCanvas(self.fig_abc)
        self.canvas_abc.setMinimumHeight(240)
        self.cartao_abc.adicionar(self.canvas_abc)

        self.cartao_top = Cartao("Maiores vendas médias/mês", "10 produtos com maior giro")
        self.fig_top = Figure(figsize=(4.6, 3), dpi=90)
        self.canvas_top = FigureCanvas(self.fig_top)
        self.canvas_top.setMinimumHeight(240)
        self.cartao_top.adicionar(self.canvas_top)

        linha_grafs.addWidget(self.cartao_abc, 1)
        linha_grafs.addWidget(self.cartao_top, 1)
        self.root.addLayout(linha_grafs)

        # --- Alertas / últimos eventos ---
        linha_info = QHBoxLayout()
        linha_info.setSpacing(14)

        self.cartao_alertas = Cartao("Inconsistências e alertas",
                                     "Itens que merecem atenção operacional")
        self.lista_alertas = QListWidget()
        self.lista_alertas.setMinimumHeight(160)
        self.cartao_alertas.adicionar(self.lista_alertas)

        self.cartao_eventos = Cartao("Últimas importações",
                                     "Histórico recente de cargas da planilha")
        self.lista_eventos = QListWidget()
        self.lista_eventos.setMinimumHeight(160)
        self.cartao_eventos.adicionar(self.lista_eventos)

        linha_info.addWidget(self.cartao_alertas, 1)
        linha_info.addWidget(self.cartao_eventos, 1)
        self.root.addLayout(linha_info)
        self.root.addStretch(1)

    # ------------------------------------------------------------------
    def atualizar(self) -> None:
        ind = estoque_service.indicadores_dashboard(self.ctx.conn)

        self.ind_produtos.definir(
            fmt_num(ind.total_produtos),
            f"{ind.com_estoque} com estoque positivo")
        self.ind_repor.definir(
            fmt_num(ind.necessitam_reposicao),
            f"{ind.com_excedente} com estoque excedente", tema.LARANJA)
        self.ind_negativo.definir(
            fmt_num(ind.disponibilidade_negativa),
            "produtos com estoque virtual < 0", tema.VERMELHO)
        self.ind_sem_norma.definir(
            fmt_num(ind.sem_norma),
            f"{ind.sem_localizacao} sem localização", tema.ROXO)
        self.ind_ocupacao.definir(
            fmt_pct(ind.ocupacao, 1),
            f"projetada {fmt_pct(ind.ocupacao_projetada, 1)} "
            f"• {fmt_num(ind.n_posicoes)} posições", tema.VERDE)

        self._desenhar_abc()
        self._desenhar_top()

        self.lista_alertas.clear()
        if not ind.inconsistencias:
            self.lista_alertas.addItem("Nenhuma inconsistência relevante encontrada.")
        for msg in ind.inconsistencias:
            self.lista_alertas.addItem("•  " + msg)
        self.lista_alertas.addItem(
            f"•  Venda média total/mês: {fmt_num(ind.total_venda_mes, 2)} unidades")
        self.lista_alertas.addItem(
            f"•  Capacidade total das posições: {fmt_num(ind.capacidade_total, 2)}")

        self.lista_eventos.clear()
        for h in historico_repo.listar_importacoes(self.ctx.conn, limite=10):
            self.lista_eventos.addItem(
                f"{h['data']} — {h['arquivo']}: +{h['novos']} novos, "
                f"{h['atualizados']} atualizados")

    # ------------------------------------------------------------------
    def _detalhar(self, chave: str) -> None:
        """Abre o drill-down do KPI: quais produtos/posições compõem o número."""
        linhas = estoque_service.calcular_reposicao(self.ctx.conn)
        if chave == "produtos":
            itens = [f"{p.codigo} — {p.descricao or '(sem descrição)'}"
                     for p in produto_repo.listar(self.ctx.conn, limite=100000)]
            titulo = "Produtos cadastrados"
        elif chave == "reposicao":
            sel = [l for l in linhas if l.sugestao_pallet > 0 or l.deficit_pallet > 0]
            itens = [f"{l.codigo} — {l.descricao} "
                     f"(déficit {fmt_num(l.deficit_pallet, 2)} pl • "
                     f"sugestão {fmt_num(l.sugestao_pallet, 2)} pl)" for l in sel]
            titulo = "Produtos que necessitam reposição"
        elif chave == "negativa":
            sel = [l for l in linhas if l.estoque_virtual < 0]
            itens = [f"{l.codigo} — {l.descricao} "
                     f"(virtual {fmt_num(l.estoque_virtual, 2)})" for l in sel]
            titulo = "Produtos com disponibilidade negativa"
        elif chave == "norma":
            sel = [l for l in linhas if not l.possui_norma]
            itens = [f"{l.codigo} — {l.descricao or '(sem descrição)'}"
                     + ("" if l.possui_localizacao else " • sem localização")
                     for l in sel]
            titulo = "Produtos sem norma válida"
        else:  # ocupacao
            itens = [f"Posição {c.posicao} — uso {fmt_num(c.uso_total, 2)} / "
                     f"cap {fmt_num(c.capacidade_total, 2)} "
                     f"({fmt_pct(c.ocupacao)}) • {c.n_produtos} produto(s)"
                     for c in estoque_service.consolidar_posicoes(self.ctx.conn)]
            titulo = "Ocupação por posição"
        DialogoLista(f"{titulo} ({len(itens)})", itens, self).exec()

    # ------------------------------------------------------------------
    def _desenhar_abc(self) -> None:
        self.fig_abc.clear()
        ax = self.fig_abc.add_subplot(111)
        abc = estoque_service.classificacao_abc_por_produto(self.ctx.conn)
        contagem = {"A": 0, "B": 0, "C": 0}
        for _, _, cls in abc.values():
            if cls in contagem:
                contagem[cls] += 1
        classes = ["A", "B", "C"]
        valores = [contagem[c] for c in classes]
        cores = [tema.VERDE, tema.LARANJA, tema.VERMELHO]
        if sum(valores) == 0:
            ax.text(0.5, 0.5, "Sem dados de giro", ha="center", va="center")
        else:
            barras = ax.bar(classes, valores, color=cores, width=0.55)
            ax.bar_label(barras, padding=2, fontsize=8)
        ax.set_ylabel("Nº de produtos", fontsize=8)
        ax.tick_params(labelsize=8)
        ax.spines[["top", "right"]].set_visible(False)
        self.fig_abc.tight_layout()
        self.canvas_abc.draw_idle()

    def _desenhar_top(self) -> None:
        self.fig_top.clear()
        ax = self.fig_top.add_subplot(111)
        from gestao_estoque.repositories import giro_repo
        giros = sorted(giro_repo.mapa(self.ctx.conn).values(),
                       key=lambda g: g.venda_media_mes, reverse=True)[:10]
        if not giros:
            ax.text(0.5, 0.5, "Sem dados de giro", ha="center", va="center")
        else:
            nomes = [g.codigo for g in reversed(giros)]
            vals = [g.venda_media_mes for g in reversed(giros)]
            barras = ax.barh(nomes, vals, color=tema.AZUL, height=0.6)
            ax.bar_label(barras, padding=2, fontsize=7, fmt="%.0f")
            ax.tick_params(labelsize=8)
        ax.set_xlabel("Venda média/mês", fontsize=8)
        ax.spines[["top", "right"]].set_visible(False)
        self.fig_top.tight_layout()
        self.canvas_top.draw_idle()
