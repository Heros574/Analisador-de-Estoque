"""Acesso de baixo nível ao SQLite (conexão e helpers de transação)."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional

from gestao_estoque import config


def connect(db_path: Optional[Path] = None) -> sqlite3.Connection:
    """Abre uma conexão SQLite configurada (chaves estrangeiras + WAL + cache)."""
    path = Path(db_path or config.DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    conn.execute("PRAGMA temp_store = MEMORY")
    conn.execute("PRAGMA cache_size = -16000")
    return conn


@contextmanager
def transacao(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Context manager que faz commit/rollback automaticamente."""
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
