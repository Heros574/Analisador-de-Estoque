"""Posições/capacidade: atual + projetado, com consolidação."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFileDialog, QHBoxLayout, QLabel, QPushButton, QSplitter,
)

from gestao_estoque import config
from gestao_estoque.exports import export_service
from gestao_estoque.services import estoque_service
from gestao_estoque.ui import tema
from gestao_estoque.ui.contexto import Contexto
from gestao_estoque.ui.pages.base import PaginaBase
from gestao_estoque.ui.widgets import Cartao, TabelaOrdenavel, criar_filtro, fmt_num, fmt_pct, item

CABECALHO_ATUAL = ["Posição", "Produtos", "Capacidade total", "Uso atual",
                   "Ocupação atual (%)", "Pallets em uso", "Média por produto"]
CABECALHO_PROJ = ["Posição", "Produtos", "Capacidade total", "Uso projetado",
                  "Ocupação projetada (%)", "Pallets (projetado)", "Média por produto"]


class PaginaPosicoes(PaginaBase):
    titulo_pagina = "Posições e Capacidade"
    subtitulo_pagina = "Consolidação por posição (atual x projetado) a partir das regras"

    def __init__(self, ctx: Contexto, parent=None):
        super().__init__(ctx, parent)

        barra = QHBoxLayout()
        self.btn_atual = QPushButton("Consolidado Atual")
        self.btn_atual.clicked.connect(lambda: self._carregar(False))
        self.btn_proj = QPushButton("Consolidado Projetado")
        self.btn_proj.clicked.connect(lambda: self._carregar(True))
        self.btn_exp = QPushButton("Exportar…")
        self.btn_exp.clicked.connect(self._exportar)
        barra.addWidget(self.btn_atual)
        barra.addWidget(self.btn_proj)
        barra.addWidget(self.btn_exp)
        barra.addStretch(1)
        self.rotulo = QLabel("Selecione o consolidado a exibir.")
        self.rotulo.setObjectName("SubtituloCartao")
        barra.addWidget(self.rotulo)
        self.root.addLayout(barra)

        cartao = Cartao("Consolidação por posição")
        self.tabela = TabelaOrdenavel(CABECALHO_ATUAL)
        cartao.adicionar(self.tabela)
        self.root.addWidget(cartao, 1)
        barra.addWidget(QLabel("Filtro:"))
        barra.addWidget(criar_filtro(self.tabela))
        self._projetado = False

    def _carregar(self, projetado: bool) -> None:
        self._projetado = projetado
        cons = estoque_service.consolidar_posicoes(self.ctx.conn, projetado=projetado)
        cab = CABECALHO_PROJ if projetado else CABECALHO_ATUAL
        self.tabela.setColumnCount(len(cab))
        self.tabela.setHorizontalHeaderLabels(cab)
        dados = []
        for p in cons:
            uso = p.uso_projetado if projetado else p.uso_total
            ocup = p.ocupacao_projetada if projetado else p.ocupacao
            dados.append([
                item(str(p.posicao), negrito=True),
                item(fmt_num(p.n_produtos), numero=p.n_produtos, alinhar_direita=True),
                item(fmt_num(p.capacidade_total), numero=p.capacidade_total, alinhar_direita=True),
                item(fmt_num(uso), numero=uso, alinhar_direita=True),
                item(fmt_pct(ocup, 1), numero=ocup, alinhar_direita=True,
                     cor=tema.VERMELHO if ocup > 1.0 else (tema.AMBAR if ocup > 0.8 else tema.VERDE)),
                item(fmt_num(p.pallets_uso), numero=p.pallets_uso, alinhar_direita=True),
                item(fmt_num(uso / p.n_produtos if p.n_produtos else 0, 1),
                     numero=(uso / p.n_produtos if p.n_produtos else 0), alinhar_direita=True),
            ])
        self.tabela.preencher(dados)
        total_cap = sum(c.capacidade_total for c in cons)
        total_uso = sum((c.uso_projetado if projetado else c.uso_total) for c in cons)
        # Duas noções de capacidade, explicitamente separadas:
        #  - das posições (planilha, em unidades): total_cap / total_uso;
        #  - física do armazém (paletes): config.CAPACIDADE_FISICA_PALLETS.
        cap_fis = float(config.CAPACIDADE_FISICA_PALLETS)
        total_pallets = sum(c.pallets_uso for c in cons)
        disp_fis = max(cap_fis - total_pallets, 0.0)
        self.rotulo.setText(
            f"{len(cons)} posições • Capacidade das posições: {fmt_num(total_cap)} • "
            f"Uso {'projetado' if projetado else 'atual'}: {fmt_num(total_uso)} • "
            f"Ocupação das posições: {fmt_pct(total_uso/total_cap if total_cap else 0, 1)}\n"
            f"Capacidade física: {fmt_num(cap_fis, 0)} paletes • "
            f"Paletes em uso: {fmt_num(total_pallets, 2)} • "
            f"Disponíveis: {fmt_num(disp_fis, 2)} • "
            f"Ocupação física: {fmt_pct(total_pallets/cap_fis if cap_fis else 0, 1)}")

    def _exportar(self) -> None:
        cons = estoque_service.consolidar_posicoes(self.ctx.conn, projetado=self._projetado)
        cab, dados = export_service.linhas_consolidado(cons)
        # adequar para projetado se necessário
        if self._projetado:
            cab = ["Posição", "Produtos", "Capacidade total", "Uso projetado",
                   "Ocupação projetada (%)"]
            dados = [[c.posicao, c.n_produtos, round(c.capacidade_total, 2),
                      round(c.uso_projetado, 2), round(c.ocupacao_projetada * 100, 2)]
                     for c in cons]
        caminho, _ = QFileDialog.getSaveFileName(
            self, "Exportar consolidação", "consolidado_posicoes.xlsx",
            "Excel (*.xlsx);;CSV (*.csv)")
        if not caminho:
            return
        export_service.exportar_tabela(caminho, "Consolidado de Posições", cab, dados)
        self.ctx.status(f"Exportado: {caminho}")

    def atualizar(self) -> None:
        self._carregar(self._projetado)
