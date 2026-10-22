"""Cadastro de produtos: consulta, criação, edição e exclusão.

Campos editados manualmente podem ser marcados para serem preservados em
futuras importações da planilha (estratégia "preservar_manual").
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout,
    QLabel, QLineEdit, QMessageBox, QPushButton, QSplitter, QVBoxLayout, QWidget,
)

from gestao_estoque.exports import export_service
from gestao_estoque.importers.numeros import parse_numero
from gestao_estoque.repositories import produto_repo
from gestao_estoque.domain.models import Produto
from gestao_estoque.ui import tema
from gestao_estoque.ui.contexto import Contexto
from gestao_estoque.ui.pages.base import PaginaBase
from gestao_estoque.ui.widgets import Cartao, TabelaOrdenavel, fmt_moeda, fmt_num, item, legenda

CABECALHOS = ["Código", "Descrição", "Un.", "Estoque", "Reservado", "Disponível",
              "Faturado/mês", "Dias est.", "Carteira", "Valor unit.", "Origem", "Manual"]

CAMPOS_NUM = [
    ("estoque", "Estoque"), ("reservado_oc", "Reservado OC"),
    ("reservado", "Reservado"), ("produzir", "Produzir"),
    ("disponivel", "Disponível (estoque virtual)"), ("faturado", "Faturado (venda/mês)"),
    ("estoque_fabalmgal", "Estoque FAB/AL/MG"), ("reservfabalmgal", "Reservado FAB/AL/MG"),
    ("dias_estoque", "Dias de estoque"),
]


class PaginaProdutos(PaginaBase):
    titulo_pagina = "Produtos"
    subtitulo_pagina = "Cadastro e edição manual dos produtos do estoque"

    def __init__(self, ctx: Contexto, parent=None):
        super().__init__(ctx, parent)
        self._codigo_atual: str | None = None
        self._produto_original: Produto | None = None

        # --- barra de ferramentas ---
        barra = QHBoxLayout()
        self.busca = QLineEdit()
        self.busca.setPlaceholderText("Buscar por código ou descrição…")
        self.busca.setClearButtonEnabled(True)
        self.busca.returnPressed.connect(self.atualizar)
        self.ordem = QComboBox()
        self.ordem.addItems(["codigo", "descricao", "estoque", "disponivel",
                             "dias_estoque", "carteira"])
        self.btn_buscar = QPushButton("Buscar")
        self.btn_buscar.clicked.connect(self.atualizar)
        self.btn_novo = QPushButton("Novo")
        self.btn_novo.clicked.connect(self._novo)
        self.btn_exportar = QPushButton("Exportar…")
        self.btn_exportar.clicked.connect(self._exportar)
        for w in (self.busca, self.ordem, self.btn_buscar, self.btn_novo, self.btn_exportar):
            barra.addWidget(w)
        barra.insertWidget(0, QLabel("Busca:"))
        self.busca.setMinimumWidth(240)
        barra.addStretch(1)
        self.rotulo_contagem = QLabel("")
        self.rotulo_contagem.setObjectName("SubtituloCartao")
        barra.addWidget(self.rotulo_contagem)
        self.root.addLayout(barra)

        # --- tabela + formulário ---
        splitter = QSplitter(Qt.Horizontal)

        cartao_tab = Cartao("Produtos")
        self.tabela = TabelaOrdenavel(CABECALHOS)
        self.tabela.itemSelectionChanged.connect(self._selecionar)
        cartao_tab.adicionar(self.tabela)
        splitter.addWidget(cartao_tab)

        cartao_form = Cartao("Ficha do produto")
        form = QFormLayout()
        form.setSpacing(8)

        self.ed_codigo = QLineEdit()
        self.ed_codigo.setPlaceholderText("código do produto")
        self.ed_descricao = QLineEdit()
        self.ed_unidade = QLineEdit()
        self.ed_empresa = QLineEdit()

        self.spins: dict[str, QDoubleSpinBox] = {}
        form.addRow("Código*", self.ed_codigo)
        form.addRow("Descrição", self.ed_descricao)
        form.addRow("Unidade", self.ed_unidade)
        form.addRow("Empresa", self.ed_empresa)
        for campo, rotulo in CAMPOS_NUM:
            sp = QDoubleSpinBox()
            sp.setDecimals(3)
            sp.setRange(-1_000_000_000, 1_000_000_000)
            sp.setGroupSeparatorShown(True)
            self.spins[campo] = sp
            form.addRow(rotulo, sp)

        self.ed_valor = QLineEdit()
        self.ed_valor.setPlaceholderText("ex.: 12.50 (vazio = não informado)")
        self.ed_cubagem = QLineEdit()
        self.ed_cubagem.setPlaceholderText("ex.: 0.085 (vazio = não informado)")
        form.addRow("Valor unitário (R$)", self.ed_valor)
        form.addRow("Cubagem unitária (m³)", self.ed_cubagem)

        self.chk_manual = QCheckBox("Marcar campos alterados como edição manual")
        self.chk_manual.setChecked(True)
        self.chk_manual.setToolTip(
            "Campos marcados manualmente não são sobrescritos ao reimportar a planilha.")
        form.addRow(self.chk_manual)

        self.rotulo_manuais = QLabel("Campos manuais: —")
        self.rotulo_manuais.setObjectName("SubtituloCartao")
        form.addRow(self.rotulo_manuais)

        cartao_form.corpo().addLayout(form)

        botoes = QHBoxLayout()
        self.btn_salvar = QPushButton("Salvar")
        self.btn_salvar.setObjectName("Primario")
        self.btn_salvar.clicked.connect(self._salvar)
        self.btn_excluir = QPushButton("Excluir")
        self.btn_excluir.setObjectName("Perigo")
        self.btn_excluir.clicked.connect(self._excluir)
        botoes.addWidget(self.btn_salvar)
        botoes.addWidget(self.btn_excluir)
        cartao_form.corpo().addLayout(botoes)
        splitter.addWidget(cartao_form)
        splitter.setSizes([720, 360])

        self.root.addWidget(splitter, 1)

    # ------------------------------------------------------------------
    def atualizar(self) -> None:
        busca = self.busca.text().strip()
        produtos = produto_repo.listar(self.ctx.conn, busca=busca, ordem=self.ordem.currentText(),
                                       limite=5000)
        linhas = []
        for p in produtos:
            manuais = ", ".join(sorted(p.manual_set)) or "—"
            linhas.append([
                item(p.codigo, negrito=True),
                item(p.descricao),
                item(p.unidade),
                item(fmt_num(p.estoque), numero=p.estoque, alinhar_direita=True),
                item(fmt_num(p.reservado), numero=p.reservado, alinhar_direita=True),
                item(fmt_num(p.disponivel), numero=p.disponivel, alinhar_direita=True,
                     cor=tema.VERMELHO if p.disponivel < 0 else None),
                item(fmt_num(p.faturado), numero=p.faturado, alinhar_direita=True),
                item(fmt_num(p.dias_estoque, 1), numero=p.dias_estoque, alinhar_direita=True),
                item(fmt_num(p.carteira, 2), numero=p.carteira, alinhar_direita=True),
                item(fmt_moeda(p.valor_unitario) if p.valor_unitario is not None else "",
                     numero=p.valor_unitario or 0, alinhar_direita=True),
                item(p.origem),
                item(manuais),
            ])
        self.tabela.preencher(linhas)
        self.rotulo_contagem.setText(f"{len(produtos)} produto(s) exibido(s)")

    # ------------------------------------------------------------------
    def _selecionar(self) -> None:
        sel = self.tabela.selectionModel().selectedRows()
        if not sel:
            return
        cod = self.tabela.item(sel[0].row(), 0).text()
        p = produto_repo.obter(self.ctx.conn, cod)
        if not p:
            return
        self._codigo_atual = p.codigo
        self._produto_original = p
        self.ed_codigo.setText(p.codigo)
        self.ed_codigo.setReadOnly(True)
        self.ed_descricao.setText(p.descricao)
        self.ed_unidade.setText(p.unidade)
        self.ed_empresa.setText(p.empresa)
        for campo, _ in CAMPOS_NUM:
            self.spins[campo].setValue(float(getattr(p, campo) or 0.0))
        self.ed_valor.setText("" if p.valor_unitario is None else str(p.valor_unitario))
        self.ed_cubagem.setText("" if p.cubagem_unitaria is None else str(p.cubagem_unitaria))
        self.rotulo_manuais.setText("Campos manuais: " + (", ".join(sorted(p.manual_set)) or "—"))

    def _novo(self) -> None:
        self._codigo_atual = None
        self._produto_original = None
        self.ed_codigo.setReadOnly(False)
        self.ed_codigo.clear()
        self.ed_descricao.clear()
        self.ed_unidade.clear()
        self.ed_empresa.clear()
        for sp in self.spins.values():
            sp.setValue(0.0)
        self.ed_valor.clear()
        self.ed_cubagem.clear()
        self.rotulo_manuais.setText("Campos manuais: —")
        self.ed_codigo.setFocus()

    def _ler_form(self) -> Produto | None:
        codigo = self.ed_codigo.text().strip()
        if not codigo:
            QMessageBox.warning(self, "Produtos", "Informe o código do produto.")
            return None
        if not self.ed_descricao.text().strip():
            QMessageBox.warning(self, "Produtos", "Informe a descrição do produto.")
            return None
        p = Produto(codigo=codigo)
        p.descricao = self.ed_descricao.text().strip()
        p.unidade = self.ed_unidade.text().strip()
        p.empresa = self.ed_empresa.text().strip()
        for campo, _ in CAMPOS_NUM:
            setattr(p, campo, float(self.spins[campo].value()))
        p.valor_unitario = _opcional(self.ed_valor.text())
        p.cubagem_unitaria = _opcional(self.ed_cubagem.text())
        return p

    def _salvar(self) -> None:
        novo = self._ler_form()
        if novo is None:
            return
        original = self._produto_original
        if original and original.codigo != novo.codigo:
            # código alterado: renomear (exclui antigo e insere novo)
            produto_repo.excluir(self.ctx.conn, original.codigo)
        manuais: list[str] = []
        if self.chk_manual.isChecked() and original is not None:
            for campo in ["descricao", "unidade", "empresa", "valor_unitario",
                          "cubagem_unitaria"] + [c for c, _ in CAMPOS_NUM]:
                if _mudou(getattr(original, campo), getattr(novo, campo)):
                    manuais.append(campo)
        # A marca "sem saldo" vem da origem: só é removida quando o estoque
        # é informado à mão (aí o produto está no galpão).
        novo.sem_saldo = original.sem_saldo if original is not None else False
        if original is not None and _mudou(original.estoque, novo.estoque):
            novo.sem_saldo = False
        novo.origem = "Manual"
        from datetime import datetime
        novo.atualizado_em = datetime.now().isoformat(timespec="seconds")
        produto_repo.upsert(self.ctx.conn, novo, marcar_manual=manuais)
        self.ctx.conn.commit()
        self.ctx.status(f"Produto {novo.codigo} salvo "
                        + (f"({len(manuais)} campo(s) manual(is))" if manuais else ""))
        self._codigo_atual = novo.codigo
        self.atualizar()
        self._selecionar_codigo(novo.codigo)

    def _excluir(self) -> None:
        cod = self.ed_codigo.text().strip()
        if not cod:
            return
        if QMessageBox.question(self, "Excluir produto",
                                f"Excluir o produto {cod} e dados relacionados "
                                "(posições, normas, giro)?") != QMessageBox.Yes:
            return
        produto_repo.excluir(self.ctx.conn, cod)
        self.ctx.conn.commit()
        self.ctx.status(f"Produto {cod} excluído.")
        self._novo()
        self.atualizar()

    def _exportar(self) -> None:
        produtos = produto_repo.listar(self.ctx.conn, limite=100000)
        cab, dados = export_service.linhas_produtos(produtos)
        caminho, filtro = QFileDialog.getSaveFileName(
            self, "Exportar produtos", "produtos.xlsx",
            "Excel (*.xlsx);;CSV (*.csv)")
        if not caminho:
            return
        try:
            export_service.exportar_tabela(caminho, "Produtos", cab, dados)
            self.ctx.status(f"Exportado: {caminho}")
        except Exception as e:
            QMessageBox.critical(self, "Erro ao exportar", str(e))

    def _selecionar_codigo(self, codigo: str) -> None:
        for r in range(self.tabela.rowCount()):
            if self.tabela.item(r, 0) and self.tabela.item(r, 0).text() == codigo:
                self.tabela.selectRow(r)
                return


def _opcional(texto: str):
    """Converte um campo opcional digitado (vazio ou inválido => None).

    Usa a mesma normalização numérica da importação (aceita ``12.5`` e
    ``12,5``; vazio ou texto não numérico resulta em ``None``).
    """
    return parse_numero(texto)


def _mudou(a, b) -> bool:
    if a is None and b is None:
        return False
    try:
        return abs(float(a) - float(b)) > 1e-9
    except (TypeError, ValueError):
        return str(a) != str(b)
