"""Contexto compartilhado entre as telas do aplicativo."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from typing import Callable, Optional


@dataclass
class Contexto:
    """Reúne a conexão com o banco e callbacks de integração com a janela.

    ``status`` exibe uma mensagem na barra de status; ``notificar`` avisa a
    janela principal que algo mudou (para ela recarregar as telas quando o
    usuário trocar de página).
    """

    conn: sqlite3.Connection
    status: Callable[[str], None] = lambda _m: None
    notificar: Callable[[], None] = lambda: None
    usuario: str = "operador"
    alteracoes: int = 0
