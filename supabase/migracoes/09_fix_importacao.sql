-- 09_fix_importacao.sql
-- Corrige rpc_importar_execucao: remove coluna inexistente "empresa".
-- Executar no SQL Editor do Supabase (owner).

BEGIN;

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
    v_emp_cod bigint;
    v_emp_id bigint;
    v_parc_cod bigint;
    v_parc_id bigint;
    v_parc_nome text;
    v_grp_cod bigint;
    v_grp_id bigint;
    v_grp_nome text;
BEGIN
    IF EXISTS (SELECT 1 FROM historico_importacoes WHERE hash_arquivo = p_hash AND status = 'sucesso') THEN
        RETURN jsonb_build_object('ok', false, 'erro', 'Arquivo já importado (hash duplicado).');
    END IF;

    INSERT INTO historico_importacoes (arquivo, origem, hash_arquivo, estrategia, usuario, status)
    VALUES (p_arquivo, p_origem, p_hash, p_estrategia, p_usuario, 'em_andamento')
    RETURNING id INTO v_hist_id;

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

        INSERT INTO produtos (
            sku, descricao, unidade, status, tipo, terceirizado,
            pecas, cubagem, peso, palete, grupo_produto_id, manual_fields
        ) VALUES (
            (v_prod->>'codigo')::bigint,
            CASE WHEN v_existe AND p_estrategia='preservar_manual' AND 'descricao' = ANY(v_campos_manuais)
                 THEN v_existente.descricao
                 ELSE COALESCE(NULLIF(v_prod->>'descricao', ''), v_existente.descricao, '') END,
            CASE WHEN v_existe AND p_estrategia='preservar_manual' AND 'unidade' = ANY(v_campos_manuais)
                 THEN v_existente.unidade
                 ELSE COALESCE(NULLIF(v_prod->>'unidade', ''), v_existente.unidade, '') END,
            CASE WHEN v_existe AND p_estrategia='preservar_manual' AND 'status' = ANY(v_campos_manuais)
                 THEN v_existente.status
                 ELSE COALESCE(NULLIF(v_prod->>'status', ''), v_existente.status, 'ATIVO') END,
            CASE WHEN v_existe AND p_estrategia='preservar_manual' AND 'tipo' = ANY(v_campos_manuais)
                 THEN v_existente.tipo
                 ELSE COALESCE(NULLIF(v_prod->>'tipo', ''), v_existente.tipo, '') END,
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
            CASE WHEN v_existe
                 THEN COALESCE(NULLIF(v_prod->>'grupo_produto_id','')::integer, v_existente.grupo_produto_id)
                 ELSE NULLIF(v_prod->>'grupo_produto_id','')::integer END,
            CASE WHEN v_existe THEN v_existente.manual_fields ELSE '' END
        )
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
            grupo_produto_id = EXCLUDED.grupo_produto_id,
            manual_fields = EXCLUDED.manual_fields;

        IF v_existe THEN
            v_atualizados := v_atualizados + 1;
        ELSE
            v_novos := v_novos + 1;
        END IF;
    END LOOP;

    FOR v_pos IN SELECT * FROM jsonb_array_elements(COALESCE(p_posicoes, '[]'::jsonb))
    LOOP
        INSERT INTO localizacao (rua, nivel, posicao, capacidade, observacao)
        VALUES (
            (v_pos->>'rua')::integer, (v_pos->>'nivel')::integer,
            (v_pos->>'posicao')::integer, COALESCE((v_pos->>'capacidade')::numeric, 0), ''
        )
        ON CONFLICT (rua, nivel, posicao) DO UPDATE SET capacidade = EXCLUDED.capacidade;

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

    FOR v_fat IN SELECT * FROM jsonb_array_elements(COALESCE(p_faturamento, '[]'::jsonb))
    LOOP
        IF NULLIF(BTRIM(v_fat->>'produto_sku'), '') IS NULL
           OR NULLIF(BTRIM(v_fat->>'numero_unico'), '') IS NULL
           OR NULLIF(BTRIM(v_fat->>'data_faturamento'), '') IS NULL THEN
            CONTINUE;
        END IF;

        v_fat_total := v_fat_total + 1;
        IF COALESCE((v_fat->>'triangular')::boolean, false) THEN
            v_fat_tri := v_fat_tri + 1;
        END IF;

        -- Garante FK de produto (SKU) para não bloquear faturamento.
        INSERT INTO public.produtos (sku, descricao)
        VALUES (
            (v_fat->>'produto_sku')::bigint,
            COALESCE(NULLIF(BTRIM(v_fat->>'produto_nome_origem'), ''), 'IMPORTADO')
        )
        ON CONFLICT (sku) DO NOTHING;

        -- Resolve empresa_id (aceita codigo_externo ou id interno).
        v_emp_cod := NULLIF(regexp_replace(BTRIM(COALESCE(v_fat->>'empresa_id', '')), '\.0+$', ''), '')::bigint;
        SELECT e.id INTO v_emp_id
          FROM public.empresa e
         WHERE e.codigo_externo = v_emp_cod OR e.id = v_emp_cod
         ORDER BY (e.codigo_externo = v_emp_cod) DESC
         LIMIT 1;
        IF v_emp_id IS NULL THEN
            RAISE EXCEPTION 'Empresa não resolvida (empresa_id=%). Cadastre codigo_externo correspondente.', v_fat->>'empresa_id';
        END IF;

        -- Resolve parceiro_id e cadastra automaticamente parceiros novos da planilha.
        v_parc_cod := NULLIF(regexp_replace(BTRIM(COALESCE(v_fat->>'parceiro_id', '')), '\.0+$', ''), '')::bigint;
        IF v_parc_cod IS NULL THEN
            RAISE EXCEPTION 'Parceiro não informado no registro de faturamento (nota=%).', v_fat->>'numero_nota';
        END IF;
        SELECT p.id INTO v_parc_id
          FROM public.parceiro p
         WHERE p.codigo_externo = v_parc_cod OR p.id = v_parc_cod
         ORDER BY (p.codigo_externo = v_parc_cod) DESC
         LIMIT 1;
        IF v_parc_id IS NULL THEN
            v_parc_nome := COALESCE(NULLIF(BTRIM(v_fat->>'parceiro_nome'), ''), 'PARCEIRO ' || v_parc_cod::text);
            INSERT INTO public.parceiro (codigo_externo, nome)
            VALUES (v_parc_cod, v_parc_nome)
            ON CONFLICT (codigo_externo, nome) DO NOTHING
            RETURNING id INTO v_parc_id;
            IF v_parc_id IS NULL THEN
                SELECT p.id INTO v_parc_id
                  FROM public.parceiro p
                 WHERE p.codigo_externo = v_parc_cod
                 LIMIT 1;
            END IF;
        END IF;

        -- Resolve grupo_faturamento_id e cadastra automaticamente grupos novos.
        v_grp_id := NULL;
        v_grp_cod := NULLIF(regexp_replace(BTRIM(COALESCE(v_fat->>'grupo_faturamento_id', '')), '\.0+$', ''), '')::bigint;
        IF v_grp_cod IS NOT NULL THEN
            SELECT g.id INTO v_grp_id
              FROM public.grupo_faturamento g
             WHERE g.codigo = v_grp_cod OR g.id = v_grp_cod
             ORDER BY (g.codigo = v_grp_cod) DESC
             LIMIT 1;
            IF v_grp_id IS NULL THEN
                v_grp_nome := COALESCE(NULLIF(BTRIM(v_fat->>'grupo_faturamento_nome'), ''), 'GRUPO ' || v_grp_cod::text);
                INSERT INTO public.grupo_faturamento (codigo, nome)
                VALUES (v_grp_cod, v_grp_nome)
                ON CONFLICT (codigo) DO NOTHING
                RETURNING id INTO v_grp_id;
                IF v_grp_id IS NULL THEN
                    SELECT g.id INTO v_grp_id
                      FROM public.grupo_faturamento g
                     WHERE g.codigo = v_grp_cod
                     LIMIT 1;
                END IF;
            END IF;
        END IF;

        INSERT INTO faturamento (
            mes_origem, empresa_id, numero_unico, numero_nota, data_faturamento,
            parceiro_id, codigo_top, tipo_operacao, ordem_carga,
            grupo_faturamento_id, sequencia, produto_sku, produto_nome_origem,
            volume, quantidade, valor_total_com_imposto, valor_ipi, valor_icms,
            valor_st, valor_total_sem_imposto, triangular
        ) VALUES (
            v_fat->>'mes_origem',
            v_emp_id,
            (v_fat->>'numero_unico')::bigint,
            CASE WHEN NULLIF(BTRIM(v_fat->>'numero_nota'),'') ~ '^-?[0-9]+$'
                 THEN NULLIF(BTRIM(v_fat->>'numero_nota'),'')::bigint
                 ELSE NULL END,
            (v_fat->>'data_faturamento')::date,
            v_parc_id,
            NULLIF(v_fat->>'codigo_top','')::integer,
            NULLIF(BTRIM(v_fat->>'tipo_operacao'), ''),
            NULLIF(v_fat->>'ordem_carga','')::bigint,
            v_grp_id,
            COALESCE(NULLIF(v_fat->>'sequencia','')::integer, 0),
            (v_fat->>'produto_sku')::bigint,
            v_fat->>'produto_nome_origem',
            NULLIF(BTRIM(v_fat->>'volume'), ''),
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
    UPDATE historico_importacoes SET status = 'erro', erro = SQLERRM, data_fim = now()
     WHERE id = v_hist_id;
    RETURN jsonb_build_object('ok', false, 'erro', SQLERRM);
END;
$$;

GRANT EXECUTE ON FUNCTION public.rpc_importar_execucao TO authenticated;

COMMIT;
