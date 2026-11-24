"""Controle de reposição: cálculo por regras validadas e geração de relatórios."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFileDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton, QSplitter,
)

from gestao_estoque.exports import export_service
from gestao_estoque.repositories import historico_repo
from gestao_estoque.services import estoque_service
from gestao_estoque.ui import tema
from gestao_estoque.ui.contexto import Contexto
from gestao_estoque.ui.pages.base import PaginaBase
from gestao_estoque.ui.widgets import Cartao, TabelaOrdenavel, criar_filtro, fmt_num, fmt_pct, item, legenda

CABECALHOS = [
    "Código", "Descrição", "Classe", "Posição", "Rua", "Nível", "Capacidade",
    "Norma palete", "Norma transf.", "Estoque", "Disponível", "Est. seg.",
    "Déficit (pallet)", "Sugestão (pallet)", "Sugestão (vol)",
    "Peso total (kg)", "Volume total (m³)", "Confirmação",
    "Projeção", "Volumes pedido", "Cubagem (m³)", "Alertas",
]


class PaginaReposicao(PaginaBase):
    titulo_pagina = "Controle de Reposição"
    subtitulo_pagina = "Cálculos conforme regras da planilha (validados)"

    def __init__(self, ctx: Contexto, parent=None):
        super().__init__(ctx, parent)

        barra = QHBoxLayout()
        self.btn_calcular = QPushButton("Calcular / Atualizar")
        self.btn_calcular.clicked.connect(self.atualizar)
        self.btn_exportar = QPushButton("Exportar relatório…")
        self.btn_exportar.clicked.connect(self._exportar)
        barra.addWidget(self.btn_calcular)
        barra.addWidget(self.btn_exportar)
        barra.addStretch(1)
        self.rotulo_total = QLabel("")
        self.rotulo_total.setObjectName("SubtituloCartao")
        barra.addWidget(self.rotulo_total)
        self.root.addLayout(barra)

        splitter = QSplitter(Qt.Vertical)

        cartao = Cartao("Linhas de reposição")
        self.tabela = TabelaOrdenavel(CABECALHOS)
        cartao.adicionar(self.tabela)
        splitter.addWidget(cartao)
        barra.addWidget(QLabel("Filtro:"))
        barra.addWidget(criar_filtro(self.tabela))

        cartao_hist = Cartao("Histórico de reposições registradas")
        self.tabela_hist = TabelaOrdenavel(
            ["Data", "Código", "Descrição", "Qtd. pallet", "Qtd. volumes",
             "Cubagem (m³)", "Valor", "Usuário"])
        cartao_hist.adicionar(self.tabela_hist)
        splitter.addWidget(cartao_hist)
        splitter.setSizes([600, 180])

        self.root.addWidget(splitter, 1)

    def atualizar(self) -> None:
        todas = estoque_service.calcular_reposicao(self.ctx.conn)
        linhas = [l for l in todas if not l.fora_das_contas]
        fora = len(todas) - len(linhas)
        dados = []
        for l in linhas:
            cor_alert = None
            if l.sugestao_pallet > 0 or l.deficit_pallet > 0:
                cor_alert = tema.AMBAR
            if l.alertas:
                cor_alert = tema.VERMELHO
            dados.append([
                item(l.codigo, negrito=True),
                item(l.descricao),
                item(l.classificacao),
                item(str(l.posicao) if l.posicao is not None else "", negrito=True),
                item(str(l.rua) if l.rua is not None else ""),
                item(str(l.nivel) if l.nivel is not None else ""),
                item(fmt_num(l.capacidade), numero=l.capacidade, alinhar_direita=True),
                item(fmt_num(l.norma_palete), numero=l.norma_palete, alinhar_direita=True),
                item(fmt_num(l.norma_transferencia), numero=l.norma_transferencia, alinhar_direita=True),
                item(fmt_num(l.estoque), numero=l.estoque, alinhar_direita=True),
                item(fmt_num(l.estoque_virtual), numero=l.estoque_virtual, alinhar_direita=True,
                     cor=tema.VERMELHO if l.estoque_virtual < 0 else None),
                item(fmt_num(l.estoque_seguranca, 2), numero=l.estoque_seguranca, alinhar_direita=True),
                item(fmt_num(l.deficit_pallet, 3), numero=l.deficit_pallet, alinhar_direita=True),
                item(fmt_num(l.sugestao_pallet, 2), numero=l.sugestao_pallet, alinhar_direita=True,
                     cor=cor_alert),
                item(fmt_num(l.sugestao_volumes, 2), numero=l.sugestao_volumes, alinhar_direita=True),
                item(fmt_num(l.peso_total_sugerido, 2), numero=l.peso_total_sugerido, alinhar_direita=True),
                item(fmt_num(l.volume_total_sugerido, 3), numero=l.volume_total_sugerido, alinhar_direita=True),
                item(fmt_num(l.confirmacao_pallet), numero=l.confirmacao_pallet, alinhar_direita=True),
                item(fmt_num(l.projecao_estoque, 2), numero=l.projecao_estoque, alinhar_direita=True),
                item(fmt_num(l.volumes_pedido, 2), numero=l.volumes_pedido, alinhar_direita=True),
                item(fmt_num(l.cubagem_pedido, 2), numero=l.cubagem_pedido, alinhar_direita=True),
                item("; ".join(l.alertas) if l.alertas else ""),
            ])
        self.tabela.preencher(dados)
        self.rotulo_total.setText(
            f"{len(linhas)} linha(s) calculada(s)"
            + (f" — {fora} fora das contas (sem saldo e sem venda)" if fora else ""))

        hlin = []
        for h in historico_repo.listar_reposicoes(self.ctx.conn, limite=100):
            hlin.append([
                item(h["data"]),
                item(h["codigo"]),
                item(h["descricao"] or ""),
                item(fmt_num(h["quantidade_pallet"], 2), numero=h["quantidade_pallet"],
                     alinhar_direita=True),
                item(fmt_num(h["quantidade_volumes"], 2), numero=h["quantidade_volumes"],
                     alinhar_direita=True),
                item(fmt_num(h["cubagem_m3"], 2), numero=h["cubagem_m3"], alinhar_direita=True),
                item(fmt_num(h["valor"], 2), numero=h["valor"], alinhar_direita=True),
                item(h["usuario"] or ""),
            ])
        self.tabela_hist.preencher(hlin)

    def _exportar(self) -> None:
        linhas = [l for l in estoque_service.calcular_reposicao(self.ctx.conn)
                  if not l.fora_das_contas]
        cab, dados = export_service.linhas_reposicao(linhas)
        caminho, _ = QFileDialog.getSaveFileName(
            self, "Exportar controle de reposição", "reposicao.xlsx",
            "Excel (*.xlsx);;CSV (*.csv)")
        if not caminho:
            return
        try:
            export_service.exportar_tabela(caminho, "Reposição", cab, dados)
            self.ctx.status(f"Exportado: {caminho}")
        except Exception as e:
            QMessageBox.critical(self, "Erro ao exportar", str(e))
