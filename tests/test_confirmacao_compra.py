"""Testes do fluxo de Confirmação de Compra Sugerida e aba Compras Confirmadas."""
from __future__ import annotations

import sqlite3

from gestao_estoque.api.fachada import Fachada
from gestao_estoque.database.schema import inicializar
from gestao_estoque.domain.models import GiroProduto, NormaTransferencia, PosicaoEstoque, Produto
from gestao_estoque.repositories import giro_repo, norma_repo, posicao_repo, produto_repo


def _conn_com_item_sugerido() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    inicializar(conn)

    # Produto ativo com déficit claro para gerar sugestão automática de compra
    produto_repo.upsert(
        conn,
        Produto(
            codigo="20231",
            descricao="ODD PEDRA PERFUMADA LAVANDA 24X1",
            unidade="CX",
            estoque=5.0,
            disponivel=5.0,
            faturado=300.0,
            dias_estoque=1.0,
            sem_saldo=False,
            status_cadastro="ATIVO",
            peso_unitario=3.0,
            cubagem_unitaria=0.015,
            valor_unitario=42.50,
        ),
    )
    giro_repo.upsert(conn, GiroProduto(codigo="20231", dias_estoque=1.0, venda_media_mes=300.0))
    posicao_repo.upsert(
        conn,
        PosicaoEstoque(
            id=None,
            codigo="20231",
            und="CX",
            rua=1,
            nivel=1,
            posicao=1,
            capacidade=100.0,
            laco=10.0,
            altura=5.0,
            confirmacao_pedido_pallet=0.0,
            estoque_seguranca_manual=200.0,
        ),
    )
    norma_repo.upsert(conn, NormaTransferencia(codigo="20231", norma_personalizada=50.0, usar_personalizada=True))
    conn.commit()
    return conn


def test_confirmar_compra_sugerida_move_para_confirmadas_e_persiste():
    conn = _conn_com_item_sugerido()
    try:
        fachada = Fachada(conn)

        # Estado inicial: 0 confirmadas (aba oculta) e SKU presente em Sugeridos
        det_antes = fachada.detalhe_indicador("volumes_compra", forcar=True)
        assert det_antes["confirmados"]["total"] == 0
        assert det_antes["confirmados"]["linhas"] == []
        codigos_antes = [l[0]["t"] for l in det_antes["linhas"]]
        assert "20231" in codigos_antes

        # Confirma a compra do SKU 20231
        res = fachada.confirmar_compra_sugerida("20231")
        assert res["total_confirmadas"] == 1
        assert res["confirmado"]["codigo"] == "20231"
        assert res["confirmado"]["status"] == "Concluído"

        # Após confirmar: sai de Sugeridos e aparece em Compras Confirmadas com status Concluído
        det_depois = fachada.detalhe_indicador("volumes_compra", forcar=True)
        codigos_depois = [l[0]["t"] for l in det_depois["linhas"]]
        assert "20231" not in codigos_depois

        conf = det_depois["confirmados"]
        assert conf["total"] == 1
        assert len(conf["linhas"]) == 1
        assert conf["linhas"][0][0]["t"] == "20231"
        idx_status = conf["colunas"].index("Status")
        assert conf["linhas"][0][idx_status]["t"] == "Concluído"
        assert conf["linhas"][0][idx_status]["tom"] == "ok"
        assert "Valor estimado (R$)" not in conf["colunas"]
        assert "Valor unit. est. (R$)" not in conf["colunas"]

        # Nova instância da Fachada preserva o histórico confirmado
        fachada2 = Fachada(conn)
        det_reload = fachada2.detalhe_indicador("volumes_compra", forcar=True)
        assert det_reload["confirmados"]["total"] == 1
        assert "20231" not in [l[0]["t"] for l in det_reload["linhas"]]

        # Cancela a compra confirmada: sai de Compras Confirmadas e volta para Sugeridos
        res_cancel = fachada2.cancelar_compra_confirmada("20231")
        assert res_cancel["cancelado"] == "20231"
        assert res_cancel["total_confirmadas"] == 0

        det_final = fachada2.detalhe_indicador("volumes_compra", forcar=True)
        assert det_final["confirmados"]["total"] == 0
        assert "20231" in [l[0]["t"] for l in det_final["linhas"]]
    finally:
        conn.close()
