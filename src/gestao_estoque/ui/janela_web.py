"""Janela principal baseada em ``QWebEngineView`` (front-end React).

Carrega o bundle estático gerado pelo Vite em ``src/gestao_estoque/ui/web/``
(ou uma URL de desenvolvimento via ``ESTOQUE_DEV_URL``) e conecta a
:class:`PonteWeb` via ``QWebChannel``.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QUrl
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QMainWindow

from gestao_estoque import config
from gestao_estoque.api.fachada import Fachada
from gestao_estoque.services.dados import carregar_supabase
from gestao_estoque.supabase.errors import ErroRede, mensagem_amigavel
from gestao_estoque.ui import recursos, tema
from gestao_estoque.ui.contexto import Contexto
from gestao_estoque.ui.ponte import PonteWeb


def localizar_index_web() -> Optional[Path]:
    """Retorna o caminho do ``ui/web/index.html`` (fonte ou PyInstaller)."""
    relativo = Path("gestao_estoque") / "ui" / "web" / "index.html"
    candidatos = []
    base = getattr(sys, "_MEIPASS", None)
    if base:
        candidatos.append(Path(base) / relativo)
    candidatos.append(Path(__file__).resolve().parent / "web" / "index.html")
    for c in candidatos:
        if c.exists():
            return c
    return None


class JanelaWeb(QMainWindow):
    """Janela desktop que hospeda o SPA React via QtWebEngine."""

    def __init__(self, ctx: Contexto):
        super().__init__()
        self.ctx = ctx
        self.setWindowTitle(f"{config.APP_TITULO} v{config.APP_VERSAO}")
        self.setMinimumSize(1240, 780)
        self.resize(1380, 840)

        logo = recursos.caminho_recurso("logo.png")
        if logo is not None:
            self.setWindowIcon(QIcon(str(logo)))

        self.fachada = Fachada(ctx.conn, usuario=ctx.usuario,
                               cliente_supabase=ctx.cliente_supabase)
        if getattr(ctx, "cliente_supabase", None) is not None:
            try:
                dados = carregar_supabase(ctx.cliente_supabase)
                self.fachada._dados = dados
            except Exception as e:
                from PySide6.QtWidgets import QMessageBox
                caixa = QMessageBox()
                caixa.setIcon(QMessageBox.Icon.Critical)
                caixa.setWindowTitle(
                    "Erro de conexão" if isinstance(e, ErroRede)
                    else "Erro ao carregar dados"
                )
                caixa.setText(
                    f"{mensagem_amigavel(e)}\n\nO aplicativo será fechado."
                )
                caixa.setDetailedText(str(e))
                caixa.exec()
                raise SystemExit(1) from e
        self.ponte = PonteWeb(self.fachada, janela=self)

        self.view = QWebEngineView(self)
        self.view.page().setBackgroundColor(QColor(tema.CINZA_FUNDO))
        cfg = self.view.settings()
        sem_gpu = os.environ.get("ESTOQUE_SEM_GPU", "").strip().lower() in ("1", "true", "sim")
        cfg.setAttribute(QWebEngineSettings.WebAttribute.ScrollAnimatorEnabled, not sem_gpu)
        cfg.setAttribute(QWebEngineSettings.WebAttribute.WebGLEnabled, False)
        cfg.setAttribute(QWebEngineSettings.WebAttribute.Accelerated2dCanvasEnabled, not sem_gpu)
        cfg.setAttribute(QWebEngineSettings.WebAttribute.PluginsEnabled, False)
        cfg.setAttribute(QWebEngineSettings.WebAttribute.HyperlinkAuditingEnabled, False)
        self.canal = QWebChannel(self.view.page())
        self.canal.registerObject("ponte", self.ponte)
        self.view.page().setWebChannel(self.canal)
        self.setCentralWidget(self.view)

        dev_url = os.environ.get("ESTOQUE_DEV_URL")
        if dev_url:
            self.view.load(QUrl(dev_url))
        else:
            index = localizar_index_web()
            if index is not None:
                self.view.load(QUrl.fromLocalFile(str(index)))
            else:
                self.view.setHtml(self._html_ausente())

    @staticmethod
    def _html_ausente() -> str:
        return (
            f"<!doctype html><html><body style='font-family:Segoe UI,sans-serif;"
            f"background:{tema.CINZA_FUNDO};color:{tema.CINZA_TEXTO};padding:48px'>"
            f"<h2>Front-end React não compilado</h2>"
            f"<p>Execute <code>npm run build</code> na pasta <code>frontend/</code> "
            f"ou inicie com <code>--ui-classica</code>.</p></body></html>"
        )
