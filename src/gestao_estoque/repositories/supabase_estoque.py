"""Leitura de ``estoque_atual`` com as regras D3/D4/R10 aplicadas na borda.

Invariantes desta camada:

- ``estoque`` nulo significa **sem saldo** (``sem_saldo=True``), nunca 0
  silencioso;
- ``reservado`` negativo é anomalia de origem: conta como 0 e gera
  inconsistência (R10);
- a posição é **sempre** ``físico − reservado + trânsito``; a coluna
  ``disponivel`` do banco é ignorada (evita subtração dupla).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from gestao_estoque.supabase import ClienteSupabase
from gestao_estoque.supabase.conversao import numero, numero_opcional

COLUNAS = [
    "empresa_id",
    "produto_sku",
    "estoque",
    "reservado",
    "em_transito",
    "faturado_periodo",
    "data_referencia",
    "fonte",
]


@dataclass(frozen=True)
class EstoqueSku:
    """Posição de um SKU, com as três parcelas separadas."""

    sku: str
    empresa_id: int
    fisico: float
    reservado: float
    transito: float
    faturado_periodo: float
    sem_saldo: bool
    data_referencia: str | None = None
    fonte: str | None = None
    reserva_negativa: bool = False

    @property
    def posicao(self) -> float:
        """``IP = físico − reservado + trânsito`` (D4)."""
        return self.fisico - self.reservado + self.transito


def _converter(linha: Mapping[str, Any]) -> EstoqueSku:
    fisico_bruto = numero_opcional(linha.get("estoque"))
    sem_saldo = fisico_bruto is None
    reservado_bruto = numero(linha.get("reservado"))
    reserva_negativa = reservado_bruto < 0
    return EstoqueSku(
        sku=str(linha.get("produto_sku")),
        empresa_id=int(linha.get("empresa_id") or 0),
        fisico=0.0 if fisico_bruto is None else fisico_bruto,
        reservado=0.0 if reserva_negativa else reservado_bruto,
        transito=numero(linha.get("em_transito")),
        faturado_periodo=numero(linha.get("faturado_periodo")),
        sem_saldo=sem_saldo,
        data_referencia=linha.get("data_referencia"),
        fonte=linha.get("fonte"),
        reserva_negativa=reserva_negativa,
    )


class RepositorioEstoque:
    """Acesso somente-leitura a ``estoque_atual``."""

    def __init__(self, cliente: ClienteSupabase, empresa_id: int | None = None) -> None:
        self._cliente = cliente
        self._empresa_id = empresa_id
        self._inconsistencias: list[dict[str, Any]] = []
        self._ultimo_mapa: dict[str, EstoqueSku] | None = None

    @property
    def inconsistencias(self) -> list[dict[str, Any]]:
        """Anomalias encontradas na última carga (formato de ``inconsistencias_importacao``)."""
        return list(self._inconsistencias)

    def mapa(self) -> dict[str, EstoqueSku]:
        """Retorna ``sku -> EstoqueSku`` para toda a base de estoque."""
        filtros = {"empresa_id": self._empresa_id} if self._empresa_id is not None else None
        por_sku: dict[str, EstoqueSku] = {}
        self._inconsistencias = []

        for linha in self._cliente.selecionar_tudo(
            "estoque_atual", colunas=COLUNAS, filtros=filtros, ordem="produto_sku.asc"
        ):
            posicao = _converter(linha)
            if posicao.sku in por_sku:
                raise ValueError(
                    f"SKU {posicao.sku} aparece em mais de uma empresa; "
                    "informe empresa_id ao criar o repositório."
                )
            por_sku[posicao.sku] = posicao
            if posicao.reserva_negativa:
                self._inconsistencias.append(
                    {
                        "fonte": posicao.fonte or "estoque_atual",
                        "tipo": "reservado_negativo",
                        "chave_origem": f"{posicao.empresa_id}:{posicao.sku}",
                        "sku_origem": int(posicao.sku) if posicao.sku.isdigit() else None,
                        "descricao": "Reserva negativa tratada como zero (R10)",
                        "detalhes": {
                            "empresa_id": posicao.empresa_id,
                            "reservado_original": numero(linha.get("reservado")),
                            "estoque": linha.get("estoque"),
                        },
                        "severidade": "aviso",
                    }
                )
        self._ultimo_mapa = por_sku
        return por_sku

    def obter(self, sku: str) -> EstoqueSku | None:
        filtros: dict[str, Any] = {"produto_sku": str(sku)}
        if self._empresa_id is not None:
            filtros["empresa_id"] = self._empresa_id
        linhas = self._cliente.selecionar(
            "estoque_atual", colunas=COLUNAS, filtros=filtros, limite=1
        )
        assert isinstance(linhas, list)
        return _converter(linhas[0]) if linhas else None

    def total_fisico(self) -> float:
        return sum(item.fisico for item in self._dados().values())

    def carimbo_referencia(self) -> str | None:
        """Maior ``data_referencia`` da base (vintage do extrato)."""
        datas = [item.data_referencia for item in self._dados().values() if item.data_referencia]
        return max(datas) if datas else None

    def _dados(self) -> dict[str, EstoqueSku]:
        return self._ultimo_mapa if self._ultimo_mapa is not None else self.mapa()

    @staticmethod
    def fonte_predominante(mapa: Mapping[str, EstoqueSku]) -> str | None:
        contagem: dict[str, int] = {}
        for item in mapa.values():
            if item.fonte:
                contagem[item.fonte] = contagem.get(item.fonte, 0) + 1
        return max(contagem, key=contagem.get) if contagem else None

    @staticmethod
    def descricao(item: EstoqueSku) -> str:
        estado = "sem saldo" if item.sem_saldo else f"{item.fisico:g}"
        return f"SKU {item.sku}: físico {estado}, reservado {item.reservado:g}, posição {item.posicao:g}"
