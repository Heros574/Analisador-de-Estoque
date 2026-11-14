# Migração para Supabase — plano, modelo de dados e decisões

- **Projeto**: `amhqvmnqtdcdrxgcijzt` (`https://amhqvmnqtdcdrxgcijzt.supabase.co`)
- **Status**: Fase 6 (remoção do SQLite) concluída — app opera exclusivamente no Supabase
- **Última atualização**: 14/11/2026

Este documento é a fonte de verdade do plano de migração. Ele **não** descreve
o comportamento atual do código — para isso existe `docs/DOCUMENTACAO_TECNICA.md`.

---

## 1) Objetivo e não-objetivos

**Objetivo**: tornar o Supabase a fonte operacional única, preservando o app
desktop (PySide6 + QtWebEngine + React via QWebChannel) e as regras de negócio
já validadas.

**Não-objetivos**: reescrever o frontend, introduzir FastAPI, ou remover o
SQLite antes de comprovar paridade.

---

## 2) Arquitetura alvo

```
React  →  QWebChannel  →  PonteWeb  →  Fachada  →  Services
       →  Domain (rules.py)  →  Repositórios (interface)
       →  SupabaseRepos (REST/PostgREST + RPC)  →  PostgreSQL
```

Regras que a implementação deve respeitar:

- `domain/rules.py` continua sendo o único lugar de cálculo; nenhuma fórmula na
  UI nem no repositório.
- A `Fachada` recebe as implementações de repositório por injeção — é o único
  ponto que conhece o backend.
- Operações multi-tabela usam **RPC** (`security definer`), nunca sequência de
  chamadas REST sem transação.
- Nenhuma credencial privilegiada no executável, no frontend ou no repositório.

---

## 3) Autenticação, RLS e segurança

Decisão aprovada: **login individual obrigatório, operação online**.

Verificado em 14/11/2026 contra o projeto real:

| Verificação | Resultado |
|---|---|
| Chave publishable | válida (`GET /auth/v1/settings` → 200) |
| `anon` em `public.*` | **sem GRANT** nas 15 relações (`42501 permission denied`) |
| `authenticated` em `public.*` | **sem GRANT e sem policy** até `01_seguranca.sql`; depois: `SELECT` liberado, escrita não |
| Grants existentes | hoje **somente** `service_role` (ALL nas 15 relações); o cliente usa apenas a publishable key |
| Funções / triggers / sequências | nenhuma |
| Relações existentes | 15 confirmadas (13 tabelas + 2 views) |
| Signup | habilitado, **confirmação de e-mail obrigatória** (`mailer_autoconfirm=false`) |
| Autenticação anônima | desabilitada (`anonymous_users=false`) |

Consequências diretas:

1. O app **só funciona autenticado** — o que confirma a decisão de login.
2. **Hoje nem um usuário logado conseguiria ler nada**: faltam `GRANT` e
   políticas. É a primeira entrega da Fase 3 (ver R4/R5).
3. O `service_role` permanece fora do produto: escritas administrativas
   (importação em lote, recálculo, manutenção) vão para RPC `security definer`
   com verificação de papel.

Pendências de segurança (não decididas):

- Mecanismo de armazenamento do token no Windows (DPAPI via `win32crypt`?
  Credential Manager? cofre em arquivo com ACL?). Impacto: qualquer proposta
  precisa de aprovação, porque envolve instalação de dependência.
- Política de sessão (expiração, refresh, logout forçado, troca de senha).

---

## 4) Modelo de dados real (levantado em 14/11/2026)

O schema existe e **já está populado**: isso não é mais um alvo, é o estado
atual. Contagens reais entre parênteses.

| Tabela | PK | Linhas | Colunas relevantes | Origem local |
|---|---|---|---|---|
| `empresa` | `id` | 3 | `codigo_externo`, `nome` | — |
| `produtos` | `sku` | 976 | `descricao`, `unidade`, `pecas`, `status`, `tipo`, `terceirizado`, `pct`, `cubagem`, `peso`, `palete`, `empresa_id`, `grupo_produto_id`, `linha_produto_id` | `produtos` (1.048) |
| `estoque_atual` | (`empresa_id`,`produto_sku`) | 964 | `estoque` **nullable**, `reservado`, `disponivel`, `faturado_periodo`, `data_referencia`, `fonte` | `produtos.estoque/reservado` |
| `faturamento` | `id` (+ unique `numero_unico, sequencia, produto_sku`) | 31.946 | `data_faturamento`, `quantidade`, `valor_total_com_imposto`, `triangular`, `empresa_id`, `parceiro_id`, `grupo_faturamento_id`, `produto_sku` | `faturamento_registros` (32.031) |
| `localizacao` | `id` (+ unique `rua,nivel,posicao`) | 497 | `rua`, `nivel`, `posicao` | `posicoes` (275) |
| `produto_localizacao` | (`produto_sku`,`localizacao_id`) | 501 | **só o vínculo** | `posicoes` |
| `configuracao_paletizacao` | `id` (+ unique produto×unidade×laço×altura×norma) | 136 | `laco`, `altura`, `norma_palete`, `frequencia_origem`, `is_padrao` | `normas` (275) |
| `inconsistencias_importacao` | `id` | 136 | `fonte`, `tipo`, `sku_origem`, `detalhes` jsonb, `severidade`, `status` | `historico_importacoes` (parcial) |
| `parametros_curva_abc` | `metrica` | 2 | `limite_a = 0,80`, `limite_b = 0,95` | `config` |
| `grupo_produto` / `linha_produto` | `id` | 55 / 5 | `nome` | `produtos.grupo_produto` |
| `grupo_faturamento` / `parceiro` | `id` | 89 / 235 | `codigo`, `nome` | `faturamento_registros` |

**Views** (ambas com janela **dinâmica** = 3 meses completos anteriores a
`CURRENT_DATE`; hoje resulta em 01/08–31/10/2026):

- `vw_curva_abc` — somente `produtos.status = 'ATIVO'`, exclui `triangular`,
  calcula as duas métricas (`valor_vendido`, `quantidade`) e classifica com
  `limite_a`/`limite_b`. 472 linhas = 236 ativos × 2 métricas.
- `vw_curva_abc_auditoria` — mesma lógica **sem** o filtro de status
  (1.952 linhas = 976 × 2).

### 4.1) Mapeamento fino (campos que não têm par direto)

| Local | Supabase | Tratamento |
|---|---|---|
| `produtos.fabrica`, `tipo_produto` | `produtos.tipo` | mapear por dicionário |
| `produtos.pecas_por_unidade` | `produtos.pecas` | direto |
| `produtos.palete_cadastro` | `produtos.palete` | direto |
| `produtos.grupo_produto` (texto) | `grupo_produto.id` | dimensão normalizada |
| `produtos.lead_time_dias` | **não existe** | fica no parâmetro global (L = 3) |
| `produtos.pacote` | **não existe** | sem efeito: múltiplo de compra = 1 (D5) |
| `posicoes.capacidade/uso` | **não existe** | ver divergência 4 |
| `faturamento_registros.duplicado` | **não existe** | ver divergência 1 |
| `faturamento_registros.mes/ano` | derivado de `data_faturamento` | calcular |
| `carteira` | `estoque_atual.reservado` | D3 |
| `config` | `parametros_curva_abc` | só os limites ABC |

### 4.2) Regra de precedência de dados

1. Supabase é a única fonte operacional.
2. SQLite deixa de existir ao final (decisão aprovada), inclusive como cache.
3. Configuração local (URL do projeto, preferências de UI) vai para
   `QSettings`; nada de segredo em arquivo versionado.
4. `estoque_atual.disponivel` é **derivado** (`estoque − reservado`). A regra
   calcula `IP` a partir de `estoque` e `reservado`; a coluna só serve de
   conferência.

---

## 5) Regras de negócio definidas (rodada 2)

Registro normativo. As seis decisões abaixo estão **fechadas**; a implementação
ocorre na Fase 4, com teste em `tests/` para cada uma.

| # | Regra | Definição final | Situação |
|---|---|---|---|
| D1 | Desvio padrão | **Amostral** (denominador `n−1`), sobre os **92 dias** da janela; dia sem venda vale `0.0`; com `n < 2`, σ é **indefinido** (`None`, nunca `0` silencioso) | **implementada** — `rules.desvio_padrao_diario` + testes |
| D2 | Horizonte R | **7 dias** — o período é o dia; `d̄`, σ e `R` na mesma unidade | **já satisfeita** (`PERIODO_REVISAO_DIAS = 7.0`) |
| D3 | Carteira | **`estoque_atual.reservado`** representa os pedidos confirmados; **não existe** tabela de carteira separada | pendente (entra na migração) |
| D4 | Posição | **`IP = físico − reservado + trânsito`**, com as três parcelas em colunas distintas | **já satisfeita** (`rules.posicao_estoque_operacional`) |
| D5 | Arredondamento | `ceil` **somente** na quantidade final recomendada; múltiplo de compra = **1** | **já satisfeita** (`rules.converter_sugestao_transferencia` + teste) |
| D6 | Auditoria | Importações **permanentes**; alterações **24 meses**; logs técnicos **90 dias** | pendente (entra na migração) |

> **Efeito de D1 nos números:** σ aumenta em √(92/91) ≈ 0,549%, então ES, ROP e
> `Q` sobem na mesma proporção até o `ceil` final. Os totais de referência do
> trimestre (91.487 volumes / R$ 12.947.557,41 / 160 SKUs) **não** dependem de σ
> e continuam idênticos. A tabela `demanda_2026` já gravada no banco local está
> com o σ populacional antigo e precisa ser recalculada na próxima importação.

Notas de implementação:

- D1 — a guarda `n < 2 ⇒ σ indefinido` continua existindo para janelas curtas
  (ex.: primeiro mês de operação), mesmo que hoje `n` seja sempre 92.
- D2 — validar em código que a janela cobre `R` períodos (92 ≥ 7, ok).
- D3 — pedido faturado não pode permanecer em `reservado` (ver R2), senão a
  necessidade é descontada duas vezes.
- D4 — o banco **tem** `estoque_atual.disponivel`, mas ele é ignorado no
  cálculo: a regra soma `estoque − reservado + trânsito` para que as parcelas
  continuem auditáveis. A coluna `em_transito` passa a existir com R8
  (default 0), então D4 fecha sem alterar a fórmula.
- D5 — `ceil` é a última operação, depois de `Q = max(0, S − IP)`.

---

## 6) Pendências e decisões

### Fechadas antes de 14/11/2026

- **R1 — `fisico` inclui as reservadas.** É o total no galpão; por isso
  `IP = físico − reservado + trânsito` está correto.
- **R2 — faturamento sai do `reservado` imediatamente.** Se ficasse, a
  necessidade seria descontada duas vezes.
- **R3 — snapshot do schema.** Executado em 14/11/2026; resultados em §4 e §7.

### Fechadas em 14/11/2026

- **R4 — leitura single-tenant.** Todo usuário autenticado lê todas as
  relações; política `leitura_autenticada` (`for select to authenticated
  using (true)`) nas 13 tabelas.
- **R5 — escrita só por RPC `security definer`.** O cliente não recebe
  `INSERT/UPDATE/DELETE`; importação, cadastro e parâmetros passam por funções
  transacionais. `service_role` continua fora do app.
- **R6 — aceitar 31.946 linhas.** As 85 duplicatas são cópias exatas; a
  contagem fica documentada no invariante e nada muda no cálculo.
- **R7 — inserir os 72 legados** em `produtos` com `status = 'LEGADO'`
  (e respectivo `estoque_atual`), fora de demanda/ABC/reposição.
- **R8 — criar `estoque_atual.em_transito numeric(16,3) default 0`.**
  Valor permanece 0 até existir fonte; a fórmula de D4 não muda.
- **R9 — ABC operacional só com ATIVO.** Confirmado que a referência antiga
  (43/33/84 e 44/36/80) incluía 6 SKUs não-ATIVO no denominador; o número
  operacional passa a ser 43/32/79 e 44/35/75 entre os 154 ativos que
  venderam (+82 ativos sem venda, em C). A view de auditoria continua com
  todos os SKUs.
- **R10 — reserva negativa vira 0 + inconsistência.** O SKU 90220
  (`reservado = −620`) passa a contar com reserva 0 e o caso é registrado em
  `inconsistencias_importacao` como aviso; a posição fica 1, não 621.

Script: `supabase/migracoes/01_seguranca.sql` (executar uma vez no SQL
Editor, como owner; idempotente).

### Aberta em 14/11/2026

Estas três decisões travam a reposição (Fase 2) porque os parâmetros físicos
existem **apenas** no SQLite:

- **R11 — parâmetros da posição.** `capacidade`, `uso_por_pallet`,
  `laco`, `altura`, `observacao` (275 posições, todos preenchidos) e os
  opcionais `confirmacao_pedido_pallet`/`estoque_seguranca_manual` não existem
  no Supabase. Opções: (a) criar `posicao_operacional` 1:1 com `localizacao` e
  importar as 275 linhas; (b) manter num arquivo local (JSON/xlsx);
  (c) derivar de `configuracao_paletizacao` (perde capacidade e ocupação).
- **R12 — N:N de posições.** `produto_localizacao` tem 501 vínculos para 275
  posições e alguns SKUs ocupam 3+ posições. A tela de reposição mostra **uma**
  linha por SKU. Opções: (a) agregar por SKU (soma de capacidade, posição
  representativa = menor rua/nível/posição); (b) uma linha por SKU×posição;
  (c) considerar só o vínculo primário.
- **R13 — norma de transferência.** As 275 `normas` locais (todas
  personalizadas) não estão no Supabase; `configuracao_paletizacao.norma_palete`
  é outra grandeza. Opções: (a) criar `norma_transferencia`
  (`produto_sku`, `usar_personalizada`, `norma_personalizada`) e importar as
  275; (b) usar sempre `norma_palete`; (c) arquivo local.

---

## 7) Divergências reais entre SQLite e Supabase

Levantadas do snapshot, não são hipóteses.

1. **Duplicatas não foram materializadas.** `faturamento` tem **31.946**
   linhas; o SQLite tem 32.031. A diferença de 85 é exatamente o conjunto de
   duplicatas exatas, descartado pelo índice único
   `(numero_unico, sequencia, produto_sku)`. Não existe coluna `duplicado`.
   **Decisão R6**: aceito — são cópias exatas, sem perda de cálculo.
2. **72 produtos legados estão fora do banco.** Não estão em `produtos`
   (976 × 1.048) nem em `estoque_atual` (964 × 1.036) — a FK
   `estoque_atual.produto_sku → produtos.sku` impede o vínculo.
   **Decisão R7**: inserir em `produtos` com `status = 'LEGADO'` e o
   respectivo `estoque_atual`, fora de demanda/ABC/reposição.
3. **Estoque semântico.** `estoque` é `numeric(16,3)` **nullable**: `null` =
   "sem saldo informado", distinto de `0` e de negativo. `disponivel` é
   derivado e pode divergir. Não havia coluna de trânsito — **R8** cria
   `em_transito` (default 0), então D4 fecha sem mudar a fórmula.
4. **Endereçamento incompleto.** `localizacao` (497) tem só `rua/nivel/posicao`:
   **sem capacidade, sem ocupação e sem laço/altura**. `produto_localizacao`
   (501) guarda só o vínculo — e agora é **N:N** (um SKU em várias posições),
   enquanto o app antigo assumia **uma posição por produto** (`posicoes` = 275).
   As 275 posições locais têm capacidade, laço, altura, uso/pallet e observação
   **preenchidos**; sem esses campos não há como calcular ocupação, déficit nem
   overloading. Ver R11/R12.
5. **Paletização reduzida.** `configuracao_paletizacao` tem 136 linhas contra
   275 normas locais, e essas 275 são **todas** personalizadas
   (`usar_personalizada = 1`). Além disso, `norma_palete` (unidades/palete) não
   é a mesma coisa que a *norma de transferência* sobrescrita que o app usa.
   Ver R13.
6. **RLS sem política.** As 13 tabelas têm RLS **ligado** e `policies = []`;
   grants existem **apenas** para `service_role`. **Resolvido por
   `supabase/migracoes/01_seguranca.sql`** (R4/R5): leitura liberada,
   escrita continua restrita a RPC.
7. **Janela das views é móvel.** `vw_curva_abc` usa
   `date_trunc('month', CURRENT_DATE) - 3 months`; em novembro/2026 dá
   01/08–31/10, mas em dezembro passa a 01/09–30/11. A view de auditoria não
   filtra `status`, a principal filtra `ATIVO`.
8. **Parâmetros incompletos.** Só `limite_a`/`limite_b` vivem no banco; `L=3`,
   `R=7`, `z=1,645`, `D=92` continuam em código (`config.py`).
9. **Histórico de importação ausente.** `inconsistencias_importacao` (136)
   guarda problemas, não execuções: não há fonte/versão/início/fim por carga,
   como D6 exige.

### 7.1) Divergências já conhecidas das amostras (mantidas)

- Snapshot de estoque inconsistente: Junho = Julho = Setembro (arquivos
  idênticos); agosto em `.xls` ilegível sem `xlrd`.
- `Curva A.B.C.xlsx` inclui cópia duplicada (+R$ 34.919,70) e rotula valor
  como "QTD. VENDA".
- ABC por valor ≠ por volume (43/33/84 × 44/36/80) — ambos mantidos.
- 28 SKUs faturados no ano fora da janela do trimestre.

---

## 8) Fases

| Fase | Entrega | Critério de conclusão |
|---|---|---|
| 0 | Saneamento de amostras e baseline | suíte verde (104 passed, 1 skipped) — **concluída** |
| 1 | Snapshot do schema + matriz coluna a coluna | **concluída** em 14/11/2026 (§4, §7) — pendências R4–R8 |
| 2 | Cliente Supabase, repositórios, UoW, injeção na Fachada | leitura de produtos/faturamento/estoque funcionando autenticado |
| 3 | Auth + RLS + RPC de escrita | usuário sem permissão não lê nem escreve |
| 4 | Regras D1–D6 | testes novos + comparação com os números de referência |
| 5 | UI/ponte (seleção de curva, avisos de origem) | painel de 12 indicadores inalterado |
| 6 | Paridade e remoção do SQLite | 91.487 / R$ 12.947.557,41 / 160 SKUs conferidos |

### Entregue na Fase 2 (14/11/2026)

- `src/gestao_estoque/supabase/` — `config` (valida https e proíbe
  `service_role`), `client` (PostgREST: filtros, paginação, contagem, RPC,
  tradução de erro), `auth` (senha, refresh automático, logout,
  `TokenStore` abstrato) e `errors`.
- Sem dependência nova: transporte via `urllib`, injetável para teste.
- `tests/test_supabase_cliente.py` — 14 testes, sem rede.
- `repositories/supabase_estoque.py` — leitura de `estoque_atual` com D3/D4/R10
  aplicados na borda: `sem_saldo` explícito, reserva negativa → 0 +
  inconsistência e posição sempre recalculada (a coluna `disponivel` é
  ignorada). 9 testes em `tests/test_supabase_estoque.py`.
- `supabase/migracoes/01_seguranca.sql` — leitura autenticada (R4), bloqueio
  de escrita direta (R5) e `em_transito` (R8). **Executado em 14/11/2026**;
  conferência ok (13 políticas, `anon` sem leitura, escrita bloqueada).
- `supabase/auditoria/02_verificacao_dados.sql` — os 3 blocos executados;
  faturamento e estoque conferidos (§9.1/§9.2).
- `repositories/supabase_cadastro.py` — cadastro (`produtos`) com dimensões
  `empresa`/`grupo_produto` resolvidas e cruzamento **por SKU** com o estoque;
  `disponivel` recebe a posição calculada (D4), nunca a coluna do banco.
  12 testes em `tests/test_supabase_cadastro.py`.
- `repositories/supabase_faturamento.py` — vendas por período com intervalo
  fechado (`and=(...lte...)`), exclusão de triangulares e paginação por `id`.
  9 testes em `tests/test_supabase_faturamento.py`.
- Cliente: filtros compostos `and`/`or` (expressão crua) — necessário para
  intervalo na mesma coluna. Teste em `test_supabase_cliente.py`.
- **Validado contra a API real** (usuário de teste, 14/11/2026): 9.852 linhas
  no trimestre (9.266 válidas → 91.487 vol / R$ 12.947.557,41 / 160 SKUs),
  976 produtos (236 ATIVO), 964 posições de estoque, 142 com `faturado_periodo`.
- **Posições e paletização (14/11/2026)** — migrações `03_operacional.sql`
  e `04_importar_posicoes.sql` aplicadas: `localizacao` +94 endereços (591
  total, 136 com capacidade), `produto_localizacao` substituído (274 links,
  backup com 501), `configuracao_paletizacao` substituída (274 linhas, todas
  com `usar_personalizada=true` e `norma_transferencia`, backup com 136).
  - `repositories/supabase_posicoes.py` — agregação por SKU (R12), override de
    capacidade, endereço representativo. 0 mismatches de laço/altura vs. local.
  - `repositories/supabase_normas.py` — 274 normas, 0 mismatches.
  - `services/demanda_2026.py` — cálculo puro (D1 σ amostral, R9 ABC só
    ATIVO); reproduz exatamente 43/32/161 e 44/35/157 e 91.487/R$ 12.947.557,41.
    8 testes em `tests/test_demanda_2026.py`.
  - `services/dados.py` — `DadosOperacionais` (UoW) com `carregar_sqlite` e
    `carregar_supabase`; `normalizar()` aceita conn ou Dados. `estoque_service`
    agora consome `DadosOperacionais` (23 call sites migrados), mantendo a
    assinatura `conn | Dados` para compatibilidade.
  - Capacidade total: 7.541 (Supabase) vs. 7.577 (local) — diferença de 36
    corresponde ao SKU 1970, que não existe no cadastro mestre e foi
    excluído (decisão do usuário).
- **Falta**: injeção do Supabase na `Fachada` (Fase 5) e paridade da UI.

### Entregue na Fase 3 (14/11/2026)

- `supabase/migracoes/05_rpcs_escrita.sql` — tabelas auxiliares
  (`config_app`, `log_inconsistencias`), índices únicos para upsert e 5 RPCs
  `SECURITY DEFINER`: `rpc_salvar_produto`, `rpc_salvar_posicao`,
  `rpc_definir_criterio_abc`, `rpc_obter_criterio_abc`,
  `rpc_registrar_inconsistencia`. **Executado e validado** (round-trip de
  produto, critério e inconsistência OK).
- `repositories/supabase_escrita.py` — `RepositorioEscrita` com wrappers
  tipados para as RPCs.
- `supabase/auth.py` — `TokenStoreDPAPI`: persistência da sessão protegida
  pelo DPAPI do Windows via `ctypes` (stdlib, sem dependência nova). Round-trip
  e limpeza validados.
- Escrita direta pelo cliente permanece bloqueada (R5); toda mutação passa
  pelas RPCs.

### Entregue na Fase 5 (14/11/2026)

- `config.py` — `SUPABASE_URL` e `SUPABASE_PUBLISHABLE_KEY` (chave publicável).
- `main.py` — gate de autenticação Qt (QInputDialog e-mail/senha) antes da
  criação da janela; `TokenStoreDPAPI` usado para sessão persistente;
  `Contexto` carrega `auth` e `cliente_supabase`.
- `ui/contexto.py` — campos `auth` e `cliente_supabase`.
- `ui/janela_web.py` — `Fachada` criada com `cliente_supabase`; carrega
  `DadosOperacionais` via `carregar_supabase` quando autenticado.
- `api/fachada.py` — `_fonte()` retorna `DadosOperacionais` (Supabase) ou
  `conn` (SQLite referência); `_usa_2026()`; `info_sistema` reflete a fonte;
  métodos de leitura (painel, detalhe, categoria_abc, listar_produtos,
  reposicao, normas, posicoes, giro, exportação) usam `_fonte()`. Escrita:
  `definir_criterio_abc`, `salvar_produto` e `salvar_norma` usam
  `RepositorioEscrita` (RPCs) quando em modo Supabase.
- `supabase/migracoes/06_importacao_lote.sql` — RPCs em lote
  `rpc_importar_faturamento_lote` e `rpc_importar_estoque_lote`.
- `repositories/supabase_escrita.py` — wrappers tipados incluindo importação
  em lote.
- **Concluído**: migração do `import_service` para as RPCs em lote; app opera
  exclusivamente no Supabase (SQLite mantido apenas como referência para testes).

### Entregue na Fase 6 (14/11/2026)

- `main.py` — removida a conexão SQLite (`connect`/`bootstrap`); app inicializa
  apenas via Supabase (auth gate + cliente).
- `ui/contexto.py` — `conn` agora opcional (`None` por padrão).
- `api/fachada.py` — `conn` opcional; `_fonte()` retorna `DadosOperacionais`
  (Supabase) quando disponível.
- Importação migrada para RPCs em lote (`_aplicar_supabase`).
- Suíte: 146 passed, 1 skipped (verde).

---

## 9) Invariantes de validação

A migração só é aceita se estes números se mantiverem. **Todos os do
faturamento já foram medidos no Supabase em 14/11/2026** (§9.1).

- **31.946** linhas em `faturamento` = 32.031 − 85 duplicatas exatas (R6) ✔
- triangulares no trimestre: **586 linhas / 60.450 volumes** sem as
  duplicatas; com elas, 607 / 61.303 (as 21 duplicatas triangulares somam
  853 volumes) ✔
- trimestre 01/08–31/10/2026: **91.487 volumes**,
  **R$ 12.947.557,41**, **160 SKUs**, **154 ATIVO** ✔
- `976` SKUs no cadastro; `1.048` produtos após R7 (72 legados marcados)
- ABC **somente ATIVO** (R9), 154 SKUs vendidos + 82 sem venda:
  valor `A=43/B=32/C=161`; volume `A=44/B=35/C=157`
- estoque: **964** linhas hoje; **32.921 unidades** depois de R7
  (26.886 atuais + 6.035 do legado 96030)

### 9.1) Faturamento medido no Supabase (14/11/2026)

| Indicador | Medido | Referência | Situação |
|---|---|---|---|
| `faturamento_total` | 31.946 | 32.031 − 85 | ✔ |
| `volumes_trimestre` | 91.487,000 | 91.487 | ✔ |
| `valor_trimestre` | 12.947.557,41 | 12.947.557,41 | ✔ |
| `skus_trimestre` | 160 | 160 | ✔ |
| `skus_ativos_trimestre` | 154 | 154 | ✔ |
| `triangulares_trimestre` | 586 | 607 − 21 duplicatas | ✔ |
| `volumes_triangulares_trimestre` | 60.450,000 | 61.303 − 853 | ✔ |
| `data_min` / `data_max` | 05/01 / 31/10/2026 | ano corrente | ✔ |

A conferência local (`faturamento_registros`, 14/11/2026) fecha a conta:
607 triangulares no trimestre, 21 delas marcadas como duplicadas, somando
853 volumes. **Paridade do faturamento comprovada.**

### 9.2) Estoque medido no Supabase (14/11/2026)

| Indicador | Medido | Leitura |
|---|---|---|
| linhas | 964 | 1.036 do extrato − 72 legados (R7 pendente) |
| `estoque` nulo | 754 | célula vazia no ERP = "sem saldo", não é zero |
| `estoque` zero | 46 | saldo zero explícito |
| positivos | 164 | — |
| soma `estoque` | 26.886 | + 6.035 do legado 96030 = 32.921 |
| soma `reservado` | 4.957 | igual ao extrato |
| `reservado > estoque` | 7 | posição negativa legítima (pedido acima do saldo) |
| `disponivel` vs `estoque − reservado` | 1 divergente | SKU 90220 (reserva −620), ver R10 |
| `disponivel` vs `estoque − |reservado|` | **0 divergentes** | o ERP usa o módulo da reserva nas 964 linhas |
| empresa do estoque | 15 (VAN) | **não** coincide com `produtos.empresa_id` = 13 |
| órfãos (estoque/faturamento) | 0 | FKs íntegras |

Conferência cruzada com `Produtos_Armazenados_Setembro_2026.xlsx` (extrato de
20/10/2026): 1.036 registros, 825 nulos, 46 zeros, 165 positivos, soma 32.921,
reservado 4.957, os mesmos 7 casos de `reservado > estoque` e a mesma única
divergência de `disponivel`. A diferença para o Supabase é exatamente o
conjunto de 72 SKUs legados (71 nulos + o 96030 com 6.035 unidades).

### 9.3) Leitura autenticada pela API (14/11/2026)

Usuário de teste comum (sem `service_role`), biblioteca do app:

| Leitura | Resultado |
|---|---|
| `faturamento` no trimestre (todas) | 9.852 |
| vendas válidas (sem triangular) | 9.266 → 91.487 vol / R$ 12.947.557,41 |
| SKUs com venda | 160 |
| `faturamento` no ano (válidas) | 29.866 = 31.946 − 2.080 |
| `produtos` | 976 (236 ATIVO) |
| `estoque_atual` | 964 posições, 26.886 un., 754 sem saldo |
| `vw_curva_abc` | 472 = 236 × 2 métricas; A/B/C 43/32/161 e 44/35/157 |
| `faturado_periodo > 0` | 142 SKUs |
| inconsistências detectadas | 1 (SKU 90220, R10) |

Os três repositórios de leitura (estoque, cadastro, faturamento) rodaram
contra a API real e devolveram exatamente os invariantes acima.

---

## 10) Riscos

| Risco | Mitigação |
|---|---|
| RLS inexistente ou permissiva demais | bloco A do snapshot antes de qualquer escrita |
| Rede instável interrompe importação | RPC transacional + `inconsistencias_importacao` |
| Remoção do SQLite quebrar recurso esquecido | remoção só na Fase 6, após paridade |
| Diferença de arredondamento NumPy/`numeric` | manter precisão interna; arredondar só na saída |
| `service_role` vazando para o executável | revisão de empacotamento + teste que falha se a string aparecer |
