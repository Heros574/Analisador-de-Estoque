-- 03_operacional.sql
-- Adiciona os parametros fisicos que hoje so existem no SQLite.
-- Executar no SQL Editor do Supabase (owner), uma unica vez.
-- Ordem: 01_seguranca.sql -> 03_operacional.sql -> 04_importar_posicoes.sql

BEGIN;

-- Capacidade fisica e observacao pertencem a localizacao (endereco).
ALTER TABLE localizacao
    ADD COLUMN IF NOT EXISTS capacidade numeric(16,3) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS observacao text NOT NULL DEFAULT '';

-- Vinculo produto x posicao: override de capacidade, unidade e confirmacoes.
ALTER TABLE produto_localizacao
    ADD COLUMN IF NOT EXISTS capacidade numeric(16,3),
    ADD COLUMN IF NOT EXISTS und text NOT NULL DEFAULT '',
    ADD COLUMN IF NOT EXISTS confirmacao_pedido_pallet numeric(16,3) NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS estoque_seguranca_manual numeric(16,3);

-- Paletizacao: uso/pallet, norma de transferencia e flag de personalizacao.
ALTER TABLE configuracao_paletizacao
    ADD COLUMN IF NOT EXISTS uso_por_pallet numeric(16,3) NOT NULL DEFAULT 4,
    ADD COLUMN IF NOT EXISTS norma_transferencia numeric(16,3),
    ADD COLUMN IF NOT EXISTS usar_personalizada boolean NOT NULL DEFAULT false;

COMMIT;

-- Verificacao
SELECT 'localizacao.cols' AS item, count(*) AS n
  FROM information_schema.columns
 WHERE table_schema='public' AND table_name='localizacao'
   AND column_name IN ('capacidade','observacao')
UNION ALL
SELECT 'produto_localizacao.cols', count(*) FROM information_schema.columns
 WHERE table_schema='public' AND table_name='produto_localizacao'
   AND column_name IN ('capacidade','und','confirmacao_pedido_pallet','estoque_seguranca_manual')
UNION ALL
SELECT 'configuracao_paletizacao.cols', count(*) FROM information_schema.columns
 WHERE table_schema='public' AND table_name='configuracao_paletizacao'
   AND column_name IN ('uso_por_pallet','norma_transferencia','usar_personalizada');
