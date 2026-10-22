"""Normalização de valores lidos de planilhas (números e texto).

Centraliza as regras usadas pelos dois importadores (planilha padrão e Sankhya)
para que ambos interpretem os mesmos dados da mesma forma — e o mais próximo
possível da inserção manual no aplicativo.

Regras de número (mesma convenção do relatório Sankhya, já validada em testes):

* ``None``, célula vazia ou sentinela de erro -> ``None`` (quem chama decide o
  default, em geral ``0``);
* ``int``/``float`` -> o próprio valor;
* texto -> extrai o primeiro token numérico (ignora sufixo, ex.: ``"0,00 UN"``)
  e resolve o separador decimal: com ``.`` e ``,`` usa a convenção brasileira
  (``.`` = milhar); só ``,`` => decimal brasileiro; só ``.`` => decimal.
"""
from __future__ import annotations

import re
from typing import Any, Optional

# Resultados de erro de fórmula do Excel. Não são dados: devem ser tratados como
# vazios (mesma decisão da inserção manual, que exige uma descrição real).
ERROS_EXCEL = {
    "#N/A", "#REF!", "#DIV/0!", "#VALUE!", "#NAME?", "#NULL!", "#NUM!",
    "#GETTING_DATA", "#SPILL!", "#CALC!",
}

_NUM_TOKEN = re.compile(r"[+-]?[\d.,]+")


def eh_erro_excel(valor: Any) -> bool:
    """Indica se o valor é uma sentinela de erro de fórmula do Excel."""
    return isinstance(valor, str) and valor.strip().upper() in ERROS_EXCEL


def limpar_texto(valor: Any) -> str:
    """Texto normalizado; ``None`` e sentinelas de erro viram string vazia."""
    if valor is None or eh_erro_excel(valor):
        return ""
    return str(valor).strip()


def parse_numero(valor: Any) -> Optional[float]:
    """Converte um valor de célula em ``float`` tolerando formatos BR e US."""
    if isinstance(valor, bool):
        return float(valor)
    if isinstance(valor, (int, float)):
        return float(valor)
    if valor is None:
        return None
    texto = str(valor).strip()
    if not texto or eh_erro_excel(texto):
        return None
    m = _NUM_TOKEN.search(texto)
    if not m:
        return None
    token = m.group(0)
    try:
        if "." in token and "," in token:
            return float(token.replace(".", "").replace(",", "."))
        if "," in token:
            return float(token.replace(",", "."))
        return float(token)
    except ValueError:
        return None


def celula_vazia(valor: Any) -> bool:
    """Indica se a célula está de fato vazia (e não apenas com valor zero).

    Difere de ``parse_numero(...) is None`` no caso de texto não numérico: aqui
    "sem saldo" exige ausência de conteúdo, enquanto um texto ilegível é
    tratado como erro de leitura (e não como saldo zerado).
    """
    if valor is None:
        return True
    if isinstance(valor, str):
        return not valor.strip()
    return False
