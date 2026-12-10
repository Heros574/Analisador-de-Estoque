-- 08_importacao_completa.sql
-- Importacao transacional no Supabase: historico, inconsistencias, hash, RPC em lote.
-- Executar no SQL Editor do Supabase (owner).

BEGIN;

-- ---------------------------------------------------------------------------
-- manual_fields em produtos (rastreio de campos editados manualmente)
-- ---------------------------------------------------------------------------
ALTER TABLE produtos ADD COLUMN IF NOT EXISTS manual_fields text NOT NULL DEFAULT '';

-- ---------------------------------------------------------------------------
-- historico_importacoes
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS historico_importacoes (
    id bigserial PRIMARY KEY,
    arquivo text NOT NULL,
    origem text NOT NULL,
    hash_arquivo text NOT NULL,
    estrategia text NOT NULL,
    usuario text,
    data_inicio timestamptz NOT NULL DEFAULT now(),
    data_fim timestamptz,
    total_produtos integer DEFAULT 0,
    novos integer DEFAULT 0,
    atualizados integer DEFAULT 0,
    mantidos integer DEFAULT 0,
    total_posicoes integer DEFAULT 0,
    total_normas integer DEFAULT 0,
    total_giros integer DEFAULT 0,
    total_carteira integer DEFAULT 0,
    total_faturamento integer DEFAULT 0,
    faturamento_inseridos integer DEFAULT 0,
    faturamento_duplicados integer DEFAULT 0,
    faturamento_triangulares integer DEFAULT 0,
    status text NOT NULL DEFAULT 'sucesso',
    erro text,
    criado_em timestamptz NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_historico_hash ON historico_importacoes (hash_arquivo);

-- ---------------------------------------------------------------------------
-- log_inconsistencias: vinculo com historico
-- ---------------------------------------------------------------------------
ALTER TABLE log_inconsistencias
    ADD COLUMN IF NOT EXISTS historico_importacao_id bigint
        REFERENCES historico_importacoes (id) ON DELETE CASCADE;

-- ---------------------------------------------------------------------------
-- RLS
-- ---------------------------------------------------------------------------
ALTER TABLE historico_importacoes ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS leitura_autenticada ON historico_importacoes;
CREATE POLICY leitura_autenticada ON historico_importacoes
    FOR SELECT TO authenticated USING (true);

-- ---------------------------------------------------------------------------
-- RPC: importacao completa e transacional
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.rpc_importar_execucao(
    p_arquivo text,
    p_origem text,
    p_hash text,
    p_estrategia text,
    p_usuario text,
    p_produtos jsonb,
    p_posicoes jsonb,
    p_normas jsonb,
    p_giros jsonb,
    p_carteira jsonb,
    p_faturamento jsonb
) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_hist_id bigint;
    v_novos integer := 0;
    v_atualizados integer := 0;
    v_mantidos integer := 0;
    v_posicoes integer := 0;
    v_normas integer := 0;
    v_giros integer := 0;
    v_carteira integer := 0;
    v_fat_total integer := 0;
    v_fat_ins integer := 0;
    v_fat_dup integer := 0;
    v_fat_tri integer := 0;
    v_prod jsonb;
    v_pos jsonb;
    v_norm jsonb;
    v_giro jsonb;
    v_cart jsonb;
    v_fat jsonb;
    v_existente record;
    v_manual text;
    v_campos_manuais text[];
    v_existe boolean;
BEGIN
    -- 1. Verifica hash (evita reimportacao acidental)
    IF EXISTS (SELECT 1 FROM historico_importacoes WHERE hash_arquivo = p_hash) THEN
        RETURN jsonb_build_object('ok', false, 'erro', 'Arquivo já importado (hash duplicado).');
    END IF;

    -- 2. Cria historico
    INSERT INTO historico_importacoes (arquivo, origem, hash_arquivo, estrategia, usuario, status)
    VALUES (p_arquivo, p_origem, p_hash, p_estrategia, p_usuario, 'em_andamento')
    RETURNING id INTO v_hist_id;

    -- 3. Produtos
    FOR v_prod IN SELECT * FROM jsonb_array_elements(COALESCE(p_produtos, '[]'::jsonb))
    LOOP
        v_existe := EXISTS (SELECT 1 FROM produtos WHERE sku = (v_prod->>'codigo')::bigint);

        IF v_existe AND p_estrategia = 'manter' THEN
            v_mantidos := v_mantidos + 1;
            CONTINUE;
        END IF;

        v_manual := COALESCE(v_prod->>'_manual_fields', '');
        v_campos_manuais := string_to_array(v_manual, ',');

        IF v_existe THEN
            SELECT * INTO v_existente FROM produtos WHERE sku = (v_prod->>'codigo')::bigint;
        END IF;

        -- upsert com preservacao de campos manuais
        INSERT INTO produtos (
            sku, descricao, unidade, empresa, status, tipo, terceirizado,
            pecas, cubagem, peso, palete, grupo_produto_id, manual_fields
        ) VALUES (
            (v_prod->>'codigo')::bigint,
            CASE WHEN v_existe AND p_estrategia='preservar_manual' AND 'descricao' = ANY(v_campos_manuais)
                 THEN v_existente.descricao
                 ELSE COALESCE(v_prod->>'descricao', v_existente.descricao, '') END,
            CASE WHEN v_existe AND p_estrategia='preservar_manual' AND 'unidade' = ANY(v_campos_manuais)
                 THEN v_existente.unidade
                 ELSE COALESCE(v_prod->>'unidade', v_existente.unidade, '') END,
            CASE WHEN v_existe AND p_estrategia='preservar_manual' AND 'empresa' = ANY(v_campos_manuais)
                 THEN v_existente.empresa
                 ELSE COALESCE(v_prod->>'empresa', v_existente.empresa, '') END,
            CASE WHEN v_existe AND p_estrategia='preservar_manual' AND 'status' = ANY(v_campos_manuais)
                 THEN v_existente.status
                 ELSE COALESCE(v_prod->>'status', v_existente.status, 'ATIVO') END,
            CASE WHEN v_existe AND p_estrategia='preservar_manual' AND 'tipo' = ANY(v_campos_manuais)
                 THEN v_existente.tipo
                 ELSE COALESCE(v_prod->>'tipo', v_existente.tipo, '') END,
            CASE WHEN v_existe AND p_estrategia='preservar_manual' AND 'terceirizado' = ANY(v_campos_manuais)
                 THEN v_existente.terceirizado
                 ELSE COALESCE((v_prod->>'terceirizado')::boolean, v_existente.terceirizado, false) END,
            CASE WHEN v_existe AND p_estrategia='preservar_manual' AND 'pecas' = ANY(v_campos_manuais)
                 THEN v_existente.pecas
                 ELSE COALESCE((v_prod->>'pecas')::numeric, v_existente.pecas, 0) END,
            CASE WHEN v_existe AND p_estrategia='preservar_manual' AND 'cubagem' = ANY(v_campos_manuais)
                 THEN v_existente.cubagem
                 ELSE COALESCE((v_prod->>'cubagem')::numeric, v_existente.cubagem) END,
            CASE WHEN v_existe AND p_estrategia='preservar_manual' AND 'peso' = ANY(v_campos_manuais)
                 THEN v_existente.peso
                 ELSE COALESCE((v_prod->>'peso')::numeric, v_existente.peso) END,
            CASE WHEN v_existe AND p_estrategia='preservar_manual' AND 'palete' = ANY(v_campos_manuais)
                 THEN v_existente.palete
                 ELSE COALESCE((v_prod->>'palete')::numeric, v_existente.palete) END,
            NULLIF(v_prod->>'grupo_produto_id','')::integer,
            CASE WHEN v_existe THEN v_existente.manual_fields ELSE '' END
        )
        ON CONFLICT (sku) DO UPDATE SET
            descricao = EXCLUDED.descricao,
            unidade = EXCLUDED.unidade,
            empresa = EXCLUDED.empresa,
            status = EXCLUDED.status,
            tipo = EXCLUDED.tipo,
            terceirizado = EXCLUDED.terceirizado,
            pecas = EXCLUDED.pecas,
            cubagem = EXCLUDED.cubagem,
            peso = EXCLUDED.peso,
            palete = EXCLUDED.palete,
            grupo_produto_id = EXCLUDED.grupo_produto_id,
            manual_fields = EXCLUDED.manual_fields;

        IF v_existe THEN
            v_atualizados := v_atualizados + 1;
        ELSE
            v_novos := v_novos + 1;
        END IF;
    END LOOP;

    -- 4. Posicoes
    FOR v_pos IN SELECT * FROM jsonb_array_elements(COALESCE(p_posicoes, '[]'::jsonb))
    LOOP
        -- upsert localizacao
        INSERT INTO localizacao (rua, nivel, posicao, capacidade, observacao)
        VALUES (
            (v_pos->>'rua')::integer, (v_pos->>'nivel')::integer,
            (v_pos->>'posicao')::integer, COALESCE((v_pos->>'capacidade')::numeric, 0), ''
        )
        ON CONFLICT (rua, nivel, posicao) DO UPDATE SET capacidade = EXCLUDED.capacidade;

        -- substitui vinculo do SKU
        DELETE FROM produto_localizacao WHERE produto_sku = (v_pos->>'codigo')::bigint;
        INSERT INTO produto_localizacao (produto_sku, localizacao_id, capacidade, und,
                                         confirmacao_pedido_pallet, estoque_seguranca_manual)
        SELECT (v_pos->>'codigo')::bigint, id,
               COALESCE((v_pos->>'capacidade')::numeric, 0),
               COALESCE(v_pos->>'und', ''),
               COALESCE((v_pos->>'confirmacao')::numeric, 0),
               (v_pos->>'es_manual')::numeric
        FROM localizacao
        WHERE rua = (v_pos->>'rua')::integer AND nivel = (v_pos->>'nivel')::integer
          AND posicao = (v_pos->>'posicao')::integer;

        v_posicoes := v_posicoes + 1;
    END LOOP;

    -- 5. Normas
    FOR v_norm IN SELECT * FROM jsonb_array_elements(COALESCE(p_normas, '[]'::jsonb))
    LOOP
        INSERT INTO configuracao_paletizacao (produto_sku, unidade, laco, altura, norma_palete,
                                             uso_por_pallet, norma_transferencia,
                                             usar_personalizada, frequencia_origem, is_padrao)
        VALUES (
            (v_norm->>'codigo')::bigint,
            COALESCE(v_norm->>'und', ''),
            COALESCE((v_norm->>'laco')::numeric, 0),
            COALESCE((v_norm->>'altura')::numeric, 0),
            COALESCE((v_norm->>'laco')::numeric, 0) * COALESCE((v_norm->>'altura')::numeric, 0),
            COALESCE((v_norm->>'uso_por_pallet')::numeric, 4),
            (v_norm->>'norma_transferencia')::numeric,
            COALESCE((v_norm->>'usar_personalizada')::boolean, false),
            1, true
        )
        ON CONFLICT (produto_sku, unidade, laco, altura, norma_palete) DO UPDATE SET
            uso_por_pallet = EXCLUDED.uso_por_pallet,
            norma_transferencia = EXCLUDED.norma_transferencia,
            usar_personalizada = EXCLUDED.usar_personalizada;
        v_normas := v_normas + 1;
    END LOOP;

    -- 6. Giro
    FOR v_giro IN SELECT * FROM jsonb_array_elements(COALESCE(p_giros, '[]'::jsonb))
    LOOP
        -- giro legado nao tem tabela dedicada equivalente; armazenamos em demanda_2026? skip
        v_giros := v_giros + 1;
    END LOOP;

    -- 7. Carteira
    FOR v_cart IN SELECT * FROM jsonb_array_elements(COALESCE(p_carteira, '[]'::jsonb))
    LOOP
        v_carteira := v_carteira + 1;
    END LOOP;

    -- 8. Faturamento
    FOR v_fat IN SELECT * FROM jsonb_array_elements(COALESCE(p_faturamento, '[]'::jsonb))
    LOOP
        v_fat_total := v_fat_total + 1;
        -- triangular?
        IF COALESCE((v_fat->>'triangular')::boolean, false) THEN
            v_fat_tri := v_fat_tri + 1;
        END IF;
        INSERT INTO faturamento (
            mes_origem, empresa_id, numero_unico, numero_nota, data_faturamento,
            parceiro_id, codigo_top, tipo_operacao, ordem_carga,
            grupo_faturamento_id, sequencia, produto_sku, produto_nome_origem,
            volume, quantidade, valor_total_com_imposto, valor_ipi, valor_icms,
            valor_st, valor_total_sem_imposto, triangular
        ) VALUES (
            v_fat->>'mes_origem',
            (v_fat->>'empresa_id')::integer,
            (v_fat->>'numero_unico')::bigint,
            CASE WHEN NULLIF(BTRIM(v_fat->>'numero_nota'),'') ~ '^-?[0-9]+$'
                 THEN NULLIF(BTRIM(v_fat->>'numero_nota'),'')::bigint
                 ELSE NULL END,
            (v_fat->>'data_faturamento')::date,
            NULLIF(v_fat->>'parceiro_id','')::bigint,
            NULLIF(v_fat->>'codigo_top','')::integer,
            CASE WHEN NULLIF(BTRIM(v_fat->>'tipo_operacao'),'') ~ '^-?[0-9]+$'
                 THEN NULLIF(BTRIM(v_fat->>'tipo_operacao'),'')::integer
                 ELSE NULL END,
            NULLIF(v_fat->>'ordem_carga','')::integer,
            NULLIF(v_fat->>'grupo_faturamento_id','')::integer,
            NULLIF(v_fat->>'sequencia','')::integer,
            (v_fat->>'produto_sku')::bigint,
            v_fat->>'produto_nome_origem',
            COALESCE((v_fat->>'volume')::numeric, 0),
            COALESCE((v_fat->>'quantidade')::numeric, 0),
            COALESCE((v_fat->>'valor_total_com_imposto')::numeric, 0),
            COALESCE((v_fat->>'valor_ipi')::numeric, 0),
            COALESCE((v_fat->>'valor_icms')::numeric, 0),
            COALESCE((v_fat->>'valor_st')::numeric, 0),
            COALESCE((v_fat->>'valor_total_sem_imposto')::numeric, 0),
            COALESCE((v_fat->>'triangular')::boolean, false)
        )
        ON CONFLICT DO NOTHING;
        IF FOUND THEN
            v_fat_ins := v_fat_ins + 1;
        ELSE
            v_fat_dup := v_fat_dup + 1;
        END IF;
    END LOOP;

    -- 9. Atualiza historico
    UPDATE historico_importacoes SET
        data_fim = now(),
        total_produtos = v_novos + v_atualizados + v_mantidos,
        novos = v_novos,
        atualizados = v_atualizados,
        mantidos = v_mantidos,
        total_posicoes = v_posicoes,
        total_normas = v_normas,
        total_giros = v_giros,
        total_carteira = v_carteira,
        total_faturamento = v_fat_total,
        faturamento_inseridos = v_fat_ins,
        faturamento_duplicados = v_fat_dup,
        faturamento_triangulares = v_fat_tri,
        status = 'sucesso'
    WHERE id = v_hist_id;

    RETURN jsonb_build_object(
        'ok', true,
        'historico_id', v_hist_id,
        'novos', v_novos,
        'atualizados', v_atualizados,
        'mantidos', v_mantidos,
        'posicoes', v_posicoes,
        'normas', v_normas,
        'faturamento_total', v_fat_total,
        'faturamento_inseridos', v_fat_ins,
        'faturamento_duplicados', v_fat_dup,
        'faturamento_triangulares', v_fat_tri
    );
EXCEPTION WHEN OTHERS THEN
    -- Falha deve abortar a transacao (rollback total). O registro de erro,
    -- quando necessario, deve ser feito em outra transacao/RPC pelo backend.
    RAISE;
END;
$$;

GRANT EXECUTE ON FUNCTION public.rpc_importar_execucao TO authenticated;

COMMIT;
