"""Modelos de domínio (dataclasses) usados entre repositórios, serviços e UI."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Produto:
    codigo: str
    descricao: str = ""
    unidade: str = ""
    empresa: str = ""
    estoque: float = 0.0
    reservado_oc: float = 0.0
    reservado: float = 0.0
    produzir: float = 0.0
    disponivel: float = 0.0          # "Estoque Virtual" (V)
    faturado: float = 0.0            # usado como venda media/mes (Giro!E)
    estoque_fabalmgal: float = 0.0
    reservfabalmgal: float = 0.0
    carteira: float = 0.0
    valor_unitario: Optional[float] = None
    cubagem_unitaria: Optional[float] = None
    dias_estoque: float = 0.0
    manual_fields: str = ""
    origem: str = "Excel"
    atualizado_em: str = ""
    # True quando o produto veio do ERP/planilha sem saldo no galpão
    # (célula de estoque vazia). Não é um zero: é "sem saldo".
    sem_saldo: bool = False
    # Campos do Cadastro Produtos 2026
    status_cadastro: str = "ATIVO"
    fabrica: str = ""
    tipo_produto: str = ""
    tercerizado: str = ""
    pecas_por_unidade: float = 0.0
    pacote: float = 0.0
    peso_unitario: Optional[float] = None
    palete_cadastro: Optional[float] = None
    grupo_produto: str = ""
    lead_time_dias: Optional[float] = None

    @property
    def manual_set(self) -> set[str]:
        return {f for f in self.manual_fields.split(",") if f}

    def marcado_manual(self, campo: str) -> bool:
        return campo in self.manual_set


@dataclass
class PosicaoEstoque:
    """Linha de 'Controle de Reposição' (produto x posição física)."""
    id: Optional[int]
    codigo: str
    und: str = ""
    rua: Optional[int] = None
    nivel: Optional[int] = None
    posicao: Optional[int] = None
    capacidade: float = 0.0
    laco: float = 0.0
    altura: float = 0.0
    uso_por_pallet: float = 4.0
    confirmacao_pedido_pallet: float = 0.0
    estoque_seguranca_manual: Optional[float] = None
    observacao: str = ""


@dataclass
class NormaTransferencia:
    codigo: str
    norma_personalizada: Optional[float] = None
    usar_personalizada: bool = False


@dataclass
class GiroProduto:
    codigo: str
    dias_estoque: float = 0.0
    venda_media_mes: float = 0.0
    percentual: float = 0.0
    acumulado: float = 0.0
    classificacao: str = ""
    # Extensões 2026 (mantendo retrocompatibilidade posicional nos 6 primeiros campos)
    ranking: int = 0
    qtd_trimestre: float = 0.0
    valor_trimestre: float = 0.0
    demanda_media_diaria: float = 0.0
    desvio_padrao_diario: float = 0.0
    dias_com_venda: int = 0
    dias_sem_venda: int = 0
    demanda_intermitente: bool = False
    classe_abc_volume: str = ""
    classe_abc_valor: str = ""
    pct_volume: float = 0.0
    acum_volume: float = 0.0
    pct_valor: float = 0.0
    acum_valor: float = 0.0
    status_cadastro: str = "ATIVO"


@dataclass
class RegistroFaturamento:
    """Linha bruta de Faturamento 2026 preservada para auditoria e rastreabilidade."""
    linha_planilha: int
    mes_rotulo: str
    ano: int
    mes: int
    data_faturamento: str
    empresa_cod: str = ""
    empresa_nome: str = ""
    nro_unico: str = ""
    nro_nota: str = ""
    codigo_parceiro: str = ""
    parceiro: str = ""
    codigo_top: str = ""
    tipo_operacao: str = ""
    ordem_carga: str = ""
    codigo_grupo: str = ""
    grupo: str = ""
    sequencia: int = 0
    codigo_produto: str = ""
    descricao_produto: str = ""
    unidade_volume: str = ""
    quantidade: float = 0.0
    valor_total_c_imposto: float = 0.0
    valor_ipi: float = 0.0
    valor_icms: float = 0.0
    valor_st: float = 0.0
    valor_total_s_imposto: float = 0.0
    triangular: bool = False
    duplicado: bool = False
    periodo_valido_2026: bool = True
    arquivo_origem: str = ""
    importado_em: str = ""


@dataclass
class DemandaProduto2026:
    """Agregado estatístico e de Curva ABC 2026 (Volume e Valor) por SKU."""
    codigo: str
    qtd_anual: float = 0.0
    valor_anual: float = 0.0
    qtd_trimestre: float = 0.0
    valor_trimestre: float = 0.0
    venda_media_mes_qtd: float = 0.0
    venda_media_mes_valor: float = 0.0
    demanda_media_diaria: float = 0.0
    desvio_padrao_diario: float = 0.0
    dias_considerados: int = 92
    dias_com_venda: int = 0
    dias_sem_venda: int = 92
    adi: float = 0.0
    cv_diario: float = 0.0
    demanda_intermitente: bool = False
    pct_volume: float = 0.0
    acum_volume: float = 0.0
    classe_abc_volume: str = "C"
    ranking_volume: int = 0
    pct_valor: float = 0.0
    acum_valor: float = 0.0
    classe_abc_valor: str = "C"
    ranking_valor: int = 0
    atualizado_em: str = ""


@dataclass
class LinhaReposicao:
    """Resultado calculado para a tela de Controle de Reposição."""
    codigo: str
    descricao: str = ""
    und: str = ""
    rua: Optional[int] = None
    nivel: Optional[int] = None
    posicao: Optional[int] = None
    capacidade: float = 0.0
    laco: float = 0.0
    altura: float = 0.0
    norma_palete: float = 0.0
    norma_transferencia: float = 0.0
    usar_personalizada: bool = False
    estoque: float = 0.0
    estoque_virtual: float = 0.0
    estoque_seguranca: float = 0.0
    deficit_pallet: float = 0.0
    sugestao_pallet: float = 0.0
    sugestao_volumes: float = 0.0
    peso_total_sugerido: float = 0.0
    volume_total_sugerido: float = 0.0
    confirmacao_pallet: float = 0.0
    projecao_estoque: float = 0.0
    volumes_pedido: float = 0.0
    cubagem_pedido: float = 0.0
    capacidade_total_posicao: float = 0.0
    overloading: float = 0.0
    pallets_n0: float = 0.0
    estoque_excedente: float = 0.0
    estoque_acima_demanda: float = 0.0
    classificacao: str = ""
    dias_estoque: float = 0.0
    giro_diario: float = 0.0
    possui_norma: bool = True
    possui_localizacao: bool = True
    alertas: list[str] = field(default_factory=list)
    # True quando o produto não entra nas contas do estoque (sem saldo e sem
    # venda): fica registrado, mas não é contado nos indicadores/reposição.
    fora_das_contas: bool = False
    # Novos campos estatísticos e operacionais 2026
    status_cadastro: str = "ATIVO"
    sem_saldo: bool = False
    estado_estoque: str = "normal"  # "normal" | "zero" | "sem_saldo" | "negativo"
    demanda_media_diaria: float = 0.0
    desvio_padrao_diario: float = 0.0
    dias_com_venda: int = 0
    dias_sem_venda: int = 0
    demanda_intermitente: bool = False
    lead_time_dias: float = 3.0
    ponto_ressuprimento: float = 0.0
    estoque_alvo: float = 0.0
    posicao_estoque: float = 0.0
    necessidade_reposicao_volumes: float = 0.0
    classe_abc_volume: str = ""
    classe_abc_valor: str = ""
    qtd_vendida_trimestre: float = 0.0
    valor_vendido_trimestre: float = 0.0
    elegivel_transferencia: bool = True
    motivo_bloqueio_transferencia: str = ""
    divergencia_unidade: bool = False
    incluido_compra_manual: bool = False
    excluido_compra_manual: bool = False


@dataclass
class PosicaoConsolidada:
    posicao: int
    capacidade_total: float = 0.0
    uso_total: float = 0.0
    uso_projetado: float = 0.0
    pallets_uso: float = 0.0
    uso_por_pallet: float = 4.0
    n_produtos: int = 0

    @property
    def ocupacao(self) -> float:
        if self.capacidade_total == 0:
            return 0.0
        return self.uso_total / self.capacidade_total

    @property
    def ocupacao_projetada(self) -> float:
        if self.capacidade_total == 0:
            return 0.0
        return self.uso_projetado / self.capacidade_total
