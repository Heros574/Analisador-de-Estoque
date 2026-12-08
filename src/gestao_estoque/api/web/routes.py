"""Rotas da API web do dashboard.

Expõe os métodos da Fachada como endpoints REST, reutilizando a mesma lógica
de negócio do aplicativo desktop. Somente leitura.
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from gestao_estoque.api.fachada import ErroFachada, Fachada
from gestao_estoque.api.web.deps import get_fachada
from gestao_estoque.api.web.schemas import (
    ConsumoAnalise,
    ConsumoItem,
    DadosPainel,
    DetalheIndicador,
    ErroResponse,
    InfoSistema,
    OcupacaoGalpao,
    PosicoesResponse,
    RopAnalise,
    RopItem,
)

router = APIRouter()


# ---------------------------------------------------------------------------
# Sistema
# ---------------------------------------------------------------------------
@router.get("/info_sistema", response_model=InfoSistema)
def info_sistema(fachada: Fachada = Depends(get_fachada)):
    """Informações do sistema e critério ABC ativo."""
    return fachada.info_sistema()


@router.post("/definir_criterio_abc")
def definir_criterio_abc(
    criterio: str,
    fachada: Fachada = Depends(get_fachada),
):
    """Alterna o critério ABC entre 'volume' e 'valor'."""
    try:
        return fachada.definir_criterio_abc(criterio)
    except ErroFachada as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# Painel
# ---------------------------------------------------------------------------
@router.get("/painel", response_model=DadosPainel)
def painel(
    forcar: bool = False,
    criterio_abc: Optional[str] = Query(default=None),
    fachada: Fachada = Depends(get_fachada),
):
    """Indicadores principais do painel."""
    try:
        return fachada.painel(forcar=forcar, criterio_abc=criterio_abc)
    except ErroFachada as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/detalhe_indicador/{chave}", response_model=DetalheIndicador)
def detalhe_indicador(
    chave: str,
    forcar: bool = False,
    fachada: Fachada = Depends(get_fachada),
):
    """Detalhamento de um indicador específico."""
    try:
        return fachada.detalhe_indicador(chave, forcar=forcar)
    except ErroFachada as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/candidatos_compra_manual", response_model=dict)
def candidatos_compra_manual(fachada: Fachada = Depends(get_fachada)):
    """Lista os itens com déficit elegíveis para inclusão manual em Compra recomendada."""
    return fachada.candidatos_compra_manual()


@router.post("/salvar_compra_manual", response_model=dict)
def salvar_compra_manual(
    payload: dict,
    fachada: Fachada = Depends(get_fachada),
):
    """Salva os SKUs escolhidos para entrar em Compra recomendada."""
    codigos = payload.get("codigos") if isinstance(payload, dict) else []
    return fachada.salvar_compra_manual(codigos=list(codigos or []))


@router.post("/confirmar_selecao_origem_compra", response_model=dict)
def confirmar_selecao_origem_compra(
    payload: dict,
    fachada: Fachada = Depends(get_fachada),
):
    """Confirma a seleção de itens de Déficit ou Disponibilidade negativa para Compra recomendada."""
    origem = payload.get("origem", "itens_deficit") if isinstance(payload, dict) else "itens_deficit"
    selecionados = payload.get("codigos_selecionados", []) if isinstance(payload, dict) else []
    universo = payload.get("codigos_universo") if isinstance(payload, dict) else None
    return fachada.confirmar_selecao_origem_compra(
        origem=origem,
        codigos_selecionados=list(selecionados or []),
        codigos_universo=universo,
    )


@router.post("/remover_compra_sugerida", response_model=dict)
def remover_compra_sugerida(
    payload: dict,
    fachada: Fachada = Depends(get_fachada),
):
    """Remove um SKU de Compra recomendada."""
    codigo = payload.get("codigo", "") if isinstance(payload, dict) else ""
    return fachada.remover_compra_sugerida(codigo=str(codigo))


@router.get("/detalhe_indicador", response_model=DetalheIndicador)
def detalhe_indicador_query(
    chave: str = Query(...),
    forcar: bool = False,
    fachada: Fachada = Depends(get_fachada),
):
    """Detalhamento de um indicador específico (via query string)."""
    try:
        return fachada.detalhe_indicador(chave, forcar=forcar)
    except ErroFachada as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/exportar_detalhe_indicador/{chave}")
def exportar_detalhe_indicador(
    chave: str,
    formato: str = Query(default="xlsx", pattern="^(xlsx|csv)$"),
    fachada: Fachada = Depends(get_fachada),
):
    """Exporta a tabela de detalhamento de um indicador como planilha (.xlsx ou .csv)."""
    import re
    import tempfile
    from pathlib import Path
    from fastapi.responses import FileResponse

    try:
        det = fachada.detalhe_indicador(chave)
    except ErroFachada as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    nome_limpo = re.sub(r'[\\/*?:"<>|]+', "-", det["titulo"] or chave).strip().replace(" ", "_")
    ext = "csv" if formato.lower() == "csv" else "xlsx"
    tmp_dir = Path(tempfile.mkdtemp(prefix="estoque_export_"))
    caminho = tmp_dir / f"{nome_limpo}.{ext}"
    fachada.exportar_tabela_detalhe(det["titulo"], det["colunas"], det["linhas"], str(caminho))
    media_type = (
        "text/csv"
        if ext == "csv"
        else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    return FileResponse(path=str(caminho), filename=f"{nome_limpo}.{ext}", media_type=media_type)


@router.get("/categoria_abc/{classe}", response_model=dict)
def categoria_abc(
    classe: str,
    criterio: Optional[str] = Query(default=None),
    fachada: Fachada = Depends(get_fachada),
):
    """Produtos de uma classe ABC."""
    return fachada.categoria_abc(classe, criterio=criterio)


@router.get("/categoria_abc", response_model=dict)
def categoria_abc_query(
    classe: str = Query(...),
    criterio: Optional[str] = Query(default=None),
    fachada: Fachada = Depends(get_fachada),
):
    """Produtos de uma classe ABC (via query string)."""
    return fachada.categoria_abc(classe, criterio=criterio)


@router.get("/ocupacao_galpao", response_model=OcupacaoGalpao)
def ocupacao_galpao(fachada: Fachada = Depends(get_fachada)):
    """Ocupação física do galpão em paletes (fonte única do donut)."""
    return fachada.ocupacao_galpao()


# ---------------------------------------------------------------------------
# Produtos
# ---------------------------------------------------------------------------
@router.get("/listar_produtos", response_model=dict)
def listar_produtos(
    busca: str = Query(default=""),
    ordem: str = Query(default="codigo"),
    fachada: Fachada = Depends(get_fachada),
):
    """Lista produtos com busca e ordenação."""
    return fachada.listar_produtos(busca=busca, ordem=ordem)


@router.get("/obter_produto/{codigo}", response_model=dict)
def obter_produto(
    codigo: str,
    fachada: Fachada = Depends(get_fachada),
):
    """Obtém um produto pelo código."""
    return fachada.obter_produto(codigo)


# ---------------------------------------------------------------------------
# Reposição
# ---------------------------------------------------------------------------
@router.get("/reposicao", response_model=dict)
def reposicao(
    criterio_abc: Optional[str] = Query(default=None),
    forcar: bool = Query(default=False),
    fachada: Fachada = Depends(get_fachada),
):
    """Linhas de controle de reposição."""
    try:
        return fachada.reposicao(criterio_abc=criterio_abc, forcar=forcar)
    except ErroFachada as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# Normas
# ---------------------------------------------------------------------------
@router.get("/normas", response_model=dict)
def normas(fachada: Fachada = Depends(get_fachada)):
    """Normas de transferência por produto."""
    return fachada.normas()


@router.get("/obter_norma/{codigo}", response_model=dict)
def obter_norma(
    codigo: str,
    fachada: Fachada = Depends(get_fachada),
):
    """Obtém a norma de um produto."""
    return fachada.obter_norma(codigo)


# ---------------------------------------------------------------------------
# Posições / Capacidade
# ---------------------------------------------------------------------------
@router.get("/posicoes", response_model=dict)
def posicoes(
    projetado: bool = Query(default=False),
    fachada: Fachada = Depends(get_fachada),
):
    """Consolidação de posições do armazém."""
    return fachada.posicoes(projetado=projetado)


# ---------------------------------------------------------------------------
# Giro / ABC
# ---------------------------------------------------------------------------
@router.get("/giro", response_model=dict)
def giro(
    criterio_abc: Optional[str] = Query(default=None),
    fachada: Fachada = Depends(get_fachada),
):
    """Curva ABC / giro de produtos."""
    return fachada.giro(criterio_abc=criterio_abc)


# ---------------------------------------------------------------------------
# Análise de Ressuprimento (ROP)
# ---------------------------------------------------------------------------
@router.get("/rop_analise", response_model=RopAnalise)
def rop_analise(
    criterio_abc: Optional[str] = Query(default=None),
    fachada: Fachada = Depends(get_fachada),
):
    """Análise por Ponto de Ressuprimento."""
    return fachada.rop_analise(criterio_abc=criterio_abc)


# ---------------------------------------------------------------------------
# Análise de Média de Consumo
# ---------------------------------------------------------------------------
@router.get("/consumo_analise", response_model=ConsumoAnalise)
def consumo_analise(
    criterio_abc: Optional[str] = Query(default=None),
    fachada: Fachada = Depends(get_fachada),
):
    """Análise por Média de Consumo."""
    return fachada.consumo_analise(criterio_abc=criterio_abc)


# ---------------------------------------------------------------------------
# Vendas por linha e grupo
# ---------------------------------------------------------------------------
@router.get("/vendas_por_grupo", response_model=dict)
def vendas_por_grupo(fachada: Fachada = Depends(get_fachada)):
    """Vendas do trimestre 2026 agrupadas por grupo de produto."""
    return fachada.vendas_por_grupo()


@router.get("/vendas_por_linha", response_model=dict)
def vendas_por_linha(fachada: Fachada = Depends(get_fachada)):
    """Vendas do trimestre 2026 agrupadas por linha de produto."""
    return fachada.vendas_por_linha()
@router.get("/ranking_vendas_categorias", response_model=dict)
def ranking_vendas_categorias(fachada: Fachada = Depends(get_fachada)):
    """Ranking (Top 10) de vendas por linha e por grupo."""
    return fachada.obter_ranking_vendas_categorias()

@router.get("/obter_ranking_vendas_categorias", response_model=dict)
def obter_ranking_vendas_categorias(fachada: Fachada = Depends(get_fachada)):
    """Alias do ranking (Top 10) de vendas por linha e por grupo."""
    return fachada.obter_ranking_vendas_categorias()
