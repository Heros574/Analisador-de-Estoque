"""Manutenção das normas de transferência (personalizada ou padrão)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout,
    QLabel, QMessageBox, QPushButton, QSplitter,
)

from gestao_estoque.exports import export_service
from gestao_estoque.repositories import norma_repo, produto_repo
from gestao_estoque.domain.models import NormaTransferencia
from gestao_estoque.ui.contexto import Contexto
from gestao_estoque.ui.pages.base import PaginaBase
from gestao_estoque.ui.widgets import Cartao, TabelaOrdenavel, criar_filtro, fmt_num, item

CABECALHOS = ["Código", "Descrição", "Usa personalizada?", "Norma personalizada"]


class PaginaNormas(PaginaBase):
    titulo_pagina = "Normas de Transferência / Paletização"
    subtitulo_pagina = "Configuração da norma efetivamente usada no cálculo de reposição"

    def __init__(self, ctx: Contexto, parent=None):
        super().__init__(ctx, parent)
        self._codigo = None

        barra = QHBoxLayout()
        self.btn_exportar = QPushButton("Exportar…")
        self.btn_exportar.clicked.connect(self._exportar)
        barra.addWidget(self.btn_exportar)
        barra.addStretch(1)
        self.root.addLayout(barra)

        splitter = QSplitter(Qt.Horizontal)

        cartao = Cartao("Normas por produto")
        self.tabela = TabelaOrdenavel(CABECALHOS)
        self.tabela.itemSelectionChanged.connect(self._selecionar)
        cartao.adicionar(self.tabela)
        splitter.addWidget(cartao)
        barra.addWidget(QLabel("Filtro:"))
        barra.addWidget(criar_filtro(self.tabela))

        cartao_form = Cartao("Configuração da norma")
        form = QFormLayout()
        form.setSpacing(8)

        self.lbl_codigo = QLabel("—")
        self.lbl_desc = QLabel("—")
        form.addRow("Código", self.lbl_codigo)
        form.addRow("Descrição", self.lbl_desc)

        self.chk = QCheckBox("Utilizar norma de transferência personalizada")
        form.addRow(self.chk)

        self.sp = QDoubleSpinBox()
        self.sp.setRange(0, 1_000_000)
        self.sp.setDecimals(0)
        self.sp.setSingleStep(1)
        form.addRow("Norma personalizada (unidades)", self.sp)

        botoes = QHBoxLayout()
        self.btn_salvar = QPushButton("Salvar")
        self.btn_salvar.setObjectName("Primario")
        self.btn_salvar.clicked.connect(self._salvar)
        botoes.addWidget(self.btn_salvar)
        cartao_form.corpo().addLayout(form)
        cartao_form.corpo().addLayout(botoes)
        splitter.addWidget(cartao_form)
        splitter.setSizes([700, 340])

        self.root.addWidget(splitter, 1)

    def atualizar(self) -> None:
        normas = norma_repo.listar(self.ctx.conn)
        dados = []
        for n in normas:
            p = produto_repo.obter(self.ctx.conn, n.codigo)
            dados.append([
                item(n.codigo, negrito=True),
                item(p.descricao if p else ""),
                item("Sim" if n.usar_personalizada else "Não"),
                item(fmt_num(n.norma_personalizada or 0), numero=n.norma_personalizada or 0,
                     alinhar_direita=True),
            ])
        self.tabela.preencher(dados)

    def _selecionar(self) -> None:
        sel = self.tabela.selectionModel().selectedRows()
        if not sel:
            return
        cod = self.tabela.item(sel[0].row(), 0).text()
        n = norma_repo.obter(self.ctx.conn, cod)
        p = produto_repo.obter(self.ctx.conn, cod)
        if not n:
            n = NormaTransferencia(cod)
        self._codigo = cod
        self.lbl_codigo.setText(cod)
        self.lbl_desc.setText(p.descricao if p else "")
        self.chk.setChecked(n.usar_personalizada)
        self.sp.setValue(float(n.norma_personalizada or 0))

    def _salvar(self) -> None:
        if not self._codigo:
            QMessageBox.information(self, "Normas", "Selecione um produto.")
            return
        n = NormaTransferencia(self._codigo)
        n.usar_personalizada = self.chk.isChecked()
        n.norma_personalizada = self.sp.value() if self.chk.isChecked() else None
        norma_repo.upsert(self.ctx.conn, n)
        self.ctx.conn.commit()
        self.ctx.status(f"Norma atualizada para {self._codigo}")
        self.atualizar()

    def _exportar(self) -> None:
        linhas = norma_repo.listar(self.ctx.conn)
        cab, dados = [], []
        for n in linhas:
            p = produto_repo.obter(self.ctx.conn, n.codigo)
            cab = ["Código", "Descrição", "Usa personalizada", "Norma personalizada"]
            dados.append([n.codigo, p.descricao if p else "", "SIM" if n.usar_personalizada else "NÃO",
                          n.norma_personalizada or 0])
        from gestao_estoque.exports import export_service
        caminho, _ = QFileDialog.getSaveFileName(
            self, "Exportar normas", "normas.xlsx", "Excel (*.xlsx);;CSV (*.csv)")
        if not caminho:
            return
        export_service.exportar_tabela(caminho, "Normas de Transferência", cab, dados)
        self.ctx.status(f"Exportado: {caminho}")
