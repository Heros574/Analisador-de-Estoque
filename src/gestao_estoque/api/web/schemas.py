"""Schemas Pydantic para a API web do dashboard.

Reutiliza os mesmos nomes e estruturas retornados pela Fachada, garantindo
consistência entre desktop e web.
"""
from __future__ import annotations

from typing import Any, List, Optional

from pydantic import BaseModel, Field


class Celula(BaseModel):
    t: str
    v: Optional[float] = None
    tom: Optional[str] = None


class IndicadorItem(BaseModel):
    chave: str
    titulo: str
    valor: str
    valor_completo: Optional[str] = None
    codigo: Optional[str] = None
    unidade: str = ""
    legenda: str = ""
    tom: str = ""
    dica: str = ""
    destaque: bool = False
    fracao: Optional[float] = None


class FaixaAtualizacao(BaseModel):
    quando: str
    detalhe: str
    produtos: str
    produtos_bruto: int
    vazio: bool


class OcupacaoGalpao(BaseModel):
    """Ocupação física do galpão, calculada uma única vez no backend."""

    ativo: bool
    sem_dados: bool
    capacidade_total: float
    capacidade_piso: float
    capacidade_gondolas: float
    ocupado: float
    disponivel: float
    ocupado_grafico: float
    disponivel_grafico: float
    percentual_ocupado: float
    percentual_disponivel: float
    excedente: float
    negativo: bool
    inconsistente: bool
    mensagem: str = ""


class DadosPainel(BaseModel):
    faixa: FaixaAtualizacao
    indicadores: List[IndicadorItem]
    layout: dict
    criterio_abc: Optional[str] = None
    modo_2026: Optional[bool] = None
    ocupacao_galpao: OcupacaoGalpao
    abc: dict
    resumo_2026: Optional[dict] = None
    top_vendas: List[dict]
    inconsistencias: List[str] = []


class ResumoDetalheItem(BaseModel):
    rotulo: str
    valor: str
    bruto: Optional[float] = None
    unidade: Optional[str] = None


class DetalheIndicador(BaseModel):
    chave: str
    titulo: str
    valor: str
    unidade: str
    criterio: str
    colunas: List[str]
    linhas: List[List[Celula]]
    resumo: List[ResumoDetalheItem] = []
    selecionados: List[str] = []


class CategoriaABC(BaseModel):
    classe: str
    criterio_abc: str
    nomes: List[str]
    itens: List[dict]


class InfoSistema(BaseModel):
    titulo: str
    versao: str
    banco: str
    dados: str
    backups: str
    exportacoes: str
    logs: str
    criterio_abc: str
    modo_2026: bool


class RopItem(BaseModel):
    codigo: str
    descricao: str
    estoque_atual: float
    rop_calculado: float
    abaixo_rop: bool
    acima_rop: bool
    deficit: float
    status: str


class RopAnalise(BaseModel):
    ativo: bool
    produtos_abaixo: int
    produtos_acima: int
    deficit_total: float
    itens: List[RopItem]
    rop_estimado: float
    criterio: str


class ConsumoItem(BaseModel):
    codigo: str
    descricao: str
    qtd_vendida_trimestre: float
    media_diaria: float
    desvio_padrao: float
    coeficiente_variacao: float
    cobertura_dias: float
    status: str


class ConsumoAnalise(BaseModel):
    ativo: bool
    media_diaria_geral: float
    qtd_total_vendida: float
    produtos_sem_historico: int
    produtos_necessitam_reposicao: int
    itens: List[ConsumoItem]


class PosicaoConsolidada(BaseModel):
    posicao: int
    n_produtos: int
    capacidade_total: float
    uso_total: float
    uso_projetado: float
    ocupacao: float
    pallets_uso: float


class PosicoesResponse(BaseModel):
    linhas: List[List[Celula]]
    resumo: List[dict]
    total: int
    fora_das_contas: int
    criterio_abc: str
    modo_2026: bool
    detalhes_2026: dict


class ErroResponse(BaseModel):
    erro: str