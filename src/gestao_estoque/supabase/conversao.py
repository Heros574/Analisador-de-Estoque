"""Conversão de tipos vindos do PostgREST.

O PostgREST devolve ``numeric`` ora como número, ora como texto (dependendo da
versão/configuração), e ``null`` quando a coluna é nula. Estas funções isolam
essa variação para o resto do app não precisar adivinhar.
"""
from __future__ import annotations

from typing import Any


def numero(valor: Any, padrao: float = 0.0) -> float:
    """Converte número/texto em ``float``, usando ``padrao`` para nulo/inválido."""
    convertido = numero_opcional(valor)
    return padrao if convertido is None else convertido


def numero_opcional(valor: Any) -> float | None:
    """Como :func:`numero`, mas preserva ``None`` (usado para "sem saldo")."""
    if valor is None:
        return None
    if isinstance(valor, bool):
        return float(valor)
    if isinstance(valor, (int, float)):
        return float(valor)
    if isinstance(valor, str):
        texto = valor.strip()
        if not texto:
            return None
        try:
            return float(texto)
        except ValueError:
            return None
    try:
        return float(valor)
    except (TypeError, ValueError):
        return None


def inteiro(valor: Any, padrao: int = 0) -> int:
    convertido = numero_opcional(valor)
    return padrao if convertido is None else int(convertido)


def booleano(valor: Any, padrao: bool = False) -> bool:
    if valor is None:
        return padrao
    if isinstance(valor, str):
        return valor.strip().lower() in {"1", "true", "t", "sim", "s", "yes"}
    return bool(valor)


def texto(valor: Any, padrao: str = "") -> str:
    return padrao if valor is None else str(valor)
