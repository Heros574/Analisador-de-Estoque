# CONTEXTO PARA IA — CONTROLE DE REPOSIÇÃO E ESTOQUE / SANKHYA

> **Documento de transferência de contexto (handoff)** — elaborado em 15/10/2026 a partir da conversa com o usuário e da inspeção dos arquivos Excel disponíveis. Este documento descreve o que foi feito, a lógica identificada, o que ainda falta e as condições para a próxima IA continuar o projeto com segurança.
>
> **Estado atual:** versão operacional **parcial** referente a **01/07/2026–30/09/2026**. Faturamento mensal foi importado; **estoque e carteira históricos em 30/09 não foram apurados**. **Não é seguro gerar pedidos de reposição automaticamente ainda.**

## 0. INSTRUÇÃO INICIAL À PRÓXIMA IA

Você continuará um trabalho de modernização/atualização de uma planilha Excel de controle de estoque, giro, paletização e reposição, alimentada com exportações do ERP Sankhya. **Leia este documento e abra os arquivos efetivos antes de alterar qualquer fórmula, macro ou dado.** Priorize a integridade funcional e a rastreabilidade, não apenas a aparência. Não invente dados ausentes. Preserve o `.xlsm` original e entregue edições como cópias versionadas até que o usuário peça explicitamente a substituição de um arquivo. O objetivo imediato é tornar a cópia realmente utilizável com base histórica fechada em **30/09/2026**, acrescentando outubro somente quando o usuário disponibilizar os dados e confirmar a mudança do período de referência.

### Resumo executivo

- **Empresa:** código **4**, `VAN DISTRIBUIDORA DE PRODUTOS LTDA`.
- **ERP:** Sankhya Om. Usuário tem acesso ao dashboard **Produtos Faturados** e ao **Comercial → Consulta → Portal de Vendas**, mas informou que **não tem acesso ao Extrator de Dados**; também não localizou/acessou os caminhos sugeridos de Análise de Giro e Gerente On-line.
- **Intervalo escolhido:** 01/07/2026 a 30/09/2026, **sem outubro**.
- **Dados já obtidos:** quatro exportações do dashboard Produtos Faturados (uma geral e uma de cada mês julho, agosto e setembro), além do cabeçalho de documentos do Portal de Vendas.
- **Novos produtos/códigos nas exportações:** **1.036 códigos distintos**.
- **Faturamento quantitativo:** julho **34.192**, agosto **29.719**, setembro **29.839**; **total 93.750 unidades**, média **31.250 unidades/mês** no conjunto de produtos. **Esses valores são quantidades, não reais.**
- **Produtos com FATURADO > 0 por mês:** 164 (jul), 156 (ago), 142 (set).
- **Cópia criada:** `CONTROLE_REPOSICAO_JUL_SET_2026_MACROS.xlsm`, derivada de `PLANILHA ATUALIZADA - COM ENTRADA DE PRODUTOS MANUAL.xlsm`.
- **Macros:** o componente binário `xl/vbaProject.bin` da cópia é **byte a byte idêntico ao original** (SHA-256 `4edd386174cadc8dbe8ea187bcd7febe98673625690c831c2867d11f166b33d9`). Isto **não comprova que as macros executam sem erro** no novo layout.
- **Flag de proteção no arquivo novo:** `LEIA-ME!B12 = NÃO`. Não alterar para `SIM` sem conferir e importar **estoque e carteira de pedidos históricos em 30/09**, testar os cálculos e validar com usuário.
- **Limitação estrutural importante:** o cadastro/faturamento alcança 1.036 produtos, mas as abas legadas de reposição, normas e endereçamento têm aproximadamente **286 linhas parametrizadas**; não presumir que todos os 1.036 já estejam atendidos por elas.

## 1. ARQUIVOS E SUA FUNÇÃO

> Mantenha os nomes ao importar ou trate-os explicitamente em código. Uma IA que receba apenas este `.md` **não terá automaticamente acesso aos arquivos**; é necessário anexar também, sobretudo, a cópia `.xlsm`.

| Arquivo | Papel | Situação |
|---|---|---|
| `PLANILHA ATUALIZADA - COM ENTRADA DE PRODUTOS MANUAL.xlsm` | Planilha principal **original**; referência da lógica, layout e macros | **Não modificar** |
| `CONTROLE_REPOSICAO_JUL_SET_2026_MACROS.xlsm` | **Cópia de trabalho atualizada** para julho–setembro de 2026 | Ponto de partida para próximos ajustes |
| `produtos faturados_julho.xls` | Produtos faturados no intervalo **01/07–31/07/2026** | Importado |
| `produtos_faturados_agosto.xls` | Produtos faturados no intervalo **01/08–31/08/2026** | Importado |
| `produtos_faturados_setembro.xls` | Produtos faturados no intervalo **01/09–30/09/2026** | Importado |
| `Produtos_Faturados.xls` | Exportação geral do dashboard; apoio para cadastro e leitura da estrutura de colunas | Fonte complementar; **não usar o estoque como saldo de 30/09** |
| `Cabecalho_da_Nota_Faturadas e etc.xls` | Cabeçalhos de documentos fiscais/comerciais do Portal de Vendas; sem granularidade garantida de itens | Não suficiente para reconstruir carteira histórica sozinho |
| `Consolidado_Sankhya_Julho_a_Setembro_2026.xlsx` | Consolidação intermediária com abas `Resumo`, `Giro Jul-Set`, `Produtos Originais`, `Snapshot Estoque` e `Pendências` | Apoio à auditoria e cruzamento dos dados |

**Origem e natureza:** as exportações `.xls` são arquivos no formato Excel binário antigo (OLE/BIFF); as planilhas `.xlsm`/`.xlsx` são arquivos Office Open XML. Nunca converta/reescreva um `.xlsm` como `.xlsx` achando que o VBA será preservado. Antes de programar alterações, faça uma cópia de segurança e teste a biblioteca/estratégia de edição para a preservação de VBA, estilos, fórmulas, validações, nomes definidos e folhas ocultas.

## 2. INTENÇÃO DO USUÁRIO E DECISÕES TOMADAS

1. A planilha original estava desatualizada, contendo referências/dados de anos anteriores (ex.: posição diária do estoque de 2018, comentário/data de 2019, relatório de entrada de 2022). O usuário perguntou como atualizar tudo com dados do Sankhya.
2. Descobriu-se que o usuário tem **acesso operacional limitado**, sem Extrator de Dados. As instruções passaram a usar o dashboard **Produtos Faturados** e o **Portal de Vendas**.
3. No dashboard Produtos Faturados foi possível alterar o filtro **Período Faturamento**, empresa 4, e exportar os dados para Excel. Cada mês foi exportado separadamente. A coluna `FATURADO`/`FATUR` mudou com os períodos e foi usada como quantidade faturada no respectivo mês.
4. A tabela superior do Portal de Vendas exporta **cabeçalhos**; a grade inferior `Itens` mostra os itens do **documento selecionado**, não necessariamente de todos os documentos multisselecionados. O usuário testou selecionar todas as notas e a grade inferior continuou exibindo os itens de uma nota. Um relatório formatado de separação de material também não trouxe o consolidado necessário. **Não orientar a exportar uma nota por vez como solução padrão.**
5. O usuário decidiu não incluir outubro na base inicial: **somente julho a setembro de 2026**. Planeja fornecer outubro **ao fechamento do mês** para incorporá-lo futuramente.
6. O usuário quer os **pedidos que estavam pendentes em 30/09**, **não os pendentes atuais**. Pedidos anteriores a julho também podem contar se ainda estavam em aberto na data de corte. A situação atual `Pendente` do Portal **não é reconstrução histórica**.
7. Solicitou uma **cópia** da planilha, limpando os dados operacionais antigos e substituindo-os pelos novos de julho a setembro, **mantendo a lógica**. A cópia foi criada com a limitação de que estoque e carteira históricos ainda não estavam disponíveis.
8. Em seguida, pediu a lista de pendências e agora solicitou este arquivo de contexto para outra IA continuar o trabalho.

## 3. COMO ERA A PLANILHA ORIGINAL

**Nome:** `PLANILHA ATUALIZADA - COM ENTRADA DE PRODUTOS MANUAL.xlsm`.

Continha **9 abas**, algumas ocultas, muitas fórmulas e um projeto VBA incorporado. A estrutura principal (nomes de abas tal como encontrados):

| Aba original | Visibilidade original | Finalidade identificada |
|---|---|---|
| `Consolidado Posições` | Oculta | Somar capacidade, utilização e percentual de ocupação por posição física de estoque. Liga-se à aba `Controle de Reposição`. |
| `Consolidado Posições Projetado` | Oculta | Calcular uso/capacidade projetados, inclusive estimativas por palete, a partir da reposição planejada. |
| `Relatório de Reposição` | Visível | Saída de relatório; conteúdo salvo originalmente praticamente vazio, possivelmente populado por macro/fluxo de Excel. Necessita teste funcional. |
| `Plan1` | Oculta | Posição diária/movimentação de estoque por produto; exportação antiga de **27/08/2018 a 27/09/2018**. |
| `Carteira` | Oculta | Código do produto, descrição e quantidade na carteira de pedidos. |
| `Controle de Reposição` | Visível | Núcleo da operação: endereçamento, paletização, estoque, reserva, segurança, sugestões, confirmação de pedido e projeções. |
| `Norma para Transferência` | Visível | Normas padrão/personalizadas de paletização e transferências; habilitação por produto. |
| `Giro` | Visível | Média de vendas, giro diário, cobertura, participação e classificação ABC. |
| `Entrada de Produtos` | Visível | Relatório de produtos/estoque importado; antigo relatório emitido em **31/03/2022**. |

### 3.1. Campos importantes em `Controle de Reposição`

Aba de aproximadamente 286 produtos/linhas configuradas. Cabeçalhos principais nas colunas:

- `A` Código Produto; `B` Descrição; `C` Und; `D` Rua; `E` Nível; `F` Posição;
- `G` Capacidade; `H` Laço; `I` Altura; `J` Norma por palete (`=H*I` em linhas exemplares);
- `K` Estoque; `L` Estoque - N0; `M` Pallets - N0; `N` Pallets arredondados; `O` Pallets;
- `P` Capacidade total/Posição; `Q` Capacidade total/Posição/Palete; `R` Overloading;
- `S` Estoque Virtual (Estoque - Carteira) Manual; `T` Estoque de Segurança; `U` Estoque Deficitário/Palete;
- `V` Estoque Virtual (Estoque - Carteira); `W` Sugestão de pedido/Palete; `X` Sugestão de pedido/Volumes;
- `Y` Confirmação de Pedido/Palete; `Z` Cubagem do Pedido/m³;
- `AA` Projeção de Estoque; `AB` Volumes do Pedido; `AC` Confirmação de Pedido Arredondado;
- `AO` Norma de Paletização Transferência (busca norma padrão ou personalizada).

A planilha usa funções como `VLOOKUP`/`PROCV`, `SUMIF`/`SOMASE`, `IF`/`SE`, `IFERROR`/`SEERRO`, `ROUNDUP`/`ARREDONDAR.PARA.CIMA`. **Não substituir fórmulas complexas por valores fixos.** Uma parte dos parâmetros é manual e deve ser conferida com o estoque, não apagada indiscriminadamente: endereço (rua/nível/posição), capacidade, unidades, laço, altura, paletização, cubagem e normas personalizadas.

### 3.2. Campos importantes em `Plan1`

Relatório antigo de posição e movimentos por produto. Cabeçalhos observados: código, descrição, unidade, saldo inicial, compra/produção, devolução, entrada por transferência, outras entradas, total entradas, vendas, bonificações, saídas por transferência, outras saídas, ajustes de inventário, total saídas, saldo parcial, pendência/empenho, saldo final, estoque mínimo, diferença, quantidade a ressuprir e cubagem. A planilha utiliza várias fórmulas por linha; essas fórmulas podem servir na futura reconstrução, mas dados da extração antiga não podem ser reaproveitados como estoque de 2026.

### 3.3. Campos importantes em `Norma para Transferência`

Código do produto; descrição; classificação ABC; giro diário; laço; norma padrão; norma personalizada; indicador `Usar norma personalizada?` com valores `SIM`/`NÃO`. A fórmula da transferência pode alternar entre norma padrão/personalizada usando esse indicador. **Manter a intenção dessas regras** ao expandir produtos e preencher endereços.

### 3.4. Regras principais de negócio inferidas

1. Identificar produtos **pelo código**, nunca pela posição da linha ou apenas pela descrição.
2. Calcular giro/média a partir de vendas faturadas **do período correto** e de unidades compatíveis.
3. Determinar estoque disponível/virtual descontando os pedidos ainda pendentes e as reservas conforme as regras concretas do ERP (não duplicar descontos).
4. Aplicar estoque de segurança conforme dias de cobertura/parâmetros do produto.
5. Converter necessidade em volumes/paletes usando as regras físicas do produto.
6. Permitir sugerir e confirmar pedidos; calcular projeção de ocupação da armazenagem e relatórios.
7. Preservar diferenciação entre normas de transferência **padrão** e **personalizada**.

**Importante:** estes são os objetivos/raciocínios reconstruídos pela análise de colunas e fórmulas. A regra comercial completa e o comportamento exato de cada macro **não foram auditados ou homologados**.

### 3.5. Problemas identificados na versão original

- Dados históricos ultrapassados: 2018 (`Plan1`), 2022 (`Entrada de Produtos`) e indicação de atualização de 2019.
- Intervalos de busca legados limitados, por exemplo até a linha `1000` ou até produtos nas linhas `287`/`298`.
- Referência a livro externo antigo (na origem havia um vínculo com `Estoque Atualizado (3).xls` / aba `Matriz`, relacionado ao outro computador).
- **93 células com erro armazenado na versão original**: 41 em `Controle de Reposição`, 12 em `Norma para Transferência` (muitas `#N/A`) e 40 em `Giro` (muitas `#REF!`).
- O modelo físico continha apenas aproximadamente 286 produtos configurados, insuficiente para supor cadastro físico automático dos 1.036 códigos atuais.

## 4. DADOS DO SANKHYA UTILIZADOS

### 4.1. Dashboard `Produtos Faturados`

Filtros usados: empresa **4 — VAN DISTRIBUIDORA DE PRODUTOS LTDA**, período de faturamento em cada mês, com exportação das grades em `.xls`. A interface mostrava colunas semelhantes a:

`Cód. Emp.`, `Empresa`, `Cód. Prod.`, `Produto`, `Estoque`, `ESTQFABALMGAL`, `RESERVADO_OC`, `RESERVADO`, `Produzir`, `Disponível`, `FATURADO` (ou `FATUR`) e `RESERVFABALMGAL`.

Nos três arquivos mensais, **1.036 códigos de produtos estavam presentes em cada exportação**; o campo `FATURADO` variou mensalmente. A interpretação adotada é **quantidade faturada no intervalo filtrado**. Ainda é necessário confirmar a unidade de medida e o tratamento de devoluções/cancelamentos, especialmente se a reposição exige demanda líquida.

| Mês | Janela | Total da coluna de quantidade faturada | Produtos com venda > 0 |
|---|---|---:|---:|
| Julho | 01/07–31/07/2026 | 34.192 | 164 |
| Agosto | 01/08–31/08/2026 | 29.719 | 156 |
| Setembro | 01/09–30/09/2026 | 29.839 | 142 |
| **Julho–setembro** | 01/07–30/09/2026 | **93.750** | Não somar contagens mensais como produtos únicos |

**Verificação executada:** os dados efetivos da aba `Faturamento Jul-Set` da nova cópia têm 1.036 códigos únicos; as somas das colunas C/D/E resultam exatamente em 34.192/29.719/29.839. A cópia Excel passou em teste de integridade ZIP/CRC. Isso **não equivale a validação de todos os cálculos do Excel**.

### 4.2. Estoque exibido no dashboard ≠ estoque em 30/09

Ao comparar as exportações mensais, os campos de estoque apresentavam os mesmos valores nos arquivos de julho e agosto, enquanto o faturamento mudou. A interpretação mais segura é que os saldos de estoque representam **posição consultada no dia da exportação**, não necessariamente o saldo histórico dos períodos selecionados. No arquivo intermediário há referência à emissão de **15/10/2026**. **Não transportar esses saldos para a posição de 30/09.** Mantê-los apenas como snapshot contemporâneo/de auditoria, com data e origem explícitas.

### 4.3. Portal de Vendas

Acesso confirmado: **Comercial → Consulta → Portal de Vendas**. Usuário acessou `Nota de Venda` e `Pedido de Venda` e exportou `Cabecalho_da_Nota_Faturadas e etc.xls`. Em prints, o Portal retornou **1.442 notas** em uma consulta e **2.250 pedidos** em outra; esses números são resultados de filtros exibidos, **não totais homologados de venda nem de pendência**.

A exportação da grade **superior** contém informações dos documentos; a grade **inferior Itens** mostra a nota/pedido ativo e não agregou automaticamente os itens das centenas de documentos selecionados. Uma opção de `Relatórios Formatados → SEPARACAO DE MATERIAL` foi testada, mas não forneceu o consolidado solicitado. **Não confundir arquivos de cabeçalhos com detalhamento por item.**

No Portal existe seleção `Situação do item → Pendente`, mas ela reflete o estado da consulta no momento atual. Isso **não prova** quanto estava pendente em **30/09**; pedidos faturados em outubro podem ter sido pendentes em setembro e hoje constarem como atendidos.

## 5. COMO A NOVA CÓPIA FOI MONTADA

**Arquivo principal de trabalho:** `CONTROLE_REPOSICAO_JUL_SET_2026_MACROS.xlsm`.

### 5.1. Abas e mudanças na cópia

| Aba da cópia | Origem/alteração | Estado atual |
|---|---|---|
| `Consolidado Posições` (oculta) | Mantida a estrutura/fórmulas do original | Depende do controle operacional; não tratar zeros atuais como ocupação validada |
| `Consolidado Posições Projetado` (oculta) | Mantida a estrutura/fórmulas do original | Projeções dependem de estoque/pedidos válidos |
| `Relatório de Reposição` | Mantida como saída | Ainda requer teste da macro/geração |
| `Plan1` (oculta) | Limpos dados de movimentação de 2018; título informa ausência da posição histórica | **Sem movimentos jul–set de 2026**; fórmulas-modelo continuam presentes |
| `Carteira` (oculta) | Limpos registros anteriores; título adverte pendência de 30/09 não apurada | **Sem carteira histórica** |
| `Controle de Reposição` | Estrutura e parâmetros físicos retidos para códigos reconhecidos; buscas/indicadores ajustados, com trava em campos críticos | **Não liberar sugestões ainda** |
| `Norma para Transferência` | Mantidos códigos e parâmetros manuais pertinentes; buscas ampliadas | Exige validação e ampliação do cadastro físico |
| `Giro` | Reconstruída a base de 1.036 códigos, ordenados/organizados para análise e ABC | Média e classificação a recalcular pelo Excel; coberturas dependem de saldo válido |
| `Entrada de Produtos` | Antiga extração substituída por cadastro atualizado de 1.036 códigos, empresa 4, sem saldos históricos falsos | A coluna K traz média mensal de jul–set por fórmula |
| `Faturamento Jul-Set` | **Nova aba**, fonte quantitativa mensal | Dados de julho/agosto/setembro; total, média mensal e média diária calculados |
| `LEIA-ME` | **Nova aba**, instruções, rastreabilidade e travas | Define janela de análise e bloqueio de reposição |

### 5.2. Fluxo de dependências de dados

```text
Sankhya: Produtos Faturados (JUL, AGO, SET)
           │
           ▼
[Faturamento Jul-Set]
  A Código | B Descrição | C Julho | D Agosto | E Setembro
  F Total  | G Média/mês | H Média/dia | I Estado estoque histórico
           │ média (G)
           ▼
[Entrada de Produtos] (C código, D descrição, K média)
           │
           ▼
[Giro] (média, giro diário, participação e classificação ABC)
           │                          ┌─────────────────────────────┐
           └─────────────────────────►│ Norma para Transferência    │
                                      └──────────────┬──────────────┘
                                                     │
[Estoque em 30/09] ───────────┐                      │
[Pedidos pendentes em 30/09] ─┼──► [Controle de Reposição] ◄─┘
[Parâmetros de armazenagem] ──┘       │
                                      ├──► [Consolidado Posições]
                                      ├──► [Consolidado Posições Projetado]
                                      └──► [Relatório de Reposição]
```

Setas de estoque e carteira são **pendências**, não ligações já alimentadas com dados reais em 30/09.

### 5.3. Exemplos de fórmulas e convenções atuais

- Em `Faturamento Jul-Set`, dados ocupam **linhas 2:1037**: `F = SUM(C:E)`; `G = F/3` (média mensal); `H = G/30` (média diária **padronizada em 30 dias/mês**, não cálculo de 92 dias reais). A fórmula de cada produto depende dos dados mensais nas colunas C/D/E.
- Em `Entrada de Produtos`, cabeçalho na **linha 3**, cadastro inicia na **linha 4**; `K` faz busca da média mensal calculada na aba `Faturamento Jul-Set`, por código do produto. Os campos de estoque, reserva e disponível **estão vazios**, porque a posição histórica não foi obtida.
- Em `Giro`, cabeçalho na **linha 1**, cadastro inicia na **linha 2** e termina por volta da **linha 1037**. `E` busca média mensal em `Entrada de Produtos`; `D = E/30`; `G = E / total geral`; `H` acumula a participação; `I` classifica por faixas de 50%/80%: A antes de 50%, B antes de 80%, C demais. **Esses limites são os observados nas fórmulas da cópia** e não devem ser confundidos automaticamente com outras convenções de ABC.
- Em `Controle de Reposição`, vários cálculos de estoque, sugestões e projeções verificam `LEIA-ME!$B$12 = "SIM"`; quando a flag é `NÃO`, esses resultados ficam em branco. Isso é uma medida de segurança até validar a carteira e o estoque de 30/09.
- Em `Norma para Transferência`, fórmulas pesquisam dados em `Giro` e `Controle de Reposição`; o campo de opção de norma personalizada continua relevante.
- **Excel precisa recalcular** depois de abrir a nova cópia: no OOXML o arquivo define `calcMode=auto`, `fullCalcOnLoad=1`, `forceFullCalc=1`. Várias fórmulas novas não possuem cache de resultado no arquivo salvo; a ausência de erro cacheado **não garante ausência de erros após recálculo real no Excel**.

### 5.4. O que foi preservado e o que não foi

- Preservado: macros VBA binárias originais; nomes e estruturas das nove abas antigas, folhas ocultas, muitas fórmulas de negócio, layout técnico e dados manuais de endereçamento/paletização nos produtos reconhecidos.
- Atualizado: base do faturamento jul–set; cadastro de códigos do dashboard; fórmula de média; giro e ABC; orientação de data-base; aumento de alguns intervalos de PROCV.
- Removido dos **campos operacionais**: histórico anterior de `Plan1`, registros antigos de `Carteira`, antigos saldos em `Entrada de Produtos`. **As folhas e fórmulas-modelo continuam existentes**, inclusive áreas formatadas além das linhas preenchidas.
- **275 produtos** foram identificados com parâmetros físicos de endereçamento reaproveitados; **761 dos 1.036** não têm configuração física correspondente na cópia. Alguns podem não exigir endereço de depósito; isso deve ser definido com a operação antes de criar posições arbitrárias.
- Os **11 códigos da base antiga não encontrados na nova exportação** são: `1720`, `1840`, `1850`, `1910`, `1920`, `1940`, `2050`, `2060`, `2070`, `2094`, `2105`. **Não assumir venda zero nem descartar sem validação do cadastro.** Consultar a aba `Pendências` do consolidado intermediário.

## 6. PENDÊNCIAS REAIS PARA CONCLUIR A ATUALIZAÇÃO

As próximas extrações devem respeitar **posição histórica em 30/09/2026**, não o estado atual do sistema em 15/10/2026. Priorize:

### P0 — Condições para liberar a reposição (obrigatórias)

**P0.1. Estoque de 30/09/2026 por produto e local**

Requerer: código empresa, código produto, unidade, local/depósito, saldo inicial, entradas/saídas, saldo final em 30/09, bloqueios/reservas, disponível e metodologia de apuração. Pode exigir relatório **posição histórica de estoque**, Kardex ou conciliação de movimentos. Diferenciar saldo físico, saldo contábil, reservado e disponível; evitar reservas em duplicidade. Validar data de corte e hora do fechamento.

**P0.2. Carteira que estava pendente em 30/09/2026**

Requerer: `NUNOTA`/identificador único do pedido se disponível, empresa, código produto, quantidade originalmente solicitada, unidade, quantidade faturada/atendida **até 30/09**, data/hora dos atendimentos, cortes, cancelamentos, devoluções e saldo efetivo ainda pendente em 30/09. Incluir **pedidos abertos antes de julho** que ainda estavam parcialmente pendentes em setembro. **Não usar apenas o filtro atual "Pendente".**

Fórmula conceitual por item, sujeita às particularidades de operação:

`pendente_na_data = quantidade_solicitada_vigente_na_data - quantidade_atendida_ate_data - quantidade_cancelada/cortada_ate_data`.

Não subtrair cancelamento duas vezes se ele já estiver embutido na quantidade solicitada vigente. Vincular faturamentos ao **item de origem**, não apenas ao número impresso da nota. Considerar estornos, devoluções e situações/Tipos de Operação (TOP) conforme regras do negócio.

**P0.3. Movimentações jul–set por produto**

Se não existir posição histórica pronta: reconstruir a partir de saldo confiável e movimentos de **01/07 a 30/09/2026**, incluindo compras, produção, transferências, vendas, bonificações, devoluções, ajustes e reservas quando cabíveis. Usar no `Plan1` após conciliação; não transportar extrato de 2018.

### P1 — Qualidade de reposição/paletização

**P1.1. Cadastro físico dos produtos:** rua, nível, posição, capacidade, caixas por laço, altura, unidades por palete, regras especiais e volumes/cubagem. Validar 275 configurações herdadas; resolver pertinência dos 761 ainda não parametrizados.

**P1.2. Estoque mínimo e segurança:** cobertura desejada (dias), reposição mínima/máxima, lead time, periodicidade, lote mínimo, restrições por produto e as regras comerciais usadas de verdade. Não inventar parâmetros.

**P1.3. Custos e unidades:** tipo de embalagem, fator de conversão entre unidade/caixa/fardo/palete, custo unitário, cubagem e eventuais preços de compra. Validar se o campo `FATURADO` representa a mesma unidade de `Controle de Reposição`.

### P2 — Auditoria de dados e código

**P2.1. Validar 11 códigos antigos divergentes** e eventual substituição/obsolescência no cadastro Sankhya.

**P2.2. Revisar critérios de faturamento do dashboard:** incluir/excluir TOPs de venda, devoluções, notas canceladas, bonificações, transferências e quantidade líquida ou bruta. Confirmar filtros realmente usados em julho/agosto/setembro e necessidade de registro das datas no próprio arquivo-fonte.

**P2.3. Testar macros e integração Excel:** habilitar conteúdo apenas em ambiente confiável e sob controle do usuário, executar fluxos com uma **cópia de teste**, verificar eventos de abertura, geração de relatório, seleção de produtos, impressão, filtros, macros que referenciam índices de planilhas e intervalos antigos.

## 7. RISCOS TÉCNICOS ENCONTRADOS NA CÓPIA ATUAL

> **Não interpretar a cópia como homologada.** A validação executada foi estrutural e de consistência dos dados principais, **não** um teste de execução de todas as fórmulas/macros no Excel.

1. **Vínculo externo remanescente em fórmula:** apesar de o pacote `.xlsm` novo não conter o componente `xl/externalLinks` que existia na origem, a célula **`Controle de Reposição!AE1` ainda contém a fórmula `=[1]Matriz!G1`**, com valor/texto cacheado `ATUALIZADO - 07/02/2019 10:05`. A IA deve inspecionar a dependência e corrigir/retirar a referência obsoleta com segurança, não assumir que desapareceu integralmente.
2. **Sem posição de estoque e carteira histórica:** valores em branco **não são zero**; as tabelas de consolidação podem aparentemente mostrar zeros por causa de `SUMIF` em colunas vazias. **Não transformar em indicador operacional validado.**
3. **Trava parcial com flag:** várias fórmulas de reposição verificam `LEIA-ME!B12`, mas isso **não significa que todas as fórmulas ou todos os eventos VBA estejam bloqueados**. Auditar antes de habilitar.
4. **Escalas distintas de cadastro:** cadastro de faturamento tem 1.036 produtos, ao passo que parte do endereçamento/transferência permanece em ~286 linhas; existem fórmulas até ~1200 ou 1100, mas a configuração física **não foi preenchida** para 1.036 produtos. Faixas fixas precisarão ser redimensionadas quando a base crescer, de preferência por tabelas estruturadas sem quebrar VBA.
5. **Ausência de cache de resultados:** várias fórmulas novas têm resultado ainda não salvo/calculado; o Excel deve abrir e recalcular. Checar `#REF!`, `#N/D`, `#VALOR!`, `#DIV/0!`, circularidade e compatibilidade real com Office na máquina do usuário.
6. **ABC e ordenação:** a classificação usa participação acumulada, portanto a ordem por faturamento precisa permanecer coerente. Ao adicionar outubro ou novos produtos, ordenar/atualizar a base e confirmar os limites ABC antes de aceitar a classificação.
7. **Compatibilidade das macros:** VBA original preservado byte a byte, porém macros podem conter endereços ou quantidade de linhas codificados para a planilha antiga. Fazer testes antes de afirmar equivalência funcional.
8. **Unidade e forma de agregação:** 93.750 é soma da quantidade faturada no dashboard; ainda não foi validado se mistura unidade, caixa e fardo. É inadequado comparar esse total com m³/capacidade sem conversões por produto.
9. **Histórico para o futuro:** setembro fechado **não é** estoque de 15/10. Quando outubro for adicionado, separar o fluxo vendido de outubro da foto de estoque/pendentes de 31/10. Nunca reescrever o passado com os saldos atuais.

## 8. COMO CONTINUAR O TRABALHO — PLANO RECOMENDADO

### Etapa A — Validar antes de importar qualquer arquivo novo

- Trabalhar na cópia `.xlsm`; reservar original intocado.
- Abrir `LEIA-ME` e confirmar `B12 = NÃO`.
- Verificar integridade das abas e do componente `vbaProject.bin`.
- Recalcular no Excel em uma cópia de teste, revisar logs/erros de fórmulas e macros.
- Documentar fórmulas e dependências do núcleo de reposição; identificar referências externas remanescentes e intervalos fixos.

### Etapa B — Obter dados históricos faltantes do Sankhya

- Solicitar/gerar **estoque em 30/09**, de preferência pronto; se indisponível, Kardex com movimentações suficientes para reconstrução.
- Solicitar/gerar **pedidos e seus itens, atendimentos/cortes/cancelamentos até 30/09**, com vínculo item↔nota; incluir pedidos anteriores a julho ainda em aberto.
- Exigir identificação de **empresa, produto, unidade, depósito, tipo de movimento, data da ocorrência e status**, além de data de emissão/exportação.
- Se usuário não tiver acesso às consultas, preparar especificação de relatório ao responsável pelo Sankhya; não orientar procedimentos para contornar permissões.

### Etapa C — Importar, reconciliar e só depois liberar

- Guardar os novos relatórios brutos em abas de origem ou arquivos auxiliares imutáveis com rótulo de data-base.
- Normalizar código, empresa, unidade; tratar duplicidades e múltiplos locais com chaves compostas quando necessário.
- Calcular/somar saldos por produto, conferir com totais do relatório Sankhya e marcar divergências.
- Preencher `Plan1`, `Carteira` e `Entrada de Produtos` **conforme as respectivas semânticas**, sem zerar células desconhecidas.
- Validar cálculo de estoque virtual, segurança, sugestão em volumes/paletes, ocupação e relatórios para uma amostra de produtos de alto giro, baixo giro e sem venda.
- Somente após homologação alterar `LEIA-ME!B12` para `SIM`, mantendo opção clara de bloqueio/reversão.

### Etapa D — Outubro (somente quando o usuário enviar)

- O usuário pretende, **ao fim de outubro**, enviar uma nova exportação de `Produtos Faturados` referente a **01/10–31/10/2026**.
- Acrescentar o mês à base **sem apagar julho–setembro**. A política exata de média móvel (julho–outubro, últimos 3 meses, média ponderada etc.) deve ser combinada antes de alterar o cálculo.
- Se houver nova posição de estoque/carteira em **31/10**, identificar explicitamente a data de corte; se só houver faturamento de outubro, **não atualizar implicitamente estoque e carteira**.
- Versionar a entrega, por exemplo `CONTROLE_REPOSICAO_JUL_OUT_2026_MACROS.xlsm`, preservando uma versão de setembro.

## 9. CHECKLIST DE ACEITAÇÃO / TESTES

- [ ] Preservar o arquivo original e produzir cópia versionada funcional em `.xlsm`.
- [ ] Validar código VBA original quando a intenção for apenas atualizar dados; caso alterado, registrar diff e motivo.
- [ ] Comparar 1.036 códigos únicos entre fonte e `Faturamento Jul-Set`; conferir códigos vazios e duplicados.
- [ ] Reconferir totais: **34.192 / 29.719 / 29.839**, total **93.750**.
- [ ] Conferir métrica mensal/diária: média mensal em 3 meses; média diária padronizada em 30 dias/mês ou nova regra formalmente aprovada.
- [ ] Classificação ABC coerente com a ordenação por média/total faturado.
- [ ] Nenhum saldo de outubro aplicado retroativamente a 30/09.
- [ ] Dados de estoque históricos validados por empresa/local/produto e reconciliados com o Sankhya.
- [ ] Quantidades pendentes históricas por item com vinculação de faturamentos e cancelamentos.
- [ ] Conferir 275 produtos parametrizados, 761 sem posição e 11 códigos legados ausentes.
- [ ] Inspecionar `Controle de Reposição!AE1` (fórmula externa `[1]Matriz!G1`).
- [ ] Resolver referências quebradas, intervalos fixos, problemas de unidade e campos desconhecidos.
- [ ] Revisar fórmulas com Excel recalculado; não confiar só em caches armazenados.
- [ ] Validar macros que geram `Relatório de Reposição` e qualquer botão/evento relevante.
- [ ] Checar que `LEIA-ME!B12` continua `NÃO` até validação completa.
- [ ] Testar casos: sem venda, venda alta, estoque negativo, saldo 0 real, saldo desconhecido, pedido parcialmente atendido em outubro, norma personalizada e mais de um local por produto.
- [ ] Entregar changelog e limitações explícitas ao usuário.

## 10. O QUE NÃO FAZER

- **Não** usar o estoque extraído em 15/10 como se fosse de 30/09.
- **Não** usar apenas o status atual `Pendente` para representar pendência histórica em 30/09.
- **Não** confundir `Cabecalho_da_Nota` com relatório de itens vendidos.
- **Não** supor que os 1.036 produtos já tenham endereçamento ou norma cadastrada.
- **Não** apagar parâmetros físicos válidos só porque foram inseridos manualmente anos atrás; **validar** antes de remover/manter.
- **Não** presumir que a ausência de um código em um dashboard seja prova de descontinuação ou venda 0.
- **Não** transformar valor em branco/desconhecido em 0 automaticamente.
- **Não** executar macros não auditadas sobre o original nem permitir mudanças que alterem o Sankhya por engano.
- **Não** declarar a planilha homologada porque o VBA foi copiado ou porque o `.xlsm` abre sem erro aparente.
- **Não** adicionar outubro agora: o usuário decidiu iniciar com julho, agosto e setembro e fornecer os dados de outubro depois.

## 11. PEDIDO RESUMIDO PARA UMA NOVA IA

> **Continue a atualização da planilha Excel de estoque, giro e reposição conectada ao Sankhya, respeitando a data-base 30/09/2026.** Leia este documento e inspecione `PLANILHA ATUALIZADA - COM ENTRADA DE PRODUTOS MANUAL.xlsm` e `CONTROLE_REPOSICAO_JUL_SET_2026_MACROS.xlsm` antes de editar. Preserve macros e a lógica de reposição/paletização. Os dados de faturamento já foram integrados: 1.036 produtos, 34.192 unidades em julho, 29.719 em agosto, 29.839 em setembro. Ainda faltam o estoque, as movimentações e a carteira de pedidos como estavam em 30/09, assim como a validação dos parâmetros físicos e de 11 códigos antigos. Não utilize o estoque exportado em 15/10 nem os pendentes atuais como histórico. Mantenha a trava `LEIA-ME!B12 = NÃO` até que tudo seja reconciliado. Documente alterações, realize testes reais no Excel e só incorpore outubro após o usuário enviar o relatório correspondente.

---

### Proveniência e grau de confiança

- **Verificado diretamente nos arquivos:** nomes/visibilidade de abas; presença e igualdade binária do projeto VBA; quantidade de 1.036 linhas/códigos únicos no faturamento; totais mensais; estrutura de cabeçalhos e fórmulas exemplares; existência de `LEIA-ME!B12 = NÃO`; referência externa residual em `Controle de Reposição!AE1`; 93 erros cacheados no original; ausência de cache de resultados em diversas fórmulas novas; integridade dos pacotes `.xlsm`.
- **Registrado pela conversa e interface do usuário:** caminhos acessíveis no Sankhya, limitações de permissão, testes de exportação de notas/itens, necessidade de pendentes históricos, intenção de adicionar outubro depois.
- **Ainda precisa de comprovação operacional:** resultado das macros no Excel, integridade de todos os cálculos após recálculo, regras comerciais/financeiras específicas da empresa, unidade de medida por produto, saldos e pedidos em 30/09, critérios exatos da carteira e reposição.

**Fim do documento de contexto — versão 1.0, 15/10/2026.**
