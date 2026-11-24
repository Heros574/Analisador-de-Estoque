"""Detalhamento dos indicadores do painel (versão sem Qt, para o front web).

Espelha ``ui/pages/detalhe.py::especificacao``: para cada indicador devolve o
título, o valor consolidado, o critério do cálculo e a tabela dos registros
reais que originaram o número. Toda a matemática vem de ``estoque_service``.
"""
from __future__ import annotations

import sqlite3
from typing import Optional

from gestao_estoque import config
from gestao_estoque.api.formatacao import celula, fmt_moeda, fmt_num, fmt_pct
from gestao_estoque.repositories import faturamento_repo, giro_repo, produto_repo
from gestao_estoque.services import estoque_service
from gestao_estoque.services.dados import DadosOperacionais

CHAVES = (
    "ocupacao", "pallets_ocupados", "pallets_disponiveis",
    "venda", "excedente", "negativa", "itens_deficit",
    "volumes_compra", "mais_vendido", "menos_vendido", "produtos",
)


def nome_produto(produto, codigo: str) -> str:
    """Descrição do produto; sem descrição, o código (nunca vazio)."""
    return ((produto.descricao if produto and produto.descricao else "") or str(codigo))


def produtos_por_codigo(conn) -> dict:
    if isinstance(conn, DadosOperacionais):
        return dict(conn.produtos)
    return produto_repo.mapa(conn)


def _detalhe(chave, titulo, valor, unidade, criterio, colunas, linhas) -> dict:
    return {
        "chave": chave, "titulo": titulo, "valor": valor, "unidade": unidade,
        "criterio": criterio, "colunas": list(colunas), "linhas": linhas,
    }


def _linhas_giro(giros, produtos, criterio_abc: str = "volume", modo_2026: bool = False) -> list:
    linhas = []
    for g in giros:
        p = produtos.get(g.codigo)
        if modo_2026:
            venda_fmt = (
                fmt_moeda(g.venda_media_mes)
                if criterio_abc == "valor"
                else fmt_num(g.venda_media_mes, 2)
            )
            linhas.append([
                celula(g.codigo),
                celula((p.descricao if p else "") or "(sem descrição)"),
                celula(venda_fmt, g.venda_media_mes),
                celula(fmt_num(g.demanda_media_diaria, 2), g.demanda_media_diaria),
                celula(fmt_num(g.dias_estoque, 1), g.dias_estoque),
            ])
        else:
            linhas.append([
                celula(g.codigo),
                celula((p.descricao if p else "") or "(sem descrição)"),
                celula(fmt_num(g.venda_media_mes, 2), g.venda_media_mes),
                celula(fmt_num(g.dias_estoque, 1), g.dias_estoque),
            ])
    return linhas


def detalhe_indicador(
    conn: sqlite3.Connection,
    chave: str,
    ind=None,
    criterio_abc: Optional[str] = None,
) -> dict:
    """Monta o detalhe do indicador ``chave`` (``KeyError`` se desconhecido)."""
    if chave not in CHAVES:
        raise KeyError(f"Indicador sem detalhe: {chave}")
    crit = estoque_service.obter_criterio_abc(conn, criterio_abc)
    if ind is None:
        ind = estoque_service.indicadores_dashboard(conn, criterio_abc=crit)
    if isinstance(conn, DadosOperacionais):
        modo_2026 = conn.usa_demanda_2026
    else:
        modo_2026 = faturamento_repo.tem_demanda_2026(conn)

    if chave == "produtos":
        produtos = estoque_service.produtos_que_entram_nas_contas(conn)
        linhas = [[
            celula(p.codigo),
            celula(p.descricao or "(sem descrição)"),
            celula(p.unidade or ""),
            celula("Sem saldo" if p.sem_saldo else fmt_num(p.estoque, 2), p.estoque),
            celula("Sem saldo" if p.sem_saldo else fmt_num(p.disponivel, 2), p.disponivel),
        ] for p in produtos]
        return _detalhe(
            chave, "Produtos ativos", fmt_num(ind.total_produtos), "produtos",
            "Total de produtos que entram nas contas operacionais do estoque. "
            "Produtos sem saldo no galpão e sem venda registrada ficam de fora.",
            ("Código", "Descrição", "Unidade", "Estoque", "Disponível"), linhas)

    if chave in ("ocupacao", "ocupacao_projetada"):
        projetado = chave == "ocupacao_projetada"
        linhas = []
        for c in estoque_service.consolidar_posicoes(conn, projetado=projetado):
            uso = c.uso_projetado if projetado else c.uso_total
            ocup = uso / c.capacidade_total if c.capacidade_total else 0.0
            linhas.append([
                celula(str(c.posicao)),
                celula(fmt_num(c.n_produtos), c.n_produtos),
                celula(fmt_num(c.capacidade_total, 2), c.capacidade_total),
                celula(fmt_num(uso, 2), uso),
                celula(fmt_pct(ocup, 1), ocup),
            ])
        return _detalhe(
            chave, "Ocupação projetada" if projetado else "Ocupação atual",
            fmt_pct(ind.ocupacao_projetada if projetado else ind.ocupacao, 1), "%",
            "Uso " + ("projetado (pedidos confirmados)" if projetado else "atual")
            + " dividido pela capacidade calculada das posições "
            "(Controle!P = capacidade + norma×3, na unidade de cada produto), "
            "somando todas as posições. NÃO é a ocupação física em paletes.",
            ("Posição", "Produtos", "Capacidade total",
             "Uso projetado" if projetado else "Uso atual", "Ocupação"),
            linhas)

    if chave in ("pallets_ocupados", "ocupacao_fisica", "pallets_disponiveis"):
        linhas = []
        for c in estoque_service.consolidar_posicoes(conn):
            if c.pallets_uso <= 0:
                continue
            linhas.append([
                celula(str(c.posicao)),
                celula(fmt_num(c.n_produtos), c.n_produtos),
                celula(fmt_num(c.pallets_uso, 2), c.pallets_uso),
                celula(fmt_num(c.capacidade_total, 2), c.capacidade_total),
                celula(fmt_pct(c.ocupacao, 1), c.ocupacao),
            ])
        cap_fis = float(config.CAPACIDADE_FISICA_PALLETS)
        composicao = (
            f"Capacidade física do armazém: {fmt_num(config.CAPACIDADE_PISO_PALLETS)} "
            f"no piso + {fmt_num(config.CAPACIDADE_GONDOLAS_PALLETS)} nas gôndolas "
            f"= {fmt_num(cap_fis)} paletes.")
        if chave == "pallets_disponiveis":
            titulo, valor = "Pallets disponíveis", fmt_num(ind.paletes_disponiveis, 2)
            criterio = (composicao + " Disponível = capacidade física − paletes "
                        "ocupados (Σ Controle!O), nunca negativo.")
        elif chave == "ocupacao_fisica":
            titulo, valor = "Ocupação física", fmt_pct(ind.ocupacao_fisica, 1)
            criterio = composicao + " Ocupação física = paletes ocupados ÷ capacidade física."
        else:
            titulo, valor = "Paletes ocupados", fmt_num(ind.paletes_ocupados, 2)
            criterio = "Soma dos paletes ocupados por posição (Σ Controle!O, 'Pallets')."
        return _detalhe(
            chave, titulo, valor, "paletes", criterio,
            ("Posição", "Produtos", "Pallets em uso", "Capacidade total (un.)",
             "Ocupação das posições"), linhas)

    if chave == "venda":
        if modo_2026:
            giros = estoque_service.listar_curva_abc(conn, criterio=crit, incluir_sem_venda=False)
            val_fmt = fmt_moeda(ind.total_venda_mes) if crit == "valor" else fmt_num(ind.total_venda_mes, 2)
            und_txt = "R$/mês" if crit == "valor" else "un./mês"
            return _detalhe(
                chave, "Venda média por mês (2026)", val_fmt, und_txt,
                "Média mensal do trimestre operacional (01/08/2026 a 31/10/2026), "
                "excluindo duplicidades exatas e operações triangulares.",
                ("Código", "Descrição", "Venda média/mês", "Demanda/dia", "Cobertura (dias)"),
                _linhas_giro(giros, produtos_por_codigo(conn), criterio_abc=crit, modo_2026=True))

        if isinstance(conn, DadosOperacionais):
            giros = []
        else:
            giros = sorted(giro_repo.mapa(conn).values(),
                           key=lambda g: g.venda_media_mes, reverse=True)
        return _detalhe(
            chave, "Venda média por mês", fmt_num(ind.total_venda_mes, 2), "un./mês",
            "Somatório da venda média mensal de todos os produtos com giro (aba 'Giro').",
            ("Código", "Descrição", "Venda média/mês", "Dias estoque (Giro)"),
            _linhas_giro(giros, produtos_por_codigo(conn)))

    if chave in ("mais_vendido", "menos_vendido"):
        maior = chave == "mais_vendido"
        produtos = produtos_por_codigo(conn)
        if modo_2026:
            giros = estoque_service.listar_curva_abc(conn, criterio=crit, incluir_sem_venda=False)
            if not maior:
                giros = list(reversed(giros))
            valor = (f"{giros[0].codigo} — {nome_produto(produtos.get(giros[0].codigo), giros[0].codigo)}"
                     if giros else "—")
            ordem = "maior para o menor" if maior else "menor para o maior"
            return _detalhe(
                chave, "Mais vendido (média/mês)" if maior else "Menos vendido (média/mês)",
                valor, "",
                f"Produtos com venda operacional no trimestre 01/08/2026–31/10/2026 ordenados da {ordem}.",
                ("Código", "Descrição", "Venda média/mês", "Demanda/dia", "Cobertura (dias)"),
                _linhas_giro(giros, produtos, criterio_abc=crit, modo_2026=True))

        if isinstance(conn, DadosOperacionais):
            giros = []
        else:
            giros = sorted(giro_repo.mapa(conn).values(),
                           key=lambda g: g.venda_media_mes, reverse=maior)
        valor = (nome_produto(produtos.get(giros[0].codigo), giros[0].codigo)
                 if giros else "—")
        ordem = "maior para o menor" if maior else "menor para o maior"
        return _detalhe(
            chave, "Mais vendido (média/mês)" if maior else "Menos vendido (média/mês)",
            valor, "",
            f"Produtos com giro (aba 'Giro') ordenados pela venda média mensal da "
            f"{ordem}; o valor acima é o produto do topo dessa ordem.",
            ("Código", "Descrição", "Venda média/mês", "Dias estoque (Giro)"),
            _linhas_giro(giros, produtos))

    if chave == "excedente":
        sel = [l for l in estoque_service.calcular_reposicao(conn, incluir_sem_saldo=False, criterio_abc=crit)
               if l.estoque_acima_demanda > 0]
        sel.sort(key=lambda l: l.estoque_acima_demanda, reverse=True)
        linhas = [[
            celula(l.codigo),
            celula(l.descricao or "(sem descrição)"),
            celula(fmt_num(l.estoque, 2), l.estoque),
            celula(fmt_num(l.estoque_virtual, 2), l.estoque_virtual),
            celula(fmt_num(l.estoque_seguranca, 2), l.estoque_seguranca),
            celula(fmt_num(l.estoque_acima_demanda, 2), l.estoque_acima_demanda),
        ] for l in sel]
        return _detalhe(
            chave, "Estoque excedente", fmt_num(ind.com_excedente_demanda), "produtos",
            "Produtos cujo estoque virtual (disponível) ultrapassa a demanda de "
            "cobertura (estoque de segurança / ponto de ressuprimento). "
            "Sobra = MAX(disponível − cobertura, 0).",
            ("Código", "Descrição", "Estoque", "Disponível",
             "Est. segurança (demanda)", "Sobra"), linhas)

    if chave == "itens_deficit":
        sel = [l for l in estoque_service.calcular_reposicao(conn, criterio_abc=crit)
               if not l.fora_das_contas and l.deficit_pallet > 0 and l.estoque_virtual >= 0 and l.estado_estoque != "negativo"]
        sel.sort(key=lambda l: l.deficit_pallet, reverse=True)
        linhas = [[
            celula(l.codigo),
            celula(l.descricao or "(sem descrição)"),
            celula(l.classificacao or ""),
            celula(fmt_num(l.estoque, 2), l.estoque),
            celula(fmt_num(l.estoque_virtual, 2), l.estoque_virtual),
            celula(fmt_num(l.estoque_seguranca, 2), l.estoque_seguranca),
            celula(fmt_num(l.deficit_pallet, 2), l.deficit_pallet),
            celula(fmt_num(l.sugestao_pallet, 2), l.sugestao_pallet),
        ] for l in sel]
        return _detalhe(
            chave, "Itens com déficit", fmt_num(len(linhas)), "itens",
            "Produtos com necessidade de reposição (ponto de ressuprimento / estoque de segurança "
            "acima do disponível) e saldo não-negativo. Itens com disponibilidade negativa "
            "são contados no indicador 'Disponibilidade negativa'.",
            ("Código", "Descrição", "Classe", "Estoque", "Disponível",
             "Est. segurança", "Déficit (pallet)", "Sugestão (pallet)"), linhas)

    if chave == "volumes_compra":
        sel = [l for l in estoque_service.calcular_reposicao(conn, criterio_abc=crit)
               if not l.fora_das_contas and l.sugestao_volumes > 0]
        sel.sort(key=lambda l: l.sugestao_volumes, reverse=True)
        linhas = [[
            celula(l.codigo),
            celula(l.descricao or "(sem descrição)"),
            celula(l.classificacao or ""),
            celula(fmt_num(l.sugestao_pallet, 2), l.sugestao_pallet),
            celula(fmt_num(l.sugestao_volumes, 2), l.sugestao_volumes),
            celula(fmt_num(l.peso_total_sugerido, 2), l.peso_total_sugerido),
            celula(fmt_num(l.volume_total_sugerido, 3), l.volume_total_sugerido),
        ] for l in sel]
        return _detalhe(
            chave, "Compra recomendada", fmt_num(sum(l.sugestao_volumes for l in sel)), "un",
            "Soma dos volumes de transferência/reposição sugeridos (em unidades) para "
            "produtos ativos com localização e norma válidas.",
            ("Código", "Descrição", "Classe", "Sugestão (pallet)", "Sugestão (vol)",
             "Peso total (kg)", "Volume total (m³)"),
            linhas)

    # chave == "negativa"
    sel = [l for l in estoque_service.calcular_reposicao(conn, incluir_sem_saldo=False, criterio_abc=crit)
           if l.estoque_virtual < 0 or l.estoque < 0 or l.estado_estoque == "negativo"]
    sel.sort(key=lambda l: l.estoque_virtual)
    linhas = [[
        celula(l.codigo),
        celula(l.descricao or "(sem descrição)"),
        celula(fmt_num(l.estoque_virtual, 2), l.estoque_virtual, "perigo"),
        celula(fmt_num(l.estoque, 2), l.estoque),
    ] for l in sel]
    return _detalhe(
        chave, "Disponibilidade negativa", fmt_num(ind.disponibilidade_negativa), "produtos",
        "Produtos com estoque físico, disponível ou reserva negativa (requerem investigação).",
        ("Código", "Descrição", "Disponível", "Estoque"), linhas)
