"""Janela dedicada de detalhes de um indicador e modal da classificação ABC.

Em vez de uma tela por indicador, há **uma única janela parametrizada**
(:class:`JanelaDetalheIndicador`): cada indicador do painel fornece uma
:class:`EspecificacaoDetalhe` — título, valor consolidado, critério de cálculo
e a tabela com os registros reais que originaram o número.

A montagem dos dados é delegada a ``gestao_estoque.api.detalhes`` (fonte única
de verdade compartilhada com o front-end React).
"""
from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout, QLabel, QMessageBox,
    QPushButton, QVBoxLayout,
)

from gestao_estoque import config
from gestao_estoque.api import detalhes as api_detalhes
from gestao_estoque.exports import export_service
from gestao_estoque.ui import tema
from gestao_estoque.ui.contexto import Contexto
from gestao_estoque.ui.widgets import (
    TabelaOrdenavel, criar_filtro, item,
)

# Cada célula é ``(texto, valor)``: quando ``valor`` é numérico, a coluna é
# alinhada à direita e ordenada pelo número (via ``Qt.UserRole``).
Celula = tuple[str, float | None]

nome_produto = api_detalhes.nome_produto


@dataclass(frozen=True)
class EspecificacaoDetalhe:
    chave: str
    titulo: str
    valor: str
    unidade: str
    criterio: str
    cabecalhos: tuple[str, ...]
    linhas: list[list[Celula]]


def especificacao(ctx: Contexto, chave: str, ind=None) -> EspecificacaoDetalhe:
    """Monta a especificação de detalhe do indicador ``chave``."""
    d = api_detalhes.detalhe_indicador(ctx.conn, chave, ind=ind)
    linhas: list[list[Celula]] = [
        [(c["t"], c["v"]) for c in linha]
        for linha in d["linhas"]
    ]
    return EspecificacaoDetalhe(
        chave=d["chave"],
        titulo=d["titulo"],
        valor=d["valor"],
        unidade=d["unidade"],
        criterio=d["criterio"],
        cabecalhos=tuple(d["colunas"]),
        linhas=linhas,
    )


# ---------------------------------------------------------------------------
# Janela de detalhe (parametrizada)
# ---------------------------------------------------------------------------

class JanelaDetalheIndicador(QDialog):
    """Janela separada (não modal) com os registros que compõem um indicador."""

    def __init__(self, espec: EspecificacaoDetalhe, parent=None):
        super().__init__(parent)
        self.especificacao = espec
        self.setWindowTitle(f"Detalhe — {espec.titulo}")
        self.setModal(False)
        self.resize(760, 520)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)

        titulo = QLabel(espec.titulo)
        titulo.setObjectName("TituloCartao")
        lay.addWidget(titulo)

        # Valor consolidado + unidade.
        linha_valor = QHBoxLayout()
        linha_valor.setSpacing(6)
        self.valor = QLabel(espec.valor)
        self.valor.setObjectName("IndicadorValor")
        self.valor.setStyleSheet(f"color: {tema.MARCA};")
        linha_valor.addWidget(self.valor, 0, Qt.AlignBottom)
        self.unidade = QLabel(espec.unidade)
        self.unidade.setObjectName("IndicadorUnidade")
        linha_valor.addWidget(self.unidade, 0, Qt.AlignBottom)
        linha_valor.addStretch(1)
        self.total = QLabel(f"{len(espec.linhas)} registro(s)")
        self.total.setObjectName("SubtituloCartao")
        linha_valor.addWidget(self.total, 0, Qt.AlignBottom)
        lay.addLayout(linha_valor)

        criterio = QLabel(espec.criterio)
        criterio.setObjectName("SubtituloCartao")
        criterio.setWordWrap(True)
        lay.addWidget(criterio)

        # Tabela + filtro reutilizados dos componentes existentes.
        self.tabela = TabelaOrdenavel(list(espec.cabecalhos))
        self.filtro = criar_filtro(self.tabela, "Pesquisar nos registros…")
        lay.addWidget(self.filtro)

        self.vazio = QLabel("Nenhum registro para este indicador.")
        self.vazio.setObjectName("SubtituloCartao")
        self.vazio.setAlignment(Qt.AlignCenter)
        self.vazio.setVisible(not espec.linhas)
        lay.addWidget(self.vazio)

        self.tabela.setVisible(bool(espec.linhas))
        lay.addWidget(self.tabela, 1)

        self._preencher(espec.linhas)

        barra_botoes = QHBoxLayout()
        self.btn_exportar = QPushButton("Exportar planilha…")
        self.btn_exportar.clicked.connect(self._exportar)
        barra_botoes.addWidget(self.btn_exportar)
        barra_botoes.addStretch(1)
        botoes = QDialogButtonBox(QDialogButtonBox.Close)
        botoes.rejected.connect(self.close)
        barra_botoes.addWidget(botoes)
        lay.addLayout(barra_botoes)

    def _exportar(self, caminho: str | None = None) -> str | None:
        if not caminho:
            sugestao = f"{self.especificacao.titulo}.xlsx".replace(" ", "_").replace("/", "-")
            padrao = str(config.EXPORT_DIR / sugestao)
            caminho, _ = QFileDialog.getSaveFileName(
                self,
                "Exportar detalhamento",
                padrao,
                "Excel (*.xlsx);;CSV (*.csv)",
            )
        if not caminho:
            return None
        try:
            dados = [
                [numero if numero is not None else texto for texto, numero in linha]
                for linha in self.especificacao.linhas
            ]
            export_service.exportar_tabela(
                caminho,
                self.especificacao.titulo,
                list(self.especificacao.cabecalhos),
                dados,
            )
            return caminho
        except Exception as e:
            QMessageBox.critical(self, "Erro ao exportar", str(e))
            return None

    def _preencher(self, linhas: list[list[Celula]]) -> None:
        dados = []
        for linha in linhas:
            celulas = []
            for col, (texto, numero) in enumerate(linha):
                celulas.append(item(
                    texto, numero=numero,
                    alinhar_direita=numero is not None,
                    negrito=col == 0 and numero is None,
                ))
            dados.append(celulas)
        self.tabela.preencher(dados)


# ---------------------------------------------------------------------------
# Modal da classificação ABC (apenas nomes)
# ---------------------------------------------------------------------------

class JanelaCategoriaABC(QDialog):
    """Modal interno: somente os nomes dos produtos de uma categoria ABC."""

    def __init__(self, categoria: str, nomes: list[str], parent=None):
        super().__init__(parent)
        self.categoria = categoria
        self.nomes = nomes
        self.setWindowTitle(f"Classificação ABC — Categoria {categoria}")
        self.setModal(True)
        self.resize(520, 460)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)

        titulo = QLabel(f"Produtos da categoria {categoria}")
        titulo.setObjectName("TituloCartao")
        lay.addWidget(titulo)
        sub = QLabel(f"{len(nomes)} produto(s)")
        sub.setObjectName("SubtituloCartao")
        lay.addWidget(sub)

        tabela = TabelaOrdenavel(("Produto",))
        tabela.setVisible(bool(nomes))
        tabela.preencher([[item(nome)] for nome in nomes])
        lay.addWidget(tabela, 1)

        if not nomes:
            vazio = QLabel("Nenhum produto nesta categoria.")
            vazio.setObjectName("SubtituloCartao")
            vazio.setAlignment(Qt.AlignCenter)
            lay.addWidget(vazio)

        barra_botoes = QHBoxLayout()
        self.btn_exportar = QPushButton("Exportar planilha…")
        self.btn_exportar.clicked.connect(self._exportar)
        barra_botoes.addWidget(self.btn_exportar)
        barra_botoes.addStretch(1)
        botoes = QDialogButtonBox(QDialogButtonBox.Close)
        botoes.rejected.connect(self.reject)
        barra_botoes.addWidget(botoes)
        lay.addLayout(barra_botoes)
        self.tabela = tabela

    def _exportar(self, caminho: str | None = None) -> str | None:
        if not caminho:
            sugestao = f"Categoria_ABC_{self.categoria}.xlsx"
            padrao = str(config.EXPORT_DIR / sugestao)
            caminho, _ = QFileDialog.getSaveFileName(
                self,
                "Exportar categoria ABC",
                padrao,
                "Excel (*.xlsx);;CSV (*.csv)",
            )
        if not caminho:
            return None
        try:
            export_service.exportar_tabela(
                caminho,
                f"Categoria ABC {self.categoria}",
                ["Produto"],
                [[nome] for nome in self.nomes],
            )
            return caminho
        except Exception as e:
            QMessageBox.critical(self, "Erro ao exportar", str(e))
            return None
