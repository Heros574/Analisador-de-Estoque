"""Giro e classificação ABC."""
from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QSplitter

from gestao_estoque.repositories import giro_repo, produto_repo
from gestao_estoque.services import estoque_service
from gestao_estoque.ui.contexto import Contexto
from gestao_estoque.ui.pages.base import PaginaBase
from gestao_estoque.ui.widgets import Cartao, TabelaOrdenavel, criar_filtro, fmt_num, fmt_pct, item

CABECALHOS = ["Código", "Descrição", "Dias estoque (Giro)", "Venda média/mês",
              "%", "Acumulado", "Classe ABC"]


class PaginaGiro(PaginaBase):
    titulo_pagina = "Giro e ABC"
    subtitulo_pagina = "Classificação ABC por venda média/mês (ordem decrescente)"

    def __init__(self, ctx: Contexto, parent=None):
        super().__init__(ctx, parent)

        barra = QHBoxLayout()
        self.btn_atual = QPushButton("Recalcular")
        self.btn_atual.clicked.connect(self.atualizar)
        barra.addWidget(self.btn_atual)
        barra.addStretch(1)
        self.root.addLayout(barra)

        cartao = Cartao("Classificação ABC")
        self.tabela = TabelaOrdenavel(CABECALHOS)
        cartao.adicionar(self.tabela)
        self.root.addWidget(cartao, 1)
        barra.addWidget(QLabel("Filtro:"))
        barra.addWidget(criar_filtro(self.tabela))

    def atualizar(self) -> None:
        abc = estoque_service.classificacao_abc_por_produto(self.ctx.conn)
        giros = sorted(giro_repo.mapa(self.ctx.conn).values(),
                       key=lambda g: g.venda_media_mes, reverse=True)
        dados = []
        total = sum(g.venda_media_mes for g in giros)
        for g in giros:
            p = produto_repo.obter(self.ctx.conn, g.codigo)
            pct, acc, cls = abc.get(g.codigo, (0, 0, ""))
            dados.append([
                item(g.codigo, negrito=True),
                item(p.descricao if p else ""),
                item(fmt_num(g.dias_estoque, 1), numero=g.dias_estoque, alinhar_direita=True),
                item(fmt_num(g.venda_media_mes, 2), numero=g.venda_media_mes, alinhar_direita=True),
                item(fmt_pct(pct), numero=pct, alinhar_direita=True),
                item(fmt_pct(acc), numero=acc, alinhar_direita=True),
                item(cls, negrito=True),
            ])
        self.tabela.preencher(dados)
