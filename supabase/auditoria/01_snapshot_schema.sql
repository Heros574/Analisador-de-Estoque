-- ===========================================================================
-- Snapshot de schema e segurança do projeto Supabase  (SOMENTE LEITURA)
-- ===========================================================================
-- Projeto : amhqvmnqtdcdrxgcijzt
-- Uso     : colar cada bloco no SQL Editor do Supabase e devolver o JSON.
--           Nenhum comando aqui altera dados, permissões ou estrutura.
--
-- Por que isto é necessário: a chave publishable (anon) NÃO tem GRANT em
-- nenhuma das 15 relações do schema public (erro 42501), e o endpoint
-- OpenAPI de /rest/v1 passou a exigir chave secreta. A introspecção via
-- SQL Editor é o caminho seguro, sem expor service_role.
-- ===========================================================================


-- ===========================================================================
-- BLOCO A — estrutura: colunas, constraints, índices, RLS, policies, grants
-- ===========================================================================
select jsonb_pretty(jsonb_build_object(
  'colunas',
    (select coalesce(jsonb_agg(jsonb_build_object(
        'tabela', table_name,
        'pos', ordinal_position,
        'coluna', column_name,
        'tipo', data_type,
        'udt', udt_name,
        'nulo', is_nullable,
        'default', column_default,
        'tamanho', character_maximum_length,
        'precisao', numeric_precision,
        'escala', numeric_scale
      ) order by table_name, ordinal_position), '[]'::jsonb)
     from information_schema.columns
     where table_schema = 'public'),

  'constraints',
    (select coalesce(jsonb_agg(jsonb_build_object(
        'tabela', rel.relname,
        'nome', con.conname,
        'tipo', con.contype,
        'definicao', pg_get_constraintdef(con.oid)
      ) order by rel.relname, con.conname), '[]'::jsonb)
     from pg_constraint con
     join pg_class rel on rel.oid = con.conrelid
     join pg_namespace n on n.oid = rel.relnamespace
     where n.nspname = 'public'),

  'indices',
    (select coalesce(jsonb_agg(indexdef order by indexdef), '[]'::jsonb)
     from pg_indexes where schemaname = 'public'),

  'rls',
    (select coalesce(jsonb_agg(jsonb_build_object(
        'relacao', c.relname,
        'tipo', c.relkind,
        'rls_ligado', c.relrowsecurity,
        'rls_forcado', c.relforcerowsecurity
      ) order by c.relname), '[]'::jsonb)
     from pg_class c
     join pg_namespace n on n.oid = c.relnamespace
     where n.nspname = 'public' and c.relkind in ('r', 'p', 'v', 'm')),

  'policies',
    (select coalesce(jsonb_agg(jsonb_build_object(
        'tabela', tablename,
        'nome', policyname,
        'permissiva', permissive,
        'papeis', roles,
        'comando', cmd,
        'usando', qual,
        'checagem', with_check
      ) order by tablename, policyname), '[]'::jsonb)
     from pg_policies where schemaname = 'public'),

  'grants',
    (select coalesce(jsonb_agg(jsonb_build_object(
        'tabela', table_name,
        'papel', grantee,
        'privilegio', privilege_type,
        'concedente', grantor
      ) order by table_name, grantee, privilege_type), '[]'::jsonb)
     from information_schema.role_table_grants
     where table_schema = 'public'
       and grantee in ('anon', 'authenticated', 'service_role'))
));


-- ===========================================================================
-- BLOCO B — views, funções/RPC, triggers, extensões, sequências, contagens
-- ===========================================================================
select jsonb_pretty(jsonb_build_object(
  'views',
    (select coalesce(jsonb_agg(jsonb_build_object(
        'nome', viewname,
        'dono', viewowner,
        'definicao', pg_get_viewdef(format('%I.%I', schemaname, viewname)::regclass, true)
      ) order by viewname), '[]'::jsonb)
     from pg_views where schemaname = 'public'),

  'funcoes',
    (select coalesce(jsonb_agg(jsonb_build_object(
        'nome', p.proname,
        'argumentos', pg_get_function_arguments(p.oid),
        'retorno', pg_get_function_result(p.oid),
        'security_definer', p.prosecdef,
        'config', p.proconfig,
        'volatilidade', p.provolatile
      ) order by p.proname), '[]'::jsonb)
     from pg_proc p
     join pg_namespace n on n.oid = p.pronamespace
     where n.nspname = 'public'),

  'triggers',
    (select coalesce(jsonb_agg(jsonb_build_object(
        'tabela', c.relname,
        'nome', t.tgname,
        'definicao', pg_get_triggerdef(t.oid)
      ) order by c.relname, t.tgname), '[]'::jsonb)
     from pg_trigger t
     join pg_class c on c.oid = t.tgrelid
     join pg_namespace n on n.oid = c.relnamespace
     where n.nspname = 'public' and not t.tgisinternal),

  'extensoes',
    (select coalesce(jsonb_agg(jsonb_build_object(
        'nome', e.extname, 'versao', e.extversion, 'schema', n.nspname
      ) order by e.extname), '[]'::jsonb)
     from pg_extension e
     join pg_namespace n on n.oid = e.extnamespace),

  'sequencias',
    (select coalesce(jsonb_agg(jsonb_build_object(
        'nome', sequence_name, 'tipo', data_type,
        'inicio', start_value, 'incremento', increment
      ) order by sequence_name), '[]'::jsonb)
     from information_schema.sequences where sequence_schema = 'public'),

  'contagens',
    (select coalesce(jsonb_object_agg(t, total), '{}'::jsonb) from (
       select c.relname::text as t,
              (xpath('/row/c/text()',
                     query_to_xml(format('select count(*) as c from public.%I', c.relname),
                                  false, true, '')))[1]::text::bigint as total
       from pg_class c
       join pg_namespace n on n.oid = c.relnamespace
       where n.nspname = 'public' and c.relkind in ('r', 'p', 'v', 'm')
     ) s)
));


-- ===========================================================================
-- BLOCO C — amostra de 2 linhas por relação (para conferir formato real)
-- ===========================================================================
drop table if exists _amostras_schema;
create temp table _amostras_schema (relacao text, linhas jsonb);

do $$
declare
  r record;
begin
  for r in
    select c.relname
    from pg_class c
    join pg_namespace n on n.oid = c.relnamespace
    where n.nspname = 'public' and c.relkind in ('r', 'p', 'v', 'm')
    order by c.relname
  loop
    execute format(
      'insert into _amostras_schema
       select %L, coalesce(jsonb_agg(t), ''[]''::jsonb)
       from (select * from public.%I limit 2) t',
      r.relname, r.relname
    );
  end loop;
end $$;

select jsonb_pretty(jsonb_object_agg(relacao, linhas)) from _amostras_schema;

drop table if exists _amostras_schema;
