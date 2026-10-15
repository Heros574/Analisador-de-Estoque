"""Acesso a recursos visuais embutidos (imagens) do pacote.

Resolve o caminho tanto na execução normal (a partir do código-fonte) quanto no
executável empacotado pelo PyInstaller (``sys._MEIPASS``).
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional


def caminho_recurso(*partes: str) -> Optional[Path]:
    """Retorna o caminho de um recurso em ``ui/assets`` ou ``None`` se ausente."""
    relativo = Path("gestao_estoque") / "ui" / "assets" / Path(*partes)
    candidatos = []
    base = getattr(sys, "_MEIPASS", None)
    if base:
        candidatos.append(Path(base) / relativo)
    candidatos.append(Path(__file__).resolve().parent / "assets" / Path(*partes))
    for caminho in candidatos:
        if caminho.exists():
            return caminho
    return None
