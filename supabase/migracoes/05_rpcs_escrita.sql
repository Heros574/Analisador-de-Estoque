-- 05_rpcs_escrita.sql
-- RPCs SECURITY DEFINER para escrita (Fase 3) + tabelas auxiliares.
-- Executar no SQL Editor do Supabase (owner).

BEGIN;

-- ---------------------------------------------------------------------------
-- Indices unicos necessarios para os upserts dos RPCs
-- ---------------------------------------------------------------------------
CREATE UNIQUE INDEX IF NOT EXISTS ux_localizacao_endereco
    ON localizacao (rua, nivel, posicao);

CREATE UNIQUE INDEX IF NOT EXISTS ux_configuracao_paletizacao_chave
    ON configuracao_paletizacao (produto_sku, unidade, laco, altura, norma_palete);

-- ---------------------------------------------------------------------------
-- Tabelas auxiliares (config global e log de inconsistencias)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS config_app (
    chave text PRIMARY KEY,
    valor text NOT NULL
);

CREATE TABLE IF NOT EXISTS log_inconsistencias (
    id bigserial PRIMARY KEY,
    sku bigint,
    tipo text NOT NULL,
    detalhe text,
    criado_em timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE config_app ENABLE ROW LEVEL SECURITY;
ALTER TABLE log_inconsistencias ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS leitura_autenticada ON config_app;
CREATE POLICY leitura_autenticada ON config_app
    FOR SELECT TO authenticated USING (true);

DROP POLICY IF EXISTS leitura_autenticada ON log_inconsistencias;
CREATE POLICY leitura_autenticada ON log_inconsistencias
    FOR SELECT TO authenticated USING (true);

-- ---------------------------------------------------------------------------
-- RPC: salvar produto (cadastro)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.rpc_salvar_produto(
    p_sku bigint,
    p_descricao text,
    p_unidade text,
    p_status text,
    p_tipo text,
    p_terceirizado boolean,
    p_pecas numeric,
    p_cubagem numeric,
    p_peso numeric,
    p_palete numeric,
    p_empresa_id integer,
    p_grupo_produto_id integer
) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public
AS $$
BEGIN
    INSERT INTO produtos (sku, descricao, unidade, status, tipo, terceirizado,
                          pecas, cubagem, peso, palete, empresa_id, grupo_produto_id)
    VALUES (p_sku, p_descricao, p_unidade, p_status, p_tipo, p_terceirizado,
            p_pecas, p_cubagem, p_peso, p_palete, p_empresa_id, p_grupo_produto_id)
    ON CONFLICT (sku) DO UPDATE SET
        descricao = EXCLUDED.descricao,
        unidade = EXCLUDED.unidade,
        status = EXCLUDED.status,
        tipo = EXCLUDED.tipo,
        terceirizado = EXCLUDED.terceirizado,
        pecas = EXCLUDED.pecas,
        cubagem = EXCLUDED.cubagem,
        peso = EXCLUDED.peso,
        palete = EXCLUDED.palete,
        empresa_id = EXCLUDED.empresa_id,
        grupo_produto_id = EXCLUDED.grupo_produto_id;
END;
$$;

-- ---------------------------------------------------------------------------
-- RPC: salvar posicao + paletizacao de um SKU (substitui vinculos anteriores)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.rpc_salvar_posicao(
    p_sku bigint,
    p_rua integer,
    p_nivel integer,
    p_posicao integer,
    p_capacidade numeric,
    p_und text,
    p_confirmacao numeric,
    p_es_manual numeric,
    p_laco numeric,
    p_altura numeric,
    p_norma_transferencia numeric,
    p_usar_personalizada boolean,
    p_uso_por_pallet numeric
) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_loc_id bigint;
BEGIN
    -- upsert endereco
    INSERT INTO localizacao (rua, nivel, posicao, capacidade, observacao)
    VALUES (p_rua, p_nivel, p_posicao, p_capacidade, '')
    ON CONFLICT (rua, nivel, posicao) DO UPDATE SET capacidade = EXCLUDED.capacidade
    RETURNING id INTO v_loc_id;

    IF v_loc_id IS NULL THEN
        SELECT id INTO v_loc_id FROM localizacao
         WHERE rua = p_rua AND nivel = p_nivel AND posicao = p_posicao;
    END IF;

    -- substitui vinculos anteriores do SKU
    DELETE FROM produto_localizacao WHERE produto_sku = p_sku;

    INSERT INTO produto_localizacao (produto_sku, localizacao_id, capacidade, und,
                                     confirmacao_pedido_pallet, estoque_seguranca_manual)
    VALUES (p_sku, v_loc_id, p_capacidade, p_und, p_confirmacao, p_es_manual);

    -- upsert paletizacao + norma
    INSERT INTO configuracao_paletizacao (produto_sku, unidade, laco, altura,
                                          norma_palete, uso_por_pallet,
                                          norma_transferencia, usar_personalizada,
                                          frequencia_origem, is_padrao)
    VALUES (p_sku, p_und, p_laco, p_altura, p_laco * p_altura, p_uso_por_pallet,
            p_norma_transferencia, p_usar_personalizada, 1, true)
    ON CONFLICT (produto_sku, unidade, laco, altura, norma_palete) DO UPDATE SET
        uso_por_pallet = EXCLUDED.uso_por_pallet,
        norma_transferencia = EXCLUDED.norma_transferencia,
        usar_personalizada = EXCLUDED.usar_personalizada;
END;
$$;

-- ---------------------------------------------------------------------------
-- RPC: criterio ABC global
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.rpc_definir_criterio_abc(p_valor text)
RETURNS void
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public
AS $$
BEGIN
    INSERT INTO config_app (chave, valor) VALUES ('criterio_abc', p_valor)
    ON CONFLICT (chave) DO UPDATE SET valor = EXCLUDED.valor;
END;
$$;

CREATE OR REPLACE FUNCTION public.rpc_obter_criterio_abc()
RETURNS text
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public
AS $$
DECLARE v text;
BEGIN
    SELECT valor INTO v FROM config_app WHERE chave = 'criterio_abc';
    RETURN COALESCE(v, 'volume');
END;
$$;

-- ---------------------------------------------------------------------------
-- RPC: registrar inconsistencia (reserva negativa, etc.)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.rpc_registrar_inconsistencia(
    p_sku bigint, p_tipo text, p_detalhe text
) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public
AS $$
BEGIN
    INSERT INTO log_inconsistencias (sku, tipo, detalhe)
    VALUES (p_sku, p_tipo, p_detalhe);
END;
$$;

-- Grants
GRANT EXECUTE ON FUNCTION public.rpc_salvar_produto TO authenticated;
GRANT EXECUTE ON FUNCTION public.rpc_salvar_posicao TO authenticated;
GRANT EXECUTE ON FUNCTION public.rpc_definir_criterio_abc TO authenticated;
GRANT EXECUTE ON FUNCTION public.rpc_obter_criterio_abc TO authenticated;
GRANT EXECUTE ON FUNCTION public.rpc_registrar_inconsistencia TO authenticated;

COMMIT;
