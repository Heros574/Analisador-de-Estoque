# Documentação Técnica - Gestão de Estoque Desktop

## 1) Visão geral
Aplicativo desktop (PySide6) para gestão de estoque derivado da planilha Excel fornecida. Arquitetura em camadas: UI → services → repositories → domain → database/importers/exports. Banco SQLite persistente no perfil do usuário. Sem execução de macros VBA.

Stack: Python 3.12, PySide6 6.12+, openpyxl 3.1+, matplotlib 3.8+, xlrd 2.0+, pytest 9.1+.

## 2) Estrutura de pastas
```
src/gestao_estoque/
├── config.py
├── main.py                     # entry point: python -m gestao_estoque.main
├── database/      # conexão, schema, migrações (user_version)
├── domain/        # modelos + regras puras (rules.py)
├── repositories/  # CRUD por entidade
├── services/      # orquestração (estoque/import/export/bootstrap/backup)
├── importers/     # leitura controlada Excel/Sankhya + normalização (numeros.py)
├── exports/       # exportação xlsx/csv
└── ui/            # PySide6 (tema, widgets, páginas, janela)
tests/             # testes automatizados + golden fixtures (tests/fixtures)
scripts/diagnostics/  # utilitários de diagnóstico da planilha + dumps de referência
scripts/gerar_padrao_dados.py  # gera o PDF normativo de inserção/importação
data/samples/      # planilha original (golden) + bases 2026; aceita layout plano ou em subpastas
                   # (config.localizar_amostra resolve pelo nome do arquivo)
docs/              # manual do usuário + documentação técnica + PDF do padrão de dados
INICIAR_WINDOWS.bat
estoque.spec      # PyInstaller
requirements.txt
pyproject.toml
```

## 3) Regras de negócio (domain/rules.py)
Funções puras extraídas e validadas contra a planilha:
- `norma_palete(laco, altura)` = Laço×Altura (Controle!J)
- `norma_transferencia_usada(usar_personalizada, pers, padrao)` = IF(H="SIM", pers, padrao)
- `giro_diario(venda_media_mes)` = venda/30
- `estoque_seguranca(dias, giro_diario)` = dias×giro_diario (respeita override manual vindo de T sem fórmula)
- `estoque_deficitario_pallet(seg, virtual, norma)` = MAX(T-V,0)/norma
- `estoque_acima_demanda(estoque_virtual, estoque_seguranca)` = MAX(V-T,0) — sobra de estoque sobre a demanda de cobertura (estoque de segurança); complementa o déficit e alimenta o indicador **"Estoque excedente"**
- `sugestao_pallet(u, classe, norma_palete, seg, virtual)` conforme lógica aninhada da planilha
- `capacidade_total_posicao(cap, norma)` = cap + norma×3
- `overloading(nivel, cap, estoque, norma)` = Nível==0 ? MAX(estoque-cap,0) : MAX(estoque-norma,0)
- `projecao_estoque(conf_pallet, norma_transf, virtual)` = conf×norma_transf + virtual
- `volumes_pedido(conf_pallet, norma_palete)` = conf×norma_palete
- `cubagem_pedido(conf_pallet, norma_palete, cubagem_unit)` = conf×norma_palete×cubagem_unit (arredondado p/ 2)
- `fora_das_contas(sem_saldo, faturado, venda_media_mes)` = regra de **estoque vazio**: produto que veio da planilha/ERP sem saldo no galpão (célula de estoque vazia) **e** sem venda registrada não entra nas contas do estoque (indicadores e reposição); com venda, é mantido com estoque zerado.

## 3b) Capacidade e ocupação — dois conceitos distintos
O sistema representa **duas noções de capacidade** que não devem ser confundidas:

1. **Capacidade calculada das posições** (derivada da planilha): `Controle!P = capacidade + norma×3`
   (`capacidade_total_posicao`), na **unidade de cada produto**. Em `indicadores_dashboard`,
   `capacidade_total` = Σ P, `uso_total` = Σ `Controle!K` (estoque) e `ocupacao = uso_total/capacidade_total`
   (métrica da coluna D de *Consolidado Posições*). No dashboard aparece como **"Capacidade das posições"** e
   **"Ocupação atual/projetada"**.
2. **Capacidade física do armazém** (informada pela operação), em **paletes** — constantes em `config.py`:
   - piso (chão): **90** paletes (`CAPACIDADE_PISO_PALLETS`);
   - gôndolas: **558** paletes (`CAPACIDADE_GONDOLAS_PALLETS`);
   - total: **648** paletes (`CAPACIDADE_FISICA_PALLETS` = soma das duas).
   - Ocupação em paletes = Σ `Controle!O` (`pallets_n0`) → `Indicador.paletes_ocupados`.
   - Disponível = 648 − ocupado → `Indicador.paletes_disponiveis` (nunca negativo).
   - Ocupação física = ocupados/648 → `Indicador.ocupacao_fisica`.
   No dashboard aparecem como **"Paletes ocupados"**, **"Paletes disponíveis"** e
   **"Ocupação física"**.

> A planilha assume 4 paletes por posição (*Consolidado Posições Projetado*, coluna E = 4). O valor de 648
> vem da operação e **não** é derivado desse cálculo; por isso é exibido separadamente da capacidade das
> posições. Nenhuma regra de negócio existente foi alterada: os 648 apenas alimentam os novos indicadores físicos.

## 4) Importação segura
- Não executa macros VBA. Usa `openpyxl.load_workbook(..., data_only=True/False)`.
- `abrir_formulas()` abre em `data_only=False` para detectar se célula é fórmula (`startswith('=')`). Coluna T (20) de Controle: se **não** for fórmula → valor manual → persistido em `posicoes.estoque_seguranca_manual` e usado no cálculo.
- **Normalização compartilhada** (`importers/numeros.py`): `parse_numero` (BR/US, sufixo de unidade, vazio→`None`), `limpar_texto` (strip) e `eh_erro_excel` (sentinela `#N/A`, `#REF!`, `#DIV/0!`… → vazio). Usados por `excel_reader`, `sankhya_reader` e pela tela de Produtos (`_opcional`), garantindo que importar e digitar interpretem o mesmo valor da mesma forma.
- Prévia (`analisar`): valida estrutura e classifica em novos/existentes/duplicados/inválidos com as **mesmas regras** de `aplicar` (ver abaixo), retornando `PreviaImportacao`.
- Aplicação (`aplicar`): transacional (`transacao` com commit/rollback). Helpers `_produtos_efetivos`, `_descricoes_auxiliares` e `_codigos_auxiliares` compartilhados entre prévia e aplicação.
- **Regras de efetivação (alinhadas à inserção manual, que exige código *e* descrição):**
  - A **primeira ocorrência** de um código na Entrada prevalece; linhas repetidas viram "duplicados".
  - Descrição vazia/erro é recuperada das abas auxiliares; prioridade (a última não vazia prevalece): **Carteira < Controle < Norma < Giro < Plan1**.
  - Sem descrição em lugar algum ⇒ linha **inválida** (não importada).
  - Produtos só presentes em abas auxiliares (com descrição) são criados como cadastro mínimo para não descartar posições/giro/normas/carteira.
- Estratégias: `preservar_manual` (padrão), `atualizar`, `manter`. Campos marcados manualmente em `produtos.manual_fields` são preservados na primeira estratégia.
- **Estoque vazio ≠ estoque zero**: a célula de estoque vazia na origem marca `produtos.sem_saldo = 1` (`importers/numeros.celula_vazia` distingue vazio de 0 explícito). A prévia avisa quantos produtos vieram sem saldo e quantos deles ficarão fora das contas. Estoque informado à mão (campo manual) remove a marca.
- Banco: `user_version=5`. Migrações: `estoque_seguranca_manual` em `posicoes` (v2), `sem_saldo` em `produtos` (v3), `data_emissao` em `historico_importacoes` (v4) e colunas cadastrais 2026 (`status_cadastro`, `fabrica`, `tipo_produto`, `tercerizado`, `pecas_por_unidade`, `pacote`, `peso_unitario`, `palete_cadastro`, `grupo_produto`, `lead_time_dias`) + tabelas `faturamento_registros` e `demanda_2026` (v5).
- Padrão oficial documentado em `docs/padrao_insercao_importacao_dados.pdf` (gerado por `scripts/gerar_padrao_dados.py`).

## 4c) Regras Operacionais 2026 (Demanda Oficial, Curva ABC Dupla, Estoque de Segurança e ROP)

> **Decisões aprovadas em 14/11/2026.** Situação por decisão:
> **D1 implementada** — desvio padrão **amostral (n−1)** sobre os 92 dias, dia
> sem venda = `0.0`, e `None` (indefinido) quando há menos de 2 observações.
> **D2, D4 e D5 já estavam satisfeitas** pelo código — R = 7 dias, `IP = físico −
> reservado + trânsito` e `ceil` apenas na recomendação final.
> **D3 e D6 pendentes** — carteira confirmada = `estoque_atual.reservado` e
> auditoria em três categorias (importações permanentes; alterações 24 meses;
> logs técnicos 90 dias) entram junto com a migração.
> Plano, impactos e pendências: `docs/MIGRACAO_SUPABASE.md` §5–§6.

- **Uso exclusivo dos dados de 2026**: quando o banco contém a demanda de 2026 (`demanda_2026`), todos os cálculos operacionais de demanda, ABC, estoque de segurança, ponto de ressuprimento (`ROP`) e recomendação de transferência utilizam **exclusivamente** o faturamento de 2026 (`Faturamento 2026.xlsx`) e o cadastro atual (`Cadastro Produtos.xlsx`). Os 286 registros antigos da tabela `giro` são preservados para auditoria histórica, mas totalmente isolados das análises operacionais atuais.
- **Deduplicação e Triangulares**: `importers/faturamento_reader.py` preserva todas as `32.031` linhas na tabela `faturamento_registros` para rastreabilidade, marcando `duplicado = 1` nas `85` duplicidades exatas e `triangular = 1` nas operações com `Triangular == "Triangular"` (`607` linhas / `61.303` volumes no trimestre). Ambas são excluídas dos cálculos operacionais.
- **Janela Estatística**: últimos três meses completos (`01/08/2026` a `31/10/2026`, $D = 92$ dias corridos: `91.487` volumes e `R$ 12.947.557,41` em `160` SKUs com venda, sendo `154` com `STATUS == 'ATIVO'`).
- **Curva ABC Dupla (Volume e Valor)**:
  - Calculada independentemente para **Volume** (padrão operacional para transferência) e **Valor** (`R$`), com limites aprovados: **Classe A $\le 80\%$**, **Classe B $\le 95\%$**, **Classe C $> 95\%$**.
  - Seletor dinâmico entre Volume (`A=44, B=36, C=80`) e Valor (`A=43, B=33, C=84`, conferido com `Curva A.B.C.xlsx`) na interface e na `Fachada`, sem alterar indicadores físicos de paletes/ocupação.
- **Fórmulas Estatísticas (`domain/rules.py`)**:
  - Demanda média diária: $\bar{d} = \frac{\sum Q_t}{92}$.
  - Desvio padrão diário $\sigma$: **amostral** ($n-1$), calculado sobre os 92 dias do período, incluindo explicitamente os dias sem venda (`0.0`); com menos de 2 observações o desvio é indefinido (`None`).
  - Intermitência: identifica `dias_sem_venda = 92 - dias_com_venda`, $ADI = 92 / \text{dias\_com\_venda}$ e alerta quando $ADI > 1{,}32$ ou $\ge 80\%$ dos dias sem venda.
  - Lead time operacional confirmado: $L = 3$ dias (`config.LEAD_TIME_DIAS`, com suporte a override por SKU em `produtos.lead_time_dias`).
  - Nível de serviço de $95\%$ ($z = 1{,}645$): Estoque de segurança $ES = z \times \sigma \times \sqrt{L}$ e Ponto de ressuprimento $ROP = \bar{d} \times L + ES$.
  - Estoque-alvo $S = \bar{d} \times (L + R) + ES$ ($R = 7$ dias) e necessidade líquida $Q = \max(0, S - IP)$ quando $IP \le ROP$.
- **Distinção de Saldo e Elegibilidade de Transferência**:
  - `estado_estoque_produto`: distingue `"zero"` (zero explícito, ativo, participa de ruptura/ROP/transferência), `"sem_saldo"` (dado ausente na origem, bloqueia transferência baseada em saldo presumido), `"negativo"` (estoque físico, disponível ou reserva negativa, gera alerta de investigação) e `"normal"`.
  - Produtos `INATIVO` e `RACIONALIZAÇÃO` permanecem no histórico/ABC, mas não geram novas transferências; produtos `EXPORTAÇÃO` ficam separados do estoque doméstico; produtos ativos sem posição em `posicoes` permanecem visíveis com alerta `"Sem localização"` e recomendação de transferência bloqueada até o cadastramento da posição.

## 4b) Importação do estoque virtual Sankhya
- Detecção em `import_service.analisar`: a planilha padrão tem prioridade
  (aba `Entrada de Produtos`); se ausente, procura as âncoras `CODPROD` +
  `DESCRPROD` nas primeiras linhas de alguma aba (`.xls`/`.xlsx`/`.xlsm`) ou no CSV.
  Sem âncoras, a prévia retorna problema e nada é importado.
- Leitor em `importers/sankhya_reader.py` (`.xls` via `xlrd`, resto via
  `openpyxl`/csv): cabeçalho tolerante a variações
  (normaliza caixa/acentos/espaços; tabela de apelidos por campo), números em
  padrão BR (`1.234,56`, `2,00000`, `0,00 UN`), agregação por produto (soma de
  empresas/locais/parceiros) e descarte de linhas com `SITUACAO` de estoque de
  outra empresa (contabilizadas nos avisos).
- Mapeamento: `CODPROD`→codigo, `DESCRPROD`→descricao, `CODEMP`→empresa,
  quantidade→estoque, `RESERVADO`→reservado, virtual→disponivel,
  `FATURADO`→faturado, `CODVOL`→unidade.
  Coluna ausente no relatório = campo preservado (não zerado). `origem` do
  produto passa a `Sankhya` e o histórico registra a importação normalmente.
  No relatório "Produtos Faturados" as colunas `ESTQFABALMGAL`, `RESERVADO_OC`,
  `Produzir` e `RESERVFABALMGAL` são irrelevantes (ver `Contexto.txt`) e por isso
  não são mapeadas.
- **Vintage do extrato**: a data/hora de emissão do relatório (cabeçalho
  `Emissão:20/10/2026 11:42:16`) é extraída por
  `sankhya_reader.extrair_emissao` (regex tolerante a acentos e à hora
  ausente) e devolvida em `LeituraSankhya.emissao`. A prévia expõe
  `PreviaImportacao.data_emissao`; ao aplicar, o valor é gravado em
  `historico_importacoes.data_emissao` e em `config["vintage_dados"]`
  (`config.CHAVE_VINTAGE`). A planilha padrão **não** tem vintage.
  Se o extrato for **mais antigo** que o vintage já carregado, a prévia
  avisa (`_avisar_vintage`) que a importação substituirá dados mais novos por
  dados mais antigos. A tela de Importação mostra "Emitido em" (prévia e
  histórico) e o painel mostra "extrato de ..." na faixa de atualização.
- **Dimensão incorreta do ERP**: a exportação do Sankhya grava
  `<dimension ref="A1"/>` (dimensão inválida). Em modo `read_only` o openpyxl
  passa a ler **uma única linha**, e o cabeçalho nunca era encontrado;
  `sankhya_reader.detectar` agora chama `ws.reset_dimensions()` e limita a
  varredura a `MAX_LINHAS_CABECALHO` linhas. A importação (modo normal) nunca
  foi afetada.
- Testes em `tests/test_sankhya.py` (xls BIFF + xlsx + csv + rejeição de arquivo fora do padrão + dimensão quebrada + vintage).

## 5) Persistência
> **Em migração:** o Supabase passa a ser a fonte operacional única e o SQLite
> será removido ao final (decisão aprovada em 14/11/2026). Até a Fase 6, o
> SQLite continua sendo a fonte real. Ver `docs/MIGRACAO_SUPABASE.md`.

Diretório persistente: `%LOCALAPPDATA%\EstoqueDesktop\` (Windows). Sobrescrito por `ESTOQUE_DATA_DIR` e `ESTOQUE_DB_PATH` (testes).
Tabelas: `config`, `produtos`, `posicoes`, `normas`, `giro`, `carteira`, `historico_importacoes`, `historico_reposicoes`, `log_operacoes`. FKs com `ON DELETE CASCADE`. WAL + `synchronous=NORMAL`.
`produtos.sem_saldo` (0/1) registra que o produto veio da origem sem saldo no galpão (célula de estoque vazia).
`historico_importacoes.data_emissao` guarda a data/hora de emissão do extrato importado (vintage; vazio para a planilha padrão). A chave `config["vintage_dados"]` mantém o vintage do último extrato do ERP importado — é a referência usada para avisar que um novo extrato é mais antigo que os dados atuais.

## 6) Serviços
- `estoque_service`: `calcular_reposicao(conn, incluir_sem_saldo=True)`, `consolidar_posicoes`, `classificacao_abc_por_produto`, `indicadores_dashboard`, `produtos_que_entram_nas_contas`. Usa override de estoque de segurança quando presente.
  Os **contadores de produtos** dos indicadores (produtos cadastrados, com estoque, disponibilidade negativa, precisam de reposição, sem norma, sem localização, excedentes) desconsideram quem está fora das contas (`rules.fora_das_contas`); os **agregados de posição** (capacidade, uso, uso projetado, paletes ocupados) consideram todas as posições, como a planilha. A tela de Reposição e os relatórios listam apenas as linhas que entram nas contas.
- `import_service`: análise+aplicação com regras compartilhadas (`_produtos_efetivos`, `_descricoes_auxiliares`, `_codigos_auxiliares`) — primeira ocorrência vence, descrição obrigatória com fallback nas abas auxiliares e placeholders para códigos só de abas auxiliares.
- `export_service`: `.xlsx`/.csv` com cabeçalho estilizado (openpyxl). CSV usa `utf-8-sig` e separador `;`.
- `backup_service`: backup via `conn.backup()` SQLite.
- `bootstrap`: inicializa esquema + carga inicial se banco vazio (prefere a cópia com
  endereçamento, com fallback para a original). A cópia é gerada por
  `scripts/diagnostics/aplicar_enderecamento.py` a partir da original +
  `Testes_PLanilhas/ENDEREÇAMENTO PICKING.xlsx` (atualiza Controle/Entrada, replica
  fórmulas, preserva a original; testes golden continuam na original).

## 7) Testes
Testes localizados em `tests/` com fixtures isoladas (banco temporário). Golden fixtures em `tests/fixtures/*.csv` exportados da planilha original.
- `test_rules.py`: fórmulas validadas + capacidade física do armazém (90/558/648) + sobra de estoque sobre a demanda (`estoque_acima_demanda`)
- `test_reposicao.py`: 2932 comparações (Controle), ABC (Giro), consolidados (atual/projetado) e indicadores de capacidade física em paletes
- `test_import_and_db.py`: importação, validação, rollback, preservação manual, integridade
- `test_sankhya.py`: estoque virtual (xlsx/csv; xls BIFF quando `xlwt` disponível), xlsx do ERP com `<dimension ref="A1"/>` quebrada e vintage (extração, registro no histórico/`config` e aviso de extrato mais antigo)
- `test_leitura.py`: normalização numérica/texto, sentinelas de erro do Excel, duplicados (primeira ocorrência), linha sem descrição (inválida) e recuperação de descrição em abas auxiliares
- `test_export.py`: exportação xlsx/csv + backup
- `test_dashboard.py`: UI offscreen (`QT_QPA_PLATFORM=offscreen`) — o painel expõe exatamente os doze indicadores na ordem definida e todos são clicáveis (os 10 numéricos com unidade; os 2 de destaque com legenda); o layout mantém os 2 destaques no topo (50% cada) e os outros 10 em três fileiras (4 + 3 + 3, larguras iguais dentro de cada fileira); o total de produtos ativos aparece na faixa de última atualização (o detalhamento interno de produtos continua consistente); cada detalhe é consistente com o valor do painel (excedente, disponibilidade negativa, itens com déficit e compra recomendada); o tooltip do top 10 traz o nome completo e a quantidade; o clique no ABC abre o modal com apenas os nomes da categoria (e trata categoria vazia); o painel funciona sem dados
- `test_supabase_cliente.py`: cliente PostgREST (filtros `eq`/`is.null`/`gte`/`in`, paginação, `Content-Range`, tradução de 401/403/409, RPC) e autenticação (login, refresh automático, logout, uso do mesmo JWT no cliente) — tudo com transporte falso
- `test_supabase_estoque.py`: posição sempre recalculada (`físico − reservado + trânsito`), coluna `disponivel` ignorada, `estoque` nulo → `sem_saldo` (não zero), reserva negativa → 0 + inconsistência (R10), numéricos em texto, filtro por empresa e detecção de SKU duplicado entre empresas
- `test_supabase_cadastro.py`: cadastro + dimensões (`empresa`, `grupo_produto`), cruzamento por SKU com o estoque, `disponivel` recebendo a posição calculada, produto sem linha de estoque → `sem_saldo`, nulos do cadastro, `terceirizado` booleano → `"SIM"`, filtros/ordem de `listar`
- `test_supabase_faturamento.py`: intervalo fechado via `and=(...)`, filtro `triangular=eq.false`, descarte defensivo de triangular/fora do intervalo, paginação por `id`, datas do `config`, agrupamentos por SKU e por dia
- `test_demanda_2026.py`: demanda 2026 pura — σ amostral (n−1) sobre 92 dias com dias sem venda = 0, ABC operacional apenas ATIVO (não-ATIVO fica classe C sem ranking), totais anuais/trimestrais, SKU fora do cadastro entra como ATIVO, `contar_classes`

Execução (a partir da raiz do repo): `$env:PYTHONUTF8=1; python -m pytest tests -q` → **146 passed, 1 skipped** (suíte toda verde; o skip é o teste xls/BIFF que depende do `xlwt` opcional). Os 53 testes novos cobrem cliente Supabase, autenticação, os repositórios de leitura (estoque, cadastro, faturamento, posições e normas), o cálculo puro da demanda 2026 e a UoW `DadosOperacionais`, tudo com transporte falso e sem rede.

## 8) UI (PySide6)
Tema centralizado (`ui/tema.py`) com paleta sóbria. Componentes reutilizáveis (`ui/widgets.py`): cartões, indicadores, tabelas ordenáveis com `Qt.UserRole` para valores numéricos. Contexto compartilhado (`ui/contexto.py`). Páginas: Dashboard, Produtos, Importação, Reposição, Normas, Posições/Capacidade, Giro/ABC, Relatórios/Backup. MainWindow com **sidebar retrátil** (botão ☰ anima `maximumWidth` via `QPropertyAnimation`) + topo + stacked pages. Matplotlib embutido para gráficos ABC e top 10.

**Painel:** apresenta **exclusivamente doze indicadores**, na ordem: Ocupação atual; Ocupação projetada; Paletes ocupados; Paletes disponíveis; Venda média/mês; Estoque excedente; Disponibilidade negativa; Ocupação física; Itens com déficit; Compra recomendada; Mais vendido (média/mês); Menos vendido (média/mês). O total de **produtos ativos** (cadastrados que entram nas contas) aparece como **número compacto na faixa de última atualização**, em vez de um cartão. Os dois últimos mostram o **nome** do produto (com legenda da venda média/mês e drill-down do ranking). Cada cartão exibe **um único dado** (título, valor, unidade e descrição contextual) e é clicável: abre uma **janela dedicada, não modal** (`ui/pages/detalhe.py`, `JanelaDetalheIndicador`) montada a partir de **uma única especificação parametrizada** (`especificacao(ctx, chave)`) — valor consolidado, critérios do cálculo e a tabela dos registros reais com busca/ordenação/filtro. Os indicadores físicos usam a capacidade do armazém de **648 paletes** (piso 90 + gôndolas 558) e a ocupação em paletes (Σ `Controle!O`); "Ocupação atual/projetada" continuam na métrica calculada da planilha (unidades) — ver §3b. "Estoque excedente" conta os produtos cujo estoque virtual supera a demanda de cobertura (estoque de segurança, `estoque_acima_demanda`). "Itens com déficit" conta os produtos com `deficit_pallet > 0` **e** `estoque_virtual >= 0` (os negativos ficam em "Disponibilidade negativa") e "Compra recomendada" soma `sugestao_volumes` (unidades) das linhas do Controle de Reposição (produtos fora das contas excluídos), no mesmo cálculo usado pelos demais contadores. Layout: **Mais vendido** e **Menos vendido** ocupam a faixa superior, lado a lado, com 50% da largura cada; os outros 10 indicadores são distribuídos em três fileiras proporcionais (4 + 3 + 3), preenchendo a largura disponível.
Gráficos: o **ABC** (barras A/B/C) abre um **modal interno** (`JanelaCategoriaABC`) que lista **apenas os nomes** dos produtos da categoria clicada (categoria vazia mostra "Nenhum produto nesta categoria"); o **top 10 de vendas** mostra, ao passar o mouse/toque sobre a barra, um balão com o **nome completo** do produto e a quantidade vendida.
Tabelas de Reposição, Normas, Posições e Giro têm filtro instantâneo (insensível a maiúsculas/acentos), reaplicado a cada recarga.

## 9) Empacotamento
`estoque.spec`: Analysis+EXE+COLLECT, console=False (janela), UPX habilitado. Gerar: `pyinstaller estoque.spec` → `dist/GestaoEstoque/`. Dependências: PySide6, openpyxl, matplotlib, xlrd.

## 10) Riscos/limitações conhecidas
- Testes de UI são feitos em modo **offscreen** (`tests/test_dashboard.py`), cobrindo os doze indicadores, as janelas de detalhe, o tooltip do top 10 e o modal da classificação ABC; a verificação visual fina ainda é feita por smoke test offscreen manual.
- PDF normativo implementado: `scripts/gerar_padrao_dados.py` gera `docs/padrao_insercao_importacao_dados.pdf` (A4, via `QTextDocument`+`QPrinter`). Exportações operacionais seguem em `.xlsx`/`.csv`.
- `estoque.spec` não embute ícone (none). Pode-se adicionar `icon='icone.ico'` se houver.
- Em modo script, matplotlib usa backend `qtagg` (ok). No .exe, PyInstaller cuida de `hiddenimports`.

## 11) Manutenção
- Regras: editar `src/gestao_estoque/domain/rules.py` + `tests/test_rules.py` se houver mudança na planilha.
- Schema: incrementar `SCHEMA_VERSAO` e adicionar migração em `_migrar()`.
- Override T manual: detectado em `excel_reader.ler` via `wb_formulas`. Se estrutura mudar (colunas), revisar.
- Placeholders: lógica em `import_service.aplicar` (união de códigos). Prioridades podem ser ajustadas.

## 12) Validação final
- Comparações golden: 2932 ok (test_reposicao)
- ABC divergências: <=5 (tolera empates de venda)
- Consolidados: conferem totais >100
- Importação: detecta duplicados/sem descrição, rollback funcional
- Preservação manual: validada
- Exportações: geram arquivos válidos
- Bootstrap: encontra planilha nos locais candidatos
