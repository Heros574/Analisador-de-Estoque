-- View de ranking de vendas por linha e grupo (Top 10 por quantidade/valor).
-- Fonte: public.faturamento (trimestre operacional 2026, vendas nao triangulares)
-- cruzado com public.produtos, public.linha_produto e public.grupo_produto.
-- A posicao e baseada em quantidade vendida; a ordenacao por valor e recalculada
-- no servico Python.

create or replace view public.vw_ranking_vendas_categorias as
with vendas as (
    select
        f.produto_sku,
        f.quantidade,
        f.valor_total_com_imposto
    from public.faturamento f
    where f.data_faturamento >= '2026-08-01'
      and f.data_faturamento <= '2026-10-31'
      and coalesce(f.triangular, false) = false
),
agregado as (
    select
        'linha'::text as classificacao,
        coalesce(lp.nome, 'Nao informado') as nome,
        sum(v.quantidade) as quantidade_vendida,
        sum(v.valor_total_com_imposto) as valor_total_vendido
    from vendas v
    join public.produtos p on p.sku = v.produto_sku
    left join public.linha_produto lp on lp.id = p.linha_produto_id
    group by coalesce(lp.nome, 'Nao informado')

    union all

    select
        'grupo'::text as classificacao,
        coalesce(gp.nome, 'Nao informado') as nome,
        sum(v.quantidade) as quantidade_vendida,
        sum(v.valor_total_com_imposto) as valor_total_vendido
    from vendas v
    join public.produtos p on p.sku = v.produto_sku
    left join public.grupo_produto gp on gp.id = p.grupo_produto_id
    group by coalesce(gp.nome, 'Nao informado')
),
ranqueado as (
    select
        classificacao,
        nome,
        quantidade_vendida,
        valor_total_vendido,
        row_number() over (
            partition by classificacao
            order by quantidade_vendida desc, valor_total_vendido desc, nome asc
        ) as posicao
    from agregado
)
select
    classificacao,
    posicao,
    nome,
    quantidade_vendida,
    valor_total_vendido
from ranqueado;

grant select on public.vw_ranking_vendas_categorias to authenticated;
PY