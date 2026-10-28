"""Serviços de estoque: reposição, consolidação de posições, giro/ABC e dashboard.

Concentra a orquestração das regras de negócio (``app.domain.rules``) sobre os
dados persistidos no SQLite.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Optional

from gestao_estoque import config
from gestao_estoque.domain import rules as R
from gestao_estoque.domain.models import LinhaReposicao, PosicaoConsolidada
from gestao_estoque.repositories import (
    carteira_repo, giro_repo, norma_repo, posicao_repo, produto_repo,
)


# ---------------------------------------------------------------------------
# Giro / Classificação ABC
# ---------------------------------------------------------------------------

def classificacao_abc_por_produto(conn: sqlite3.Connection) -> dict[str, tuple[float, float, str]]:
    """Calcula (percentual, acumulado, classe) por produto.

    Os produtos são ordenados pela venda média/mês decrescente (ordem em que a
    planilha calcula o acumulado). O total é a soma das vendas médias/mês.
    """
    giros = giro_repo.mapa(conn)
    total = sum(g.venda_media_mes for g in giros.values())
    ordenados = sorted(giros.values(), key=lambda g: g.venda_media_mes, reverse=True)
    acc = 0.0
    resultado: dict[str, tuple[float, float, str]] = {}
    for g in ordenados:
        pct = R.percentual_venda(g.venda_media_mes, total) if total else 0.0
        acc += pct
        resultado[g.codigo] = (pct, acc, R.classificacao_abc(acc))
    return resultado


# ---------------------------------------------------------------------------
# Controle de reposição
# ---------------------------------------------------------------------------

def _fora_das_contas(produto, giro) -> bool:
    """Indica se o produto fica fora das contas do estoque (regra em ``rules``)."""
    return R.fora_das_contas(
        produto.sem_saldo,
        produto.faturado,
        giro.venda_media_mes if giro else 0.0,
    )


def _linha(produto, posicao, norma, giro, classif, campos_abc,
           fora_das_contas: bool = False) -> LinhaReposicao:
    pct, acc, cls = campos_abc
    laco = posicao.laco if posicao else 0.0
    altura = posicao.altura if posicao else 0.0
    cap = posicao.capacidade if posicao else 0.0
    nivel = posicao.nivel if posicao else 0
    usar = norma.usar_personalizada if norma else False
    norma_pers = norma.norma_personalizada if norma else None

    norma_palete = R.norma_palete(laco, altura)
    norma_transf = R.norma_transferencia_usada(usar, norma_pers, norma_palete)

    estoque = produto.estoque
    estoque_virtual = produto.disponivel
    dias = produto.dias_estoque if produto.dias_estoque else (giro.dias_estoque if giro else 0.0)
    gdiario = R.giro_diario(produto.faturado if produto.faturado else (giro.venda_media_mes if giro else 0.0))
    # Coluna T da planilha normalmente é calculada; quando o valor foi digitado
    # manualmente (sem fórmula), respeitamos o override vindo da importação.
    if posicao is not None and posicao.estoque_seguranca_manual is not None:
        estoque_seg = float(posicao.estoque_seguranca_manual)
    else:
        estoque_seg = R.estoque_seguranca(dias, gdiario)

    deficit = R.estoque_deficitario_pallet(estoque_seg, estoque_virtual, norma_transf)
    sugestao = R.sugestao_pallet(deficit, cls, norma_palete, estoque_seg, estoque_virtual)
    sugestao_vol = R.sugestao_volumes(sugestao, norma_transf)
    conf = posicao.confirmacao_pedido_pallet if posicao else 0.0
    projecao = R.projecao_estoque(conf, norma_transf, estoque_virtual)
    volumes_ped = R.volumes_pedido(conf, norma_palete)
    cubagem = R.cubagem_pedido(conf, norma_palete, produto.cubagem_unitaria)

    alertas = []
    if norma_transf <= 0:
        alertas.append("Sem norma de transferência válida")
    if cap <= 0:
        alertas.append("Capacidade da posição não configurada")
    if posicao is None or posicao.posicao is None:
        alertas.append("Sem localização")
    if estoque_virtual < 0:
        alertas.append("Disponibilidade negativa")
    if R.estoque_excedente(estoque, cap) > 0:
        alertas.append("Estoque excedente")

    return LinhaReposicao(
        codigo=produto.codigo,
        descricao=produto.descricao,
        und=posicao.und if posicao and posicao.und else produto.unidade,
        rua=posicao.rua if posicao else None,
        nivel=posicao.nivel if posicao else None,
        posicao=posicao.posicao if posicao else None,
        capacidade=cap,
        laco=laco, altura=altura,
        norma_palete=norma_palete,
        norma_transferencia=norma_transf,
        usar_personalizada=usar,
        estoque=estoque,
        estoque_virtual=estoque_virtual,
        estoque_seguranca=estoque_seg,
        deficit_pallet=deficit,
        sugestao_pallet=sugestao,
        sugestao_volumes=sugestao_vol,
        confirmacao_pallet=conf,
        projecao_estoque=projecao,
        volumes_pedido=volumes_ped,
        cubagem_pedido=cubagem,
        capacidade_total_posicao=R.capacidade_total_posicao(cap, norma_palete),
        overloading=R.overloading(nivel, cap, estoque, norma_palete),
        pallets_n0=R.pallets_n0(estoque, cap, norma_palete),
        estoque_excedente=R.estoque_excedente(estoque, cap),
        estoque_acima_demanda=R.estoque_acima_demanda(estoque_virtual, estoque_seg),
        classificacao=cls,
        dias_estoque=dias,
        giro_diario=gdiario,
        possui_norma=norma_transf > 0,
        possui_localizacao=bool(posicao and posicao.posicao is not None),
        alertas=alertas,
        fora_das_contas=fora_das_contas,
    )


def calcular_reposicao(conn: sqlite3.Connection,
                       incluir_sem_saldo: bool = True) -> list[LinhaReposicao]:
    """Calcula todas as linhas de reposição (uma por produto/posição).

    ``incluir_sem_saldo``: quando ``False``, omite os produtos que ficaram
    fora das contas (sem saldo no galpão e sem venda registrada). O padrão
    (``True``) mantém o cálculo completo, que é o validado contra a planilha.
    """
    produtos = {p.codigo: p for p in produto_repo.listar(conn, limite=100000)}
    posicoes = {p.codigo: p for p in posicao_repo.listar(conn)}
    normas = norma_repo.mapa(conn)
    giros = giro_repo.mapa(conn)
    abc = classificacao_abc_por_produto(conn)

    linhas: list[LinhaReposicao] = []
    # Percorre produtos que têm posição cadastrada (base do Controle de Reposição);
    # inclui também produtos presentes no giro sem posição cadastrada.
    codigos = list(dict.fromkeys(list(posicoes.keys()) + list(produtos.keys())))
    for cod in codigos:
        prod = produtos.get(cod)
        if prod is None:
            continue
        pos = posicoes.get(cod)
        campos = abc.get(cod, (0.0, 0.0, ""))
        giro = giros.get(cod)
        fora = _fora_das_contas(prod, giro)
        if fora and not incluir_sem_saldo:
            continue
        linhas.append(_linha(prod, pos, normas.get(cod), giro, campos[2], campos, fora))
    linhas.sort(key=lambda l: l.codigo)
    return linhas


def produtos_que_entram_nas_contas(conn: sqlite3.Connection) -> list:
    """Produtos que compõem os indicadores do painel.

    Produtos sem saldo no galpão **e** sem venda registrada ficam de fora
    (mesma regra de ``_fora_das_contas``).
    """
    giros = giro_repo.mapa(conn)
    return [p for p in produto_repo.listar(conn, limite=100000)
            if not _fora_das_contas(p, giros.get(p.codigo))]


# ---------------------------------------------------------------------------
# Consolidação de posições
# ---------------------------------------------------------------------------

def consolidar_posicoes(conn: sqlite3.Connection, projetado: bool = False) -> list[PosicaoConsolidada]:
    """Agrupa capacidade/uso por posição (atual ou projetado)."""
    linhas = calcular_reposicao(conn)
    grupos: dict[int, PosicaoConsolidada] = {}
    for l in linhas:
        if l.posicao is None:
            continue
        g = grupos.get(l.posicao)
        if g is None:
            g = PosicaoConsolidada(posicao=l.posicao, uso_por_pallet=4.0)
            grupos[l.posicao] = g
        g.capacidade_total += l.capacidade_total_posicao
        g.uso_total += l.estoque
        g.uso_projetado += l.projecao_estoque if projetado else l.estoque
        g.pallets_uso += l.pallets_n0
        g.n_produtos += 1
    return [grupos[k] for k in sorted(grupos)]


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

@dataclass
class Indicadores:
    total_produtos: int = 0
    com_estoque: int = 0
    disponibilidade_negativa: int = 0
    necessitam_reposicao: int = 0
    sem_norma: int = 0
    sem_localizacao: int = 0
    com_excedente: int = 0
    # Produtos cujo estoque virtual ultrapassa a demanda de cobertura
    # (estoque de segurança). Métrica do indicador "Estoque excedente".
    com_excedente_demanda: int = 0
    # Indicadores derivados do Controle de Reposição.
    itens_com_deficit: int = 0
    volumes_compra: float = 0.0
    capacidade_total: float = 0.0
    uso_total: float = 0.0
    uso_projetado: float = 0.0
    n_posicoes: int = 0
    total_venda_mes: float = 0.0
    # Capacidade física operacional do armazém (paletes), informada pela
    # operação. É distinta de ``capacidade_total`` (capacidade calculada das
    # posições, Controle!P = Capacidade + Norma * 3, em unidades de produto).
    paletes_capacidade_fisica: float = float(config.CAPACIDADE_FISICA_PALLETS)
    # Paletes efetivamente ocupados = soma de ``pallets_n0`` (Controle!O).
    paletes_ocupados: float = 0.0
    inconsistencias: list[str] = None  # type: ignore

    @property
    def ocupacao(self) -> float:
        return self.uso_total / self.capacidade_total if self.capacidade_total else 0.0

    @property
    def ocupacao_projetada(self) -> float:
        return self.uso_projetado / self.capacidade_total if self.capacidade_total else 0.0

    @property
    def capacidade_disponivel(self) -> float:
        return max(self.capacidade_total - self.uso_total, 0.0)

    @property
    def paletes_disponiveis(self) -> float:
        """Capacidade física em paletes ainda livre (nunca negativa)."""
        return max(self.paletes_capacidade_fisica - self.paletes_ocupados, 0.0)

    @property
    def ocupacao_fisica(self) -> float:
        """Ocupação dos paletes físicos = ocupados / capacidade física."""
        cap = self.paletes_capacidade_fisica
        return self.paletes_ocupados / cap if cap else 0.0


def indicadores_dashboard(conn: sqlite3.Connection) -> Indicadores:
    linhas = calcular_reposicao(conn)
    ind = Indicadores()
    ind.total_venda_mes = giro_repo.total_venda_mes(conn)
    ind.inconsistencias = []

    for l in linhas:
        # Contadores de produtos: desconsidera quem está fora das contas
        # (sem saldo no galpão e sem venda registrada).
        if not l.fora_das_contas:
            ind.total_produtos += 1
            if l.estoque > 0:
                ind.com_estoque += 1
            if l.estoque_virtual < 0:
                ind.disponibilidade_negativa += 1
            if l.sugestao_pallet > 0 or l.deficit_pallet > 0:
                ind.necessitam_reposicao += 1
            if not l.possui_norma:
                ind.sem_norma += 1
            if not l.possui_localizacao:
                ind.sem_localizacao += 1
            if l.estoque_excedente > 0:
                ind.com_excedente += 1
            if l.estoque_acima_demanda > 0:
                ind.com_excedente_demanda += 1
            # Prioridade para "Disponibilidade negativa": saldo negativo não entra
            # também em "Itens com déficit".
            if l.deficit_pallet > 0 and l.estoque_virtual >= 0:
                ind.itens_com_deficit += 1
            ind.volumes_compra += l.sugestao_volumes
        # Agregados de posição: refletem o depósito físico e por isso
        # consideram todas as posições (como a planilha).
        ind.capacidade_total += l.capacidade_total_posicao
        ind.uso_total += l.estoque
        ind.uso_projetado += l.projecao_estoque
        ind.paletes_ocupados += l.pallets_n0

    posicoes = {l.posicao for l in linhas if l.posicao is not None}
    ind.n_posicoes = len(posicoes)
    if ind.sem_norma:
        ind.inconsistencias.append(f"{ind.sem_norma} produto(s) sem norma de transferência válida.")
    if ind.sem_localizacao:
        ind.inconsistencias.append(f"{ind.sem_localizacao} produto(s) sem localização física definida.")
    if ind.disponibilidade_negativa:
        ind.inconsistencias.append(f"{ind.disponibilidade_negativa} produto(s) com disponibilidade negativa.")
    if ind.ocupacao > 1:
        ind.inconsistencias.append("A ocupação total das posições ultrapassa a capacidade configurada.")
    if ind.paletes_ocupados > ind.paletes_capacidade_fisica:
        ind.inconsistencias.append(
            "Os paletes ocupados ultrapassam a capacidade física do armazém.")
    return ind
