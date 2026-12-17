"""Formatação numérica no padrão brasileiro (sem dependência de Qt).

Mesmas regras de ``ui/widgets.py`` (``fmt_num``/``fmt_pct``/``fmt_moeda``), para
que o front-end web exiba exatamente os mesmos textos da interface clássica.
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_FLOOR
import math

# Preferência visual (não altera regra de negócio/cálculo). Quando ativa:
# - espaço/quantidades (fmt_num): arredonda PARA CIMA para inteiro
# - dinheiro (fmt_moeda): arredonda PARA BAIXO para real inteiro (sem centavos)
_ARREDONDAMENTO_VISUAL = False


def configurar_arredondamento_visual(ativo: bool) -> bool:
    global _ARREDONDAMENTO_VISUAL
    _ARREDONDAMENTO_VISUAL = bool(ativo)
    return _ARREDONDAMENTO_VISUAL


def arredondamento_visual_ativo() -> bool:
    return _ARREDONDAMENTO_VISUAL


def _aplicar_arredondamento(x: float, dec: int, modo: str | None) -> float:
    if not _ARREDONDAMENTO_VISUAL or modo is None or not math.isfinite(x):
        return x
    casas = max(dec, 0)
    if modo == "dinheiro":
        regra = ROUND_FLOOR
    elif modo == "espaco":
        regra = ROUND_CEILING
    else:
        return x
    try:
        # Remove ruído binário residual (ex.: 0.1 + 0.2 = 0.30000000000000004)
        # mantendo precisão exata mesmo em valores altos (evita erro de ULP).
        d = Decimal(str(round(x, casas + 9)))
        passo = Decimal(1).scaleb(-casas) if casas > 0 else Decimal(1)
        res = float(d.quantize(passo, rounding=regra))
    except (InvalidOperation, ValueError, OverflowError):
        return x
    return 0.0 if res == 0 else res


def fmt_num(v, dec: int = 0, *, modo: str | None = "espaco") -> str:
    """Formata número no padrão brasileiro (1.234,56)."""
    if v is None:
        return ""
    try:
        x = float(v)
    except (TypeError, ValueError):
        return str(v)
    arredondando_espaco = _ARREDONDAMENTO_VISUAL and modo == "espaco"
    dec_exib = 0 if arredondando_espaco else dec
    x = _aplicar_arredondamento(x, dec_exib, modo)
    if not math.isfinite(x):
        return str(x)
    if dec_exib == 0 and abs(x - round(x)) < 1e-9:
        return f"{int(round(x)):,}".replace(",", ".")
    inteiro, _, casas = f"{x:,.{dec_exib}f}".partition(".")
    return inteiro.replace(",", ".") + ("," + casas if casas else "")


def fmt_moeda(v) -> str:
    if v is None:
        return ""
    try:
        x = float(v)
    except (TypeError, ValueError):
        return str(v)
    if _ARREDONDAMENTO_VISUAL:
        x = _aplicar_arredondamento(x, 0, "dinheiro")
    return "R$ " + fmt_num(x, 2, modo=None)


def fmt_pct(v, dec: int = 1) -> str:
    if v is None:
        return ""
    try:
        # percentual não é dinheiro nem espaço físico; não força arredondamento visual
        return fmt_num(float(v) * 100, dec, modo=None) + " %"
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
