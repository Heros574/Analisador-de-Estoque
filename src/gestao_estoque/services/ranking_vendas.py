"""Servico de ranking de vendas por linha e grupo.

A view ``public.vw_ranking_vendas_categorias`` entrega as agregacoes. Este
modulo apenas separa as classificacoes, ordena por quantidade ou valor, recalcula
as posicoes (a ``posicao`` da view e baseada em quantidade) e limita ao Top 10.
"""
from __future__ import annotations

from typing import Any, Iterable, Mapping

from gestao_estoque.repositories.supabase_ranking_vendas import RepositorioRankingVendas


def _get(row: Any, chave: str) -> Any:
    if isinstance(row, Mapping):
        return row.get(chave)
    return getattr(row, chave, None)


def _normalizar_item(row: Any) -> dict[str, Any]:
    return {
        "classificacao_original": _get(row, "classificacao"),
        "classificacao": str(_get(row, "classificacao") or "").strip().lower(),
        "posicao_view": _get(row, "posicao"),
        "nome": str(_get(row, "nome") or "").strip() or "Nao informado",
        "quantidade_vendida": float(_get(row, "quantidade_vendida") or 0.0),
        "valor_total_vendido": float(_get(row, "valor_total_vendido") or 0.0),
    }


def _classificacao_canonica(valor: Any) -> str:
    texto = str(valor or "").strip().lower()
    if "linha" in texto:
        return "linha"
    if "grupo" in texto:
        return "grupo"
    return texto


def _montar_metrica(itens: list[dict[str, Any]], metrica: str) -> dict[str, Any]:
    chave_metrica = (
        "quantidade_vendida" if metrica == "quantidade" else "valor_total_vendido"
    )
    chave_secundaria = (
        "valor_total_vendido" if metrica == "quantidade" else "quantidade_vendida"
    )
    total_quantidade = round(sum(i["quantidade_vendida"] for i in itens), 2)
    total_valor = round(sum(i["valor_total_vendido"] for i in itens), 2)
    total_metrica = (
        total_quantidade if metrica == "quantidade" else total_valor
    )

    # Ordenacao estavel: metrica desc, secundaria desc, nome asc.
    ordenados = sorted(itens, key=lambda i: i["nome"])
    ordenados = sorted(ordenados, key=lambda i: i[chave_secundaria], reverse=True)
    ordenados = sorted(ordenados, key=lambda i: i[chave_metrica], reverse=True)

    top: list[dict[str, Any]] = []
    for posicao, item in enumerate(ordenados[:10], start=1):
        percentual_metrica = (
            (item[chave_metrica] / total_metrica * 100.0)
            if total_metrica > 0
            else 0.0
        )
        percentual_quantidade = (
            (item["quantidade_vendida"] / total_quantidade * 100.0)
            if total_quantidade > 0
            else 0.0
        )
        percentual_valor = (
            (item["valor_total_vendido"] / total_valor * 100.0)
            if total_valor > 0
            else 0.0
        )
        top.append(
            {
                "posicao": posicao,
                "posicao_view": item["posicao_view"],
                "nome": item["nome"],
                "quantidade_vendida": round(item["quantidade_vendida"], 2),
                "valor_total_vendido": round(item["valor_total_vendido"], 2),
                "percentual": round(percentual_metrica, 2),
                "percentual_quantidade": round(percentual_quantidade, 2),
                "percentual_valor": round(percentual_valor, 2),
            }
        )

    return {
        "itens": top,
        "total": round(total_metrica, 2),
        "total_quantidade": total_quantidade,
        "total_valor": total_valor,
        "quantidade_itens": len(itens),
    }


def montar_ranking_vendas_categorias(rows: Iterable[Any]) -> dict[str, Any]:
    """Separa, ordena e monta os rankings a partir das linhas da view."""
    linhas_brutas: list[dict[str, Any]] = []
    grupos_brutos: list[dict[str, Any]] = []
    ignorados = 0

    for row in rows or []:
        item = _normalizar_item(row)
        canonica = _classificacao_canonica(item["classificacao"])
        if canonica == "linha":
            linhas_brutas.append(item)
        elif canonica == "grupo":
            grupos_brutos.append(item)
        else:
            ignorados += 1

    def bloco(itens_brutos: list[dict[str, Any]]) -> dict[str, Any]:
        return {
            "quantidade": _montar_metrica(itens_brutos, "quantidade"),
            "valor": _montar_metrica(itens_brutos, "valor"),
        }

    resultado = {
        "ativo": True,
        "erro": None,
        "linhas": bloco(linhas_brutas),
        "grupos": bloco(grupos_brutos),
        "quantidade_linhas": len(linhas_brutas),
        "quantidade_grupos": len(grupos_brutos),
        "ignorados": ignorados,
    }
    # Aliases para compatibilidade com diferentes consumidores.
    resultado["ranking_linhas"] = resultado["linhas"]
    resultado["ranking_grupos"] = resultado["grupos"]
    resultado["vendas_por_linha"] = {
        "ativo": True,
        "itens": resultado["linhas"]["valor"]["itens"],
        "total": resultado["linhas"]["valor"]["total_valor"],
    }
    resultado["vendas_por_grupo"] = {
        "ativo": True,
        "itens": resultado["grupos"]["valor"]["itens"],
        "total": resultado["grupos"]["valor"]["total_valor"],
    }
    return resultado


# Aliases de nome.
ranking_vendas_categorias = montar_ranking_vendas_categorias
separar_ranking_vendas_categorias = montar_ranking_vendas_categorias
separar_rankings_vendas_categorias = montar_ranking_vendas_categorias


def obter_ranking_vendas_categorias(
    fonte: Any = None,
    cliente_supabase: Any = None,
    rows: Iterable[Any] | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    """Obtem o ranking, consultando a view quando necessario."""
    if rows is None and cliente_supabase is None and isinstance(fonte, (list, tuple)):
        rows = fonte
        fonte = None

    if rows is None:
        if cliente_supabase is None and hasattr(fonte, "selecionar"):
            cliente_supabase = fonte
        if cliente_supabase is None:
            cliente_supabase = getattr(fonte, "_cliente_supabase", None)
        if cliente_supabase is None:
            return {
                "ativo": False,
                "erro": "Cliente Supabase nao disponivel.",
                "linhas": {"quantidade": _vazio(), "valor": _vazio()},
                "grupos": {"quantidade": _vazio(), "valor": _vazio()},
            }
        try:
            rows = RepositorioRankingVendas(cliente_supabase).buscar_ranking_vendas_categorias()
            # Normaliza dataclass para dicionarios, se necessario.
            rows = [
                {
                    "classificacao": getattr(r, "classificacao", None)
                    if not isinstance(r, Mapping)
                    else r.get("classificacao"),
                    "posicao": getattr(r, "posicao", None)
                    if not isinstance(r, Mapping)
                    else r.get("posicao"),
                    "nome": getattr(r, "nome", None)
                    if not isinstance(r, Mapping)
                    else r.get("nome"),
                    "quantidade_vendida": getattr(r, "quantidade_vendida", 0.0)
                    if not isinstance(r, Mapping)
                    else r.get("quantidade_vendida"),
                    "valor_total_vendido": getattr(r, "valor_total_vendido", 0.0)
                    if not isinstance(r, Mapping)
                    else r.get("valor_total_vendido"),
                }
                for r in rows
            ]
        except Exception as exc:  # pragma: no cover - depende de rede
            return {
                "ativo": False,
                "erro": str(exc),
                "linhas": {"quantidade": _vazio(), "valor": _vazio()},
                "grupos": {"quantidade": _vazio(), "valor": _vazio()},
            }

    resultado = montar_ranking_vendas_categorias(rows)
    # Preserva ativo=False quando a consulta nao retornou nada por falta de view?
    # Uma consulta bem-sucedida com zero linhas ainda e "ativa".
    return resultado


def _vazio() -> dict[str, Any]:
    return {
        "itens": [],
        "total": 0.0,
        "total_quantidade": 0.0,
        "total_valor": 0.0,
        "quantidade_itens": 0,
    }
