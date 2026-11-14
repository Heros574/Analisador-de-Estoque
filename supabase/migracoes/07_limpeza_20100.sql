-- 07_limpeza_20100.sql
-- Remove o SKU 20100 (nao existe no cadastro mestre) de todas as tabelas.
-- Executar no SQL Editor do Supabase (owner).

BEGIN;

DELETE FROM produto_localizacao WHERE produto_sku = 20100;
DELETE FROM configuracao_paletizacao WHERE produto_sku = 20100;
DELETE FROM estoque_atual WHERE produto_sku = 20100;
DELETE FROM produtos WHERE sku = 20100;
DELETE FROM log_inconsistencias WHERE sku = 20100;

-- RPC para exclusao futura (usada pelo app)
CREATE OR REPLACE FUNCTION public.rpc_excluir_produto(p_sku bigint)
RETURNS void
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public
AS $$
BEGIN
    DELETE FROM produto_localizacao WHERE produto_sku = p_sku;
    DELETE FROM configuracao_paletizacao WHERE produto_sku = p_sku;
    DELETE FROM estoque_atual WHERE produto_sku = p_sku;
    DELETE FROM produtos WHERE sku = p_sku;
END;
$$;

GRANT EXECUTE ON FUNCTION public.rpc_excluir_produto TO authenticated;

COMMIT;
