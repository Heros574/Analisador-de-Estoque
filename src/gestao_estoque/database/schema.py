"""Esquema do banco e migrações controladas por ``user_version``."""
from __future__ import annotations

import sqlite3
from typing import Optional

from gestao_estoque.database.connection import connect, transacao

SCHEMA_VERSAO = 5

DDL = """
CREATE TABLE IF NOT EXISTS config (
    chave TEXT PRIMARY KEY,
    valor TEXT
);

CREATE TABLE IF NOT EXISTS produtos (
    codigo            TEXT PRIMARY KEY,
    descricao         TEXT DEFAULT '',
    unidade           TEXT DEFAULT '',
    empresa           TEXT DEFAULT '',
    estoque           REAL DEFAULT 0,
    reservado_oc      REAL DEFAULT 0,
    reservado         REAL DEFAULT 0,
    produzir          REAL DEFAULT 0,
    disponivel        REAL DEFAULT 0,
    faturado          REAL DEFAULT 0,
    estoque_fabalmgal REAL DEFAULT 0,
    reservfabalmgal   REAL DEFAULT 0,
    carteira          REAL DEFAULT 0,
    valor_unitario    REAL,
    cubagem_unitaria  REAL,
    dias_estoque      REAL DEFAULT 0,
    manual_fields     TEXT DEFAULT '',
    origem            TEXT DEFAULT 'Excel',
    atualizado_em     TEXT DEFAULT '',
    -- 1 = veio do ERP/planilha sem saldo no galpão (célula de estoque vazia)
    sem_saldo         INTEGER DEFAULT 0,
    -- Campos cadastrais 2026 (Cadastro Produtos.xlsx) e parâmetros por SKU
    status_cadastro   TEXT DEFAULT 'ATIVO',
    fabrica           TEXT DEFAULT '',
    tipo_produto      TEXT DEFAULT '',
    tercerizado       TEXT DEFAULT '',
    pecas_por_unidade REAL DEFAULT 0,
    pacote            REAL DEFAULT 0,
    peso_unitario     REAL,
    palete_cadastro   REAL,
    grupo_produto     TEXT DEFAULT '',
    lead_time_dias    REAL
);
CREATE INDEX IF NOT EXISTS idx_produtos_descricao ON produtos(descricao);

CREATE TABLE IF NOT EXISTS posicoes (
    id                        INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo                    TEXT NOT NULL,
    und                       TEXT DEFAULT '',
    rua                       INTEGER,
    nivel                     INTEGER,
    posicao                   INTEGER,
    capacidade                REAL DEFAULT 0,
    laco                      REAL DEFAULT 0,
    altura                    REAL DEFAULT 0,
    uso_por_pallet            REAL DEFAULT 4,
    confirmacao_pedido_pallet REAL DEFAULT 0,
    estoque_seguranca_manual  REAL,
    observacao                TEXT DEFAULT '',
    UNIQUE(codigo, posicao),
    FOREIGN KEY(codigo) REFERENCES produtos(codigo) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_posicoes_posicao ON posicoes(posicao);
CREATE INDEX IF NOT EXISTS idx_posicoes_codigo ON posicoes(codigo);

CREATE TABLE IF NOT EXISTS normas (
    codigo              TEXT PRIMARY KEY,
    norma_personalizada REAL,
    usar_personalizada  INTEGER DEFAULT 0,
    FOREIGN KEY(codigo) REFERENCES produtos(codigo) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS giro (
    codigo          TEXT PRIMARY KEY,
    dias_estoque    REAL DEFAULT 0,
    venda_media_mes REAL DEFAULT 0,
    FOREIGN KEY(codigo) REFERENCES produtos(codigo) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS carteira (
    codigo   TEXT PRIMARY KEY,
    descricao TEXT DEFAULT '',
    valor    REAL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS faturamento_registros (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    linha_planilha        INTEGER,
    mes_rotulo            TEXT DEFAULT '',
    ano                   INTEGER NOT NULL,
    mes                   INTEGER NOT NULL,
    data_faturamento      TEXT NOT NULL,
    empresa_cod           TEXT DEFAULT '',
    empresa_nome          TEXT DEFAULT '',
    nro_unico             TEXT DEFAULT '',
    nro_nota              TEXT DEFAULT '',
    codigo_parceiro       TEXT DEFAULT '',
    parceiro              TEXT DEFAULT '',
    codigo_top            TEXT DEFAULT '',
    tipo_operacao         TEXT DEFAULT '',
    ordem_carga           TEXT DEFAULT '',
    codigo_grupo          TEXT DEFAULT '',
    grupo                 TEXT DEFAULT '',
    sequencia             INTEGER,
    codigo_produto        TEXT NOT NULL,
    descricao_produto     TEXT DEFAULT '',
    unidade_volume        TEXT DEFAULT '',
    quantidade            REAL DEFAULT 0,
    valor_total_c_imposto REAL DEFAULT 0,
    valor_ipi             REAL DEFAULT 0,
    valor_icms            REAL DEFAULT 0,
    valor_st              REAL DEFAULT 0,
    valor_total_s_imposto REAL DEFAULT 0,
    triangular            INTEGER NOT NULL DEFAULT 0,
    duplicado             INTEGER NOT NULL DEFAULT 0,
    periodo_valido_2026   INTEGER NOT NULL DEFAULT 1,
    arquivo_origem        TEXT DEFAULT '',
    importado_em          TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_fat_cod_data
    ON faturamento_registros(codigo_produto, data_faturamento);
CREATE INDEX IF NOT EXISTS idx_fat_operacional
    ON faturamento_registros(ano, duplicado, triangular, data_faturamento);

CREATE TABLE IF NOT EXISTS demanda_2026 (
    codigo                TEXT PRIMARY KEY,
    qtd_anual             REAL DEFAULT 0,
    valor_anual           REAL DEFAULT 0,
    qtd_trimestre         REAL DEFAULT 0,
    valor_trimestre       REAL DEFAULT 0,
    venda_media_mes_qtd   REAL DEFAULT 0,
    venda_media_mes_valor REAL DEFAULT 0,
    demanda_media_diaria  REAL DEFAULT 0,
    desvio_padrao_diario  REAL DEFAULT 0,
    dias_considerados     INTEGER DEFAULT 92,
    dias_com_venda        INTEGER DEFAULT 0,
    dias_sem_venda        INTEGER DEFAULT 92,
    adi                   REAL DEFAULT 0,
    cv_diario             REAL DEFAULT 0,
    demanda_intermitente  INTEGER DEFAULT 0,
    pct_volume            REAL DEFAULT 0,
    acum_volume           REAL DEFAULT 0,
    classe_abc_volume     TEXT DEFAULT 'C',
    ranking_volume        INTEGER DEFAULT 0,
    pct_valor             REAL DEFAULT 0,
    acum_valor            REAL DEFAULT 0,
    classe_abc_valor      TEXT DEFAULT 'C',
    ranking_valor         INTEGER DEFAULT 0,
    atualizado_em         TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS historico_importacoes (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    data           TEXT NOT NULL,
    arquivo        TEXT,
    novos          INTEGER DEFAULT 0,
    atualizados    INTEGER DEFAULT 0,
    ignorados      INTEGER DEFAULT 0,
    invalidos      INTEGER DEFAULT 0,
    resumo         TEXT,
    -- data/hora de emissao do extrato importado (vintage); vazio p/ planilha
    data_emissao   TEXT
);

CREATE TABLE IF NOT EXISTS historico_reposicoes (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    data               TEXT NOT NULL,
    codigo             TEXT,
    descricao          TEXT,
    quantidade_pallet  REAL DEFAULT 0,
    quantidade_volumes REAL DEFAULT 0,
    cubagem_m3         REAL DEFAULT 0,
    valor              REAL DEFAULT 0,
    usuario            TEXT
);

CREATE TABLE IF NOT EXISTS log_operacoes (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    data     TEXT NOT NULL,
    nivel    TEXT,
    mensagem TEXT,
    detalhe  TEXT
);
"""


def inicializar(conn: Optional[sqlite3.Connection] = None) -> sqlite3.Connection:
    """Cria/atualiza o esquema. Retorna a conexão utilizada."""
    own = conn is None
    conn = conn or connect()
    with transacao(conn):
        conn.executescript(DDL)
    _migrar(conn)
    if own:
        return conn
    return conn


def _migrar(conn: sqlite3.Connection) -> None:
    versao = conn.execute("PRAGMA user_version").fetchone()[0]
    with transacao(conn):
        if versao < 2:
            cols = [r[1] for r in conn.execute("PRAGMA table_info(posicoes)").fetchall()]
            if "estoque_seguranca_manual" not in cols:
                conn.execute("ALTER TABLE posicoes ADD COLUMN estoque_seguranca_manual REAL")
        if versao < 3:
            cols = [r[1] for r in conn.execute("PRAGMA table_info(produtos)").fetchall()]
            if "sem_saldo" not in cols:
                conn.execute(
                    "ALTER TABLE produtos ADD COLUMN sem_saldo INTEGER NOT NULL DEFAULT 0")
        if versao < 4:
            cols = [r[1] for r in conn.execute(
                "PRAGMA table_info(historico_importacoes)").fetchall()]
            if "data_emissao" not in cols:
                conn.execute(
                    "ALTER TABLE historico_importacoes ADD COLUMN data_emissao TEXT")
        if versao < 5:
            cols = [r[1] for r in conn.execute("PRAGMA table_info(produtos)").fetchall()]
            novas_colunas_produtos = [
                ("status_cadastro", "TEXT DEFAULT 'ATIVO'"),
                ("fabrica", "TEXT DEFAULT ''"),
                ("tipo_produto", "TEXT DEFAULT ''"),
                ("tercerizado", "TEXT DEFAULT ''"),
                ("pecas_por_unidade", "REAL DEFAULT 0"),
                ("pacote", "REAL DEFAULT 0"),
                ("peso_unitario", "REAL"),
                ("palete_cadastro", "REAL"),
                ("grupo_produto", "TEXT DEFAULT ''"),
                ("lead_time_dias", "REAL"),
            ]
            for nome_col, definicao in novas_colunas_produtos:
                if nome_col not in cols:
                    conn.execute(f"ALTER TABLE produtos ADD COLUMN {nome_col} {definicao}")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_produtos_status ON produtos(status_cadastro)")
        if versao < SCHEMA_VERSAO:
            conn.execute("CREATE INDEX IF NOT EXISTS idx_produtos_status ON produtos(status_cadastro)")
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSAO}")
