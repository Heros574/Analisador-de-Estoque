"""Regras de negócio puras, extraídas das fórmulas da planilha Excel.

Todas as funções são determinísticas, não dependem do banco de dados e podem
ser testadas isoladamente. Cada função documenta a fórmula original.

Convenção: valores ``None`` são tratados como ``0`` (a planilha usa ``IFERROR``
e ``N``). ``norma`` e ``capacidade`` iguais a zero são tratados como "sem
parâmetro", evitando divisões por zero (que no Excel gerariam ``#DIV/0!``).
"""
from __future__ import annotations

import math
from typing import Optional

from gestao_estoque import config

Num = Optional[float]


def _n(x: Num, default: float = 0.0) -> float:
    """Converte para float tratando None/texto/inválidos como ``default``."""
    if x is None:
        return default
    if isinstance(x, bool):
        return float(x)
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


# ---------------------------------------------------------------------------
# Normas de paletização / transferência
# ---------------------------------------------------------------------------

def norma_palete(laco: Num, altura: Num) -> float:
    """Norma p/ palete (Controle!J) = Laço x Altura."""
    return _n(laco) * _n(altura)


def norma_transferencia_usada(usar_personalizada: bool,
                              norma_personalizada: Num,
                              norma_padrao: Num) -> float:
    """Norma efetivamente usada (Controle!AO).

    ``=IF('Norma para Transferência'!H="SIM"; personalizada; padrão)``
    Havendo norma personalizada marcada, ela tem precedência.
    """
    if usar_personalizada:
        return _n(norma_personalizada)
    return _n(norma_padrao)


# ---------------------------------------------------------------------------
# Giro / médias
# ---------------------------------------------------------------------------

def giro_diario(venda_media_mes: Num) -> float:
    """Estoque / dia (Giro!D) = Venda média/mês / 30."""
    return _n(venda_media_mes) / config.DIAS_MES


def percentual_venda(venda_produto: Num, venda_total: Num) -> float:
    """Giro!G = Venda do produto / Total de vendas (média/mês)."""
    total = _n(venda_total)
    if total == 0:
        return 0.0
    return _n(venda_produto) / total


def classificacao_abc(acumulado: Num) -> str:
    """Giro!I = Classe ABC a partir do percentual acumulado.

    ``< 50%`` -> A ; ``< 80%`` -> B ; caso contrário -> C.
    """
    a = _n(acumulado)
    if a < config.LIMITE_ABC_A:
        return "A"
    if a < config.LIMITE_ABC_B:
        return "B"
    return "C"


# ---------------------------------------------------------------------------
# Estoque
# ---------------------------------------------------------------------------

def estoque_seguranca(dias_estoque: Num, giro_diario_val: Num) -> float:
    """Controle!T = Dias de estoque x Estoque/dia (giro diário)."""
    return _n(dias_estoque) * _n(giro_diario_val)


def estoque_excedente(estoque: Num, capacidade: Num) -> float:
    """Estoque - N0 (Controle!L) = MAX(Estoque - Capacidade, 0)."""
    return max(_n(estoque) - _n(capacidade), 0.0)


def estoque_acima_demanda(estoque_virtual: Num, estoque_seguranca: Num) -> float:
    """Sobra de estoque sobre a demanda de cobertura (estoque de segurança).

    É o complemento de ``estoque_deficitario_pallet``: enquanto o déficit mede
    quanto **falta** para cobrir a demanda (``MAX(T - V, 0)``), este valor mede
    quanto **sobra** (``MAX(V - T, 0)``). Aqui ``T`` é o estoque de segurança
    (*Controle!T* = dias de estoque × giro diário), a demanda que se deseja
    cobrir, e ``V`` é o estoque virtual disponível (*Controle!V*).

    Um produto com valor maior que zero tem estoque acima do que a demanda
    exige para o horizonte configurado.
    """
    return max(_n(estoque_virtual) - _n(estoque_seguranca), 0.0)


def pallets_excedente(estoque: Num, capacidade: Num, norma: Num) -> float:
    """Pallets - N0 (Controle!M) = (Estoque - N0) / Norma p/ palete."""
    n = _n(norma)
    if n == 0:
        return 0.0
    return estoque_excedente(estoque, capacidade) / n


def pallets_excedente_arredondado(estoque: Num, capacidade: Num, norma: Num) -> float:
    """Controle!N = ROUNDUP(Pallets - N0)."""
    return float(math.ceil(pallets_excedente(estoque, capacidade, norma))) \
        if _n(norma) else 0.0


def pallets_n0(estoque: Num, capacidade: Num, norma: Num) -> float:
    """Controle!O (Pallets) = pallets ocupados considerando a capacidade."""
    e, g, j = _n(estoque), _n(capacidade), _n(norma)
    if g == 0:
        return 0.0
    ratio = e / g
    if ratio > 1:
        inner = 1.0 + (e / j if j else 0.0)
    else:
        inner = ratio
    return 0.0 if inner < 0 else inner


def capacidade_total_posicao(capacidade: Num, norma: Num) -> float:
    """Controle!P = Capacidade + Norma p/ palete * 3."""
    return _n(capacidade) + _n(norma) * config.CAP_POSICAO_MULT


def overloading(nivel: Num, capacidade: Num, estoque: Num, norma: Num) -> float:
    """Controle!R (Overloading) - excesso sobre a capacidade/palete.

    Nível 0  -> MAX(Estoque - Capacidade, 0)
    Demais   -> MAX(Estoque - Norma, 0)
    """
    if _n(nivel) == 0:
        return max(_n(estoque) - _n(capacidade), 0.0)
    return max(_n(estoque) - _n(norma), 0.0)


# ---------------------------------------------------------------------------
# Contagem do estoque (regra do "sem saldo")
# ---------------------------------------------------------------------------

def fora_das_contas(sem_saldo: bool, faturado: Num, venda_media_mes: Num) -> bool:
    """Indica se o produto deve ser desconsiderado nas contas do estoque.

    Regra de negócio: estoque **vazio** na origem (planilha ou relatório do ERP)
    significa que o produto não está no galpão — não é o mesmo que estoque zero.

    * Sem saldo **e** sem venda (faturado e giro zerados) => fica **fora** das
      contas: não conta nos indicadores nem aparece na reposição.
    * Sem saldo **com** venda => é mantido (estoque zerado): é ele que alimenta
      a sugestão de reposição.
    * Produto com saldo (inclusive zero explícito) => sempre conta.
    """
    if not sem_saldo:
        return False
    if _n(faturado) > 0:
        return False
    return _n(venda_media_mes) <= 0


# ---------------------------------------------------------------------------
# Reposição
# ---------------------------------------------------------------------------

def estoque_deficitario_pallet(estoque_seg: Num, estoque_virtual: Num, norma: Num) -> float:
    """Controle!U = MAX(T - V, 0) / Norma de transferência (em pallets)."""
    diff = _n(estoque_seg) - _n(estoque_virtual)
    n = _n(norma)
    if diff > 0 and n != 0:
        return diff / n
    return 0.0


def sugestao_pallet(u: Num, classificacao: str, norma_palete_val: Num,
                    estoque_seg: Num, estoque_virtual: Num) -> float:
    """Controle!W - Sugestão de pedido em pallets.

    Regra original (aninhada):
        U >= 0.5                          -> ROUNDUP(U)
        senão se classe A                 -> U se Norma_palete > Estoque_seg senão 0
        senão se Estoque virtual < 0      -> U se classe C senão 0
        senão se classe B                 -> U se (Estoque_seg < Norma_palete e U > 0.1) senão 0
        senão                             -> 0
    """
    u = _n(u)
    if u >= 0.5:
        return float(math.ceil(u))
    if classificacao == "A":
        return u if _n(norma_palete_val) > _n(estoque_seg) else 0.0
    if _n(estoque_virtual) < 0:
        return u if classificacao == "C" else 0.0
    if classificacao == "B":
        if _n(estoque_seg) < _n(norma_palete_val):
            return u if u > 0.1 else 0.0
        return 0.0
    return 0.0


def sugestao_volumes(sugestao_pallet_val: Num, norma_transf: Num) -> float:
    """Controle!X = Sugestão de pedido (pallets) x Norma de transferência."""
    return _n(sugestao_pallet_val) * _n(norma_transf)


def volumes_pedido(confirmacao_pallet: Num, norma_palete_val: Num) -> float:
    """Controle!AB = Confirmação de pedido (pallets) x Norma p/ palete."""
    return _n(confirmacao_pallet) * _n(norma_palete_val)


def projecao_estoque(confirmacao_pallet: Num, norma_transf: Num, estoque_virtual: Num) -> float:
    """Controle!AA = Confirmação (pallets) x Norma de transferência + Estoque virtual."""
    return _n(confirmacao_pallet) * _n(norma_transf) + _n(estoque_virtual)


def cubagem_pedido(confirmacao_pallet: Num, norma_palete_val: Num, cubagem_unitaria: Num) -> float:
    """Controle!Z = Confirmação (pallets) x Norma p/ palete x Cubagem unitária (M³)."""
    return round(_n(confirmacao_pallet) * _n(norma_palete_val) * _n(cubagem_unitaria), 2)


# ---------------------------------------------------------------------------
# Consolidação de posições
# ---------------------------------------------------------------------------

def ocupacao_posicao(uso_total: Num, capacidade_total: Num) -> float:
    """Consolidado!D = Uso total / Capacidade total (0 se capacidade 0)."""
    cap = _n(capacidade_total)
    if cap == 0:
        return 0.0
    return _n(uso_total) / cap
