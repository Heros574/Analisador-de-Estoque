"""Giro e classificação ABC."""
from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton

from gestao_estoque.repositories import faturamento_repo, giro_repo, produto_repo
from gestao_estoque.services import estoque_service
from gestao_estoque.ui.contexto import Contexto
from gestao_estoque.ui.pages.base import PaginaBase
from gestao_estoque.ui.widgets import Cartao, TabelaOrdenavel, criar_filtro, fmt_moeda, fmt_num, fmt_pct, item

CABECALHOS = ["Código", "Descrição", "Dias estoque (Giro)", "Venda média/mês",
              "%", "Acumulado", "Classe ABC"]


class PaginaGiro(PaginaBase):
    titulo_pagina = "Giro e ABC"
    subtitulo_pagina = "Classificação ABC por Volume (padrão) ou Valor (R$)"

    def __init__(self, ctx: Contexto, parent=None):
        super().__init__(ctx, parent)

        barra = QHBoxLayout()
        self.btn_atual = QPushButton("Recalcular")
        self.btn_atual.clicked.connect(self.atualizar)
        self.btn_volume = QPushButton("ABC Volume (Padrão)")
        self.btn_valor = QPushButton("ABC Valor (R$)")
        self.btn_volume.clicked.connect(lambda: self._trocar_criterio("volume"))
        self.btn_valor.clicked.connect(lambda: self._trocar_criterio("valor"))
        barra.addWidget(self.btn_atual)
        barra.addWidget(self.btn_volume)
        barra.addWidget(self.btn_valor)
        barra.addStretch(1)
        self.root.addLayout(barra)

        cartao = Cartao("Classificação ABC")
        self.tabela = TabelaOrdenavel(CABECALHOS)
        cartao.adicionar(self.tabela)
        self.root.addWidget(cartao, 1)
        barra.addWidget(QLabel("Filtro:"))
        barra.addWidget(criar_filtro(self.tabela))

    def _trocar_criterio(self, criterio: str) -> None:
        estoque_service.definir_criterio_abc(self.ctx.conn, criterio)
        self.atualizar()

    def atualizar(self) -> None:
        produtos = produto_repo.mapa(self.ctx.conn)
        crit = estoque_service.obter_criterio_abc(self.ctx.conn)
        if faturamento_repo.tem_demanda_2026(self.ctx.conn):
            giros = estoque_service.listar_curva_abc(self.ctx.conn, criterio=crit, incluir_sem_venda=False)
            dados = []
            for g in giros:
                p = produtos.get(g.codigo)
                venda_txt = fmt_moeda(g.venda_media_mes) if crit == "valor" else fmt_num(g.venda_media_mes, 2)
                dados.append([
                    item(g.codigo, negrito=True),
                    item(p.descricao if p else ""),
                    item(fmt_num(g.dias_estoque, 1), numero=g.dias_estoque, alinhar_direita=True),
                    item(venda_txt, numero=g.venda_media_mes, alinhar_direita=True),
                    item(fmt_pct(g.percentual), numero=g.percentual, alinhar_direita=True),
                    item(fmt_pct(g.acumulado), numero=g.acumulado, alinhar_direita=True),
                    item(g.classificacao, negrito=True),
                ])
            self.tabela.preencher(dados)
            return

        abc = estoque_service.classificacao_abc_por_produto(self.ctx.conn)
        giros = sorted(giro_repo.mapa(self.ctx.conn).values(),
                       key=lambda g: g.venda_media_mes, reverse=True)
        dados = []
        for g in giros:
            p = produtos.get(g.codigo)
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
