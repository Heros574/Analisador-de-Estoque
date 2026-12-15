"""Regras de negócio puras, extraídas das fórmulas da planilha Excel e das regras operacionais 2026.

Todas as funções são determinísticas, não dependem do banco de dados e podem
ser testadas isoladamente. Cada função documenta a fórmula original ou a regra
estatística/operacional de 2026.

Convenção: valores ``None`` são tratados como ``0`` (a planilha usa ``IFERROR``
e ``N``). ``norma`` e ``capacidade`` iguais a zero são tratados como "sem
parâmetro", evitando divisões por zero (que no Excel gerariam ``#DIV/0!``).
"""
from __future__ import annotations

import math
from typing import Mapping, Optional, Sequence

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
# Giro / médias (legado e base)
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
    """Giro!I = Classe ABC a partir do percentual acumulado (planilha original).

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
    (*Controle!T* = dias de estoque × giro diário, ou ROP/ES estatístico em 2026),
    a demanda que se deseja cobrir, e ``V`` é o estoque virtual disponível (*Controle!V*).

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
# Contagem do estoque (regra do "sem saldo", "estoque zero" e "estoque negativo")
# ---------------------------------------------------------------------------

def fora_das_contas(sem_saldo: bool, faturado: Num, venda_media_mes: Num) -> bool:
    """Indica se o produto deve ser desconsiderado nas contas do estoque.

    Regra de negócio: estoque **vazio** na origem (planilha ou relatório do ERP)
    significa que o produto não está no galpão — não é o mesmo que estoque zero.

    * Sem saldo **e** sem venda (faturado e giro zerados) => fica **fora** das
      contas: não conta nos indicadores nem aparece na reposição.
    * Sem saldo **com** venda => é mantido nas análises de venda/demanda/ABC,
      porém identificado como dado ausente de estoque.
    * Produto com saldo (inclusive zero explícito) => sempre conta.
    """
    if not sem_saldo:
        return False
    if _n(faturado) > 0:
        return False
    return _n(venda_media_mes) <= 0


def estado_estoque_produto(
    estoque: Num,
    disponivel: Num,
    sem_saldo: bool,
    reservado: Num = 0.0,
) -> str:
    """Classifica de forma centralizada a situação de saldo do produto (§4).

    Retorna uma das 4 categorias mutuamente exclusivas:
    - ``"sem_saldo"``: estoque vazio/nulo/sem informação confiável na origem.
    - ``"negativo"``: estoque físico, disponível ou reservado negativo (exige investigação).
    - ``"zero"``: estoque informado explicitamente como zero (sem divergência negativa).
    - ``"normal"``: estoque positivo informado.
    """
    est = _n(estoque)
    disp = _n(disponivel)
    res = _n(reservado)
    if est < 0 or disp < 0 or res < 0:
        return "negativo"
    if sem_saldo:
        return "sem_saldo"
    if est == 0:
        return "zero"
    return "normal"


# ---------------------------------------------------------------------------
# Regras operacionais 2026: Curva ABC (Volume e Valor), Demanda, ES, ROP e Q
# ---------------------------------------------------------------------------

def classificacao_abc_2026(acumulado: Num, posicao_na_classe: int = 0) -> str:
    """Classifica na Curva ABC 2026 segundo os limites aprovados (§5):

    - Classe A: até 80% do acumulado (``<= 0.80``) — ou o 1º item se sozinho já superar 80%.
    - Classe B: até 95% do acumulado (``<= 0.95``).
    - Classe C: restante (``> 0.95``).
    """
    a = _n(acumulado)
    tol = 1e-9
    if a <= config.LIMITE_ABC_2026_A + tol or posicao_na_classe == 1:
        return "A"
    if a <= config.LIMITE_ABC_2026_B + tol:
        return "B"
    return "C"


def calcular_curva_abc_2026(
    metricas_por_sku: Mapping[str, float],
) -> dict[str, tuple[float, float, str, int]]:
    """Calcula a Curva ABC independente (por Volume ou por Valor) para um mapa ``{sku: valor}``.

    Ordena os SKUs com métrica > 0 em ordem decrescente (desempate por código),
    acumula o percentual e classifica em A (<= 80%), B (<= 95%) e C (> 95%).
    SKUs com métrica <= 0 recebem percentual 0, acumulado 1.0 e classe C.

    Retorna ``{sku: (percentual, acumulado, classe, ranking)}``.
    """
    positivos = [
        (str(cod), float(val))
        for cod, val in metricas_por_sku.items()
        if _n(val) > 0
    ]
    positivos.sort(key=lambda kv: (-kv[1], kv[0]))
    total = sum(v for _, v in positivos)

    resultado: dict[str, tuple[float, float, str, int]] = {}
    acum = 0.0
    for idx, (cod, val) in enumerate(positivos, start=1):
        pct = (val / total) if total > 0 else 0.0
        acum += pct
        # Evita ultrapassar 1.0 por imprecisão de ponto flutuante
        if acum > 1.0 and idx == len(positivos):
            acum = 1.0
        classe = classificacao_abc_2026(acum, posicao_na_classe=idx)
        resultado[cod] = (pct, acum, classe, idx)

    rank_extra = len(positivos)
    for cod in sorted(metricas_por_sku.keys()):
        s_cod = str(cod)
        if s_cod not in resultado:
            rank_extra += 1
            resultado[s_cod] = (0.0, 1.0 if total > 0 else 0.0, "C", rank_extra)

    return resultado


def demanda_media_diaria(
    quantidade_total: Num,
    dias_considerados: int = config.DIAS_TRIMESTRE_2026,
) -> float:
    """Demanda média diária (§6): ``d_bar = sum(Q_t) / D``.

    Não arredonda internamente para evitar distorção acumulada.
    """
    if dias_considerados <= 0:
        return 0.0
    return _n(quantidade_total) / float(dias_considerados)


def desvio_padrao_diario(
    vendas_por_dia: Sequence[float] | Mapping[str, float],
    dias_considerados: int = config.DIAS_TRIMESTRE_2026,
    populacional: bool = False,
) -> float | None:
    """Desvio padrão diário no período válido (01/08/2026 a 31/10/2026, D=92).

    Regra aprovada em 14/11/2026: desvio padrão **amostral** (``n-1`` no
    denominador), calculado sobre os ``dias_considerados`` dias da janela, com
    os dias sem venda valendo ``0.0`` (não são descartados).

    Com menos de duas observações o desvio é **indefinido** e a função retorna
    ``None`` — não devolve zero silencioso. ``populacional=True`` existe apenas
    para conferir comparações legadas com a planilha.
    """
    if dias_considerados < 2:
        return None
    if isinstance(vendas_por_dia, Mapping):
        valores = [_n(v) for v in vendas_por_dia.values()]
    else:
        valores = [_n(v) for v in vendas_por_dia]

    if len(valores) < dias_considerados:
        valores = valores + [0.0] * (dias_considerados - len(valores))
    elif len(valores) > dias_considerados:
        valores = valores[:dias_considerados]

    media = sum(valores) / float(dias_considerados)
    soma_quad = sum((v - media) ** 2 for v in valores)
    divisor = float(dias_considerados) if populacional else float(dias_considerados - 1)
    return math.sqrt(soma_quad / divisor)


def indicadores_intermitencia(
    dias_com_venda: int,
    dias_considerados: int = config.DIAS_TRIMESTRE_2026,
    media_diaria: float = 0.0,
    sigma_diario: float = 0.0,
) -> tuple[int, float, float, bool]:
    """Calcula indicadores de demanda intermitente / concentrada (§6).

    Retorna ``(dias_sem_venda, adi, cv_diario, demanda_intermitente)``:
    - ``dias_sem_venda = max(0, D - dias_com_venda)``
    - ``adi = D / dias_com_venda`` (Average Demand Interval; 0 se sem venda)
    - ``cv_diario = sigma_diario / media_diaria`` (Coeficiente de variação diário)
    - ``demanda_intermitente``: True quando há venda no período e o intervalo médio
      entre vendas supera o limiar de Syntetos-Boylan (``ADI > 1.32``) ou a
      proporção de dias sem venda é ``>= 80%``.
    """
    d_total = max(int(dias_considerados), 0)
    d_venda = max(min(int(dias_com_venda), d_total), 0)
    d_sem_venda = max(0, d_total - d_venda)

    if d_venda <= 0 or d_total <= 0:
        return (d_sem_venda, 0.0, 0.0, False)

    adi = float(d_total) / float(d_venda)
    cv = (_n(sigma_diario) / _n(media_diaria)) if _n(media_diaria) > 0 else 0.0
    pct_sem_venda = float(d_sem_venda) / float(d_total)
    intermitente = (
        adi > config.LIMIAR_ADI_INTERMITENTE
        or pct_sem_venda >= config.LIMIAR_PCT_SEM_VENDA_CONCENTRADA
    )
    return (d_sem_venda, adi, cv, intermitente)


def estoque_seguranca_estatistico(
    sigma_diario: Num,
    lead_time_dias: Num = config.LEAD_TIME_DIAS,
    z: Num = config.Z_PADRAO_95,
) -> float:
    """Estoque de segurança estatístico (§7): ``ES = z * sigma * sqrt(L)``.

    Nível de serviço padrão de 95% (``z = 1.645``) e lead time confirmado ``L = 3`` dias.
    Mantém precisão total sem arredondar internamente.
    """
    s = max(_n(sigma_diario), 0.0)
    lt = max(_n(lead_time_dias), 0.0)
    fator_z = max(_n(z), 0.0)
    return fator_z * s * math.sqrt(lt)


def ponto_ressuprimento(
    media_diaria: Num,
    lead_time_dias: Num = config.LEAD_TIME_DIAS,
    estoque_seg: Num = 0.0,
) -> float:
    """Ponto de ressuprimento (§7): ``ROP = d_bar * L + ES``."""
    d = max(_n(media_diaria), 0.0)
    lt = max(_n(lead_time_dias), 0.0)
    es = max(_n(estoque_seg), 0.0)
    return d * lt + es


def posicao_estoque_operacional(
    estoque_fisico: Num,
    reservado: Num = 0.0,
    disponivel: Optional[float] = None,
    em_transito: Num = 0.0,
) -> float:
    """Posição de estoque líquida ``IP`` (§4 e §7).

    Quando ``disponivel`` é informado pelo ERP/planilha (``estoque - reservado``),
    utiliza ``disponivel + em_transito``; caso contrário calcula
    ``estoque_fisico - max(reservado, 0) + em_transito``.
    Preserva fielmente saldos negativos para não mascarar rupturas ou divergências.
    """
    transito = _n(em_transito)
    if disponivel is not None:
        return _n(disponivel) + transito
    return _n(estoque_fisico) - _n(reservado) + transito


def estoque_alvo_operacional(
    media_diaria: Num,
    lead_time_dias: Num = config.LEAD_TIME_DIAS,
    periodo_revisao_dias: Num = config.PERIODO_REVISAO_DIAS,
    estoque_seg: Num = 0.0,
) -> float:
    """Estoque-alvo operacional ``S`` (§7): ``S = d_bar * (L + R) + ES``."""
    d = max(_n(media_diaria), 0.0)
    lt = max(_n(lead_time_dias), 0.0)
    rev = max(_n(periodo_revisao_dias), 0.0)
    es = max(_n(estoque_seg), 0.0)
    return d * (lt + rev) + es


def quantidade_reposicao_necessaria(
    estoque_alvo: Num,
    posicao_estoque: Num,
    rop: Optional[float] = None,
) -> float:
    """Quantidade necessária de reposição (§7): ``Q = max(0, S - IP)``.

    Se ``rop`` for informado, a reposição é acionada quando ``IP <= ROP``
    (ou quando ``IP < S`` caso ``rop`` não seja restritivo). Quando ``IP > ROP``
    e ``rop`` está definido, retorna ``0.0``.
    """
    s = _n(estoque_alvo)
    ip = _n(posicao_estoque)
    if rop is not None and ip > _n(rop):
        return 0.0
    return max(0.0, s - ip)


def elegibilidade_transferencia(
    status_cadastro: str,
    sem_saldo: bool,
    possui_localizacao: bool,
    possui_norma: bool,
) -> tuple[bool, str]:
    """Avalia se um SKU pode receber recomendação operacional de transferência (§3, §4, §8, §9).

    Regras obrigatórias:
    - Produtos ``INATIVO`` não geram novas transferências.
    - Produtos em ``RACIONALIZAÇÃO`` não geram novas transferências.
    - Produtos de ``EXPORTAÇÃO`` são separados do estoque doméstico e não geram transferências domésticas.
    - Produtos ``sem_saldo`` (saldo ausente/vazio na origem) não geram recomendação baseada em saldo presumido.
    - Produtos sem posição cadastrada (``not possui_localizacao``) continuam visíveis, com indicação de que a transferência não pode ser calculada por falta de localização operacional.
    - Produtos sem norma válida não podem ser convertidos em paletes.
    """
    st = (status_cadastro or "ATIVO").strip().upper()
    if st in ("EXPORTAÇÃO", "EXPORTACAO"):
        return (False, "Produto de exportação — separado do estoque doméstico")
    if st == "INATIVO":
        return (False, "Produto inativo — não gera novas transferências")
    if st in ("RACIONALIZAÇÃO", "RACIONALIZACAO"):
        return (False, "Produto em racionalização — não gera novas transferências")
    if sem_saldo:
        return (False, "Sem saldo informado (dado ausente) — transferência bloqueada")
    if not possui_localizacao:
        return (False, "Sem posição cadastrada — transferência não calculável por falta de localização")
    if not possui_norma:
        return (False, "Sem norma de paletização/transferência válida")
    return (True, "")


def converter_sugestao_transferencia(
    qtd_necessaria_volumes: Num,
    norma_palete_val: Num,
    norma_transf_val: Num = 0.0,
    arredondar_palete_inteiro: bool = False,
) -> tuple[float, float]:
    """Converte a necessidade líquida ``Q`` (em volumes) para ``(sugestao_pallet, sugestao_volumes)`` (§7 e §8).

    - Não arredonda etapas intermediárias; arredonda a recomendação física de volumes
      para cima (``math.ceil``) respeitando a unidade operacional inteira (CX/FD/UN).
    - Converte volumes em paletes dividindo pela norma efetiva do palete.
    - Se ``arredondar_palete_inteiro=True``, arredonda para paletes inteiros.
    """
    q = max(_n(qtd_necessaria_volumes), 0.0)
    if q <= 0:
        return (0.0, 0.0)

    cap_palete = _n(norma_transf_val) if _n(norma_transf_val) > 0 else _n(norma_palete_val)
    if cap_palete <= 0:
        return (0.0, 0.0)

    volumes = float(math.ceil(q - 1e-9))
    if arredondar_palete_inteiro:
        pallets = float(math.ceil(volumes / cap_palete))
        volumes = pallets * cap_palete
    else:
        pallets = round(volumes / cap_palete, 4)
    return (pallets, volumes)


# ---------------------------------------------------------------------------
# Reposição (planilha original / legado)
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


def peso_total_sugerido(sugestao_volumes_val: Num, peso_unitario: Num) -> float:
    """Peso total (kg) da quantidade sugerida = Sugestão (volumes) x Peso unitário."""
    return peso_total_quantidade(sugestao_volumes_val, peso_unitario)


def volume_total_sugerido(sugestao_volumes_val: Num, cubagem_unitaria: Num) -> float:
    """Volume total / cubagem (m³) da quantidade sugerida = Sugestão (volumes) x Cubagem unitária."""
    return volume_total_quantidade(sugestao_volumes_val, cubagem_unitaria)


def peso_total_quantidade(quantidade_val: Num, peso_unitario: Num) -> float:
    """Peso total (kg) para uma quantidade física de unidades/volumes."""
    return round(max(_n(quantidade_val), 0.0) * max(_n(peso_unitario), 0.0), 3)


def volume_total_quantidade(quantidade_val: Num, cubagem_unitaria: Num) -> float:
    """Volume total / cubagem (m³) para uma quantidade física de unidades/volumes."""
    return round(max(_n(quantidade_val), 0.0) * max(_n(cubagem_unitaria), 0.0), 4)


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


# ---------------------------------------------------------------------------
# Valor estimado de compra (baseado no preço médio de faturamento 2026)
# ---------------------------------------------------------------------------

def valor_unitario_estimado(
    valor_trimestre: Num = 0.0,
    qtd_trimestre: Num = 0.0,
    valor_anual: Num = 0.0,
    qtd_anual: Num = 0.0,
    valor_unitario_cadastro: Num = None,
) -> float:
    """Preço médio unitário estimado por volume (R$/vol).

    Prioridade:
    1. Média ponderada do trimestre operacional 2026 (valor / quantidade);
    2. Média ponderada do acumulado anual 2026 (valor / quantidade);
    3. Valor unitário cadastrado no produto (quando disponível).
    """
    qt = _n(qtd_trimestre)
    vt = _n(valor_trimestre)
    if qt > 0 and vt > 0:
        return vt / qt
    qa = _n(qtd_anual)
    va = _n(valor_anual)
    if qa > 0 and va > 0:
        return va / qa
    vc = _n(valor_unitario_cadastro)
    if vc > 0:
        return vc
    return 0.0


def valor_estimado_compra(quantidade_volumes: Num, valor_unitario: Num) -> float:
    """Valor estimado (R$) de uma compra em volumes."""
    q = max(0.0, _n(quantidade_volumes))
    vu = max(0.0, _n(valor_unitario))
    return q * vu
