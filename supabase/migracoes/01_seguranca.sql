-- =====================================================================
-- 01_seguranca.sql — habilita leitura autenticada e adiciona trânsito
--
-- Decisões aplicadas (14/11/2026):
--   R4 — single-tenant: todo usuário autenticado lê todas as relações.
--   R5 — escrita NÃO é liberada para o cliente: apenas RPC security
--        definer (criadas nas migrações seguintes). O app nunca usa
--        service_role.
--   R8 — cria estoque_atual.em_transito (default 0) para fechar D4.
--
-- Executar UMA vez no SQL Editor do projeto, como owner (postgres).
-- É idempotente e roda em transação.
-- =====================================================================

begin;

-- ---------------------------------------------------------------------
-- R8 — componente de trânsito, separado das outras parcelas (D4)
-- ---------------------------------------------------------------------
alter table public.estoque_atual
    add column if not exists em_transito numeric(16, 3) not null default 0;

comment on column public.estoque_atual.em_transito is
    'Unidades em trânsito fábrica→CD. Parcela separada de estoque/reservado (D4). '
    'Sem fonte automática ainda: permanece 0 até a integração existir.';


-- ---------------------------------------------------------------------
-- R4 — leitura para autenticados
-- ---------------------------------------------------------------------
grant usage on schema public to authenticated;

-- Inclui tabelas e views (views são relações em GRANT ... ON ALL TABLES).
grant select on all tables in schema public to authenticated;

-- Relações criadas no futuro já nascem legíveis para autenticados.
alter default privileges in schema public
    grant select on tables to authenticated;

-- Funções/RPC criadas no futuro serão executáveis por autenticados;
-- a autorização fina fica dentro de cada função (security definer).
alter default privileges in schema public
    grant execute on functions to authenticated;

-- Política de leitura: single-tenant (sem recorte por empresa).
do $$
declare
    rel record;
begin
    for rel in
        select c.relname
          from pg_class c
          join pg_namespace n on n.oid = c.relnamespace
         where n.nspname = 'public'
           and c.relkind = 'r'
    loop
        execute format('drop policy if exists leitura_autenticada on public.%I', rel.relname);
        execute format(
            'create policy leitura_autenticada on public.%I '
            'for select to authenticated using (true)',
            rel.relname
        );
    end loop;
end
$$;


-- ---------------------------------------------------------------------
-- R5 — nenhuma escrita direta pelo cliente
-- ---------------------------------------------------------------------
revoke insert, update, delete, truncate, references, trigger
    on all tables in schema public
    from anon, authenticated;

-- `anon` não enxerga nada.
revoke all on all tables in schema public from anon;
revoke execute on all functions in schema public from anon;

-- Defesa em profundidade: escrita direta também fica bloqueada para
-- relações futuras (as RPCs usam security definer e não dependem disto).
alter default privileges in schema public
    revoke insert, update, delete, truncate on tables from anon, authenticated;

commit;


-- ---------------------------------------------------------------------
-- Conferência (devolver o JSON)
-- ---------------------------------------------------------------------
select jsonb_pretty(jsonb_build_object(
    'policies_criadas',      (select count(*) from pg_policies
                               where schemaname = 'public'
                                 and policyname = 'leitura_autenticada'),
    'tabelas_public',        (select count(*) from pg_class c
                                join pg_namespace n on n.oid = c.relnamespace
                               where n.nspname = 'public' and c.relkind = 'r'),
    'le_select_authenticated', (select bool_and(has_table_privilege('authenticated', c.oid, 'SELECT'))
                                  from pg_class c
                                  join pg_namespace n on n.oid = c.relnamespace
                                 where n.nspname = 'public' and c.relkind in ('r', 'v')),
    'escreve_authenticated', (select bool_or(has_table_privilege('authenticated', c.oid, 'INSERT')
                                          or has_table_privilege('authenticated', c.oid, 'UPDATE')
                                          or has_table_privilege('authenticated', c.oid, 'DELETE'))
                                from pg_class c
                                join pg_namespace n on n.oid = c.relnamespace
                               where n.nspname = 'public' and c.relkind = 'r'),
    'le_anon',               (select bool_or(has_table_privilege('anon', c.oid, 'SELECT'))
                                from pg_class c
                                join pg_namespace n on n.oid = c.relnamespace
                               where n.nspname = 'public' and c.relkind in ('r', 'v')),
    'em_transito_existe',    (select exists (
                                 select 1 from information_schema.columns
                                  where table_schema = 'public'
                                    and table_name = 'estoque_atual'
                                    and column_name = 'em_transito'))
));

-- Esperado:
--   policies_criadas = 13
--   tabelas_public   = 13
--   le_select_authenticated = true
--   escreve_authenticated   = false
--   le_anon                 = false
--   em_transito_existe      = true
