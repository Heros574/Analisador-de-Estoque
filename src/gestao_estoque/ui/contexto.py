"""Contexto compartilhado entre as telas do aplicativo."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from typing import Any, Callable, Optional


@dataclass
class Contexto:
    """Reúne a conexão com o banco e callbacks de integração com a janela.

    ``status`` exibe uma mensagem na barra de status; ``notificar`` avisa a
    janela principal que algo mudou (para ela recarregar as telas quando o
    usuário trocar de página).
    """

    conn: Optional[sqlite3.Connection] = None
    status: Callable[[str], None] = lambda _m: None
    notificar: Callable[[], None] = lambda: None
    usuario: str = "operador"
    alteracoes: int = 0
    # Supabase (Fase 5)
    auth: Optional[Any] = None
    cliente_supabase: Optional[Any] = None
