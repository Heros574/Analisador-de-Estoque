"""Formatação numérica no padrão brasileiro (sem dependência de Qt).

Mesmas regras de ``ui/widgets.py`` (``fmt_num``/``fmt_pct``/``fmt_moeda``), para
que o front-end web exiba exatamente os mesmos textos da interface clássica.
"""
from __future__ import annotations

from datetime import datetime


def fmt_num(v, dec: int = 0) -> str:
    """Formata número no padrão brasileiro (1.234,56)."""
    if v is None:
        return ""
    try:
        x = float(v)
    except (TypeError, ValueError):
        return str(v)
    if dec == 0 and abs(x - round(x)) < 1e-9:
        return f"{round(x):,}".replace(",", ".")
    inteiro, _, casas = f"{x:,.{dec}f}".partition(".")
    return inteiro.replace(",", ".") + ("," + casas if casas else "")


def fmt_moeda(v) -> str:
    if v is None:
        return ""
    return "R$ " + fmt_num(v, 2)


def fmt_pct(v, dec: int = 1) -> str:
    if v is None:
        return ""
    try:
        return fmt_num(float(v) * 100, dec) + " %"
    except (TypeError, ValueError):
        return str(v)


def fmt_data_hora(valor, formato: str = "%d/%m/%Y às %H:%M") -> str | None:
    """Converte um carimbo ISO em texto amigável; ``None`` se vazio."""
    if not valor:
        return None
    texto = str(valor)
    try:
        return datetime.fromisoformat(texto).strftime(formato)
    except ValueError:
        return texto


# ---------------------------------------------------------------------------
# Tabelas genéricas (consumidas pelo componente DataTable do front-end)
# ---------------------------------------------------------------------------

def celula(texto, numero: float | None = None, tom: str | None = None) -> dict:
    """Célula de tabela: texto exibido, valor numérico (ordenação) e tom.

    ``tom`` (opcional) colore a célula: ``perigo``, ``aviso``, ``ok``.
    """
    c = {"t": "" if texto is None else str(texto), "v": numero}
    if tom:
        c["tom"] = tom
    return c


def tabela(colunas, linhas) -> dict:
    return {"colunas": list(colunas), "linhas": linhas}
