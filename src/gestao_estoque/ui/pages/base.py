"""Classe-base das páginas: cada tela herda e implementa ``atualizar``."""
from __future__ import annotations

from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from gestao_estoque.ui.contexto import Contexto


class PaginaBase(QWidget):
    titulo_pagina = ""
    subtitulo_pagina = ""

    def __init__(self, ctx: Contexto, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(20, 18, 20, 18)
        self.root.setSpacing(14)

    # Será chamado pela janela principal quando a página fica visível.
    def atualizar(self) -> None:  # pragma: no cover - trivial
        pass

    def titulo(self) -> QLabel:  # conveniência
        return QLabel(self.titulo_pagina)
