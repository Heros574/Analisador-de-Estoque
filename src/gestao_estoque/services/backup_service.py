"""Serviço de backup e restauração do banco SQLite."""
from __future__ import annotations

import os
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Optional

from gestao_estoque import config


def criar_backup(conn: sqlite3.Connection, destino_dir: Optional[Path] = None) -> Path:
    """Cria um backup consistente do banco (usando a API de backup do SQLite).

    Efetua commit de eventual transação pendente antes de copiar: a API de
    backup bloquearia indefinidamente sobre o lock de uma escrita não
    confirmada na conexão de origem.
    """
    try:
        conn.commit()
    except Exception:
        pass
    destino_dir = Path(destino_dir or config.BACKUP_DIR)
    destino_dir.mkdir(parents=True, exist_ok=True)
    nome = f"estoque_backup_{datetime.now():%Y%m%d_%H%M%S}.db"
    destino = destino_dir / nome
    bkp = sqlite3.connect(str(destino))
    try:
        conn.backup(bkp)
    finally:
        bkp.close()
    return destino


def listar_backups(destino_dir: Optional[Path] = None) -> list[Path]:
    destino_dir = Path(destino_dir or config.BACKUP_DIR)
    if not destino_dir.exists():
        return []
    arquivos = sorted(destino_dir.glob("estoque_backup_*.db"), reverse=True)
    return arquivos


def restaurar_backup(origem: Path) -> None:
    """Restaura um backup sobre o banco atual, guardando uma cópia do atual."""
    origem = Path(origem)
    if not origem.exists():
        raise FileNotFoundError(origem)
    if config.DB_PATH.exists():
        copia = config.DB_PATH.with_suffix(".antes_restauracao.db")
        shutil.copy2(config.DB_PATH, copia)
    shutil.copy2(origem, config.DB_PATH)
