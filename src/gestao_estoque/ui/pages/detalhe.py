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
    QDialog, QDialogButtonBox, QFileDialog, QFrame, QHBoxLayout, QLabel,
    QMessageBox, QPushButton, QVBoxLayout,
)

from gestao_estoque import config
from gestao_estoque.api import detalhes as api_detalhes
from gestao_estoque.exports import export_service
from gestao_estoque.services import estoque_service
from gestao_estoque.ui import tema
from gestao_estoque.ui.contexto import Contexto
from gestao_estoque.ui.widgets import (
    TabelaOrdenavel, criar_filtro, fmt_num, item,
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
    resumo: tuple[dict, ...] = ()
    selecionados: tuple[str, ...] = ()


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
        resumo=tuple(d.get("resumo") or ()),
        selecionados=tuple(d.get("selecionados") or ()),
    )


# ---------------------------------------------------------------------------
# Janela de detalhe (parametrizada)
# ---------------------------------------------------------------------------

class JanelaDetalheIndicador(QDialog):
    """Janela separada (não modal) com os registros que compõem um indicador."""

    def __init__(
        self,
        espec: EspecificacaoDetalhe,
        parent=None,
        ctx: Contexto | None = None,
        modo_escolha: bool = False,
    ):
        super().__init__(parent)
        self.especificacao = espec
        self.ctx = ctx if ctx is not None else getattr(parent, "ctx", None)
        self.modo_escolha = bool(modo_escolha and espec.chave in ("itens_deficit", "negativa"))
        self.setWindowTitle(f"Detalhe — {espec.titulo}")
        self.setModal(False)
        self.setWindowFlags(self.windowFlags() | Qt.WindowMaximizeButtonHint)
        self.resize(1240, 740)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)

        self.lbl_titulo = QLabel(espec.titulo)
        self.lbl_titulo.setObjectName("TituloCartao")
        lay.addWidget(self.lbl_titulo)

        # Valor consolidado + unidade + indicadores de peso/volume (quando aplicável).
        linha_valor = QHBoxLayout()
        linha_valor.setSpacing(6)
        self.valor = QLabel(espec.valor)
        self.valor.setObjectName("IndicadorValor")
        self.valor.setStyleSheet(f"color: {tema.MARCA};")
        linha_valor.addWidget(self.valor, 0, Qt.AlignBottom)
        self.unidade = QLabel(espec.unidade)
        self.unidade.setObjectName("IndicadorUnidade")
        linha_valor.addWidget(self.unidade, 0, Qt.AlignBottom)

        self.indicadores_resumo: list[tuple[str, str]] = []
        if espec.resumo:
            linha_valor.addSpacing(16)
            for item_res in espec.resumo:
                rot = str(item_res.get("rotulo") or "")
                val = str(item_res.get("valor") or "")
                self.indicadores_resumo.append((rot, val))
                chip = QFrame()
                chip.setObjectName("Cartao")
                chip_lay = QVBoxLayout(chip)
                chip_lay.setContentsMargins(10, 6, 10, 6)
                chip_lay.setSpacing(1)
                lbl_rot = QLabel(rot.upper())
                lbl_rot.setObjectName("IndicadorTitulo")
                lbl_val = QLabel(val)
                lbl_val.setObjectName("FaixaValor")
                lbl_val.setStyleSheet(f"color: {tema.GRAFITE}; font-weight: bold;")
                chip_lay.addWidget(lbl_rot)
                chip_lay.addWidget(lbl_val)
                linha_valor.addWidget(chip)

        linha_valor.addStretch(1)
        self.total = QLabel(f"{len(espec.linhas)} registro(s)")
        self.total.setObjectName("SubtituloCartao")
        linha_valor.addWidget(self.total, 0, Qt.AlignBottom)
        lay.addLayout(linha_valor)

        self.lbl_criterio = QLabel(espec.criterio)
        self.lbl_criterio.setObjectName("SubtituloCartao")
        self.lbl_criterio.setWordWrap(True)
        lay.addWidget(self.lbl_criterio)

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
        if self.ctx is not None:
            self.btn_escolher_compra = QPushButton("Escolher com déficit…")
            self.btn_escolher_compra.clicked.connect(lambda: self._iniciar_fluxo_escolha("itens_deficit"))
            self.btn_escolher_negativo = QPushButton("Escolher com negativo…")
            self.btn_escolher_negativo.clicked.connect(lambda: self._iniciar_fluxo_escolha("negativa"))
            self.btn_confirmar_compra = QPushButton("Confirmar para Compra sugerida")
            self.btn_confirmar_compra.setObjectName("Primario")
            self.btn_confirmar_compra.clicked.connect(self._confirmar_para_compra_sugerida)
            self.btn_remover_sugerido = QPushButton("Remover sugerido selecionado")
            self.btn_remover_sugerido.setObjectName("Perigo")
            self.btn_remover_sugerido.clicked.connect(self._remover_sugerido_selecionado)
            for b in (
                self.btn_escolher_compra,
                self.btn_escolher_negativo,
                self.btn_confirmar_compra,
                self.btn_remover_sugerido,
            ):
                barra_botoes.addWidget(b)
            self._atualizar_botoes_fluxo()
        barra_botoes.addStretch(1)
        botoes = QDialogButtonBox(QDialogButtonBox.Close)
        botoes.rejected.connect(self.close)
        barra_botoes.addWidget(botoes)
        lay.addLayout(barra_botoes)

    def _atualizar_botoes_fluxo(self) -> None:
        if self.ctx is None:
            return
        chave = self.especificacao.chave
        self.btn_escolher_compra.setVisible(
            chave == "volumes_compra" or (chave == "itens_deficit" and not self.modo_escolha)
        )
        if chave == "itens_deficit":
            self.btn_escolher_compra.setText("Escolher para Compra sugerida…")
        else:
            self.btn_escolher_compra.setText("Escolher com déficit…")

        self.btn_escolher_negativo.setVisible(
            chave == "volumes_compra" or (chave == "negativa" and not self.modo_escolha)
        )
        if chave == "negativa":
            self.btn_escolher_negativo.setText("Escolher para Compra sugerida…")
        else:
            self.btn_escolher_negativo.setText("Escolher com negativo…")

        self.btn_confirmar_compra.setVisible(
            self.modo_escolha and chave in ("itens_deficit", "negativa")
        )
        self.btn_remover_sugerido.setVisible(chave == "volumes_compra")

    def _carregar_chave(self, nova_chave: str, modo_escolha: bool = False) -> None:
        if self.ctx is None:
            return
        nova_espec = especificacao(self.ctx, nova_chave)
        self.especificacao = nova_espec
        self.modo_escolha = bool(modo_escolha and nova_chave in ("itens_deficit", "negativa"))
        self.setWindowTitle(f"Detalhe — {nova_espec.titulo}")
        self.lbl_titulo.setText(nova_espec.titulo)
        self.valor.setText(nova_espec.valor)
        self.unidade.setText(nova_espec.unidade)
        self.lbl_criterio.setText(nova_espec.criterio)
        self.total.setText(f"{len(nova_espec.linhas)} registro(s)")
        self.vazio.setVisible(not nova_espec.linhas)
        self.tabela.setVisible(bool(nova_espec.linhas))
        self._preencher(nova_espec.linhas)
        self._atualizar_botoes_fluxo()

    def _iniciar_fluxo_escolha(self, chave_origem: str) -> None:
        self._carregar_chave(chave_origem, modo_escolha=True)

    def _codigos_marcados_na_tabela(self) -> list[str]:
        cods: list[str] = []
        for r in range(self.tabela.rowCount()):
            it = self.tabela.item(r, 0)
            if it is not None and it.checkState() == Qt.Checked:
                cods.append(it.text().strip())
        return cods

    def _confirmar_para_compra_sugerida(self) -> list[str]:
        if self.ctx is None:
            return []
        origem = self.especificacao.chave
        marcados = self._codigos_marcados_na_tabela()
        universo = [linha[0][0] for linha in self.especificacao.linhas if linha]
        estoque_service.confirmar_selecao_origem_compra(
            self.ctx.conn,
            origem=origem,
            codigos_selecionados=marcados,
            codigos_universo_origem=universo,
        )
        if self.parent() is not None and hasattr(self.parent(), "atualizar"):
            self.parent().atualizar()
        # Vai para Compra sugerida -> Fim
        self._carregar_chave("volumes_compra", modo_escolha=False)
        return marcados

    def remover_sugerido_por_codigo(self, codigo: str) -> None:
        if self.ctx is None or not codigo:
            return
        estoque_service.remover_sku_compra_sugerida(self.ctx.conn, codigo)
        if self.parent() is not None and hasattr(self.parent(), "atualizar"):
            self.parent().atualizar()
        self._carregar_chave(self.especificacao.chave, modo_escolha=self.modo_escolha)

    def _remover_sugerido_selecionado(self) -> None:
        sel = self.tabela.selectionModel().selectedRows()
        if not sel:
            return
        it = self.tabela.item(sel[0].row(), 0)
        if it is not None:
            self.remover_sugerido_por_codigo(it.text().strip())

    def _abrir_escolha_compra(self) -> JanelaEscolhaCompraManual | None:
        if self.ctx is None:
            return None
        dlg = JanelaEscolhaCompraManual(self.ctx, self)
        if dlg.exec() == QDialog.Accepted:
            self._carregar_chave("volumes_compra", modo_escolha=False)
            if self.parent() is not None and hasattr(self.parent(), "atualizar"):
                self.parent().atualizar()
        return dlg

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
        from PySide6.QtGui import QColor
        self.tabela.setColumnCount(len(self.especificacao.cabecalhos))
        self.tabela.setHorizontalHeaderLabels(list(self.especificacao.cabecalhos))
        destacados = set(self.especificacao.selecionados or ())
        dados = []
        for linha in linhas:
            cod_linha = linha[0][0] if linha else ""
            eh_destacado = cod_linha in destacados
            celulas = []
            for col, (texto, numero) in enumerate(linha):
                cel = item(
                    texto, numero=numero,
                    alinhar_direita=numero is not None,
                    negrito=col == 0 and numero is None,
                )
                if col == 0 and self.modo_escolha and self.especificacao.chave in ("itens_deficit", "negativa"):
                    cel.setFlags(cel.flags() | Qt.ItemIsUserCheckable)
                    cel.setCheckState(Qt.Checked if eh_destacado else Qt.Unchecked)
                if eh_destacado:
                    cel.setBackground(QColor(tema.MARCA_CLARA_2))
                celulas.append(cel)
            dados.append(celulas)
        self.tabela.preencher(dados)
        self.tabela.resizeColumnsToContents()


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
        self.setWindowFlags(self.windowFlags() | Qt.WindowMaximizeButtonHint)
        self.resize(920, 660)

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


# ---------------------------------------------------------------------------
# Modal para escolher itens com déficit para irem para Compra recomendada
# ---------------------------------------------------------------------------

class JanelaEscolhaCompraManual(QDialog):
    """Janela onde o usuário escolhe quais itens com déficit entram em Compra recomendada."""

    CABECALHOS = (
        "Incluir", "Código", "Descrição", "Classe", "Disponível",
        "Est. seg.", "Déficit (pallet)", "Sugestão (pallet)", "Sugestão (vol)",
        "Peso total (kg)", "Volume total (m³)", "Motivo original",
    )

    def __init__(self, ctx: Contexto, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.candidatos = estoque_service.listar_candidatos_compra_manual(ctx.conn)
        self.setWindowTitle("Escolher itens com déficit para Compra recomendada")
        self.setModal(True)
        self.setWindowFlags(self.windowFlags() | Qt.WindowMaximizeButtonHint)
        self.resize(1220, 700)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)

        titulo = QLabel("Escolher itens com déficit para Compra recomendada")
        titulo.setObjectName("TituloCartao")
        lay.addWidget(titulo)

        sub = QLabel(
            "Marque os produtos com déficit (sem posição cadastrada ou abaixo de 0,5 palete) "
            "que você deseja incluir em Compra recomendada."
        )
        sub.setObjectName("SubtituloCartao")
        sub.setWordWrap(True)
        lay.addWidget(sub)

        self.tabela = TabelaOrdenavel(self.CABECALHOS)
        self.filtro = criar_filtro(self.tabela, "Filtrar código SKU, descrição, classe ou motivo…")

        barra_topo = QHBoxLayout()
        barra_topo.addWidget(self.filtro, 1)
        self.btn_marcar_todos = QPushButton("Marcar todos")
        self.btn_marcar_todos.clicked.connect(lambda: self._definir_todos(True))
        self.btn_desmarcar_todos = QPushButton("Desmarcar todos")
        self.btn_desmarcar_todos.clicked.connect(lambda: self._definir_todos(False))
        barra_topo.addWidget(self.btn_marcar_todos)
        barra_topo.addWidget(self.btn_desmarcar_todos)
        lay.addLayout(barra_topo)

        self._popular()
        lay.addWidget(self.tabela, 1)

        barra_rodape = QHBoxLayout()
        barra_rodape.addStretch(1)
        self.btn_aplicar = QPushButton("Aplicar seleção")
        self.btn_aplicar.setObjectName("Primario")
        self.btn_aplicar.clicked.connect(self.aplicar)
        self.btn_cancelar = QPushButton("Cancelar")
        self.btn_cancelar.clicked.connect(self.reject)
        barra_rodape.addWidget(self.btn_aplicar)
        barra_rodape.addWidget(self.btn_cancelar)
        lay.addLayout(barra_rodape)

    def _popular(self) -> None:
        self.tabela.setSortingEnabled(False)
        self.tabela.setRowCount(0)
        for c in self.candidatos:
            r = self.tabela.rowCount()
            self.tabela.insertRow(r)
            chk = item("")
            chk.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            chk.setCheckState(Qt.Checked if c.get("selecionado") else Qt.Unchecked)
            chk.setData(Qt.UserRole, c["codigo"])
            celulas = [
                chk,
                item(c["codigo"], negrito=True),
                item(c["descricao"]),
                item(c["classificacao"]),
                item(fmt_num(c["disponivel"], 2), numero=c["disponivel"], alinhar_direita=True),
                item(fmt_num(c["estoque_seguranca"], 2), numero=c["estoque_seguranca"], alinhar_direita=True),
                item(fmt_num(c["deficit_pallet"], 3), numero=c["deficit_pallet"], alinhar_direita=True),
                item(fmt_num(c["sugestao_pallet"], 2), numero=c["sugestao_pallet"], alinhar_direita=True),
                item(fmt_num(c["sugestao_volumes"], 2), numero=c["sugestao_volumes"], alinhar_direita=True),
                item(fmt_num(c["peso_total"], 2), numero=c["peso_total"], alinhar_direita=True),
                item(fmt_num(c["volume_total"], 3), numero=c["volume_total"], alinhar_direita=True),
                item(c["motivo"]),
            ]
            for col_idx, cel in enumerate(celulas):
                self.tabela.setItem(r, col_idx, cel)
        self.tabela.resizeColumnsToContents()

    def _definir_todos(self, marcar: bool) -> None:
        estado = Qt.Checked if marcar else Qt.Unchecked
        for r in range(self.tabela.rowCount()):
            if not self.tabela.isRowHidden(r):
                it = self.tabela.item(r, 0)
                if it is not None:
                    it.setCheckState(estado)

    def codigos_selecionados(self) -> list[str]:
        cods: list[str] = []
        for r in range(self.tabela.rowCount()):
            it = self.tabela.item(r, 0)
            if it is not None and it.checkState() == Qt.Checked:
                cod = it.data(Qt.UserRole) or (self.tabela.item(r, 1).text() if self.tabela.item(r, 1) else "")
                if cod:
                    cods.append(str(cod))
        return cods

    def aplicar(self) -> list[str]:
        salvos = estoque_service.definir_skus_compra_manual(self.ctx.conn, self.codigos_selecionados())
        self.accept()
        return salvos
