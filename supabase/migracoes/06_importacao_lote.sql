-- 06_importacao_lote.sql
-- RPCs em lote para importacao de faturamento e estoque (Fase 5).
-- Executar no SQL Editor do Supabase (owner).

BEGIN;

CREATE OR REPLACE FUNCTION public.rpc_importar_faturamento_lote(p_linhas jsonb)
RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_count integer := 0;
    v_linha jsonb;
BEGIN
    FOR v_linha IN SELECT * FROM jsonb_array_elements(p_linhas)
    LOOP
        INSERT INTO faturamento (
            mes_origem, empresa_id, numero_unico, numero_nota, data_faturamento,
            parceiro_id, codigo_top, tipo_operacao, ordem_carga,
            grupo_faturamento_id, sequencia, produto_sku, produto_nome_origem,
            volume, quantidade, valor_total_com_imposto, valor_ipi, valor_icms,
            valor_st, valor_total_sem_imposto, triangular
        ) VALUES (
            (v_linha->>'mes_origem')::text,
            (v_linha->>'empresa_id')::integer,
            (v_linha->>'numero_unico')::bigint,
            (v_linha->>'numero_nota')::text,
            (v_linha->>'data_faturamento')::date,
            NULLIF(v_linha->>'parceiro_id','')::bigint,
            NULLIF(v_linha->>'codigo_top','')::integer,
            NULLIF(v_linha->>'tipo_operacao','')::integer,
            NULLIF(v_linha->>'ordem_carga','')::integer,
            NULLIF(v_linha->>'grupo_faturamento_id','')::integer,
            NULLIF(v_linha->>'sequencia','')::integer,
            (v_linha->>'produto_sku')::bigint,
            v_linha->>'produto_nome_origem',
            COALESCE((v_linha->>'volume')::numeric, 0),
            COALESCE((v_linha->>'quantidade')::numeric, 0),
            COALESCE((v_linha->>'valor_total_com_imposto')::numeric, 0),
            COALESCE((v_linha->>'valor_ipi')::numeric, 0),
            COALESCE((v_linha->>'valor_icms')::numeric, 0),
            COALESCE((v_linha->>'valor_st')::numeric, 0),
            COALESCE((v_linha->>'valor_total_sem_imposto')::numeric, 0),
            COALESCE((v_linha->>'triangular')::boolean, false)
        )
        ON CONFLICT DO NOTHING;
        v_count := v_count + 1;
    END LOOP;
    RETURN v_count;
END;
$$;

CREATE OR REPLACE FUNCTION public.rpc_importar_estoque_lote(p_linhas jsonb)
RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    v_count integer := 0;
    v_linha jsonb;
BEGIN
    FOR v_linha IN SELECT * FROM jsonb_array_elements(p_linhas)
    LOOP
        INSERT INTO estoque_atual (
            empresa_id, produto_sku, estoque, reservado, disponivel,
            faturado_periodo, data_referencia, atualizado_em, fonte, em_transito
        ) VALUES (
            (v_linha->>'empresa_id')::integer,
            (v_linha->>'produto_sku')::bigint,
            (v_linha->>'estoque')::numeric,
            (v_linha->>'reservado')::numeric,
            (v_linha->>'disponivel')::numeric,
            (v_linha->>'faturado_periodo')::numeric,
            (v_linha->>'data_referencia')::date,
            (v_linha->>'atualizado_em')::timestamptz,
            v_linha->>'fonte',
            COALESCE((v_linha->>'em_transito')::numeric, 0)
        )
        ON CONFLICT (empresa_id, produto_sku) DO UPDATE SET
            estoque = EXCLUDED.estoque,
            reservado = EXCLUDED.reservado,
            disponivel = EXCLUDED.disponivel,
            faturado_periodo = EXCLUDED.faturado_periodo,
            data_referencia = EXCLUDED.data_referencia,
            atualizado_em = EXCLUDED.atualizado_em,
            fonte = EXCLUDED.fonte,
            em_transito = EXCLUDED.em_transito;
        v_count := v_count + 1;
    END LOOP;
    RETURN v_count;
END;
$$;

GRANT EXECUTE ON FUNCTION public.rpc_importar_faturamento_lote TO authenticated;
GRANT EXECUTE ON FUNCTION public.rpc_importar_estoque_lote TO authenticated;

COMMIT;
