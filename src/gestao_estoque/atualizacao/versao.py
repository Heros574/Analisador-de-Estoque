"""Comparação de versões no formato semântico (``MAJOR.MINOR.PATCH``)."""
from __future__ import annotations

import re

_PARTES = re.compile(r"\d+")


class VersaoInvalida(ValueError):
    pass


def parse(versao: str) -> tuple[int, int, int]:
    """Converte ``"v1.2.3"``/``"1.2"`` em ``(1, 2, 3)``/``(1, 2, 0)``.

    Sufixos de pré-lançamento (``-beta``) são ignorados na comparação.
    """
    texto = str(versao or "").strip().lstrip("vV").split("-")[0].split("+")[0]
    numeros = _PARTES.findall(texto)
    if not numeros or not re.fullmatch(r"\d+(\.\d+){0,2}", texto):
        raise VersaoInvalida(f"Versão inválida: {versao!r}")
    partes = [int(n) for n in numeros[:3]]
    while len(partes) < 3:
        partes.append(0)
    return tuple(partes)  # type: ignore[return-value]


def comparar(a: str, b: str) -> int:
    """-1 se ``a < b``, 0 se iguais, 1 se ``a > b``."""
    pa, pb = parse(a), parse(b)
    return (pa > pb) - (pa < pb)


def eh_mais_nova(remota: str, local: str) -> bool:
    return comparar(remota, local) > 0
