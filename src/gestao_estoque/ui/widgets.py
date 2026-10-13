"""Componentes de interface reutilizáveis (cartões, indicadores, tabelas).

Também reúne funções utilitárias de formatação numérica no padrão brasileiro.
"""
from __future__ import annotations

from typing import Iterable, Sequence

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView, QFrame, QHBoxLayout, QHeaderView, QLabel, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from gestao_estoque.ui import tema

# ---------------------------------------------------------------------------
# Formatação
# ---------------------------------------------------------------------------


def fmt_num(v, dec: int = 0) -> str:
    """Formata número no padrão brasileiro (1.234,56)."""
    if v is None:
        return ""
    try:
        x = float(v)
    except (TypeError, ValueError):
        return str(v)
    if dec == 0 and abs(x - round(x)) < 1e-9:
        s = f"{round(x):,}".replace(",", ".")
    else:
        inteiro, _, casas = f"{x:,.{dec}f}".partition(".")
        s = inteiro.replace(",", ".") + ("," + casas if casas else "")
    return s


def fmt_moeda(v) -> str:
    if v is None:
        return ""
    try:
        return "R$ " + fmt_num(v, 2)
    except (TypeError, ValueError):
        return str(v)


def fmt_pct(v, dec: int = 1) -> str:
    if v is None:
        return ""
    try:
        return fmt_num(float(v) * 100, dec) + " %"
    except (TypeError, ValueError):
        return str(v)


# ---------------------------------------------------------------------------
# Cartões e indicadores
# ---------------------------------------------------------------------------


class Cartao(QFrame):
    """Painel branco com borda, título opcional e um layout vertical interno."""

    def __init__(self, titulo: str = "", subtitulo: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("Cartao")
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(16, 14, 16, 16)
        self._layout.setSpacing(10)

        if titulo:
            linha = QVBoxLayout()
            linha.setSpacing(2)
            lbl = QLabel(titulo)
            lbl.setObjectName("TituloCartao")
            linha.addWidget(lbl)
            if subtitulo:
                sub = QLabel(subtitulo)
                sub.setObjectName("SubtituloCartao")
                sub.setWordWrap(True)
                linha.addWidget(sub)
            self._layout.addLayout(linha)

    def corpo(self) -> QVBoxLayout:
        return self._layout

    def adicionar(self, w: QWidget):
        self._layout.addWidget(w)
        return w

    def adicionar_layout(self, layout):
        self._layout.addLayout(layout)
        return layout


class Indicador(QFrame):
    """Cartão de KPI: título pequeno, valor grande colorido e legenda."""

    def __init__(self, titulo: str, valor: str = "0", legenda: str = "",
                 cor: str = tema.AZUL, parent=None):
        super().__init__(parent)
        self.setObjectName("Cartao")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(2)

        self.titulo = QLabel(titulo.upper())
        self.titulo.setObjectName("IndicadorTitulo")

        self.valor = QLabel(valor)
        self.valor.setObjectName("IndicadorValor")
        self.valor.setStyleSheet(f"color: {cor};")

        self.legenda = QLabel(legenda)
        self.legenda.setObjectName("IndicadorSub")
        self.legenda.setWordWrap(True)

        lay.addWidget(self.titulo)
        lay.addWidget(self.valor)
        lay.addWidget(self.legenda)

    def definir(self, valor: str, legenda: str = "", cor: str | None = None):
        self.valor.setText(valor)
        if legenda:
            self.legenda.setText(legenda)
        if cor:
            self.valor.setStyleSheet(f"color: {cor};")


class BarraResumo(QFrame):
    """Faixa horizontal de indicadores."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._lay = QHBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(12)

    def adicionar(self, w: QWidget):
        self._lay.addWidget(w)
        return w


# ---------------------------------------------------------------------------
# Tabelas
# ---------------------------------------------------------------------------


def nova_tabela(cabecalhos: Sequence[str], ordenavel: bool = True) -> QTableWidget:
    t = QTableWidget(0, len(cabecalhos))
    t.setHorizontalHeaderLabels(list(cabecalhos))
    t.verticalHeader().setVisible(False)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setAlternatingRowColors(True)
    t.setSortingEnabled(False)
    t.setWordWrap(False)
    t.horizontalHeader().setStretchLastSection(True)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
    t.setShowGrid(False)
    return t


def item(texto, *, numero=None, alinhar_direita: bool = False, cor: str | None = None,
         negrito: bool = False, tooltip: str | None = None) -> QTableWidgetItem:
    """Cria um QTableWidgetItem. Se ``numero`` for informado, ordena por valor."""
    it = QTableWidgetItem("" if texto is None else str(texto))
    if numero is not None:
        it.setData(Qt.UserRole, float(numero))
    if alinhar_direita:
        it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
    if cor:
        it.setForeground(QColor(cor))
    if negrito:
        f = it.font()
        f.setBold(True)
        it.setFont(f)
    if tooltip:
        it.setToolTip(tooltip)
    return it


class TabelaOrdenavel(QTableWidget):
    """QTableWidget com ordenação numérica correta usando Qt.UserRole."""

    def __init__(self, cabecalhos: Sequence[str], parent=None):
        super().__init__(0, len(cabecalhos), parent)
        self.setHorizontalHeaderLabels(list(cabecalhos))
        self.verticalHeader().setVisible(False)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setAlternatingRowColors(True)
        self.setWordWrap(False)
        self.setShowGrid(False)
        self.setSortingEnabled(True)
        self.horizontalHeader().setStretchLastSection(True)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)

    def preencher(self, linhas: Iterable[Sequence[QTableWidgetItem]]):
        self.setSortingEnabled(False)
        self.setRowCount(0)
        for valores in linhas:
            r = self.rowCount()
            self.insertRow(r)
            for c, it in enumerate(valores):
                self.setItem(r, c, it)
        self.setSortingEnabled(True)


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------


def titulo(texto: str) -> QLabel:
    l = QLabel(texto)
    l.setObjectName("TituloCartao")
    return l


def legenda(texto: str) -> QLabel:
    l = QLabel(texto)
    l.setObjectName("SubtituloCartao")
    l.setWordWrap(True)
    return l


def definir_negrito(widget: QWidget):
    f = widget.font()
    f.setWeight(QFont.Bold)
    widget.setFont(f)
    return widget
