-- =====================================================================
-- 02_verificacao_dados.sql — conferência dos invariantes de paridade
--
-- Somente leitura (nenhum INSERT/UPDATE/DELETE/DDL).
-- Executar no SQL Editor do projeto e devolver os 3 blocos JSON.
--
-- Objetivo: provar que a base no Supabase reproduz os números de
-- referência do SQLite antes de qualquer mudança de código:
--   91.487 volumes / R$ 12.947.557,41 / 160 SKUs (154 ATIVO)
--   ABC valor A=43 B=33 C=84 | ABC volume A=44 B=36 C=80
-- =====================================================================


-- ---------------------------------------------------------------------
-- BLOCO 1 — totais do trimestre (janela fixa 01/08–31/10/2026)
-- ---------------------------------------------------------------------
select jsonb_pretty(jsonb_build_object(
    'faturamento_total',              (select count(*) from public.faturamento),
    'faturamento_trimestre',          (select count(*) from public.faturamento
                                        where data_faturamento >= date '2026-08-01'
                                          and data_faturamento <  date '2026-11-01'),
    'volumes_trimestre',              (select sum(quantidade) from public.faturamento
                                        where data_faturamento >= date '2026-08-01'
                                          and data_faturamento <  date '2026-11-01'
                                          and triangular is not true),
    'valor_trimestre',                (select sum(valor_total_com_imposto) from public.faturamento
                                        where data_faturamento >= date '2026-08-01'
                                          and data_faturamento <  date '2026-11-01'
                                          and triangular is not true),
    'skus_trimestre',                 (select count(distinct produto_sku) from public.faturamento
                                        where data_faturamento >= date '2026-08-01'
                                          and data_faturamento <  date '2026-11-01'
                                          and triangular is not true),
    'skus_ativos_trimestre',          (select count(distinct f.produto_sku)
                                         from public.faturamento f
                                         join public.produtos p on p.sku = f.produto_sku
                                        where f.data_faturamento >= date '2026-08-01'
                                          and f.data_faturamento <  date '2026-11-01'
                                          and f.triangular is not true
                                          and p.status = 'ATIVO'),
    'triangulares_total',             (select count(*) from public.faturamento
                                        where triangular is true),
    'triangulares_trimestre',         (select count(*) from public.faturamento
                                        where data_faturamento >= date '2026-08-01'
                                          and data_faturamento <  date '2026-11-01'
                                          and triangular is true),
    'volumes_triangulares_trimestre', (select sum(quantidade) from public.faturamento
                                        where data_faturamento >= date '2026-08-01'
                                          and data_faturamento <  date '2026-11-01'
                                          and triangular is true),
    'data_min',                       (select min(data_faturamento) from public.faturamento),
    'data_max',                       (select max(data_faturamento) from public.faturamento)
));


-- ---------------------------------------------------------------------
-- BLOCO 2 — sanidade do estoque e das dimensões
-- ---------------------------------------------------------------------
select jsonb_pretty(jsonb_build_object(
    'estoque_linhas',            (select count(*) from public.estoque_atual),
    'estoque_nulos',             (select count(*) from public.estoque_atual where estoque is null),
    'estoque_zeros',             (select count(*) from public.estoque_atual where estoque = 0),
    'estoque_negativos',         (select count(*) from public.estoque_atual where estoque < 0),
    'soma_estoque',              (select sum(estoque) from public.estoque_atual),
    'soma_reservado',            (select sum(reservado) from public.estoque_atual),
    'reservado_maior_que_estoque', (select count(*) from public.estoque_atual
                                     where estoque is not null and reservado > estoque),
    'disponivel_divergente',     (select count(*) from public.estoque_atual
                                   where estoque is not null
                                     and disponivel is distinct from (estoque - coalesce(reservado, 0))),
    'estoque_skus_sem_produto',  (select count(*) from public.estoque_atual e
                                   where not exists (select 1 from public.produtos p
                                                      where p.sku = e.produto_sku)),
    'faturamento_skus_sem_produto', (select count(*) from public.faturamento f
                                      where not exists (select 1 from public.produtos p
                                                         where p.sku = f.produto_sku)),
    'produtos_por_status',       (select jsonb_object_agg(coalesce(status, '<nulo>'), qtd)
                                    from (select status, count(*) qtd
                                            from public.produtos
                                           group by status) s),
    'estoque_por_empresa',       (select jsonb_object_agg(empresa_id, qtd)
                                    from (select empresa_id, count(*) qtd
                                            from public.estoque_atual
                                           group by empresa_id) s),
    'faturamento_por_empresa',   (select jsonb_object_agg(empresa_id, qtd)
                                    from (select empresa_id, count(*) qtd
                                            from public.faturamento
                                           group by empresa_id) s),
    'empresas',                  (select jsonb_agg(jsonb_build_object('id', id, 'nome', nome)
                                                   order by id)
                                    from public.empresa)
));


-- ---------------------------------------------------------------------
-- BLOCO 3 — curva ABC com janela FIXA (mesma lógica de vw_curva_abc,
-- mas sem depender de CURRENT_DATE)
-- ---------------------------------------------------------------------
with totais_produto as (
    select p.sku,
           coalesce(sum(f.valor_total_com_imposto), 0)::numeric(20,2) as valor_vendido,
           coalesce(sum(f.quantidade), 0)::numeric(20,3)                as quantidade_vendida
      from public.produtos p
      left join public.faturamento f
             on f.produto_sku = p.sku
            and f.data_faturamento >= date '2026-08-01'
            and f.data_faturamento <  date '2026-11-01'
            and f.triangular is not true
     where p.status = 'ATIVO'
     group by p.sku
),
metricas as (
    select sku, 'valor_vendido'::text as metrica, valor_vendido::numeric as valor
      from totais_produto
    union all
    select sku, 'quantidade'::text, quantidade_vendida::numeric
      from totais_produto
),
acumulados as (
    select m.sku,
           m.metrica,
           m.valor,
           sum(m.valor) over (partition by m.metrica) as total_metrica,
           sum(m.valor) over (partition by m.metrica
                              order by m.valor desc, m.sku
                              rows between unbounded preceding and current row) as valor_acumulado
      from metricas m
),
classificado as (
    select a.sku,
           a.metrica,
           a.valor,
           case
               when a.total_metrica = 0 then 'C'::text
               when a.valor_acumulado / a.total_metrica <= cfg.limite_a then 'A'::text
               when a.valor_acumulado / a.total_metrica <= cfg.limite_b then 'B'::text
               else 'C'::text
           end as classe
      from acumulados a
      join public.parametros_curva_abc cfg on cfg.metrica = a.metrica
)
select jsonb_pretty(jsonb_build_object(
    'valor_vendido', (select jsonb_object_agg(classe, qtd)
                        from (select classe, count(*) qtd
                                from classificado
                               where metrica = 'valor_vendido'
                               group by classe) s),
    'quantidade',    (select jsonb_object_agg(classe, qtd)
                        from (select classe, count(*) qtd
                                from classificado
                               where metrica = 'quantidade'
                               group by classe) s),
    'sku_com_venda_valor', (select count(*) from classificado
                             where metrica = 'valor_vendido' and valor > 0),
    'sku_com_venda_qtd',   (select count(*) from classificado
                             where metrica = 'quantidade' and valor > 0)
));
