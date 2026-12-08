"""Relatórios e exportações gerais, além de backup do banco."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtWidgets import (
    QFileDialog, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QListWidget,
    QMessageBox, QPushButton, QVBoxLayout,
)

from gestao_estoque import config
from gestao_estoque.exports import export_service
from gestao_estoque.repositories import historico_repo, produto_repo
from gestao_estoque.services import backup_service, estoque_service
from gestao_estoque.ui.contexto import Contexto
from gestao_estoque.ui.pages.base import PaginaBase
from gestao_estoque.ui.widgets import Cartao, fmt_num


class PaginaRelatorios(PaginaBase):
    titulo_pagina = "Relatórios, Exportação e Backup"
    subtitulo_pagina = "Exportação de dados, cópias de segurança e informações do sistema"

    def __init__(self, ctx: Contexto, parent=None):
        super().__init__(ctx, parent)

        grid = QGridLayout()
        grid.setSpacing(14)

        # --- Exportações ---
        g_exp = QGroupBox("Exportações")
        v = QVBoxLayout(g_exp)
        v.setSpacing(8)

        self.btn_exp_reposicao = QPushButton("Exportar Controle de Reposição (.xlsx/.csv)")
        self.btn_exp_reposicao.clicked.connect(lambda: self._exp_reposicao())
        self.btn_exp_consolidado = QPushButton("Exportar Consolidação de Posições (.xlsx/.csv)")
        self.btn_exp_consolidado.clicked.connect(lambda: self._exp_consolidado())
        self.btn_exp_produtos = QPushButton("Exportar Produtos (.xlsx/.csv)")
        self.btn_exp_produtos.clicked.connect(lambda: self._exp_produtos())
        for b in (self.btn_exp_reposicao, self.btn_exp_consolidado, self.btn_exp_produtos):
            v.addWidget(b)
        grid.addWidget(g_exp, 0, 0)

        # --- Backup ---
        g_bkp = QGroupBox("Backup e Restauração")
        vb = QVBoxLayout(g_bkp)
        vb.setSpacing(8)
        self.lbl_bkp_dir = QLabel(str(config.BACKUP_DIR))
        self.lbl_bkp_dir.setWordWrap(True)
        self.btn_bkp_criar = QPushButton("Criar backup do banco")
        self.btn_bkp_criar.setObjectName("Primario")
        self.btn_bkp_criar.clicked.connect(self._criar_backup)
        self.btn_bkp_abrir = QPushButton("Abrir pasta de backups")
        self.btn_bkp_abrir.clicked.connect(self._abrir_backups)
        self.lista_bkp = QListWidget()
        self.lista_bkp.setMaximumHeight(120)
        vb.addWidget(self.lbl_bkp_dir)
        vb.addWidget(self.btn_bkp_criar)
        vb.addWidget(self.btn_bkp_abrir)
        vb.addWidget(QLabel("Backups existentes:"))
        vb.addWidget(self.lista_bkp)
        grid.addWidget(g_bkp, 0, 1)

        # --- Sistema ---
        g_sys = QGroupBox("Informações do Sistema")
        vs = QVBoxLayout(g_sys)
        vs.setSpacing(4)
        self.lbl_sys = QLabel(
            f"Versão: {config.APP_VERSAO}\n"
            f"Banco: {config.DB_PATH}\n"
            f"Diretório de dados: {config.DATA_DIR}\n"
            f"Exportações: {config.EXPORT_DIR}\n"
            f"Logs: {config.LOG_DIR}")
        self.lbl_sys.setWordWrap(True)
        vs.addWidget(self.lbl_sys)
        grid.addWidget(g_sys, 1, 0, 1, 2)

        self.root.addLayout(grid)
        self.root.addStretch(1)

    def atualizar(self) -> None:
        self.lista_bkp.clear()
        for p in backup_service.listar_backups():
            self.lista_bkp.addItem(p.name + " — " + datetime.fromtimestamp(p.stat().st_mtime).strftime("%d/%m/%Y %H:%M"))

    def _exp_reposicao(self) -> None:
        linhas = [l for l in estoque_service.calcular_reposicao(self.ctx.conn)
                  if not l.fora_das_contas]
        cab, dados = export_service.linhas_reposicao(linhas)
        self._salvar("reposicao", cab, dados)

    def _exp_consolidado(self) -> None:
        cons = estoque_service.consolidar_posicoes(self.ctx.conn, False)
        cab, dados = export_service.linhas_consolidado(cons)
        self._salvar("consolidado_posicoes", cab, dados)

    def _exp_produtos(self) -> None:
        prods = produto_repo.listar(self.ctx.conn, limite=100000)
        cab, dados = export_service.linhas_produtos(prods)
        self._salvar("produtos", cab, dados)

    def _salvar(self, nome: str, cab, dados) -> None:
        caminho, _ = QFileDialog.getSaveFileName(
            self, "Exportar", f"{nome}_{datetime.now():%Y%m%d_%H%M%S}.xlsx",
            "Excel (*.xlsx);;CSV (*.csv)")
        if not caminho:
            return
        try:
            export_service.exportar_tabela(caminho, nome.replace("_", " ").title(), cab, dados)
            self.ctx.status(f"Exportado: {caminho}")
            QMessageBox.information(self, "Exportação", "Arquivo exportado com sucesso.")
        except Exception as e:
            QMessageBox.critical(self, "Erro ao exportar", str(e))

    def _criar_backup(self) -> None:
        if self.ctx.conn is None:
            QMessageBox.information(
                self, "Backup",
                "Backup do banco local indisponível no modo Supabase: "
                "os dados ficam no servidor."
            )
            return
        try:
            arq = backup_service.criar_backup(self.ctx.conn)
            self.ctx.status(f"Backup criado: {arq.name}")
            self.atualizar()
            QMessageBox.information(self, "Backup", f"Backup salvo em:\n{arq}")
        except Exception as e:
            QMessageBox.critical(self, "Erro ao criar backup", str(e))

    def _abrir_backups(self) -> None:
        p = config.BACKUP_DIR
        try:
            import os, sys
            if sys.platform.startswith('win'):
                os.startfile(p)
            elif sys.platform == 'darwin':
                os.system(f'open "{p}"')
            else:
                os.system(f'xdg-open "{p}"')
        except Exception as e:
            QMessageBox.information(self, "Pasta de backups", str(p))
