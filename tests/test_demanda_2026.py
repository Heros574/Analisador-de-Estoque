"""Testes automatizados das novas regras operacionais 2026 (§1 a §16).

Cobre:
1. Regra obrigatória de utilização exclusiva dos dados atuais de 2026 (isolamento do giro antigo).
2. Importação de ``Faturamento 2026.xlsx`` (32.031 linhas), deduplicação exata (85 linhas),
   identificação de operações triangulares (61.303 volumes no trimestre), preservação integral
   para auditoria e validação contra os números de referência (§14):
   - 32.031 registros de faturamento
   - 976 SKUs cadastrados em ``Cadastro Produtos.xlsx``
   - 154 produtos ativos com venda no trimestre (01/08/2026 a 31/10/2026)
   - 91.487 volumes operacionais vendidos no trimestre após deduplicação
   - R$ 12.947.557,41 (~R$ 12,95 milhões) de faturamento operacional no trimestre
3. Nova classificação ABC dupla e independente (Volume como padrão e Valor como seletor)
   com limites 80%/95% e conferência direta com ``Curva A.B.C.xlsx``.
4. Estatística diária no trimestre de 92 dias: média diária, desvio padrão diário (incluindo
   dias sem venda), dias sem venda e indicadores de demanda intermitente.
5. Parâmetros estatísticos de reposição: Lead time L=3 dias, NS=95% (z=1,645),
   ES = z*sigma*sqrt(L), ROP = d_bar*L + ES, S = d_bar*(L+R) + ES e Q = max(0, S - IP).
6. Distinção obrigatória entre Estoque Zero, Sem Saldo Informado e Estoque/Reserva Negativa.
7. Tratamento de produtos sem posição cadastrada, inativos, em racionalização e de exportação.
8. Seletor dinâmico entre Volume e Valor na Fachada/UI sem alterar indicadores físicos.
9. Migração aditiva do banco SQLite (v4 -> v5) preservando dados históricos e manuais.
"""
from __future__ import annotations

import math
from pathlib import Path
import sqlite3

import openpyxl
import pytest

from gestao_estoque import config
from gestao_estoque.api.fachada import Fachada
from gestao_estoque.database import schema
from gestao_estoque.domain import rules as R
from gestao_estoque.domain.models import GiroProduto, NormaTransferencia, PosicaoEstoque, Produto
from gestao_estoque.repositories import (
    faturamento_repo, giro_repo, norma_repo, posicao_repo, produto_repo,
)
from gestao_estoque.services import bootstrap, estoque_service, import_service


SAMPLES_DIR = Path(__file__).resolve().parents[1] / "data" / "samples"
PATH_FATURAMENTO_2026 = SAMPLES_DIR / config.FATURAMENTO_2026_NOME
PATH_CADASTRO_2026 = SAMPLES_DIR / config.CADASTRO_PRODUTOS_2026_NOME
PATH_CURVA_ABC_2026 = SAMPLES_DIR / config.CURVA_ABC_2026_NOME


@pytest.fixture(scope="module")
def banco_2026_path(tmp_path_factory) -> Path:
    """Cria um banco SQLite completo com a planilha base + Cadastro 2026 + Faturamento 2026."""
    pasta = tmp_path_factory.mktemp("golden_2026")
    db_file = pasta / "estoque_2026.db"
    conn = sqlite3.connect(str(db_file))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    schema.inicializar(conn)

    # 1. Carrega posições/normas/saldos iniciais da planilha base
    excel_base = SAMPLES_DIR / config.EXCEL_PADRAO_NOMES[0]
    prev_base = import_service.analisar(str(excel_base), conn)
    assert prev_base.valido
    import_service.aplicar(prev_base, conn, estrategia="atualizar")

    # 2. Carrega Cadastro Produtos 2026 e Faturamento 2026
    res_2026 = bootstrap.carregar_bases_2026(conn, estrategia="preservar_manual")
    assert res_2026["cadastro"] is not None
    assert res_2026["faturamento"] is not None
    conn.close()
    return db_file


@pytest.fixture
def conn_2026(banco_2026_path, tmp_path):
    """Conexão isolada (cópia por teste) com os dados de 2026."""
    import shutil
    destino = tmp_path / "teste_2026.db"
    shutil.copy2(banco_2026_path, destino)
    conn = sqlite3.connect(str(destino))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    yield conn
    conn.close()


# ---------------------------------------------------------------------------
# 1. Validação dos números de referência da análise (§14) e Curva A.B.C.xlsx
# ---------------------------------------------------------------------------

def test_numeros_referencia_2026_faturamento_e_cadastro(conn_2026):
    aud = faturamento_repo.resumo_auditoria(conn_2026)
    assert aud["ativo"] is True
    assert aud["ano_operacional"] == 2026
    assert aud["periodo_inicio"] == "2026-08-01"
    assert aud["periodo_fim"] == "2026-10-31"
    assert aud["dias_considerados"] == 92

    # 32.031 registros brutos preservados para auditoria
    assert aud["total_registros_faturamento"] == 32031
    # 85 duplicidades exatas identificadas e isoladas
    assert aud["duplicidades_exatas"] == 85
    # 61.303 volumes triangulares no trimestre isolados
    assert aud["triangulares_trimestre_linhas"] == 607
    assert math.isclose(float(aud["triangulares_trimestre_volumes"]), 61303.0, abs_tol=1e-6)
    # 91.487 volumes vendidos no trimestre após deduplicação e sem triangulares
    assert math.isclose(float(aud["volumes_operacionais_trimestre"]), 91487.0, abs_tol=1e-6)
    # ~R$ 12,95 milhões (exatos R$ 12.947.557,41) de faturamento operacional no trimestre
    assert math.isclose(float(aud["valor_operacional_trimestre"]), 12947557.41, abs_tol=0.05)
    # 160 SKUs totais com venda no trimestre, sendo 154 ATIVOS no Cadastro Produtos.xlsx
    assert aud["skus_com_venda_trimestre"] == 160
    assert aud["skus_ativos_com_venda_trimestre"] == 154


def test_cadastro_produtos_976_skus_e_status(conexao_vazia):
    prev = import_service.analisar(str(PATH_CADASTRO_2026), conexao_vazia)
    assert prev.valido
    assert prev.origem == "CadastroProdutos"
    assert prev.total_produtos == 976
    res = import_service.aplicar(prev, conexao_vazia, estrategia="atualizar")
    assert res["novos"] == 976
    assert produto_repo.contar(conexao_vazia) == 976

    # Verifica distribuição de status do Cadastro Produtos.xlsx
    rows = conexao_vazia.execute(
        "SELECT status_cadastro, COUNT(*) AS n FROM produtos GROUP BY status_cadastro"
    ).fetchall()
    por_status = {r["status_cadastro"]: r["n"] for r in rows}
    assert por_status["ATIVO"] == 236
    assert por_status["INATIVO"] == 569
    assert por_status["EXPORTAÇÃO"] == 166
    assert por_status["RACIONALIZAÇÃO"] == 5


def test_conferencia_curva_abc_valor_com_planilha_oficial(conn_2026):
    """Confere a classificação ABC por Valor contra a planilha ``Curva A.B.C.xlsx``."""
    wb = openpyxl.load_workbook(str(PATH_CURVA_ABC_2026), data_only=True, read_only=True)
    ws = wb["CURVA ABC"]
    linhas_planilha = list(ws.iter_rows(values_only=True))
    wb.close()

    # No resumo da planilha Curva A.B.C.xlsx (células I1:K3): A=43, B=33, C=84 (dos 160 com venda)
    itens_valor = estoque_service.listar_curva_abc(conn_2026, criterio="valor", incluir_sem_venda=False)
    assert len(itens_valor) == 160
    contagem_val = {"A": 0, "B": 0, "C": 0}
    for it in itens_valor:
        contagem_val[it.classificacao] += 1
    assert contagem_val == {"A": 43, "B": 33, "C": 84}

    # Confere que a lista de SKUs de Classe A (43 itens) e Classe B (33 itens) bate com Curva A.B.C.xlsx
    skus_a_plan = set()
    skus_b_plan = set()
    for row in linhas_planilha[3:]:
        if row[0] is None:
            continue
        cod = str(int(row[0])) if isinstance(row[0], (int, float)) else str(row[0] or "").strip()
        cls_plan = str(row[6] or "").strip()
        if cls_plan == "A":
            skus_a_plan.add(cod)
        elif cls_plan == "B":
            skus_b_plan.add(cod)
    skus_a_sis = {it.codigo for it in itens_valor if it.classe_abc_valor == "A"}
    skus_b_sis = {it.codigo for it in itens_valor if it.classe_abc_valor == "B"}
    assert skus_a_sis == skus_a_plan
    assert skus_b_sis == skus_b_plan

    # Confere ABC por Volume (critério padrão operacional): A=44, B=36, C=80
    itens_volume = estoque_service.listar_curva_abc(conn_2026, criterio="volume", incluir_sem_venda=False)
    assert len(itens_volume) == 160
    contagem_vol = {"A": 0, "B": 0, "C": 0}
    for it in itens_volume:
        contagem_vol[it.classificacao] += 1
    assert contagem_vol == {"A": 44, "B": 36, "C": 80}


# ---------------------------------------------------------------------------
# 2. Exclusividade dos dados de 2026 (isolamento do histórico antigo de giro)
# ---------------------------------------------------------------------------

def test_isolamento_total_do_giro_antigo_quando_2026_ativo(conn_2026):
    """Altera drasticamente os 286 registros da tabela antiga ``giro`` e verifica que
    NENHUM indicador operacional de 2026 (demanda, ABC, ES, sigma, ROP, Q) é alterado."""
    ind_antes = estoque_service.indicadores_dashboard(conn_2026)
    rep_antes = {l.codigo: l for l in estoque_service.calcular_reposicao(conn_2026)}
    abc_antes = estoque_service.classificacao_abc_por_produto(conn_2026)

    # Preserva que os registros históricos continuam no banco (auditoria), mas injeta valores extremos
    n_giro_historico = conn_2026.execute("SELECT COUNT(*) FROM giro").fetchone()[0]
    assert n_giro_historico == 286
    conn_2026.execute("UPDATE giro SET venda_media_mes = 9999999.0, dias_estoque = 999.0")
    conn_2026.commit()

    ind_depois = estoque_service.indicadores_dashboard(conn_2026)
    rep_depois = {l.codigo: l for l in estoque_service.calcular_reposicao(conn_2026)}
    abc_depois = estoque_service.classificacao_abc_por_produto(conn_2026)

    assert math.isclose(ind_antes.total_venda_mes, ind_depois.total_venda_mes, abs_tol=1e-9)
    assert math.isclose(ind_antes.volumes_compra, ind_depois.volumes_compra, abs_tol=1e-9)
    assert abc_antes == abc_depois

    for cod, l1 in rep_antes.items():
        l2 = rep_depois[cod]
        assert math.isclose(l1.demanda_media_diaria, l2.demanda_media_diaria, abs_tol=1e-9)
        assert math.isclose(l1.desvio_padrao_diario, l2.desvio_padrao_diario, abs_tol=1e-9)
        assert math.isclose(l1.estoque_seguranca, l2.estoque_seguranca, abs_tol=1e-9)
        assert math.isclose(l1.ponto_ressuprimento, l2.ponto_ressuprimento, abs_tol=1e-9)
        assert math.isclose(l1.sugestao_volumes, l2.sugestao_volumes, abs_tol=1e-9)


# ---------------------------------------------------------------------------
# 3. Cálculos estatísticos: média diária, desvio padrão c/ dias zero, intermitência, ES, ROP, Q
# ---------------------------------------------------------------------------

def test_formulas_estatisticas_puras_em_rules():
    # Período de 92 dias: 2 dias com venda de 46 unidades cada -> total = 92, média = 1.0/dia
    vendas = [46.0, 46.0]
    media = R.demanda_media_diaria(sum(vendas), dias_considerados=92)
    assert math.isclose(media, 1.0, abs_tol=1e-9)

    # Desvio padrão populacional incluindo os 90 dias com zero venda:
    # soma((46-1)^2 * 2 + (0-1)^2 * 90) = 2*2025 + 90*1 = 4140 -> sqrt(4140/92) = sqrt(45)
    sigma = R.desvio_padrao_diario(vendas, dias_considerados=92, populacional=True)
    assert math.isclose(sigma, math.sqrt(45.0), abs_tol=1e-9)

    # Intermitência: 2 dias com venda em 92 -> 90 dias sem venda, ADI = 46.0 -> intermitente = True
    dias_sem, adi, cv, intermitente = R.indicadores_intermitencia(
        dias_com_venda=2, dias_considerados=92, media_diaria=media, sigma_diario=sigma
    )
    assert dias_sem == 90
    assert math.isclose(adi, 46.0, abs_tol=1e-9)
    assert intermitente is True

    # Estoque de segurança para L=3 dias e NS=95% (z=1.645): ES = 1.645 * sigma * sqrt(3)
    es = R.estoque_seguranca_estatistico(sigma, lead_time_dias=3.0, z=1.645)
    assert math.isclose(es, 1.645 * math.sqrt(45.0) * math.sqrt(3.0), abs_tol=1e-9)

    # ROP = d_bar * L + ES = 1.0 * 3 + ES
    rop = R.ponto_ressuprimento(media, lead_time_dias=3.0, estoque_seg=es)
    assert math.isclose(rop, 3.0 + es, abs_tol=1e-9)

    # Estoque-alvo S = d_bar * (L + R) + ES = 1.0 * (3 + 7) + ES = 10.0 + ES
    s_alvo = R.estoque_alvo_operacional(media, lead_time_dias=3.0, periodo_revisao_dias=7.0, estoque_seg=es)
    assert math.isclose(s_alvo, 10.0 + es, abs_tol=1e-9)

    # Se IP = 5.0 (abaixo do ROP), Q = S - IP
    q_nec = R.quantidade_reposicao_necessaria(estoque_alvo=s_alvo, posicao_estoque=5.0, rop=rop)
    assert math.isclose(q_nec, s_alvo - 5.0, abs_tol=1e-9)

    # Se IP = 100.0 (acima do ROP), Q = 0.0
    assert R.quantidade_reposicao_necessaria(estoque_alvo=s_alvo, posicao_estoque=100.0, rop=rop) == 0.0


# ---------------------------------------------------------------------------
# 4. Estoque Zero vs Sem Saldo vs Estoque Negativo e Produtos Especiais
# ---------------------------------------------------------------------------

def test_distincao_estoque_zero_sem_saldo_e_negativo(conn_2026):
    # 1) Simula o caso do relatório Sankhya (SKU 90220 com reserva negativa: estoque=1, reservado=-620, disponivel=-619)
    conn_2026.execute(
        "UPDATE produtos SET estoque=1.0, reservado=-620.0, disponivel=-619.0, sem_saldo=0 WHERE codigo='90220'"
    )
    conn_2026.commit()
    linhas = {l.codigo: l for l in estoque_service.calcular_reposicao(conn_2026)}

    l_90220 = linhas["90220"]
    assert l_90220.estado_estoque == "negativo"
    assert any("negativa" in a.lower() for a in l_90220.alertas)

    # 2) Produto com disponibilidade negativa (ex.: reservado > estoque: estoque=7, reservado=12, disponivel=-5)
    conn_2026.execute(
        "UPDATE produtos SET estoque=7.0, reservado=12.0, disponivel=-5.0, sem_saldo=0 WHERE codigo='33521'"
    )
    conn_2026.commit()
    linhas = {l.codigo: l for l in estoque_service.calcular_reposicao(conn_2026)}
    l_neg = linhas["33521"]
    assert l_neg.estoque_virtual == -5.0
    assert l_neg.estado_estoque == "negativo"
    assert "Disponibilidade negativa" in l_neg.alertas

    # 3) Produto com Estoque Zero explícito e demanda ativa
    # Vamos configurar um SKU ativo posicionado (ex.: 33521) com estoque=0, disponivel=0, sem_saldo=False
    conn_2026.execute(
        "UPDATE produtos SET estoque=0, reservado=0, disponivel=0, sem_saldo=0 WHERE codigo='33521'"
    )
    conn_2026.commit()
    linhas_pos = {l.codigo: l for l in estoque_service.calcular_reposicao(conn_2026)}

    # 33521 tem estoque zero explícito -> participa da ruptura/ROP e gera recomendação de transferência!
    l_zero = linhas_pos["33521"]
    assert l_zero.sem_saldo is False
    assert l_zero.estado_estoque == "zero"
    assert l_zero.demanda_media_diaria > 0
    assert l_zero.necessidade_reposicao_volumes > 0
    assert l_zero.sugestao_volumes > 0
    assert any("Estoque zero" in a for a in l_zero.alertas)

    # 4) Agora marca o mesmo SKU ativo com venda (33521) como "sem_saldo = 1" (dado ausente)
    conn_2026.execute(
        "UPDATE produtos SET estoque=0, reservado=0, disponivel=0, sem_saldo=1 WHERE codigo='33521'"
    )
    conn_2026.commit()
    linhas_pos2 = {l.codigo: l for l in estoque_service.calcular_reposicao(conn_2026)}

    # Sem saldo informado (dado ausente) -> participa da demanda e ABC, mas NÃO gera transferência!
    l_sem_saldo = linhas_pos2["33521"]
    assert l_sem_saldo.sem_saldo is True
    assert l_sem_saldo.estado_estoque == "sem_saldo"
    assert l_sem_saldo.demanda_media_diaria > 0
    assert l_sem_saldo.elegivel_transferencia is False
    assert l_sem_saldo.sugestao_pallet == 0.0
    assert l_sem_saldo.sugestao_volumes == 0.0
    assert any("Sem saldo informado" in a for a in l_sem_saldo.alertas)


def test_produtos_sem_posicao_inativos_racionalizacao_e_exportacao(conn_2026):
    linhas = {l.codigo: l for l in estoque_service.calcular_reposicao(conn_2026)}

    # 1) Dos 154 SKUs ativos com venda no trimestre, 80 não possuem posição em `posicoes`.
    # Todos devem estar presentes no cálculo de reposição, com alerta "Sem localização"
    # e sugestao_volumes == 0.0 (bloqueados de transferência enquanto sem posição).
    ativos_sem_pos_com_venda = [
        l for l in linhas.values()
        if l.status_cadastro == "ATIVO" and l.qtd_vendida_trimestre > 0 and not l.possui_localizacao
    ]
    assert len(ativos_sem_pos_com_venda) == 80
    for l in ativos_sem_pos_com_venda:
        assert l.fora_das_contas is False
        assert l.elegivel_transferencia is False
        assert l.sugestao_pallet == 0.0
        assert l.sugestao_volumes == 0.0
        assert "Sem localização" in l.alertas

    # 2) Produtos INATIVOS com venda histórica em 2026 (ex.: 40024, 33454, 32891)
    for sku_inativo in ("40024", "33454", "32891"):
        l_in = linhas[sku_inativo]
        assert l_in.status_cadastro == "INATIVO"
        assert l_in.qtd_vendida_trimestre > 0
        assert l_in.elegivel_transferencia is False
        assert l_in.sugestao_pallet == 0.0
        assert l_in.sugestao_volumes == 0.0
        assert any("inativo" in a.lower() for a in l_in.alertas)

    # 3) Produtos em RACIONALIZAÇÃO com venda em 2026 (ex.: 39991, 36110, 39990)
    for sku_rac in ("39991", "36110", "39990"):
        l_rac = linhas[sku_rac]
        assert l_rac.status_cadastro == "RACIONALIZAÇÃO"
        assert l_rac.qtd_vendida_trimestre > 0
        assert l_rac.elegivel_transferencia is False
        assert l_rac.sugestao_pallet == 0.0
        assert l_rac.sugestao_volumes == 0.0
        assert any("racionalização" in a.lower() for a in l_rac.alertas)

    # 4) Produtos de EXPORTAÇÃO (166 SKUs): ficam fora das contas domésticas e não geram transferência
    exportacao = [l for l in linhas.values() if l.status_cadastro == "EXPORTAÇÃO"]
    assert len(exportacao) == 166
    for l_exp in exportacao:
        assert l_exp.fora_das_contas is True
        assert l_exp.elegivel_transferencia is False
        assert l_exp.sugestao_volumes == 0.0


# ---------------------------------------------------------------------------
# 5. Seletor ABC (Volume vs Valor) e preservação dos indicadores físicos (§5)
# ---------------------------------------------------------------------------

def test_seletor_abc_volume_vs_valor_nao_altera_indicadores_fisicos(conn_2026):
    f = Fachada(conn_2026)

    # Padrão deve ser Volume
    painel_vol = f.painel()
    assert painel_vol["criterio_abc"] == "volume"
    assert painel_vol["abc"] == {"A": 44, "B": 36, "C": 80}

    ind_vol = {i["chave"]: i for i in painel_vol["indicadores"]}

    # Alterna para Valor
    res_sel = f.definir_criterio_abc("valor")
    assert res_sel["criterio_abc"] == "valor"
    painel_val = f.painel()
    assert painel_val["criterio_abc"] == "valor"
    assert painel_val["abc"] == {"A": 43, "B": 33, "C": 84}

    ind_val = {i["chave"]: i for i in painel_val["indicadores"]}

    # Indicadores físicos NÃO podem sofrer qualquer alteração ao trocar Volume <-> Valor
    for chave_fisica in ("ocupacao", "ocupacao_projetada", "pallets_ocupados",
                         "pallets_disponiveis", "ocupacao_fisica"):
        assert ind_vol[chave_fisica]["valor"] == ind_val[chave_fisica]["valor"], chave_fisica

    # Indicador de vendas reflete a mudança (un./mês vs R$/mês)
    assert ind_vol["venda"]["unidade"] == "un./mês"
    assert ind_val["venda"]["unidade"] == "R$/mês"
    assert ind_vol["venda"]["valor"] != ind_val["venda"]["valor"]


# ---------------------------------------------------------------------------
# 6. Migração de banco de dados (v4 -> v5) sem perda de dados
# ---------------------------------------------------------------------------

def test_migracao_schema_v4_para_v5_preserva_dados_e_campos_manuais(tmp_path):
    db_file = tmp_path / "legado_v4.db"
    conn = sqlite3.connect(str(db_file))
    conn.row_factory = sqlite3.Row
    # Cria tabela produtos no formato v4 (sem as colunas de 2026)
    conn.executescript(
        """
        CREATE TABLE config (chave TEXT PRIMARY KEY, valor TEXT);
        CREATE TABLE produtos (
            codigo TEXT PRIMARY KEY,
            descricao TEXT DEFAULT '',
            unidade TEXT DEFAULT '',
            empresa TEXT DEFAULT '',
            estoque REAL DEFAULT 0,
            reservado_oc REAL DEFAULT 0,
            reservado REAL DEFAULT 0,
            produzir REAL DEFAULT 0,
            disponivel REAL DEFAULT 0,
            faturado REAL DEFAULT 0,
            estoque_fabalmgal REAL DEFAULT 0,
            reservfabalmgal REAL DEFAULT 0,
            carteira REAL DEFAULT 0,
            valor_unitario REAL,
            cubagem_unitaria REAL,
            dias_estoque REAL DEFAULT 0,
            manual_fields TEXT DEFAULT '',
            origem TEXT DEFAULT 'Excel',
            atualizado_em TEXT DEFAULT '',
            sem_saldo INTEGER DEFAULT 0
        );
        CREATE TABLE posicoes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            codigo TEXT NOT NULL,
            und TEXT DEFAULT '',
            rua INTEGER,
            nivel INTEGER,
            posicao INTEGER,
            capacidade REAL DEFAULT 0,
            laco REAL DEFAULT 0,
            altura REAL DEFAULT 0,
            uso_por_pallet REAL DEFAULT 4,
            confirmacao_pedido_pallet REAL DEFAULT 0,
            estoque_seguranca_manual REAL,
            observacao TEXT DEFAULT ''
        );
        CREATE TABLE historico_importacoes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            data TEXT NOT NULL,
            arquivo TEXT,
            novos INTEGER DEFAULT 0,
            atualizados INTEGER DEFAULT 0,
            ignorados INTEGER DEFAULT 0,
            invalidos INTEGER DEFAULT 0,
            resumo TEXT,
            data_emissao TEXT
        );
        INSERT INTO produtos (codigo, descricao, estoque, disponivel, manual_fields)
        VALUES ('10011', 'PRODUTO MANUAL PRESERVADO', 777.0, 700.0, 'descricao,estoque');
        PRAGMA user_version = 4;
        """
    )
    conn.commit()

    # Executa inicialização/migração para v5
    schema.inicializar(conn)
    versao = conn.execute("PRAGMA user_version").fetchone()[0]
    assert versao == schema.SCHEMA_VERSAO == 5

    # Verifica que o produto e seus campos manuais foram preservados intactos
    p = produto_repo.obter(conn, "10011")
    assert p is not None
    assert p.descricao == "PRODUTO MANUAL PRESERVADO"
    assert p.estoque == 777.0
    assert p.marcado_manual("descricao")
    assert p.marcado_manual("estoque")
    assert p.status_cadastro == "ATIVO"
    conn.close()
