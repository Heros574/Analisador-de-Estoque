"""Janela principal do aplicativo: barra lateral, topo e área de páginas."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QLabel, QMainWindow, QPushButton,
    QScrollArea, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget,
)

from gestao_estoque import config
from gestao_estoque.ui import tema
from gestao_estoque.ui.contexto import Contexto
from gestao_estoque.ui.pages.dashboard import PaginaDashboard
from gestao_estoque.ui.pages.produtos import PaginaProdutos
from gestao_estoque.ui.pages.importacao import PaginaImportacao
from gestao_estoque.ui.pages.reposicao import PaginaReposicao
from gestao_estoque.ui.pages.normas import PaginaNormas
from gestao_estoque.ui.pages.posicoes import PaginaPosicoes
from gestao_estoque.ui.pages.giro import PaginaGiro
from gestao_estoque.ui.pages.relatorios import PaginaRelatorios


class MainWindow(QMainWindow):
    def __init__(self, ctx: Contexto):
        super().__init__()
        self.ctx = ctx
        self.setWindowTitle(f"{config.APP_TITULO} v{config.APP_VERSAO}")
        self.setMinimumSize(1200, 760)

        central = QWidget()
        self.setCentralWidget(central)
        raiz = QHBoxLayout(central)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(0)

        # --- Barra lateral ---
        barra = QFrame()
        barra.setObjectName("BarraLateral")
        barra.setFixedWidth(260)
        lay_barra = QVBoxLayout(barra)
        lay_barra.setContentsMargins(0, 0, 0, 0)
        lay_barra.setSpacing(0)

        self.logo = QLabel(config.APP_TITULO)
        self.logo.setObjectName("Logotipo")
        self.sublogo = QLabel("Gestão de Estoque • Desktop")
        self.sublogo.setObjectName("SubtituloApp")
        lay_barra.addWidget(self.logo)
        lay_barra.addWidget(self.sublogo)

        self.botoes_menu: list[QPushButton] = []
        self.stacked = QStackedWidget()

        # Páginas
        self.pagina_dashboard = PaginaDashboard(ctx)
        self.pagina_produtos = PaginaProdutos(ctx)
        self.pagina_importacao = PaginaImportacao(ctx)
        self.pagina_reposicao = PaginaReposicao(ctx)
        self.pagina_normas = PaginaNormas(ctx)
        self.pagina_posicoes = PaginaPosicoes(ctx)
        self.pagina_giro = PaginaGiro(ctx)
        self.pagina_relatorios = PaginaRelatorios(ctx)

        paginas = [
            ("Painel", self.pagina_dashboard),
            ("Produtos", self.pagina_produtos),
            ("Importação", self.pagina_importacao),
            ("Reposição", self.pagina_reposicao),
            ("Normas", self.pagina_normas),
            ("Posições/Capacidade", self.pagina_posicoes),
            ("Giro/ABC", self.pagina_giro),
            ("Relatórios/Backup", self.pagina_relatorios),
        ]
        for idx, (nome, pagina) in enumerate(paginas):
            self.stacked.addWidget(pagina)
            btn = self._criar_botao(nome)
            btn.setChecked(idx == 0)
            btn.clicked.connect(lambda checked=False, i=idx: self._mudar_pagina(i))
            lay_barra.addWidget(btn)
            self.botoes_menu.append(btn)

        lay_barra.addStretch(1)

        # Rodapé barra lateral
        self.lbl_db = QLabel(str(config.DB_PATH))
        self.lbl_db.setObjectName("SubtituloApp")
        self.lbl_db.setWordWrap(True)
        lay_barra.addWidget(self.lbl_db)

        raiz.addWidget(barra)

        # --- Área de conteúdo ---
        area = QVBoxLayout()
        area.setContentsMargins(0, 0, 0, 0)
        area.setSpacing(0)

        # Topo
        topo = QFrame()
        topo.setObjectName("BarraTopo")
        topo.setFixedHeight(70)
        lay_topo = QHBoxLayout(topo)
        lay_topo.setContentsMargins(20, 8, 20, 8)

        self.titulo_top = QLabel("Painel")
        self.titulo_top.setObjectName("TituloPagina")
        self.subtitulo_top = QLabel(self.pagina_dashboard.subtitulo_pagina)
        self.subtitulo_top.setObjectName("SubtituloPagina")

        vtop = QVBoxLayout()
        vtop.addWidget(self.titulo_top)
        vtop.addWidget(self.subtitulo_top)
        lay_topo.addLayout(vtop)
        lay_topo.addStretch(1)

        self.status_label = QLabel("Pronto.")
        self.status_label.setObjectName("InfoConexao")
        lay_topo.addWidget(self.status_label, alignment=Qt.AlignRight)
        area.addWidget(topo)

        # Página
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(self.stacked)
        area.addWidget(scroll, 1)

        raiz.addLayout(area, 1)

        self.ctx.status = self._set_status
        self._mudar_pagina(0)

    def _criar_botao(self, texto: str) -> QPushButton:
        b = QPushButton(texto)
        b.setObjectName("MenuBotao")
        b.setCheckable(True)
        b.setCursor(Qt.PointingHandCursor)
        b.setMinimumHeight(44)
        return b

    def _mudar_pagina(self, idx: int) -> None:
        for i, b in enumerate(self.botoes_menu):
            b.setChecked(i == idx)
        w = self.stacked.widget(idx)
        self.stacked.setCurrentIndex(idx)
        if hasattr(w, "titulo_pagina"):
            self.titulo_top.setText(getattr(w, "titulo_pagina"))
        if hasattr(w, "subtitulo_pagina"):
            self.subtitulo_top.setText(getattr(w, "subtitulo_pagina"))
        if hasattr(w, "atualizar"):
            try:
                w.atualizar()
            except Exception:
                pass

    def _set_status(self, msg: str) -> None:
        self.status_label.setText(msg)

    def mostrar_event(self, event):  # tipo: ignore
        super().mostrar_event(event)
        self._mudar_pagina(self.stacked.currentIndex())
