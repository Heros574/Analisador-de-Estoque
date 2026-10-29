"""Componentes de interface reutilizáveis (cartões, indicadores, tabelas).

Também reúne funções utilitárias de formatação numérica no padrão brasileiro.
"""
from __future__ import annotations

import unicodedata
from typing import Callable, Iterable, Sequence

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QDialogButtonBox, QFrame, QHBoxLayout, QHeaderView,
    QLabel, QLayout, QLineEdit, QListWidget, QSizePolicy, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from gestao_estoque.ui import tema


def normalizar_busca(texto: str | None) -> str:
    """Minúsculas sem acentos, para filtros tolerantes a digitação."""
    if not texto:
        return ""
    base = unicodedata.normalize("NFD", str(texto))
    return "".join(c for c in base if unicodedata.category(c) != "Mn").casefold()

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
    """Cartão de KPI: título pequeno, valor grande colorido, unidade e legenda.

    Aceita ``unidade`` (sufixo curto exibido ao lado do valor), ``dica`` (balão
    explicativo no hover) e ``ao_clicar`` para abrir o detalhamento
    (drill-down) dos itens em uma janela dedicada.
    """

    def __init__(self, titulo: str, valor: str = "0", legenda: str = "",
                 cor: str = tema.MARCA, parent=None,
                 dica: str = "",
                 unidade: str = "",
                 ao_clicar: Callable[[], None] | None = None):
        super().__init__(parent)
        self.setObjectName("Cartao")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(2)

        self.titulo = QLabel(titulo.upper())
        self.titulo.setObjectName("IndicadorTitulo")

        # Valor + unidade na mesma linha (a unidade é discreta, rente à base).
        linha_valor = QHBoxLayout()
        linha_valor.setContentsMargins(0, 0, 0, 0)
        linha_valor.setSpacing(6)

        self.valor = QLabel(valor)
        self.valor.setObjectName("IndicadorValor")
        self.valor.setStyleSheet(f"color: {cor};")
        linha_valor.addWidget(self.valor, 0, Qt.AlignBottom)

        self.unidade = QLabel(unidade)
        self.unidade.setObjectName("IndicadorUnidade")
        self.unidade.setVisible(bool(unidade))
        linha_valor.addWidget(self.unidade, 0, Qt.AlignBottom)
        linha_valor.addStretch(1)

        self.legenda = QLabel(legenda)
        self.legenda.setObjectName("IndicadorSub")
        self.legenda.setWordWrap(True)

        lay.addWidget(self.titulo)
        lay.addLayout(linha_valor)
        lay.addWidget(self.legenda)

        self._dica = dica
        self._ao_clicar: Callable[[], None] | None = None
        self._atualizar_tooltip()
        if ao_clicar is not None:
            self.definir_clique(ao_clicar)

    def definir(self, valor: str, legenda: str = "", cor: str | None = None):
        self.valor.setText(valor)
        if legenda:
            self.legenda.setText(legenda)
        if cor:
            self.valor.setStyleSheet(f"color: {cor};")

    def definir_clique(self, fn: Callable[[], None]) -> None:
        self._ao_clicar = fn
        self.setCursor(Qt.PointingHandCursor)
        # Estado visual de clique + foco de teclado (acessibilidade).
        self.setProperty("clicavel", "true")
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(self.titulo.text())
        self._atualizar_tooltip()
        # Reaplica o QSS para o novo estado (hover/foco) ter efeito.
        estilo = self.style()
        if estilo is not None:
            estilo.unpolish(self)
            estilo.polish(self)

    def _atualizar_tooltip(self) -> None:
        partes = [p for p in (self._dica,
                              "Clique para ver os itens deste indicador"
                              if self._ao_clicar else "") if p]
        self.setToolTip("\n\n".join(partes))

    def mousePressEvent(self, event) -> None:
        if self._ao_clicar is not None and event.button() == Qt.LeftButton:
            self._ao_clicar()
        super().mousePressEvent(event)

    def keyPressEvent(self, event) -> None:
        if self._ao_clicar is not None and event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self._ao_clicar()
            return
        super().keyPressEvent(event)


class LayoutFluxo(QLayout):
    """Layout que distribui widgets em linhas, quebrando conforme a largura.

    Ideal para barras de indicadores responsivas: evita rolagem horizontal e
    cortes de conteúdo em telas estreitas (tablets/notebooks). O espaço restante
    de cada linha é distribuído igualmente entre os cartões.
    """

    def __init__(self, parent=None, espacamento_h: int = 12, espacamento_v: int = 12,
                 largura_item: int = 0, max_por_linha: int = 0):
        super().__init__(parent)
        self._itens: list = []
        self._esp_h = espacamento_h
        self._esp_v = espacamento_v
        self._largura_item = largura_item          # largura mínima desejada por item
        self._max_por_linha = max_por_linha        # 0 = sem limite
        self.setContentsMargins(0, 0, 0, 0)

    # -- contrato de QLayout ------------------------------------------------
    def addItem(self, item):  # noqa: N802 (API do Qt)
        self._itens.append(item)

    def count(self) -> int:
        return len(self._itens)

    def itemAt(self, index):  # noqa: N802
        return self._itens[index] if 0 <= index < len(self._itens) else None

    def takeAt(self, index):  # noqa: N802
        return self._itens.pop(index) if 0 <= index < len(self._itens) else None

    def expandingDirections(self):  # noqa: N802
        return Qt.Orientations(Qt.Orientation(0))

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, largura: int) -> int:  # noqa: N802
        return self._distribuir(QRect(0, 0, largura, 0), aplicar=False)

    def setGeometry(self, rect):  # noqa: N802
        super().setGeometry(rect)
        self._distribuir(rect, aplicar=True)

    def sizeHint(self):  # noqa: N802
        return self.minimumSize()

    def minimumSize(self):  # noqa: N802
        tamanho = QSize()
        for item in self._itens:
            tamanho = tamanho.expandedTo(item.minimumSize())
        m = self.contentsMargins()
        return tamanho + QSize(m.left() + m.right(), m.top() + m.bottom())

    # -- disposição ---------------------------------------------------------
    def _visiveis(self) -> list:
        return [it for it in self._itens
                if it.widget() is None or not it.widget().isHidden()]

    def _largura_base(self, itens: list) -> int:
        if self._largura_item:
            return self._largura_item
        return max((it.sizeHint().width() for it in itens), default=1)

    def _linhas(self, largura_util: int):
        itens = self._visiveis()
        if not itens:
            return []
        base = self._largura_base(itens)
        capacidade = max(1, (largura_util + self._esp_h) // (base + self._esp_h))
        if self._max_por_linha:
            capacidade = min(capacidade, self._max_por_linha)
        return [itens[i:i + capacidade] for i in range(0, len(itens), capacidade)]

    def _distribuir(self, rect: QRect, aplicar: bool) -> int:
        m = self.contentsMargins()
        x0 = rect.x() + m.left()
        y0 = rect.y() + m.top()
        largura_util = rect.width() - m.left() - m.right()
        if largura_util <= 0:
            largura_util = self.sizeHint().width()

        y = y0
        altura_total = 0
        for linha in self._linhas(max(largura_util, 1)):
            altura = max(item.sizeHint().height() for item in linha)
            n = len(linha)
            largura = (largura_util - self._esp_h * (n - 1)) // n
            x = x0
            for idx, item in enumerate(linha):
                # O último item da linha absorve o arredondamento (preenche a linha).
                larg = largura_util - (x - x0) if idx == n - 1 else largura
                if aplicar:
                    item.setGeometry(QRect(x, y, max(larg, 1), altura))
                x += larg + self._esp_h
            y += altura + self._esp_v
            altura_total += altura + self._esp_v
        if altura_total:
            altura_total -= self._esp_v
        altura_total += m.top() + m.bottom()
        return altura_total if not aplicar else 0


class BarraResumo(QFrame):
    """Faixa responsiva de indicadores (quebra em linhas conforme a largura)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("BarraResumo")
        # Cartões de ~280 px de largura mínima, no máximo 4 por linha (linhas
        # equilibradas; em telas estreitas quebra em menos colunas).
        self._lay = LayoutFluxo(self, espacamento_h=12, espacamento_v=12,
                                largura_item=280, max_por_linha=4)
        politica = self.sizePolicy()
        politica.setHeightForWidth(True)
        self.setSizePolicy(politica)

    def adicionar(self, w: QWidget):
        self._lay.addWidget(w)
        return w


class FaixaAtualizacao(QFrame):
    """Faixa discreta que informa quando os dados foram atualizados pela última vez."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("FaixaAtualizacao")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 10, 16, 10)
        lay.setSpacing(12)

        acento = QFrame()
        acento.setObjectName("FaixaAcento")
        acento.setFixedWidth(4)
        acento.setMinimumHeight(32)
        lay.addWidget(acento)

        coluna = QVBoxLayout()
        coluna.setSpacing(1)
        self.rotulo = QLabel("Última atualização dos dados")
        self.rotulo.setObjectName("FaixaRotulo")
        self.valor = QLabel("—")
        self.valor.setObjectName("FaixaValor")
        coluna.addWidget(self.rotulo)
        coluna.addWidget(self.valor)
        lay.addLayout(coluna)

        lay.addStretch(1)
        self.detalhe = QLabel("")
        self.detalhe.setObjectName("FaixaDetalhe")
        self.detalhe.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.detalhe.setWordWrap(True)
        lay.addWidget(self.detalhe)

    def definir(self, valor: str, detalhe: str = "") -> None:
        self.valor.setText(valor)
        self.detalhe.setText(detalhe)


class ItemAlerta(QFrame):
    """Linha de alerta com hierarquia visual: título, descrição e quantidade.

    A gravidade (``critico``, ``aviso``, ``info`` ou ``positivo``) define a cor
    da borda lateral e do número. A linha pode ser clicável para o detalhamento.
    """

    def __init__(self, gravidade: str, titulo: str, descricao: str = "",
                 quantidade=None, unidade: str = "", parent=None,
                 ao_clicar: Callable[[], None] | None = None):
        super().__init__(parent)
        self.setObjectName("AlertaItem")
        self.setProperty("gravidade", gravidade)
        cor = tema.COR_GRAVIDADE.get(gravidade, tema.CINZA_SUAVE)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 10, 16, 10)
        lay.setSpacing(12)

        badge = QLabel("i" if gravidade == "info" else "!")
        badge.setObjectName("AlertaBadge")
        badge.setProperty("gravidade", gravidade)
        badge.setAlignment(Qt.AlignCenter)
        badge.setFixedSize(22, 22)
        lay.addWidget(badge, 0, Qt.AlignTop)

        coluna = QVBoxLayout()
        coluna.setSpacing(2)
        lbl_titulo = QLabel(titulo)
        lbl_titulo.setObjectName("AlertaTitulo")
        coluna.addWidget(lbl_titulo)
        if descricao:
            lbl_desc = QLabel(descricao)
            lbl_desc.setObjectName("AlertaDescricao")
            lbl_desc.setWordWrap(True)
            coluna.addWidget(lbl_desc)
        lay.addLayout(coluna, 1)

        if quantidade is not None:
            col_qtd = QVBoxLayout()
            col_qtd.setSpacing(0)
            rotulo = QLabel(str(quantidade))
            rotulo.setObjectName("AlertaQtd")
            rotulo.setStyleSheet(f"color: {cor};")
            rotulo.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            col_qtd.addWidget(rotulo)
            if unidade:
                lbl_un = QLabel(unidade)
                lbl_un.setObjectName("AlertaUnidade")
                lbl_un.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
                col_qtd.addWidget(lbl_un)
            lay.addLayout(col_qtd)

        self._ao_clicar = ao_clicar
        if ao_clicar is not None:
            self.setProperty("clicavel", "true")
            self.setCursor(Qt.PointingHandCursor)
            self.setToolTip("Clique para ver os itens deste alerta")

    def mousePressEvent(self, event) -> None:
        if self._ao_clicar is not None and event.button() == Qt.LeftButton:
            self._ao_clicar()
        super().mousePressEvent(event)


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

    def setItem(self, row, column, item):
        if item is not None:
            item.setTextAlignment(Qt.AlignCenter)
        super().setItem(row, column, item)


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
        for edit in getattr(self, "_filtros", []):
            edit._reaplicar()


def criar_filtro(tabela: QTableWidget, placeholder: str = "Filtrar…") -> QLineEdit:
    """Caixa de filtro instantâneo (insensível a maiúsculas/acentos) para a tabela.

    O filtro sobrevive a recargas: é reaplicado a cada ``preencher()``.
    """
    edit = QLineEdit()
    edit.setPlaceholderText(placeholder)
    edit.setClearButtonEnabled(True)
    edit.setMinimumWidth(220)

    def aplicar() -> None:
        alvo = normalizar_busca(edit.text())
        for r in range(tabela.rowCount()):
            if not alvo:
                tabela.setRowHidden(r, False)
                continue
            visivel = any(
                alvo in normalizar_busca(
                    tabela.item(r, c).text() if tabela.item(r, c) else "")
                for c in range(tabela.columnCount()))
            tabela.setRowHidden(r, not visivel)

    edit.textChanged.connect(lambda _t: aplicar())
    edit._reaplicar = aplicar  # type: ignore[attr-defined]
    filtros = getattr(tabela, "_filtros", None)
    if filtros is None:
        filtros = tabela._filtros = []  # type: ignore[attr-defined]
    filtros.append(edit)
    return edit


class DialogoLista(QDialog):
    """Diálogo de drill-down: lista rolável de itens com filtro próprio."""

    def __init__(self, titulo: str, itens: Sequence[str], parent=None):
        super().__init__(parent)
        self.setWindowTitle(titulo)
        self.resize(560, 440)
        lay = QVBoxLayout(self)

        self.rotulo = QLabel("")
        self.rotulo.setObjectName("SubtituloCartao")
        lay.addWidget(self.rotulo)

        self.filtro = QLineEdit()
        self.filtro.setPlaceholderText("Filtrar…")
        self.filtro.setClearButtonEnabled(True)
        self.filtro.textChanged.connect(lambda _t: self._filtrar())
        lay.addWidget(self.filtro)

        self.lista = QListWidget()
        for texto in itens:
            self.lista.addItem(texto)
        lay.addWidget(self.lista, 1)

        botoes = QDialogButtonBox(QDialogButtonBox.Close)
        botoes.setCenterButtons(True)
        botoes.rejected.connect(self.reject)
        lay.addWidget(botoes)
        self._filtrar()

    def _filtrar(self) -> None:
        alvo = normalizar_busca(self.filtro.text())
        visiveis = 0
        for i in range(self.lista.count()):
            it = self.lista.item(i)
            ok = not alvo or alvo in normalizar_busca(it.text())
            it.setHidden(not ok)
            visiveis += ok
        total = self.lista.count()
        self.rotulo.setText(f"Exibindo {visiveis} de {total} item(ns)")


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
