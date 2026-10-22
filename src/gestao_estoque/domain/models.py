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
