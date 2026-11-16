"""Importação segura da planilha Excel (.xlsx / .xlsm).

Fluxo em duas etapas: primeiro uma **prévia** (não altera o banco) e só depois
a aplicação transacional, com escolha explícita da estratégia de conflito.
Nenhuma macro VBA é executada.
"""
from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QComboBox, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QListWidget,
    QMessageBox, QPushButton, QVBoxLayout,
)

from gestao_estoque.repositories import historico_repo
from gestao_estoque.services import import_service
from gestao_estoque.ui import tema
from gestao_estoque.ui.contexto import Contexto
from gestao_estoque.ui.pages.base import PaginaBase
from gestao_estoque.ui.widgets import Cartao, TabelaOrdenavel, fmt_num, item, legenda

ESTRATEGIAS_ROTULO = [
    ("preservar_manual", "Preservar edições manuais (recomendado)"),
    ("atualizar", "Sobrescrever tudo com a planilha"),
    ("manter", "Manter cadastros existentes (importar só novos)"),
]

TIPOS_IMPORTACAO_ROTULO = [
    ("auto", "Detectar automaticamente"),
    ("cadastro", "Cadastro de novos produtos (tabela: produtos)"),
    ("faturamento", "Produtos faturados (tabelas: faturamento_registros, demanda_2026)"),
    ("estoque", "Estoque (tabelas: produtos / estoque_atual / posicoes)"),
]


def _formatar_emissao(valor) -> str:
    """Data/hora de emissão do extrato (ISO) em texto amigável."""
    if not valor:
        return "—"
    try:
        momento = datetime.fromisoformat(str(valor))
    except ValueError:
        return str(valor)
    return momento.strftime("%d/%m/%Y %H:%M")


class PaginaImportacao(PaginaBase):
    titulo_pagina = "Importação"
    subtitulo_pagina = "Carga da planilha Excel ou do estoque virtual Sankhya, com prévia e controle de conflitos"

    def __init__(self, ctx: Contexto, parent=None):
        super().__init__(ctx, parent)
        self._previa = None

        # --- seleção de arquivo ---
        cartao_arq = Cartao(
            "Arquivo e tipo de importação",
            "Escolha o tipo de dado (Cadastro de novos produtos, Produtos faturados ou Estoque) e selecione a planilha — macros não são executadas",
        )
        linha_tipo = QHBoxLayout()
        linha_tipo.addWidget(QLabel("Tipo de importação:"))
        self.combo_tipo = QComboBox()
        for _, rotulo in TIPOS_IMPORTACAO_ROTULO:
            self.combo_tipo.addItem(rotulo)
        self.combo_tipo.currentIndexChanged.connect(self._ao_mudar_tipo)
        linha_tipo.addWidget(self.combo_tipo, 1)
        cartao_arq.adicionar_layout(linha_tipo)

        linha = QHBoxLayout()
        self.caminho = QLabel("Nenhum arquivo selecionado.")
        self.caminho.setObjectName("SubtituloCartao")
        self.caminho.setWordWrap(True)
        btn_abrir = QPushButton("Escolher arquivo…")
        btn_abrir.clicked.connect(self._escolher)
        linha.addWidget(self.caminho, 1)
        linha.addWidget(btn_abrir)
        cartao_arq.adicionar_layout(linha)
        self.root.addWidget(cartao_arq)

        # --- prévia ---
        cartao_prev = Cartao("Prévia da importação",
                             "Nenhum dado é gravado nesta etapa")
        self.rotulo_resumo = QLabel("Escolha um arquivo para analisar.")
        self.rotulo_resumo.setWordWrap(True)
        cartao_prev.adicionar(self.rotulo_resumo)

        self.lista_avisos = QListWidget()
        self.lista_avisos.setMaximumHeight(95)
        cartao_prev.adicionar(self.lista_avisos)

        self.rotulo_amostra = QLabel("<b>Amostra dos dados identificados:</b>")
        self.rotulo_amostra.setVisible(False)
        cartao_prev.adicionar(self.rotulo_amostra)

        self.tabela_amostra = TabelaOrdenavel(["Dados"])
        self.tabela_amostra.setMaximumHeight(180)
        self.tabela_amostra.setVisible(False)
        cartao_prev.adicionar(self.tabela_amostra)

        linha2 = QHBoxLayout()
        self.combo_estrategia = QComboBox()
        for _, rotulo in ESTRATEGIAS_ROTULO:
            self.combo_estrategia.addItem(rotulo)
        linha2.addWidget(QLabel("Estratégia de conflito:"))
        linha2.addWidget(self.combo_estrategia, 1)
        self.btn_analisar = QPushButton("Analisar")
        self.btn_analisar.clicked.connect(self._analisar)
        self.btn_importar = QPushButton("Importar agora")
        self.btn_importar.setObjectName("Primario")
        self.btn_importar.setEnabled(False)
        self.btn_importar.clicked.connect(self._importar)
        linha2.addWidget(self.btn_analisar)
        linha2.addWidget(self.btn_importar)
        cartao_prev.adicionar_layout(linha2)
        self.root.addWidget(cartao_prev)

        # --- histórico ---
        cartao_hist = Cartao("Histórico de importações")
        self.tabela = TabelaOrdenavel(
            ["Data", "Arquivo", "Emitido em", "Novos", "Atualizados", "Mantidos",
             "Inválidos", "Resumo"])
        cartao_hist.adicionar(self.tabela)
        self.root.addWidget(cartao_hist, 1)

        # --- zona de perigo ---
        cartao_perigo = Cartao(
            "Zona de perigo",
            "Apaga todos os produtos, posições, normas, giro, carteira e histórico de importações")
        self.btn_apagar = QPushButton("Apagar todas as importações…")
        self.btn_apagar.clicked.connect(self._apagar_tudo)
        cartao_perigo.adicionar(self.btn_apagar)
        self.root.addWidget(cartao_perigo)

    # ------------------------------------------------------------------
    def _tipo_selecionado(self) -> str:
        idx = self.combo_tipo.currentIndex()
        if 0 <= idx < len(TIPOS_IMPORTACAO_ROTULO):
            return TIPOS_IMPORTACAO_ROTULO[idx][0]
        return "auto"

    def _ao_mudar_tipo(self) -> None:
        caminho = self.caminho.text()
        if caminho and not caminho.startswith("Nenhum"):
            self._analisar()

    def _escolher(self) -> None:
        caminho, _ = QFileDialog.getOpenFileName(
            self, "Selecionar arquivo", "",
            "Arquivos suportados (*.xlsx *.xlsm *.xls *.csv);;Planilhas Excel (*.xlsx *.xlsm);;Sankhya (*.xls *.csv)")
        if caminho:
            self.caminho.setText(caminho)
            self._previa = None
            self.btn_importar.setEnabled(False)
            self._analisar()

    def _analisar(self) -> None:
        caminho = self.caminho.text()
        if not caminho or caminho.startswith("Nenhum"):
            QMessageBox.information(self, "Importação", "Escolha um arquivo primeiro.")
            return
        tipo_imp = self._tipo_selecionado()
        QGuiApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            previa = import_service.analisar(
                caminho,
                self.ctx.conn,
                cliente_supabase=getattr(self.ctx, "cliente_supabase", None),
                tipo_importacao=tipo_imp,
            )
        finally:
            QGuiApplication.restoreOverrideCursor()
        self._previa = previa

        if previa.problemas:
            self.rotulo_resumo.setText(
                "<b>Não foi possível validar a planilha.</b><br>" +
                "<br>".join(previa.problemas))
            self.lista_avisos.clear()
            for p in previa.problemas:
                self.lista_avisos.addItem("✖  " + p)
            self.rotulo_amostra.setVisible(False)
            self.tabela_amostra.setVisible(False)
            self.btn_importar.setEnabled(False)
            return

        emissao = (f"<br><b>Emitido em:</b> "
                   f"{previa.data_emissao.strftime('%d/%m/%Y às %H:%M')}"
                   if previa.data_emissao else "")
        destino_txt = ", ".join(previa.tabelas_destino) if previa.tabelas_destino else "—"
        extra_fat = (
            f" &nbsp;•&nbsp; <b>Registros de faturamento:</b> {previa.total_faturamento}"
            if previa.total_faturamento > 0
            else ""
        )
        self.rotulo_resumo.setText(
            f"<b>Arquivo:</b> {previa.arquivo}<br>"
            f"<b>Origem detectada:</b> {previa.origem}{emissao} &nbsp;•&nbsp; "
            f"<b>Tabelas de destino:</b> <code>{destino_txt}</code><br>"
            f"<b>Abas:</b> {', '.join(previa.abas)}<br>"
            f"<b>Produtos:</b> {previa.total_produtos} na planilha "
            f"({len(previa.novos)} novos, {len(previa.existentes)} já existentes, "
            f"{len(previa.duplicados)} duplicados, {len(previa.invalidos)} inválidos)<br>"
            f"<b>Posições:</b> {previa.total_posicoes} &nbsp;•&nbsp; "
            f"<b>Normas:</b> {previa.total_normas} &nbsp;•&nbsp; "
            f"<b>Giro:</b> {previa.total_giros} &nbsp;•&nbsp; "
            f"<b>Carteira:</b> {previa.total_carteira}{extra_fat}")
        self.lista_avisos.clear()
        for aviso in previa.avisos:
            self.lista_avisos.addItem("⚠  " + aviso)
        for cod in previa.duplicados[:50]:
            self.lista_avisos.addItem(f"⚠  Código duplicado ignorado: {cod}")
        for cod in previa.invalidos[:50]:
            self.lista_avisos.addItem(f"⚠  Linha inválida (sem descrição): {cod}")
        if not previa.avisos and not previa.duplicados and not previa.invalidos:
            self.lista_avisos.addItem("✓  Nenhum problema encontrado na leitura.")

        if previa.amostra_colunas and previa.amostra_linhas:
            self.tabela_amostra.setColumnCount(len(previa.amostra_colunas))
            self.tabela_amostra.setHorizontalHeaderLabels(previa.amostra_colunas)
            linhas_tab = []
            for row in previa.amostra_linhas:
                linha_items = []
                for v in row:
                    if isinstance(v, (int, float)):
                        dec = 2 if isinstance(v, float) and not float(v).is_integer() else 0
                        linha_items.append(item(fmt_num(v, dec), numero=float(v), alinhar_direita=True))
                    else:
                        linha_items.append(item(str(v) if v is not None else ""))
                linhas_tab.append(linha_items)
            self.tabela_amostra.preencher(linhas_tab)
            self.rotulo_amostra.setText(
                f"<b>Amostra dos dados identificados (primeiras {len(previa.amostra_linhas)} linhas):</b>"
            )
            self.rotulo_amostra.setVisible(True)
            self.tabela_amostra.setVisible(True)
        else:
            self.rotulo_amostra.setVisible(False)
            self.tabela_amostra.setVisible(False)

        self.btn_importar.setEnabled(previa.valido)

    def _importar(self) -> None:
        if self._previa is None:
            return
        estrategia = ESTRATEGIAS_ROTULO[self.combo_estrategia.currentIndex()][0]
        if QMessageBox.question(
                self, "Confirmar importação",
                f"Aplicar a importação com a estratégia:\n\n"
                f"“{self.combo_estrategia.currentText()}”?\n\n"
                "A operação é transacional: em caso de erro, nada é gravado."
        ) != QMessageBox.Yes:
            return
        QGuiApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            resumo = import_service.aplicar(
                self._previa, self.ctx.conn, estrategia=estrategia,
                usuario=self.ctx.usuario)
        except Exception as e:
            QGuiApplication.restoreOverrideCursor()
            QMessageBox.critical(self, "Erro na importação", str(e))
            return
        QGuiApplication.restoreOverrideCursor()
        self.ctx.alteracoes += 1
        self.ctx.status(f"Importação concluída: {resumo}")
        QMessageBox.information(
            self, "Importação concluída",
            f"Novos: {resumo['novos']}\nAtualizados: {resumo['atualizados']}\n"
            f"Mantidos: {resumo['mantidos']}\nPosições: {resumo['posicoes']}\n"
            f"Normas: {resumo['normas']}\nGiro: {resumo['giros']}\n"
            f"Carteira: {resumo['carteira']}")
        self.btn_importar.setEnabled(False)
        self._previa = None
        self._analisar()
        self.atualizar()

    def _apagar_tudo(self) -> None:
        continua = QMessageBox.warning(
            self, "Apagar todas as importações",
            "Isso vai APAGAR todos os produtos, posições, normas, giro, carteira "
            "e o histórico de importações.\n\n"
            "Um backup automático do banco será criado antes da exclusão.\n\n"
            "Deseja continuar?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if continua != QMessageBox.Yes:
            return
        confirma = QMessageBox.question(
            self, "Confirmar exclusão total",
            "Última confirmação: apagar TODOS os dados importados agora?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if confirma != QMessageBox.Yes:
            return
        QGuiApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            contagens = import_service.apagar_todas_importacoes(
                self.ctx.conn, usuario=self.ctx.usuario)
        except Exception as e:
            QGuiApplication.restoreOverrideCursor()
            QMessageBox.critical(self, "Erro ao apagar", str(e))
            return
        QGuiApplication.restoreOverrideCursor()
        removidos = sum(v for k, v in contagens.items() if k != "backup")
        self.ctx.alteracoes += 1
        QMessageBox.information(
            self, "Limpeza concluída",
            f"Registros apagados: {removidos}\n\n"
            f"Backup de segurança em:\n{contagens['backup']}")
        self._previa = None
        self.btn_importar.setEnabled(False)
        self.atualizar()

    # ------------------------------------------------------------------
    def atualizar(self) -> None:
        linhas = []
        for h in historico_repo.listar_importacoes(self.ctx.conn, limite=100):
            linhas.append([
                item(h["data"]),
                item(h["arquivo"] or ""),
                item(_formatar_emissao(h["data_emissao"])),
                item(fmt_num(h["novos"]), numero=h["novos"], alinhar_direita=True),
                item(fmt_num(h["atualizados"]), numero=h["atualizados"], alinhar_direita=True),
                item(fmt_num(h["ignorados"]), numero=h["ignorados"], alinhar_direita=True),
                item(fmt_num(h["invalidos"]), numero=h["invalidos"], alinhar_direita=True),
                item(h["resumo"] or ""),
            ])
        self.tabela.preencher(linhas)
