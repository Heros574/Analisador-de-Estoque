"""Escrita no Supabase exclusivamente via RPC SECURITY DEFINER (R5).

Nenhuma escrita direta (INSERT/UPDATE/DELETE) é feita pelo cliente; tudo
passa por estas funções, que rodam no servidor com privilégios elevados.
"""
from __future__ import annotations

from gestao_estoque.supabase import ClienteSupabase


class RepositorioEscrita:
    def __init__(self, cliente: ClienteSupabase):
        self.cliente = cliente

    def salvar_produto(
        self,
        *,
        sku: int,
        descricao: str,
        unidade: str = "",
        status: str = "ATIVO",
        tipo: str = "",
        terceirizado: bool = False,
        pecas: float = 0.0,
        cubagem: float | None = None,
        peso: float | None = None,
        palete: float | None = None,
        empresa_id: int = 13,
        grupo_produto_id: int | None = None,
    ) -> None:
        self.cliente.rpc("rpc_salvar_produto", {
            "p_sku": sku,
            "p_descricao": descricao,
            "p_unidade": unidade,
            "p_status": status,
            "p_tipo": tipo,
            "p_terceirizado": terceirizado,
            "p_pecas": pecas,
            "p_cubagem": cubagem,
            "p_peso": peso,
            "p_palete": palete,
            "p_empresa_id": empresa_id,
            "p_grupo_produto_id": grupo_produto_id,
        })

    def salvar_posicao(
        self,
        *,
        sku: int,
        rua: int,
        nivel: int,
        posicao: int,
        capacidade: float,
        und: str = "",
        confirmacao: float = 0.0,
        es_manual: float | None = None,
        laco: float = 0.0,
        altura: float = 0.0,
        norma_transferencia: float | None = None,
        usar_personalizada: bool = False,
        uso_por_pallet: float = 4.0,
    ) -> None:
        self.cliente.rpc("rpc_salvar_posicao", {
            "p_sku": sku,
            "p_rua": rua,
            "p_nivel": nivel,
            "p_posicao": posicao,
            "p_capacidade": capacidade,
            "p_und": und,
            "p_confirmacao": confirmacao,
            "p_es_manual": es_manual,
            "p_laco": laco,
            "p_altura": altura,
            "p_norma_transferencia": norma_transferencia,
            "p_usar_personalizada": usar_personalizada,
            "p_uso_por_pallet": uso_por_pallet,
        })

    def definir_criterio_abc(self, valor: str) -> None:
        self.cliente.rpc("rpc_definir_criterio_abc", {"p_valor": valor})

    def obter_criterio_abc(self) -> str:
        res = self.cliente.rpc("rpc_obter_criterio_abc", {})
        if isinstance(res, str):
            return res
        if isinstance(res, list) and res:
            return str(res[0])
        if isinstance(res, dict):
            for v in res.values():
                return str(v)
        return "volume"

    def importar_faturamento_lote(self, linhas: list[dict]) -> int:
        return int(self.cliente.rpc("rpc_importar_faturamento_lote", {"p_linhas": linhas}) or 0)

    def importar_estoque_lote(self, linhas: list[dict]) -> int:
        return int(self.cliente.rpc("rpc_importar_estoque_lote", {"p_linhas": linhas}) or 0)

    def registrar_inconsistencia(self, sku: int | None, tipo: str, detalhe: str) -> None:
        self.cliente.rpc("rpc_registrar_inconsistencia", {
            "p_sku": sku,
            "p_tipo": tipo,
            "p_detalhe": detalhe,
        })

    def importar_execucao(self, payload: dict) -> dict:
        res = self.cliente.rpc("rpc_importar_execucao", payload, timeout=120.0)
        if isinstance(res, list) and res:
            res = res[0]
        if isinstance(res, dict):
            if res.get("ok") is False:
                raise ValueError(res.get("erro") or "Falha na importacao.")
            return res
        return {"ok": True, "raw": res}
