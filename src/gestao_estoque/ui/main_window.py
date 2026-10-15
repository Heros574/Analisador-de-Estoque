"""Janela principal do aplicativo: barra lateral, topo e área de páginas."""
from __future__ import annotations

from PySide6.QtCore import QPropertyAnimation, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QLabel, QMainWindow, QPushButton,
    QScrollArea, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget,
)

from gestao_estoque import config
from gestao_estoque.ui import recursos, tema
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

        # --- Barra lateral (retrátil) ---
        barra = QFrame()
        barra.setObjectName("BarraLateral")
        self._barra_largura = 260
        self._barra_aberta = True
        barra.setMinimumWidth(0)
        barra.setMaximumWidth(self._barra_largura)
        self.barra_lateral = barra
        lay_barra = QVBoxLayout(barra)
        lay_barra.setContentsMargins(0, 0, 0, 0)
        lay_barra.setSpacing(0)

        # Logotipo da empresa (preserva a identidade visual) em um selo claro.
        caminho_logo = recursos.caminho_recurso("logo.png")
        if caminho_logo is not None:
            chip = QFrame()
            chip.setObjectName("LogoFundo")
            chip_layout = QVBoxLayout(chip)
            chip_layout.setContentsMargins(14, 12, 14, 12)
            imagem = QLabel()
            imagem.setAlignment(Qt.AlignCenter)
            imagem.setPixmap(
                QPixmap(str(caminho_logo)).scaledToHeight(54, Qt.SmoothTransformation))
            chip_layout.addWidget(imagem)
            margem = QHBoxLayout()
            margem.setContentsMargins(18, 18, 18, 4)
            margem.addWidget(chip)
            lay_barra.addLayout(margem)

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

        # Animação de recolher/expandir da barra lateral.
        self._anim_barra = QPropertyAnimation(self.barra_lateral, b"maximumWidth", self)
        self._anim_barra.setDuration(160)
        self._anim_barra.finished.connect(self._fim_animacao_barra)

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

        # Botão para recolher/expandir a navegação (barra lateral retrátil).
        self.btn_barra = QPushButton("\u2630")  # ☰
        self.btn_barra.setObjectName("BotaoBarra")
        self.btn_barra.setToolTip("Recolher a navegação")
        self.btn_barra.setCursor(Qt.PointingHandCursor)
        self.btn_barra.setFixedSize(38, 38)
        self.btn_barra.clicked.connect(self._alternar_barra)
        lay_topo.addWidget(self.btn_barra, alignment=Qt.AlignVCenter)
        lay_topo.addSpacing(6)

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

    def _alternar_barra(self) -> None:
        """Recolhe ou expande a barra lateral (navegação retrátil)."""
        self._barra_aberta = not self._barra_aberta
        if self._barra_aberta:
            self.barra_lateral.setVisible(True)
        destino = self._barra_largura if self._barra_aberta else 0
        self._anim_barra.stop()
        self._anim_barra.setStartValue(self.barra_lateral.maximumWidth())
        self._anim_barra.setEndValue(destino)
        self._anim_barra.start()
        self.btn_barra.setToolTip("Recolher a navegação" if self._barra_aberta
                                  else "Expandir a navegação")

    def _fim_animacao_barra(self) -> None:
        if not self._barra_aberta:
            self.barra_lateral.setVisible(False)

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
