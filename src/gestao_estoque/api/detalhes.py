"""Detalhamento dos indicadores do painel (versão sem Qt, para o front web).

Espelha ``ui/pages/detalhe.py::especificacao``: para cada indicador devolve o
título, o valor consolidado, o critério do cálculo e a tabela dos registros
reais que originaram o número. Toda a matemática vem de ``estoque_service``.
"""
from __future__ import annotations

import sqlite3
from typing import Optional

from gestao_estoque import config
from gestao_estoque.api.formatacao import celula, fmt_data_hora, fmt_moeda, fmt_num, fmt_pct
from gestao_estoque.domain import rules as R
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


def _detalhe(
    chave,
    titulo,
    valor,
    unidade,
    criterio,
    colunas,
    linhas,
    resumo=None,
    selecionados=None,
    confirmados=None,
) -> dict:
    res = {
        "chave": chave, "titulo": titulo, "valor": valor, "unidade": unidade,
        "criterio": criterio, "colunas": list(colunas), "linhas": linhas,
        "resumo": list(resumo or []),
        "selecionados": list(selecionados or []),
    }
    if confirmados is not None:
        res["confirmados"] = confirmados
    return res


def _resumo_peso_volume(
    peso_total_kg: float,
    volume_total_m3: float,
    *,
    rotulo_peso: str = "Peso total",
    rotulo_volume: str = "Volume total (cubagem)",
    extras: list[dict] | None = None,
) -> list[dict]:
    itens = list(extras or [])
    itens.extend([
        {
            "rotulo": rotulo_peso,
            "valor": f"{fmt_num(peso_total_kg, 2)} kg",
            "bruto": round(float(peso_total_kg), 3),
            "unidade": "kg",
        },
        {
            "rotulo": rotulo_volume,
            "valor": f"{fmt_num(volume_total_m3, 3)} m³",
            "bruto": round(float(volume_total_m3), 4),
            "unidade": "m³",
        },
    ])
    return itens


def _linhas_giro(giros, produtos, criterio_abc: str = "volume", modo_2026: bool = False) -> tuple[list, float, float]:
    linhas = []
    soma_peso = 0.0
    soma_vol = 0.0
    for g in giros:
        p = produtos.get(g.codigo)
        qtd_mes = (g.qtd_trimestre / float(config.MESES_TRIMESTRE_2026)) if modo_2026 else g.venda_media_mes
        peso_mes = R.peso_total_quantidade(qtd_mes, p.peso_unitario if p else None)
        vol_mes = R.volume_total_quantidade(qtd_mes, p.cubagem_unitaria if p else None)
        soma_peso += peso_mes
        soma_vol += vol_mes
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
                celula(fmt_num(peso_mes, 2), peso_mes),
                celula(fmt_num(vol_mes, 3), vol_mes),
            ])
        else:
            linhas.append([
                celula(g.codigo),
                celula((p.descricao if p else "") or "(sem descrição)"),
                celula(fmt_num(g.venda_media_mes, 2), g.venda_media_mes),
                celula(fmt_num(g.dias_estoque, 1), g.dias_estoque),
                celula(fmt_num(peso_mes, 2), peso_mes),
                celula(fmt_num(vol_mes, 3), vol_mes),
            ])
    return linhas, soma_peso, soma_vol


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
        linhas = []
        soma_peso = 0.0
        soma_vol = 0.0
        for p in produtos:
            qtd_est = 0.0 if p.sem_saldo else max(p.estoque, 0.0)
            peso_est = R.peso_total_quantidade(qtd_est, p.peso_unitario)
            vol_est = R.volume_total_quantidade(qtd_est, p.cubagem_unitaria)
            soma_peso += peso_est
            soma_vol += vol_est
            linhas.append([
                celula(p.codigo),
                celula(p.descricao or "(sem descrição)"),
                celula(p.unidade or ""),
                celula("Sem saldo" if p.sem_saldo else fmt_num(p.estoque, 2), p.estoque),
                celula("Sem saldo" if p.sem_saldo else fmt_num(p.disponivel, 2), p.disponivel),
                celula(fmt_num(peso_est, 2), peso_est),
                celula(fmt_num(vol_est, 3), vol_est),
            ])
        return _detalhe(
            chave, "Produtos ativos", fmt_num(ind.total_produtos), "produtos",
            "Total de produtos que entram nas contas operacionais do estoque. "
            "Produtos sem saldo no galpão e sem venda registrada ficam de fora.",
            ("Código", "Descrição", "Unidade", "Estoque", "Disponível",
             "Peso est. (kg)", "Volume est. (m³)"),
            linhas,
            resumo=_resumo_peso_volume(
                soma_peso,
                soma_vol,
                rotulo_peso="Peso total em estoque",
                rotulo_volume="Volume total em estoque",
            ),
        )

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
            linhas_g, soma_peso, soma_vol = _linhas_giro(
                giros, produtos_por_codigo(conn), criterio_abc=crit, modo_2026=True
            )
            return _detalhe(
                chave, "Venda média por mês (2026)", val_fmt, und_txt,
                "Média mensal do trimestre operacional (01/08/2026 a 31/10/2026), "
                "excluindo duplicidades exatas e operações triangulares.",
                ("Código", "Descrição", "Venda média/mês", "Demanda/dia", "Cobertura (dias)",
                 "Peso/mês (kg)", "Volume/mês (m³)"),
                linhas_g,
                resumo=_resumo_peso_volume(
                    soma_peso,
                    soma_vol,
                    rotulo_peso="Peso médio / mês",
                    rotulo_volume="Volume médio / mês",
                ),
            )

        if isinstance(conn, DadosOperacionais):
            giros = []
        else:
            giros = sorted(giro_repo.mapa(conn).values(),
                           key=lambda g: g.venda_media_mes, reverse=True)
        linhas_g, soma_peso, soma_vol = _linhas_giro(giros, produtos_por_codigo(conn))
        return _detalhe(
            chave, "Venda média por mês", fmt_num(ind.total_venda_mes, 2), "un./mês",
            "Somatório da venda média mensal de todos os produtos com giro (aba 'Giro').",
            ("Código", "Descrição", "Venda média/mês", "Dias estoque (Giro)",
             "Peso/mês (kg)", "Volume/mês (m³)"),
            linhas_g,
            resumo=_resumo_peso_volume(
                soma_peso,
                soma_vol,
                rotulo_peso="Peso médio / mês",
                rotulo_volume="Volume médio / mês",
            ),
        )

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
            linhas_g, soma_peso, soma_vol = _linhas_giro(
                giros, produtos, criterio_abc=crit, modo_2026=True
            )
            return _detalhe(
                chave, "Mais vendido (média/mês)" if maior else "Menos vendido (média/mês)",
                valor, "",
                f"Produtos com venda operacional no trimestre 01/08/2026–31/10/2026 ordenados da {ordem}.",
                ("Código", "Descrição", "Venda média/mês", "Demanda/dia", "Cobertura (dias)",
                 "Peso/mês (kg)", "Volume/mês (m³)"),
                linhas_g,
                resumo=_resumo_peso_volume(
                    soma_peso,
                    soma_vol,
                    rotulo_peso="Peso total vendido / mês",
                    rotulo_volume="Volume total vendido / mês",
                ),
            )

        if isinstance(conn, DadosOperacionais):
            giros = []
        else:
            giros = sorted(giro_repo.mapa(conn).values(),
                           key=lambda g: g.venda_media_mes, reverse=maior)
        valor = (nome_produto(produtos.get(giros[0].codigo), giros[0].codigo)
                 if giros else "—")
        ordem = "maior para o menor" if maior else "menor para o maior"
        linhas_g, soma_peso, soma_vol = _linhas_giro(giros, produtos)
        return _detalhe(
            chave, "Mais vendido (média/mês)" if maior else "Menos vendido (média/mês)",
            valor, "",
            f"Produtos com giro (aba 'Giro') ordenados pela venda média mensal da "
            f"{ordem}; o valor acima é o produto do topo dessa ordem.",
            ("Código", "Descrição", "Venda média/mês", "Dias estoque (Giro)",
             "Peso/mês (kg)", "Volume/mês (m³)"),
            linhas_g,
            resumo=_resumo_peso_volume(
                soma_peso,
                soma_vol,
                rotulo_peso="Peso total vendido / mês",
                rotulo_volume="Volume total vendido / mês",
            ),
        )

    if chave == "excedente":
        produtos = produtos_por_codigo(conn)
        sel = [l for l in estoque_service.calcular_reposicao(conn, incluir_sem_saldo=False, criterio_abc=crit)
               if l.estoque_acima_demanda > 0]
        sel.sort(key=lambda l: l.estoque_acima_demanda, reverse=True)
        linhas = []
        soma_peso = 0.0
        soma_vol = 0.0
        for l in sel:
            p = produtos.get(l.codigo)
            peso_sobra = R.peso_total_quantidade(l.estoque_acima_demanda, p.peso_unitario if p else None)
            vol_sobra = R.volume_total_quantidade(l.estoque_acima_demanda, p.cubagem_unitaria if p else None)
            soma_peso += peso_sobra
            soma_vol += vol_sobra
            linhas.append([
                celula(l.codigo),
                celula(l.descricao or "(sem descrição)"),
                celula(fmt_num(l.estoque, 2), l.estoque),
                celula(fmt_num(l.estoque_virtual, 2), l.estoque_virtual),
                celula(fmt_num(l.estoque_seguranca, 2), l.estoque_seguranca),
                celula(fmt_num(l.estoque_acima_demanda, 2), l.estoque_acima_demanda),
                celula(fmt_num(peso_sobra, 2), peso_sobra),
                celula(fmt_num(vol_sobra, 3), vol_sobra),
            ])
        return _detalhe(
            chave, "Estoque excedente", fmt_num(ind.com_excedente_demanda), "produtos",
            "Produtos cujo estoque virtual (disponível) ultrapassa a demanda de "
            "cobertura (estoque de segurança / ponto de ressuprimento). "
            "Sobra = MAX(disponível − cobertura, 0).",
            ("Código", "Descrição", "Estoque", "Disponível",
             "Est. segurança (demanda)", "Sobra", "Peso sobra (kg)", "Volume sobra (m³)"),
            linhas,
            resumo=_resumo_peso_volume(
                soma_peso,
                soma_vol,
                rotulo_peso="Peso total excedente",
                rotulo_volume="Volume total excedente",
                extras=[{
                    "rotulo": "Sobra total (volumes)",
                    "valor": f"{fmt_num(sum(l.estoque_acima_demanda for l in sel), 2)} un",
                    "bruto": round(sum(l.estoque_acima_demanda for l in sel), 2),
                    "unidade": "un",
                }],
            ),
        )

    if chave == "itens_deficit":
        produtos = produtos_por_codigo(conn)
        sel = [l for l in estoque_service.calcular_reposicao(conn, criterio_abc=crit)
               if not l.fora_das_contas and l.deficit_pallet > 0 and l.estoque_virtual >= 0 and l.estado_estoque != "negativo"]
        sel.sort(key=lambda l: l.deficit_pallet, reverse=True)
        linhas = []
        selecionados = []
        soma_peso = 0.0
        soma_vol = 0.0
        for l in sel:
            p = produtos.get(l.codigo)
            qtd_def = l.sugestao_volumes if l.sugestao_volumes > 0 else max(l.necessidade_reposicao_volumes, 0.0)
            peso_def = R.peso_total_quantidade(qtd_def, p.peso_unitario if p else None)
            vol_def = R.volume_total_quantidade(qtd_def, p.cubagem_unitaria if p else None)
            soma_peso += peso_def
            soma_vol += vol_def
            em_sugeridos = l.sugestao_volumes > 0
            if em_sugeridos:
                selecionados.append(l.codigo)
            linhas.append([
                celula(l.codigo),
                celula(l.descricao or "(sem descrição)"),
                celula(l.classificacao or ""),
                celula(fmt_num(l.estoque, 2), l.estoque),
                celula(fmt_num(l.estoque_virtual, 2), l.estoque_virtual),
                celula(fmt_num(l.estoque_seguranca, 2), l.estoque_seguranca),
                celula(fmt_num(l.deficit_pallet, 2), l.deficit_pallet),
                celula(fmt_num(l.sugestao_pallet, 2), l.sugestao_pallet, "ok" if em_sugeridos else None),
                celula(fmt_num(peso_def, 2), peso_def),
                celula(fmt_num(vol_def, 3), vol_def),
                celula(
                    "Em Compra sugerida" if em_sugeridos else "Apenas em Déficit",
                    None,
                    "ok" if em_sugeridos else "aviso",
                ),
            ])
        return _detalhe(
            chave, "Itens com déficit", fmt_num(len(linhas)), "itens",
            "Produtos com necessidade de reposição (ponto de ressuprimento / estoque de segurança "
            "acima do disponível) e saldo não-negativo. Itens com disponibilidade negativa "
            "são contados no indicador 'Disponibilidade negativa'.",
            ("Código", "Descrição", "Classe", "Estoque", "Disponível",
             "Est. segurança", "Déficit (pallet)", "Sugestão (pallet)",
             "Peso total (kg)", "Volume total (m³)", "Situação compra"),
            linhas,
            resumo=_resumo_peso_volume(
                soma_peso,
                soma_vol,
                rotulo_peso="Peso total sugerido",
                rotulo_volume="Volume total sugerido",
                extras=[
                    {
                        "rotulo": "Déficit total (paletes)",
                        "valor": f"{fmt_num(sum(l.deficit_pallet for l in sel), 2)} paletes",
                        "bruto": round(sum(l.deficit_pallet for l in sel), 3),
                        "unidade": "paletes",
                    },
                    {
                        "rotulo": "Em Compra sugerida",
                        "valor": f"{len(selecionados)} de {len(sel)}",
                        "bruto": float(len(selecionados)),
                        "unidade": "itens",
                    },
                ],
            ),
            selecionados=selecionados,
        )

    if chave == "volumes_compra":
        sel = [l for l in estoque_service.calcular_reposicao(conn, criterio_abc=crit)
               if not l.fora_das_contas and l.sugestao_volumes > 0]
        sel.sort(key=lambda l: l.sugestao_volumes, reverse=True)
        soma_peso = sum(l.peso_total_sugerido for l in sel)
        soma_vol = sum(l.volume_total_sugerido for l in sel)
        soma_pallets = sum(l.sugestao_pallet for l in sel)
        selecionados = [l.codigo for l in sel if l.incluido_compra_manual]
        linhas = []
        for l in sel:
            if l.estoque_virtual < 0 or l.estoque < 0 or l.estado_estoque == "negativo":
                origem_txt = "Disponibilidade negativa" + (" (manual)" if l.incluido_compra_manual else "")
                tom_origem = "perigo"
            elif l.incluido_compra_manual:
                origem_txt = "Déficit (escolhido manual)"
                tom_origem = "ok"
            else:
                origem_txt = "Déficit (automático)"
                tom_origem = "ok"
            linhas.append([
                celula(l.codigo),
                celula(l.descricao or "(sem descrição)"),
                celula(l.classificacao or ""),
                celula(fmt_num(l.sugestao_pallet, 2), l.sugestao_pallet),
                celula(fmt_num(l.sugestao_volumes, 2), l.sugestao_volumes),
                celula(fmt_num(l.peso_total_sugerido, 2), l.peso_total_sugerido),
                celula(fmt_num(l.volume_total_sugerido, 3), l.volume_total_sugerido),
                celula(origem_txt, None, tom_origem),
            ])
        confirmadas = estoque_service.obter_compras_confirmadas(conn)
        linhas_confirmadas = []
        soma_pal_conf = 0.0
        soma_peso_conf = 0.0
        soma_vol_conf = 0.0
        for item in confirmadas:
            cod_item = str(item.get("codigo") or "")
            qtd_pal = float(item.get("sugestao_pallet") or 0.0)
            qtd_vol = float(item.get("sugestao_volumes") or 0.0)
            peso_tot = float(item.get("peso_total") or 0.0)
            vol_tot = float(item.get("volume_total") or 0.0)
            soma_pal_conf += qtd_pal
            soma_peso_conf += peso_tot
            soma_vol_conf += vol_tot
            dt_fmt = fmt_data_hora(item.get("confirmado_em")) or str(item.get("confirmado_em") or "—")
            linhas_confirmadas.append([
                celula(cod_item),
                celula(str(item.get("descricao") or "(sem descrição)")),
                celula(str(item.get("classificacao") or "")),
                celula(fmt_num(qtd_pal, 2), qtd_pal),
                celula(fmt_num(qtd_vol, 2), qtd_vol),
                celula(fmt_num(peso_tot, 2), peso_tot),
                celula(fmt_num(vol_tot, 3), vol_tot),
                celula(str(item.get("origem") or "Compra sugerida")),
                celula(str(item.get("status") or "Concluído"), None, "ok"),
                celula(dt_fmt),
            ])
        bloco_confirmados = {
            "total": len(linhas_confirmadas),
            "resumo": _resumo_peso_volume(
                soma_peso_conf,
                soma_vol_conf,
                rotulo_peso="Peso total confirmado",
                rotulo_volume="Volume total confirmado",
                extras=[
                    {
                        "rotulo": "Total em paletes",
                        "valor": f"{fmt_num(soma_pal_conf, 2)} paletes",
                        "bruto": round(soma_pal_conf, 2),
                        "unidade": "paletes",
                    },
                ],
            ),
            "colunas": [
                "Código", "Descrição", "Classe", "Qtd (pallet)", "Qtd (vol)",
                "Peso total (kg)", "Volume total (m³)", "Origem", "Status", "Confirmado em",
            ],
            "linhas": linhas_confirmadas,
        }
        return _detalhe(
            chave, "Compra recomendada", fmt_num(sum(l.sugestao_volumes for l in sel)), "un",
            "Soma dos volumes de transferência/reposição sugeridos (em unidades) para "
            "produtos ativos com localização e norma válidas ou escolhidos manualmente.",
            ("Código", "Descrição", "Classe", "Sugestão (pallet)", "Sugestão (vol)",
             "Peso total (kg)", "Volume total (m³)", "Origem"),
            linhas,
            resumo=_resumo_peso_volume(
                soma_peso,
                soma_vol,
                rotulo_peso="Peso total sugerido",
                rotulo_volume="Volume total sugerido",
                extras=[{
                    "rotulo": "Total em paletes",
                    "valor": f"{fmt_num(soma_pallets, 2)} paletes",
                    "bruto": round(soma_pallets, 2),
                    "unidade": "paletes",
                }],
            ),
            selecionados=selecionados,
            confirmados=bloco_confirmados,
        )

    # chave == "negativa"
    produtos = produtos_por_codigo(conn)
    sel = [l for l in estoque_service.calcular_reposicao(conn, incluir_sem_saldo=False, criterio_abc=crit)
           if l.estoque_virtual < 0 or l.estoque < 0 or l.estado_estoque == "negativo"]
    sel.sort(key=lambda l: l.estoque_virtual)
    linhas = []
    selecionados = []
    soma_peso = 0.0
    soma_vol = 0.0
    for l in sel:
        p = produtos.get(l.codigo)
        qtd_neg = abs(min(l.estoque_virtual, l.estoque, 0.0))
        peso_neg = R.peso_total_quantidade(qtd_neg, p.peso_unitario if p else None)
        vol_neg = R.volume_total_quantidade(qtd_neg, p.cubagem_unitaria if p else None)
        soma_peso += peso_neg
        soma_vol += vol_neg
        em_sugeridos = l.sugestao_volumes > 0
        if em_sugeridos:
            selecionados.append(l.codigo)
        linhas.append([
            celula(l.codigo),
            celula(l.descricao or "(sem descrição)"),
            celula(fmt_num(l.estoque_virtual, 2), l.estoque_virtual, "perigo"),
            celula(fmt_num(l.estoque, 2), l.estoque),
            celula(fmt_num(peso_neg, 2), peso_neg),
            celula(fmt_num(vol_neg, 3), vol_neg),
            celula(
                "Em Compra sugerida" if em_sugeridos else "Apenas em Negativo",
                None,
                "ok" if em_sugeridos else "aviso",
            ),
        ])
    return _detalhe(
        chave, "Disponibilidade negativa", fmt_num(ind.disponibilidade_negativa), "produtos",
        "Produtos com estoque físico, disponível ou reserva negativa (requerem investigação).",
        ("Código", "Descrição", "Disponível", "Estoque", "Peso déficit (kg)",
         "Volume déficit (m³)", "Situação compra"),
        linhas,
        resumo=_resumo_peso_volume(
            soma_peso,
            soma_vol,
            rotulo_peso="Peso total em ruptura",
            rotulo_volume="Volume total em ruptura",
            extras=[{
                "rotulo": "Em Compra sugerida",
                "valor": f"{len(selecionados)} de {len(sel)}",
                "bruto": float(len(selecionados)),
                "unidade": "itens",
            }],
        ),
        selecionados=selecionados,
    )
