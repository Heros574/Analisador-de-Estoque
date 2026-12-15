"""Serviços de estoque: reposição, consolidação de posições, giro/ABC e dashboard.

Concentra a orquestração das regras de negócio (``gestao_estoque.domain.rules``)
sobre os dados persistidos no SQLite.

Regra obrigatória 2026:
Quando o banco possui os dados atuais de faturamento 2026 (``demanda_2026``),
TODOS os cálculos operacionais de demanda, classificação ABC (Volume e Valor),
estoque de segurança, ponto de ressuprimento (ROP) e recomendação de
transferência utilizam **exclusivamente** os dados de 2026, ignorando os
286 registros legados da tabela ``giro`` (que permanecem apenas preservados no
banco para auditoria histórica).
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from typing import Optional

from gestao_estoque import config
from gestao_estoque.domain import rules as R
from gestao_estoque.domain.models import (
    DemandaProduto2026, GiroProduto, LinhaReposicao, PosicaoConsolidada, Produto,
)
from gestao_estoque.repositories import (
    carteira_repo, config_repo, faturamento_repo, giro_repo, norma_repo,
    posicao_repo, produto_repo,
)
from gestao_estoque.services.dados import normalizar as _normalizar_dados


# ---------------------------------------------------------------------------
# Seletor de critério ABC ("volume" vs "valor")
# ---------------------------------------------------------------------------

def obter_criterio_abc(conn, criterio: Optional[str] = None) -> str:
    """Retorna o critério ABC ativo ('volume' por padrão, ou 'valor')."""
    if criterio and str(criterio).strip().lower() in config.CRITERIOS_ABC_VALIDOS:
        return str(criterio).strip().lower()
    d = _normalizar_dados(conn)
    if isinstance(conn, sqlite3.Connection):
        salvo = config_repo.obter(conn, config.CHAVE_CRITERIO_ABC, config.CRITERIO_ABC_PADRAO)
        if salvo and salvo.strip().lower() in config.CRITERIOS_ABC_VALIDOS:
            return salvo.strip().lower()
    if d.criterio_abc and d.criterio_abc in config.CRITERIOS_ABC_VALIDOS:
        return d.criterio_abc
    return config.CRITERIO_ABC_PADRAO


def definir_criterio_abc(conn, criterio: str) -> str:
    """Persiste o critério ABC selecionado ('volume' ou 'valor')."""
    c = str(criterio or "").strip().lower()
    if c not in config.CRITERIOS_ABC_VALIDOS:
        raise ValueError(f"Critério ABC inválido: {criterio!r}. Use 'volume' ou 'valor'.")
    if isinstance(conn, sqlite3.Connection):
        config_repo.definir(conn, config.CHAVE_CRITERIO_ABC, c)
    try:
        _normalizar_dados(conn).criterio_abc = c
    except Exception:
        pass
    return c


def obter_skus_compra_manual(conn) -> set[str]:
    """Retorna o conjunto de SKUs incluídos manualmente pelo usuário em Compra recomendada."""
    d = _normalizar_dados(conn)
    return set(d.skus_compra_manual or set())


def obter_skus_compra_excluidos(conn) -> set[str]:
    """Retorna o conjunto de SKUs explicitamente removidos pelo usuário de Compra recomendada."""
    d = _normalizar_dados(conn)
    return set(d.skus_compra_excluidos or set())


def _salvar_conjunto_skus(conn, chave_sqlite: str, arquivo_json, attr_dados: str, codigos) -> list[str]:
    import json
    limpos = sorted({str(c).strip() for c in (codigos or []) if str(c).strip()})
    payload = json.dumps(limpos, ensure_ascii=False)
    if isinstance(conn, sqlite3.Connection):
        config_repo.definir(conn, chave_sqlite, payload)
        conn.commit()
    else:
        try:
            arquivo_json.write_text(payload, encoding="utf-8")
        except Exception:
            pass
    try:
        setattr(_normalizar_dados(conn), attr_dados, set(limpos))
    except Exception:
        pass
    return limpos


def definir_skus_compra_manual(conn, codigos: list[str] | set[str]) -> list[str]:
    """Persiste a lista de SKUs incluídos manualmente em Compra recomendada."""
    limpos = _salvar_conjunto_skus(
        conn,
        config.CHAVE_SKUS_COMPRA_MANUAL,
        config.ARQUIVO_SKUS_COMPRA_MANUAL,
        "skus_compra_manual",
        codigos,
    )
    # Qualquer SKU incluído manualmente deixa de estar na lista de excluídos
    excluidos = obter_skus_compra_excluidos(conn) - set(limpos)
    _salvar_conjunto_skus(
        conn,
        config.CHAVE_SKUS_COMPRA_EXCLUIDOS,
        config.ARQUIVO_SKUS_COMPRA_EXCLUIDOS,
        "skus_compra_excluidos",
        excluidos,
    )
    return limpos


def definir_skus_compra_excluidos(conn, codigos: list[str] | set[str]) -> list[str]:
    """Persiste a lista de SKUs removidos manualmente de Compra recomendada."""
    return _salvar_conjunto_skus(
        conn,
        config.CHAVE_SKUS_COMPRA_EXCLUIDOS,
        config.ARQUIVO_SKUS_COMPRA_EXCLUIDOS,
        "skus_compra_excluidos",
        codigos,
    )


def remover_sku_compra_sugerida(conn, codigo: str) -> dict:
    """Remove um SKU de Compra recomendada.

    Se havia sido incluído manualmente, retira-o de ``skus_compra_manual``;
    se entrava automaticamente, adiciona-o a ``skus_compra_excluidos``.
    Ao ser removido, ele volta a ficar disponível (não selecionado) na tabela
    que comporta sua situação (Itens com déficit ou Disponibilidade negativa).
    """
    cod = str(codigo or "").strip()
    if not cod:
        return {"removido": "", "manuais": [], "excluidos": []}
    manuais = obter_skus_compra_manual(conn)
    excluidos = obter_skus_compra_excluidos(conn)
    manuais.discard(cod)
    excluidos.add(cod)
    m_salvos = _salvar_conjunto_skus(
        conn,
        config.CHAVE_SKUS_COMPRA_MANUAL,
        config.ARQUIVO_SKUS_COMPRA_MANUAL,
        "skus_compra_manual",
        manuais,
    )
    e_salvos = _salvar_conjunto_skus(
        conn,
        config.CHAVE_SKUS_COMPRA_EXCLUIDOS,
        config.ARQUIVO_SKUS_COMPRA_EXCLUIDOS,
        "skus_compra_excluidos",
        excluidos,
    )
    return {"removido": cod, "manuais": m_salvos, "excluidos": e_salvos}


def obter_compras_confirmadas(conn) -> list[dict]:
    """Retorna o histórico de compras sugeridas já confirmadas (status Concluído)."""
    d = _normalizar_dados(conn)
    return [dict(item) for item in (d.compras_confirmadas or [])]


def _salvar_compras_confirmadas(conn, itens: list[dict]) -> list[dict]:
    import json
    limpos = [dict(item) for item in (itens or []) if isinstance(item, dict) and str(item.get("codigo") or "").strip()]
    payload = json.dumps(limpos, ensure_ascii=False)
    if isinstance(conn, sqlite3.Connection):
        config_repo.definir(conn, config.CHAVE_COMPRAS_CONFIRMADAS, payload)
        conn.commit()
    else:
        try:
            config.ARQUIVO_COMPRAS_CONFIRMADAS.parent.mkdir(parents=True, exist_ok=True)
            config.ARQUIVO_COMPRAS_CONFIRMADAS.write_text(payload, encoding="utf-8")
        except Exception:
            pass
    try:
        _normalizar_dados(conn).compras_confirmadas = list(limpos)
    except Exception:
        pass
    return limpos


def confirmar_compra_sugerida(
    conn,
    codigo: str,
    criterio_abc: Optional[str] = None,
) -> dict:
    """Confirma uma compra sugerida, move o SKU para Compras Confirmadas (Concluído)
    e o retira da lista principal de Sugeridos.
    """
    from datetime import datetime

    cod = str(codigo or "").strip()
    if not cod:
        raise ValueError("Informe o código do produto para confirmar a compra.")

    crit = obter_criterio_abc(conn, criterio_abc)
    dados = _normalizar_dados(conn)
    linhas = calcular_reposicao(conn, criterio_abc=crit)
    alvo = next((l for l in linhas if l.codigo == cod and not l.fora_das_contas), None)
    prod = dados.produtos.get(cod)

    if alvo is not None:
        if alvo.estoque_virtual < 0 or alvo.estoque < 0 or alvo.estado_estoque == "negativo":
            origem_txt = "Disponibilidade negativa" + (" (manual)" if alvo.incluido_compra_manual else "")
        elif alvo.incluido_compra_manual:
            origem_txt = "Déficit (escolhido manual)"
        else:
            origem_txt = "Déficit (automático)"
        qtd_vol = float(alvo.sugestao_volumes or 0.0)
        registro = {
            "codigo": alvo.codigo,
            "descricao": alvo.descricao or "(sem descrição)",
            "classificacao": alvo.classificacao or "",
            "sugestao_pallet": float(alvo.sugestao_pallet or 0.0),
            "sugestao_volumes": qtd_vol,
            "peso_total": float(alvo.peso_total_sugerido or 0.0),
            "volume_total": float(alvo.volume_total_sugerido or 0.0),
            "origem": origem_txt,
            "era_manual": bool(alvo.incluido_compra_manual),
            "status": "Concluído",
            "confirmado_em": datetime.now().isoformat(timespec="seconds"),
        }
    else:
        registro = {
            "codigo": cod,
            "descricao": (prod.descricao if prod and prod.descricao else "(sem descrição)"),
            "classificacao": "",
            "sugestao_pallet": 0.0,
            "sugestao_volumes": 0.0,
            "peso_total": 0.0,
            "volume_total": 0.0,
            "origem": "Compra sugerida",
            "era_manual": False,
            "status": "Concluído",
            "confirmado_em": datetime.now().isoformat(timespec="seconds"),
        }

    confirmadas = obter_compras_confirmadas(conn)
    confirmadas.insert(0, registro)
    salvas = _salvar_compras_confirmadas(conn, confirmadas)

    # Remove o item da lista principal de Sugeridos
    remover_sku_compra_sugerida(conn, cod)

    return {
        "confirmado": registro,
        "total_confirmadas": len(salvas),
    }


def cancelar_compra_confirmada(
    conn,
    codigo: str,
    confirmado_em: str = "",
) -> dict:
    """Cancela uma compra confirmada e devolve o SKU para sua lista de origem (Sugeridos)."""
    cod = str(codigo or "").strip()
    if not cod:
        raise ValueError("Informe o código do produto para cancelar a compra.")
    dt_alvo = str(confirmado_em or "").strip()

    confirmadas = obter_compras_confirmadas(conn)
    removido = None
    restantes: list[dict] = []
    for item in confirmadas:
        if removido is None and str(item.get("codigo") or "").strip() == cod:
            if not dt_alvo or str(item.get("confirmado_em") or "").strip() == dt_alvo:
                removido = item
                continue
        restantes.append(item)
    if removido is None:
        # Fallback caso a data formatada não tenha batido exatamente com o ISO: remove a primeira ocorrência do SKU
        restantes = []
        for item in confirmadas:
            if removido is None and str(item.get("codigo") or "").strip() == cod:
                removido = item
                continue
            restantes.append(item)

    salvas = _salvar_compras_confirmadas(conn, restantes)

    # Devolve o SKU para onde veio: tira de excluídos e, se era manual, recoloca em manuais.
    excluidos = obter_skus_compra_excluidos(conn)
    excluidos.discard(cod)
    _salvar_conjunto_skus(
        conn,
        config.CHAVE_SKUS_COMPRA_EXCLUIDOS,
        config.ARQUIVO_SKUS_COMPRA_EXCLUIDOS,
        "skus_compra_excluidos",
        excluidos,
    )
    era_manual = bool(
        removido and (
            removido.get("era_manual")
            or "manual" in str(removido.get("origem") or "").lower()
        )
    )
    if era_manual:
        manuais = obter_skus_compra_manual(conn)
        manuais.add(cod)
        _salvar_conjunto_skus(
            conn,
            config.CHAVE_SKUS_COMPRA_MANUAL,
            config.ARQUIVO_SKUS_COMPRA_MANUAL,
            "skus_compra_manual",
            manuais,
        )

    return {
        "cancelado": cod,
        "total_confirmadas": len(salvas),
    }


def confirmar_selecao_origem_compra(
    conn,
    origem: str,
    codigos_selecionados: list[str] | set[str],
    codigos_universo_origem: list[str] | set[str] | None = None,
) -> dict:
    """Atualiza a seleção de Compra recomendada a partir da tabela de origem
    (``itens_deficit`` ou ``negativa``).

    - SKUs marcados entram em Compra recomendada (adicionados a ``skus_compra_manual``
      e removidos de ``skus_compra_excluidos``).
    - SKUs desmarcados da mesma tabela de origem saem de Compra recomendada
      (removidos de ``skus_compra_manual`` e adicionados a ``skus_compra_excluidos``
      caso entrassem automaticamente).
    """
    selecionados = {str(c).strip() for c in (codigos_selecionados or []) if str(c).strip()}
    if codigos_universo_origem is not None:
        universo = {str(c).strip() for c in codigos_universo_origem if str(c).strip()}
    else:
        linhas_atuais = calcular_reposicao(conn)
        if origem == "negativa":
            universo = {
                l.codigo for l in linhas_atuais
                if not l.fora_das_contas
                and (l.estoque_virtual < 0 or l.estoque < 0 or l.estado_estoque == "negativo")
            }
        else:
            universo = {
                l.codigo for l in linhas_atuais
                if not l.fora_das_contas
                and l.deficit_pallet > 0
                and l.estoque_virtual >= 0
                and l.estado_estoque != "negativo"
            }

    manuais = obter_skus_compra_manual(conn)
    excluidos = obter_skus_compra_excluidos(conn)

    for cod in universo:
        if cod in selecionados:
            manuais.add(cod)
            excluidos.discard(cod)
        else:
            manuais.discard(cod)
            excluidos.add(cod)

    # Também garante que qualquer código explicitamente selecionado fora do universo filtrado seja incluído
    for cod in selecionados:
        manuais.add(cod)
        excluidos.discard(cod)

    m_salvos = _salvar_conjunto_skus(
        conn,
        config.CHAVE_SKUS_COMPRA_MANUAL,
        config.ARQUIVO_SKUS_COMPRA_MANUAL,
        "skus_compra_manual",
        manuais,
    )
    e_salvos = _salvar_conjunto_skus(
        conn,
        config.CHAVE_SKUS_COMPRA_EXCLUIDOS,
        config.ARQUIVO_SKUS_COMPRA_EXCLUIDOS,
        "skus_compra_excluidos",
        excluidos,
    )
    return {
        "origem": origem,
        "selecionados": sorted(selecionados),
        "manuais": m_salvos,
        "excluidos": e_salvos,
    }


# ---------------------------------------------------------------------------
# Giro / Classificação ABC
# ---------------------------------------------------------------------------

def classificacao_abc_por_produto(
    conn: sqlite3.Connection,
    criterio: Optional[str] = None,
) -> dict[str, tuple[float, float, str]]:
    """Calcula ``(percentual, acumulado, classe)`` por produto.

    - Em modo 2026 (quando ``demanda_2026`` está carregada): usa **exclusivamente**
      a demanda operacional de 2026 (01/08/2026 a 31/10/2026), com limites
      A <= 80%, B <= 95%, C > 95%, pelo critério ativo (``volume`` ou ``valor``).
    - Em modo legado (fixture sem faturamento 2026): usa a tabela ``giro`` da
      planilha original para preservar compatibilidade com os testes legados.
    """
    d = _normalizar_dados(conn)
    if d.usa_demanda_2026:
        crit = obter_criterio_abc(conn, criterio)
        resultado: dict[str, tuple[float, float, str]] = {}
        for cod, dd in d.demandas.items():
            if crit == "valor":
                resultado[cod] = (dd.pct_valor, dd.acum_valor, dd.classe_abc_valor)
            else:
                resultado[cod] = (dd.pct_volume, dd.acum_volume, dd.classe_abc_volume)
        return resultado

    giros = d.giro
    total = sum(g.venda_media_mes for g in giros.values())
    ordenados = sorted(giros.values(), key=lambda g: g.venda_media_mes, reverse=True)
    acc = 0.0
    resultado = {}
    for g in ordenados:
        pct = R.percentual_venda(g.venda_media_mes, total) if total else 0.0
        acc += pct
        resultado[g.codigo] = (pct, acc, R.classificacao_abc(acc))
    return resultado


def listar_curva_abc(
    conn: sqlite3.Connection,
    criterio: Optional[str] = None,
    incluir_sem_venda: bool = False,
) -> list[GiroProduto]:
    """Retorna os itens da Curva ABC ordenados pelo critério selecionado ('volume' ou 'valor')."""
    d = _normalizar_dados(conn)
    crit = obter_criterio_abc(conn, criterio)
    produtos = d.produtos

    if d.usa_demanda_2026:
        demandas = d.demandas
        itens: list[GiroProduto] = []
        for cod, d in demandas.items():
            if not incluir_sem_venda and d.qtd_trimestre <= 0 and d.valor_trimestre <= 0:
                continue
            prod = produtos.get(cod)
            status_cad = (prod.status_cadastro if prod else "ATIVO") or "ATIVO"
            if crit == "valor":
                venda_mes = d.venda_media_mes_valor
                pct = d.pct_valor
                acum = d.acum_valor
                cls = d.classe_abc_valor
                rnk = d.ranking_valor
            else:
                venda_mes = d.venda_media_mes_qtd
                pct = d.pct_volume
                acum = d.acum_volume
                cls = d.classe_abc_volume
                rnk = d.ranking_volume

            dias_est = 0.0
            if prod and not prod.sem_saldo and d.demanda_media_diaria > 0:
                dias_est = max(0.0, prod.disponivel / d.demanda_media_diaria)

            itens.append(
                GiroProduto(
                    codigo=cod,
                    dias_estoque=dias_est,
                    venda_media_mes=venda_mes,
                    percentual=pct,
                    acumulado=acum,
                    classificacao=cls,
                    ranking=rnk,
                    qtd_trimestre=d.qtd_trimestre,
                    valor_trimestre=d.valor_trimestre,
                    demanda_media_diaria=d.demanda_media_diaria,
                    desvio_padrao_diario=d.desvio_padrao_diario,
                    dias_com_venda=d.dias_com_venda,
                    dias_sem_venda=d.dias_sem_venda,
                    demanda_intermitente=d.demanda_intermitente,
                    classe_abc_volume=d.classe_abc_volume,
                    classe_abc_valor=d.classe_abc_valor,
                    pct_volume=d.pct_volume,
                    acum_volume=d.acum_volume,
                    pct_valor=d.pct_valor,
                    acum_valor=d.acum_valor,
                    status_cadastro=status_cad,
                )
            )
        itens.sort(
            key=lambda g: (
                g.ranking if g.ranking > 0 else 999999,
                -g.venda_media_mes,
                g.codigo,
            )
        )
        return itens

    # Modo legado
    abc = classificacao_abc_por_produto(conn)
    giros = sorted(giro_repo.mapa(conn).values(), key=lambda x: x.venda_media_mes, reverse=True)
    resultado: list[GiroProduto] = []
    for idx, g in enumerate(giros, start=1):
        pct, acc, cls = abc.get(g.codigo, (0.0, 0.0, ""))
        prod = produtos.get(g.codigo)
        resultado.append(
            GiroProduto(
                codigo=g.codigo,
                dias_estoque=g.dias_estoque,
                venda_media_mes=g.venda_media_mes,
                percentual=pct,
                acumulado=acc,
                classificacao=cls,
                ranking=idx,
                qtd_trimestre=g.venda_media_mes * 3.0,
                valor_trimestre=(g.venda_media_mes * 3.0 * (prod.valor_unitario or 0.0)) if prod else 0.0,
                demanda_media_diaria=R.giro_diario(g.venda_media_mes),
                classe_abc_volume=cls,
                classe_abc_valor=cls,
                pct_volume=pct,
                acum_volume=acc,
                pct_valor=pct,
                acum_valor=acc,
            )
        )
    return resultado


# ---------------------------------------------------------------------------
# Controle de reposição
# ---------------------------------------------------------------------------

def _fora_das_contas_legado(produto: Produto, giro: Optional[GiroProduto]) -> bool:
    """Indica se o produto fica fora das contas do estoque (modo legado)."""
    return R.fora_das_contas(
        produto.sem_saldo,
        produto.faturado,
        giro.venda_media_mes if giro else 0.0,
    )


def _fora_das_contas_2026(
    produto: Produto,
    demanda: Optional[DemandaProduto2026],
    possui_posicao: bool,
) -> bool:
    """Determina se um SKU fica fora das contas operacionais domésticas em 2026 (§3, §4, §9).

    - Produtos de EXPORTAÇÃO são separados do estoque doméstico.
    - Produtos sem venda em 2026, sem posição no armazém e sem saldo informado
      (ex.: os ~700 SKUs inativos/históricos do cadastro sem movimentação) ficam
      fora das contas operacionais para não inflar contadores com itens obsoletos.
    - Produtos ATIVOS com venda (mesmo sem saldo ou sem posição) ou com saldo/posição
      SEMPRE entram nas análises operacionais.
    """
    status_cad = (produto.status_cadastro or "ATIVO").strip().upper()
    if status_cad in ("EXPORTAÇÃO", "EXPORTACAO"):
        return True
    qtd_trim = demanda.qtd_trimestre if demanda else 0.0
    val_trim = demanda.valor_trimestre if demanda else 0.0
    tem_venda_2026 = (qtd_trim > 0 or val_trim > 0)
    if tem_venda_2026:
        return False
    if possui_posicao:
        return R.fora_das_contas(produto.sem_saldo, 0.0, 0.0)
    if produto.sem_saldo:
        return True
    if status_cad != "ATIVO" and produto.estoque <= 0:
        return True
    return False


def _linha_2026(
    produto: Produto,
    posicao,
    norma,
    demanda: Optional[DemandaProduto2026],
    criterio_abc: str,
    fora_das_contas: bool = False,
    forcar_compra: bool = False,
    excluir_compra: bool = False,
) -> LinhaReposicao:
    laco = posicao.laco if posicao else 0.0
    altura = posicao.altura if posicao else 0.0
    cap = posicao.capacidade if posicao else 0.0
    nivel = posicao.nivel if posicao else 0
    usar = norma.usar_personalizada if norma else False
    norma_pers = norma.norma_personalizada if norma else None

    norma_palete_pos = R.norma_palete(laco, altura)
    # Em 2026, se não houver laço x altura na posição mas houver paletização no cadastro,
    # usamos a norma oficial apenas quando a posição não define laço x altura
    norma_palete = norma_palete_pos if norma_palete_pos > 0 else float(produto.palete_cadastro or 0.0)
    norma_transf = R.norma_transferencia_usada(usar, norma_pers, norma_palete)

    estoque = produto.estoque
    estoque_virtual = produto.disponivel
    estado_est = R.estado_estoque_produto(
        estoque=estoque,
        disponivel=estoque_virtual,
        sem_saldo=produto.sem_saldo,
        reservado=produto.reservado,
    )

    d_media = demanda.demanda_media_diaria if demanda else 0.0
    sigma = demanda.desvio_padrao_diario if demanda else 0.0
    dias_c_venda = demanda.dias_com_venda if demanda else 0
    dias_s_venda = demanda.dias_sem_venda if demanda else config.DIAS_TRIMESTRE_2026
    intermitente = bool(demanda.demanda_intermitente) if demanda else False
    qtd_trim = demanda.qtd_trimestre if demanda else 0.0
    val_trim = demanda.valor_trimestre if demanda else 0.0

    cls_vol = (demanda.classe_abc_volume if demanda and qtd_trim > 0 else ("C" if demanda else ""))
    cls_val = (demanda.classe_abc_valor if demanda and val_trim > 0 else ("C" if demanda else ""))
    cls_ativa = cls_val if criterio_abc == "valor" else cls_vol

    lead_time = float(produto.lead_time_dias) if produto.lead_time_dias is not None else config.LEAD_TIME_DIAS

    # Estoque de segurança estatístico 2026: ES = z * sigma * sqrt(L)
    if posicao is not None and posicao.estoque_seguranca_manual is not None:
        estoque_seg = float(posicao.estoque_seguranca_manual)
    else:
        estoque_seg = R.estoque_seguranca_estatistico(sigma, lead_time_dias=lead_time, z=config.Z_PADRAO_95)

    rop = R.ponto_ressuprimento(d_media, lead_time_dias=lead_time, estoque_seg=estoque_seg)
    s_alvo = R.estoque_alvo_operacional(
        d_media,
        lead_time_dias=lead_time,
        periodo_revisao_dias=config.PERIODO_REVISAO_DIAS,
        estoque_seg=estoque_seg,
    )
    ip = R.posicao_estoque_operacional(
        estoque_fisico=estoque,
        reservado=produto.reservado,
        disponivel=estoque_virtual,
    )

    possui_loc = bool(posicao and posicao.posicao is not None)
    possui_nrm = norma_transf > 0
    status_cad = (produto.status_cadastro or "ATIVO").strip().upper()

    elegivel, motivo_bloqueio = R.elegibilidade_transferencia(
        status_cadastro=status_cad,
        sem_saldo=produto.sem_saldo,
        possui_localizacao=possui_loc,
        possui_norma=possui_nrm,
    )

    # Necessidade teórica de reposição (para visibilidade de ruptura/déficit mesmo quando sem localização)
    if d_media > 0 and not produto.sem_saldo and status_cad == "ATIVO":
        q_nec = R.quantidade_reposicao_necessaria(estoque_alvo=s_alvo, posicao_estoque=ip, rop=rop)
    else:
        q_nec = 0.0

    deficit = (q_nec / norma_transf) if (q_nec > 0 and norma_transf > 0) else 0.0

    incluido_manual = False
    excluido_manual = False
    if excluir_compra:
        sugestao = 0.0
        sugestao_vol = 0.0
        excluido_manual = True
    elif elegivel and q_nec > 0:
        sugestao, sugestao_vol = R.converter_sugestao_transferencia(
            qtd_necessaria_volumes=q_nec,
            norma_palete_val=norma_palete,
            norma_transf_val=norma_transf,
        )
        if forcar_compra and sugestao_vol > 0:
            incluido_manual = True
    elif forcar_compra:
        q_forcar = q_nec if q_nec > 0 else max(abs(min(ip, 0.0)), R.quantidade_reposicao_necessaria(estoque_alvo=s_alvo, posicao_estoque=ip))
        if q_forcar <= 0 and (estoque_virtual < 0 or estoque < 0):
            q_forcar = abs(min(estoque_virtual, estoque))
        norma_efetiva = norma_transf if norma_transf > 0 else (norma_palete if norma_palete > 0 else 1.0)
        sugestao, sugestao_vol = R.converter_sugestao_transferencia(
            qtd_necessaria_volumes=max(q_forcar, 1.0),
            norma_palete_val=norma_efetiva,
            norma_transf_val=norma_efetiva,
        )
        incluido_manual = sugestao_vol > 0
    else:
        sugestao = 0.0
        sugestao_vol = 0.0

    conf = posicao.confirmacao_pedido_pallet if posicao else 0.0
    projecao = R.projecao_estoque(conf, norma_transf, estoque_virtual)
    volumes_ped = R.volumes_pedido(conf, norma_palete)
    cubagem = R.cubagem_pedido(conf, norma_palete, produto.cubagem_unitaria)

    dias_cobertura = (ip / d_media) if (d_media > 0 and not produto.sem_saldo and ip > 0) else 0.0

    und_pos = (posicao.und if posicao and posicao.und else "").strip().upper()
    und_cad = (produto.unidade or "").strip().upper()
    divergencia_und = bool(und_pos and und_cad and und_pos != und_cad)

    alertas: list[str] = []
    if status_cad == "INATIVO":
        alertas.append("Produto inativo — sem novas transferências")
    elif status_cad in ("RACIONALIZAÇÃO", "RACIONALIZACAO"):
        alertas.append("Produto em racionalização — sem novas transferências")
    elif status_cad in ("EXPORTAÇÃO", "EXPORTACAO"):
        alertas.append("Produto de exportação — separado do estoque doméstico")

    if produto.sem_saldo:
        alertas.append("Sem saldo informado (dado ausente)")
    elif estado_est == "zero" and d_media > 0:
        alertas.append("Estoque zero — risco de ruptura")

    if estoque < 0 or estoque_virtual < 0:
        alertas.append("Disponibilidade negativa")
    if produto.reservado < 0:
        alertas.append("Reserva negativa inconsistente — investigar")

    if not possui_loc:
        alertas.append("Sem localização")
    if not possui_nrm:
        alertas.append("Sem norma de transferência válida")
    if possui_loc and cap <= 0:
        alertas.append("Capacidade da posição não configurada")
    if intermitente and d_media > 0:
        alertas.append("Demanda intermitente / concentrada")
    if divergencia_und:
        alertas.append(f"Unidade divergente (Cadastro: {und_cad} vs Posição: {und_pos})")
    if possui_loc and R.estoque_excedente(estoque, cap) > 0:
        alertas.append("Estoque excedente")

    return LinhaReposicao(
        codigo=produto.codigo,
        descricao=produto.descricao,
        und=posicao.und if posicao and posicao.und else produto.unidade,
        rua=posicao.rua if posicao else None,
        nivel=posicao.nivel if posicao else None,
        posicao=posicao.posicao if posicao else None,
        capacidade=cap,
        laco=laco,
        altura=altura,
        norma_palete=norma_palete,
        norma_transferencia=norma_transf,
        usar_personalizada=usar,
        estoque=estoque,
        estoque_virtual=estoque_virtual,
        estoque_seguranca=estoque_seg,
        deficit_pallet=deficit,
        sugestao_pallet=sugestao,
        sugestao_volumes=sugestao_vol,
        peso_total_sugerido=R.peso_total_sugerido(sugestao_vol, produto.peso_unitario),
        volume_total_sugerido=R.volume_total_sugerido(sugestao_vol, produto.cubagem_unitaria),
        confirmacao_pallet=conf,
        projecao_estoque=projecao,
        volumes_pedido=volumes_ped,
        cubagem_pedido=cubagem,
        capacidade_total_posicao=R.capacidade_total_posicao(cap, norma_palete) if possui_loc else 0.0,
        overloading=R.overloading(nivel, cap, estoque, norma_palete) if possui_loc else 0.0,
        pallets_n0=R.pallets_n0(estoque, cap, norma_palete) if possui_loc else 0.0,
        estoque_excedente=R.estoque_excedente(estoque, cap) if possui_loc else 0.0,
        estoque_acima_demanda=(
            R.estoque_acima_demanda(estoque_virtual, rop)
            if not produto.sem_saldo
            else 0.0
        ),
        classificacao=cls_ativa,
        dias_estoque=dias_cobertura,
        giro_diario=d_media,
        possui_norma=possui_nrm,
        possui_localizacao=possui_loc,
        alertas=alertas,
        fora_das_contas=fora_das_contas,
        status_cadastro=status_cad,
        sem_saldo=produto.sem_saldo,
        estado_estoque=estado_est,
        demanda_media_diaria=d_media,
        desvio_padrao_diario=sigma,
        dias_com_venda=dias_c_venda,
        dias_sem_venda=dias_s_venda,
        demanda_intermitente=intermitente,
        lead_time_dias=lead_time,
        ponto_ressuprimento=rop,
        estoque_alvo=s_alvo,
        posicao_estoque=ip,
        necessidade_reposicao_volumes=q_nec,
        classe_abc_volume=cls_vol,
        classe_abc_valor=cls_val,
        qtd_vendida_trimestre=qtd_trim,
        valor_vendido_trimestre=val_trim,
        elegivel_transferencia=elegivel,
        motivo_bloqueio_transferencia=motivo_bloqueio,
        divergencia_unidade=divergencia_und,
        incluido_compra_manual=incluido_manual,
        excluido_compra_manual=excluido_manual,
    )


def _linha_legado(
    produto: Produto,
    posicao,
    norma,
    giro,
    classif: str,
    campos_abc: tuple[float, float, str],
    fora_das_contas: bool = False,
    forcar_compra: bool = False,
    excluir_compra: bool = False,
) -> LinhaReposicao:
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
    incluido_manual = False
    excluido_manual = False
    if excluir_compra:
        sugestao = 0.0
        sugestao_vol = 0.0
        excluido_manual = True
    else:
        if forcar_compra:
            incluido_manual = True
            if sugestao <= 0:
                if deficit > 0:
                    sugestao = deficit
                else:
                    qtd_falta = max(estoque_seg - estoque_virtual, abs(min(estoque_virtual, estoque, 0.0)), 1.0)
                    sugestao = (qtd_falta / norma_transf) if norma_transf > 0 else 1.0
        sugestao_vol = R.sugestao_volumes(sugestao, norma_transf)
        if forcar_compra and sugestao_vol <= 0:
            sugestao_vol = max(estoque_seg - estoque_virtual, abs(min(estoque_virtual, estoque, 0.0)), 1.0)
    conf = posicao.confirmacao_pedido_pallet if posicao else 0.0
    projecao = R.projecao_estoque(conf, norma_transf, estoque_virtual)
    volumes_ped = R.volumes_pedido(conf, norma_palete)
    cubagem = R.cubagem_pedido(conf, norma_palete, produto.cubagem_unitaria)

    estado_est = R.estado_estoque_produto(
        estoque=estoque,
        disponivel=estoque_virtual,
        sem_saldo=produto.sem_saldo,
        reservado=produto.reservado,
    )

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

    possui_loc = bool(posicao and posicao.posicao is not None)
    possui_nrm = norma_transf > 0
    elegivel, motivo_bloq = R.elegibilidade_transferencia(
        status_cadastro=produto.status_cadastro,
        sem_saldo=produto.sem_saldo,
        possui_localizacao=possui_loc,
        possui_norma=possui_nrm,
    )

    return LinhaReposicao(
        codigo=produto.codigo,
        descricao=produto.descricao,
        und=posicao.und if posicao and posicao.und else produto.unidade,
        rua=posicao.rua if posicao else None,
        nivel=posicao.nivel if posicao else None,
        posicao=posicao.posicao if posicao else None,
        capacidade=cap,
        laco=laco,
        altura=altura,
        norma_palete=norma_palete,
        norma_transferencia=norma_transf,
        usar_personalizada=usar,
        estoque=estoque,
        estoque_virtual=estoque_virtual,
        estoque_seguranca=estoque_seg,
        deficit_pallet=deficit,
        sugestao_pallet=sugestao,
        sugestao_volumes=sugestao_vol,
        peso_total_sugerido=R.peso_total_sugerido(sugestao_vol, produto.peso_unitario),
        volume_total_sugerido=R.volume_total_sugerido(sugestao_vol, produto.cubagem_unitaria),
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
        possui_norma=possui_nrm,
        possui_localizacao=possui_loc,
        alertas=alertas,
        fora_das_contas=fora_das_contas,
        status_cadastro=produto.status_cadastro or "ATIVO",
        sem_saldo=produto.sem_saldo,
        estado_estoque=estado_est,
        demanda_media_diaria=gdiario,
        ponto_ressuprimento=estoque_seg,
        estoque_alvo=estoque_seg,
        posicao_estoque=estoque_virtual,
        necessidade_reposicao_volumes=sugestao_vol,
        classe_abc_volume=cls,
        classe_abc_valor=cls,
        elegivel_transferencia=elegivel,
        motivo_bloqueio_transferencia=motivo_bloq,
        incluido_compra_manual=incluido_manual,
        excluido_compra_manual=excluido_manual,
    )


def calcular_reposicao(
    conn: sqlite3.Connection,
    incluir_sem_saldo: bool = True,
    criterio_abc: Optional[str] = None,
) -> list[LinhaReposicao]:
    """Calcula todas as linhas de reposição (uma por produto/posição).

    - Em modo 2026 (quando ``demanda_2026`` existe): usa exclusivamente a demanda
      de 2026, ignora ``giro`` legado, aplica $L=3$, $z=1{,}645$, $ES = z\\sigma\\sqrt{L}$,
      $ROP = \\bar{d}L + ES$, $S = \\bar{d}(L+R)+ES$, $Q = \\max(0, S-IP)$ e as regras
      de elegibilidade de status, saldo e posição.
    - Em modo legado: preserva o cálculo original validado contra a planilha.
    """
    d = _normalizar_dados(conn)
    produtos = d.produtos
    posicoes = d.posicoes
    normas = d.normas
    skus_manuais = set(d.skus_compra_manual or set())
    skus_excluidos = set(d.skus_compra_excluidos or set())
    codigos = list(dict.fromkeys(list(posicoes.keys()) + list(produtos.keys())))

    if d.usa_demanda_2026:
        crit = obter_criterio_abc(conn, criterio_abc)
        demandas = d.demandas
        linhas_2026: list[LinhaReposicao] = []
        for cod in codigos:
            prod = produtos.get(cod)
            if prod is None:
                continue
            pos = posicoes.get(cod)
            dem = demandas.get(cod)
            fora = _fora_das_contas_2026(prod, dem, possui_posicao=(pos is not None))
            if fora and not incluir_sem_saldo:
                continue
            linhas_2026.append(
                _linha_2026(
                    prod, pos, normas.get(cod), dem, crit,
                    fora_das_contas=fora,
                    forcar_compra=(cod in skus_manuais),
                    excluir_compra=(cod in skus_excluidos and cod not in skus_manuais),
                )
            )
        linhas_2026.sort(key=lambda l: l.codigo)
        return linhas_2026

    giros = d.giro
    abc = classificacao_abc_por_produto(conn)
    linhas: list[LinhaReposicao] = []
    for cod in codigos:
        prod = produtos.get(cod)
        if prod is None:
            continue
        pos = posicoes.get(cod)
        campos = abc.get(cod, (0.0, 0.0, ""))
        giro = giros.get(cod)
        fora = _fora_das_contas_legado(prod, giro)
        if fora and not incluir_sem_saldo:
            continue
        linhas.append(
            _linha_legado(
                prod, pos, normas.get(cod), giro, campos[2], campos,
                fora,
                forcar_compra=(cod in skus_manuais),
                excluir_compra=(cod in skus_excluidos and cod not in skus_manuais),
            )
        )
    linhas.sort(key=lambda l: l.codigo)
    return linhas


def _candidato_compra_potencial(
    linha: LinhaReposicao,
    produto: Optional[Produto],
    usa_2026: bool,
) -> Optional[dict]:
    """Avalia se uma linha com déficit (que não entraria automaticamente em compra) pode ser escolhida."""
    if linha.fora_das_contas or linha.deficit_pallet <= 0:
        return None
    if linha.norma_transferencia <= 0:
        return None

    # Verifica quanto ele teria sem a inclusão manual
    if usa_2026:
        if linha.elegivel_transferencia and linha.necessidade_reposicao_volumes > 0:
            return None  # já entra automaticamente
        if linha.necessidade_reposicao_volumes <= 0:
            return None
        sug_pal, sug_vol = R.converter_sugestao_transferencia(
            qtd_necessaria_volumes=linha.necessidade_reposicao_volumes,
            norma_palete_val=linha.norma_palete,
            norma_transf_val=linha.norma_transferencia,
        )
        motivo = linha.motivo_bloqueio_transferencia or "Sem posição física cadastrada no galpão"
    else:
        sug_auto = R.sugestao_pallet(
            linha.deficit_pallet,
            linha.classificacao,
            linha.norma_palete,
            linha.estoque_seguranca,
            linha.estoque_virtual,
        )
        if sug_auto > 0:
            return None  # já entra automaticamente
        sug_pal = round(linha.deficit_pallet, 4)
        sug_vol = round(R.sugestao_volumes(sug_pal, linha.norma_transferencia), 2)
        motivo = f"Déficit menor que 0,5 palete (Classe {linha.classificacao or 'C'})"

    if sug_vol <= 0:
        return None

    peso_u = produto.peso_unitario if produto else None
    cub_u = produto.cubagem_unitaria if produto else None
    return {
        "codigo": linha.codigo,
        "descricao": linha.descricao or "(sem descrição)",
        "classificacao": linha.classificacao or "C",
        "estoque": round(linha.estoque, 2),
        "disponivel": round(linha.estoque_virtual, 2),
        "estoque_seguranca": round(linha.estoque_seguranca, 2),
        "deficit_pallet": round(linha.deficit_pallet, 3),
        "norma_transferencia": round(linha.norma_transferencia, 2),
        "sugestao_pallet": round(sug_pal, 2),
        "sugestao_volumes": round(sug_vol, 2),
        "peso_total": R.peso_total_quantidade(sug_vol, peso_u),
        "volume_total": R.volume_total_quantidade(sug_vol, cub_u),
        "motivo": motivo,
        "selecionado": bool(linha.incluido_compra_manual),
    }


def listar_candidatos_compra_manual(
    conn: sqlite3.Connection,
    criterio_abc: Optional[str] = None,
) -> list[dict]:
    """Lista os itens com déficit que não entram automaticamente em Compra recomendada,
    permitindo ao usuário escolher quais deseja incluir em Compra recomendada.
    """
    d = _normalizar_dados(conn)
    crit = obter_criterio_abc(conn, criterio_abc)
    linhas = calcular_reposicao(conn, criterio_abc=crit)
    produtos = d.produtos
    candidatos: list[dict] = []
    for l in linhas:
        cand = _candidato_compra_potencial(l, produtos.get(l.codigo), d.usa_demanda_2026)
        if cand is not None:
            candidatos.append(cand)
    candidatos.sort(key=lambda c: (-c["deficit_pallet"], c["codigo"]))
    return candidatos


def produtos_que_entram_nas_contas(conn: sqlite3.Connection) -> list[Produto]:
    """Produtos que compõem os indicadores do painel."""
    d = _normalizar_dados(conn)
    produtos = d.produtos
    if d.usa_demanda_2026:
        demandas = d.demandas
        posicoes = d.posicoes
        return [
            p for p in produtos.values()
            if not _fora_das_contas_2026(p, demandas.get(p.codigo), possui_posicao=(p.codigo in posicoes))
        ]
    giros = d.giro
    return [
        p for p in produtos.values()
        if not _fora_das_contas_legado(p, giros.get(p.codigo))
    ]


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
    # (estoque de segurança / ROP). Métrica do indicador "Estoque excedente".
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
    inconsistencias: list[str] = field(default_factory=list)
    # Indicadores operacionais adicionais 2026
    modo_2026: bool = False
    criterio_abc: str = "volume"
    estoque_zero: int = 0
    sem_saldo_com_venda: int = 0
    sem_posicao_com_venda: int = 0
    demanda_intermitente: int = 0
    faturamento_trimestre_volumes: float = 0.0
    faturamento_trimestre_valor: float = 0.0
    skus_ativos_com_venda: int = 0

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


def indicadores_dashboard(
    conn: sqlite3.Connection,
    criterio_abc: Optional[str] = None,
) -> Indicadores:
    d = _normalizar_dados(conn)
    crit = obter_criterio_abc(conn, criterio_abc)
    usa_2026 = d.usa_demanda_2026
    linhas = calcular_reposicao(conn, criterio_abc=crit)
    ind = Indicadores(modo_2026=usa_2026, criterio_abc=crit, inconsistencias=[])

    if usa_2026:
        aud = d.resumo_auditoria or {}
        # fallback: recompute minimal from demandas if audit summary absent
        if not aud:
            aud = {"volumes_operacionais_trimestre": sum(dd.qtd_trimestre for dd in d.demandas.values()),
                   "valor_operacional_trimestre": sum(dd.valor_trimestre for dd in d.demandas.values()),
                   "skus_ativos_com_venda_trimestre": sum(1 for dd in d.demandas.values() if dd.qtd_trimestre > 0 or dd.valor_trimestre > 0)}
        ind.faturamento_trimestre_volumes = float(aud.get("volumes_operacionais_trimestre", 0.0) or sum(dd.qtd_trimestre for dd in d.demandas.values()))
        ind.faturamento_trimestre_valor = float(aud.get("valor_operacional_trimestre", 0.0) or sum(dd.valor_trimestre for dd in d.demandas.values()))
        ind.skus_ativos_com_venda = int(aud.get("skus_ativos_com_venda_trimestre", 0) or sum(1 for dd in d.demandas.values() if dd.qtd_trimestre > 0 or dd.valor_trimestre > 0))
        if crit == "valor":
            ind.total_venda_mes = ind.faturamento_trimestre_valor / float(config.MESES_TRIMESTRE_2026)
        else:
            ind.total_venda_mes = ind.faturamento_trimestre_volumes / float(config.MESES_TRIMESTRE_2026)
    else:
        ind.total_venda_mes = sum(g.venda_media_mes for g in d.giro.values())

    for l in linhas:
        # Contadores de produtos: desconsidera quem está fora das contas
        # (sem saldo no galpão e sem venda registrada).
        if not l.fora_das_contas:
            ind.total_produtos += 1
            if l.estoque > 0 and not l.sem_saldo:
                ind.com_estoque += 1
            if l.estado_estoque == "zero":
                ind.estoque_zero += 1
            if l.sem_saldo and (l.qtd_vendida_trimestre > 0 or l.giro_diario > 0):
                ind.sem_saldo_com_venda += 1
            if not l.possui_localizacao and (l.qtd_vendida_trimestre > 0 or l.giro_diario > 0):
                ind.sem_posicao_com_venda += 1
            if l.demanda_intermitente:
                ind.demanda_intermitente += 1
            if l.estoque_virtual < 0 or l.estoque < 0 or l.estado_estoque == "negativo":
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
            if l.deficit_pallet > 0 and l.estoque_virtual >= 0 and l.estado_estoque != "negativo":
                ind.itens_com_deficit += 1
            ind.volumes_compra += l.sugestao_volumes
        # Agregados de posição: refletem o depósito físico e por isso
        # consideram todas as posições (como a planilha).
        ind.capacidade_total += l.capacidade_total_posicao
        ind.uso_total += l.estoque if l.possui_localizacao or not usa_2026 else 0.0
        ind.uso_projetado += l.projecao_estoque if l.possui_localizacao or not usa_2026 else 0.0
        ind.paletes_ocupados += l.pallets_n0

    posicoes = {l.posicao for l in linhas if l.posicao is not None}
    ind.n_posicoes = len(posicoes)
    if ind.sem_norma:
        ind.inconsistencias.append(f"{ind.sem_norma} produto(s) sem norma de transferência válida.")
    if ind.sem_localizacao:
        ind.inconsistencias.append(f"{ind.sem_localizacao} produto(s) sem localização física definida.")
    if ind.disponibilidade_negativa:
        ind.inconsistencias.append(f"{ind.disponibilidade_negativa} produto(s) com disponibilidade/saldo negativo.")
    if ind.estoque_zero:
        ind.inconsistencias.append(f"{ind.estoque_zero} produto(s) com estoque explícito igual a zero.")
    if ind.sem_saldo_com_venda:
        ind.inconsistencias.append(
            f"{ind.sem_saldo_com_venda} produto(s) com venda em 2026 estão sem saldo informado no galpão."
        )
    if ind.ocupacao > 1:
        ind.inconsistencias.append("A ocupação total das posições ultrapassa a capacidade configurada.")
    if ind.paletes_ocupados > ind.paletes_capacidade_fisica:
        ind.inconsistencias.append(
            "Os paletes ocupados ultrapassam a capacidade física do armazém."
        )
    return ind


def resumo_ocupacao_galpao(ind: Indicadores) -> dict:
    """Resumo serializável da ocupação física do galpão (paletes).

    Centraliza a regra usada pelos gráficos do desktop e da web:

    * ``ativo`` só é verdadeiro quando há dados de ocupação (posições
      cadastradas ou paletes ocupados). Assim, ausência de dados é diferente de
      galpão vazio (ocupação igual a zero).
    * ``disponivel`` é a capacidade restante, nunca negativa.
    * ``ocupado_grafico``/``disponivel_grafico`` limitam os setores do donut à
      capacidade física; quando há excesso, ``inconsistente`` sinaliza o
      problema em vez de gerar um arco negativo ou maior que a circunferência.
    """
    capacidade = float(ind.paletes_capacidade_fisica or 0.0)
    ocupado = float(ind.paletes_ocupados or 0.0)
    ativo = bool(ind.n_posicoes) or ocupado > 0.0

    negativo = ativo and ocupado < 0.0
    disponivel = min(max(capacidade - ocupado, 0.0), capacidade) if ativo else 0.0
    excedente = max(ocupado - capacidade, 0.0) if ativo else 0.0
    ocupado_grafico = min(max(ocupado, 0.0), capacidade) if ativo and capacidade else 0.0
    disponivel_grafico = max(capacidade - ocupado_grafico, 0.0) if ativo else 0.0

    percentual_ocupado = (ocupado / capacidade * 100.0) if ativo and capacidade else 0.0
    percentual_ocupado = max(percentual_ocupado, 0.0)
    percentual_disponivel = (
        disponivel_grafico / capacidade * 100.0 if ativo and capacidade else 0.0
    )
    return {
        "ativo": ativo,
        "sem_dados": not ativo,
        "capacidade_total": capacidade,
        "capacidade_piso": float(config.CAPACIDADE_PISO_PALLETS),
        "capacidade_gondolas": float(config.CAPACIDADE_GONDOLAS_PALLETS),
        "ocupado": ocupado,
        "disponivel": disponivel,
        "ocupado_grafico": ocupado_grafico,
        "disponivel_grafico": disponivel_grafico,
        "percentual_ocupado": percentual_ocupado,
        "percentual_disponivel": percentual_disponivel,
        "excedente": excedente,
        "negativo": negativo,
        "inconsistente": excedente > 1e-9 or negativo,
    }

# Aliases de compatibilidade para o ranking de vendas por categoria.\nfrom gestao_estoque.services import ranking_vendas as _ranking_vendas_compat\n\ndef ranking_vendas_categorias(*args, **kwargs):\n    return _ranking_vendas_compat.ranking_vendas_categorias(*args, **kwargs)\n\n\ndef montar_ranking_vendas_categorias(*args, **kwargs):\n    return _ranking_vendas_compat.montar_ranking_vendas_categorias(*args, **kwargs)\n\n\ndef separar_ranking_vendas_categorias(*args, **kwargs):\n    return _ranking_vendas_compat.separar_ranking_vendas_categorias(*args, **kwargs)\n\n\ndef obter_ranking_vendas_categorias(*args, **kwargs):\n    return _ranking_vendas_compat.obter_ranking_vendas_categorias(*args, **kwargs)\n
