# Documentação Técnica - Gestão de Estoque Desktop

## 1) Visão geral
Aplicativo desktop (PySide6) para gestão de estoque derivado da planilha Excel fornecida. Arquitetura em camadas: UI → services → repositories → domain → database/importers/exports. Banco SQLite persistente no perfil do usuário. Sem execução de macros VBA.

Stack: Python 3.12, PySide6 6.12+, openpyxl 3.1+, pandas 2.0+, matplotlib 3.8+, pytest 9.1+.

## 2) Estrutura de pastas
```
src/gestao_estoque/
├── config.py
├── main.py                     # entry point: python -m gestao_estoque.main
├── database/      # conexão, schema, migrações (user_version)
├── domain/        # modelos + regras puras (rules.py)
├── repositories/  # CRUD por entidade
├── services/      # orquestração (estoque/import/export/bootstrap/backup)
├── importers/     # leitura controlada Excel
├── exports/       # exportação xlsx/csv
└── ui/            # PySide6 (tema, widgets, páginas, janela)
tests/             # testes automatizados + golden fixtures (tests/fixtures)
scripts/diagnostics/  # utilitários de diagnóstico da planilha + dumps de referência
data/samples/      # planilha original (golden) + cópia com endereçamento (bootstrap)
docs/              # manual do usuário + documentação técnica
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
- `sugestao_pallet(u, classe, norma_palete, seg, virtual)` conforme lógica aninhada da planilha
- `capacidade_total_posicao(cap, norma)` = cap + norma×3
- `overloading(nivel, cap, estoque, norma)` = Nível==0 ? MAX(estoque-cap,0) : MAX(estoque-norma,0)
- `projecao_estoque(conf_pallet, norma_transf, virtual)` = conf×norma_transf + virtual
- `volumes_pedido(conf_pallet, norma_palete)` = conf×norma_palete
- `cubagem_pedido(conf_pallet, norma_palete, cubagem_unit)` = conf×norma_palete×cubagem_unit (arredondado p/ 2)

## 4) Importação segura
- Não executa macros VBA. Usa `openpyxl.load_workbook(..., data_only=True/False)`.
- `abrir_formulas()` abre em `data_only=False` para detectar se célula é fórmula (`startswith('=')`). Coluna T (20) de Controle: se **não** for fórmula → valor manual → persistido em `posicoes.estoque_seguranca_manual` e usado no cálculo.
- Prévia (`analisar`): valida estrutura, conta novos/existentes/duplicados/inválidos, retorna `PreviaImportacao`.
- Aplicação (`aplicar`): transacional (`transacao` com commit/rollback). Cria placeholders para códigos presentes em abas auxiliares (prioridade: Plan1>Giro>Norma>Posição>Carteira) com descrição mínima.
- Estratégias: `preservar_manual` (padrão), `atualizar`, `manter`. Campos marcados manualmente em `produtos.manual_fields` são preservados na primeira estratégia.
- Banco: `user_version=2`. Migração adiciona `estoque_seguranca_manual` em `posicoes`.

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
  quantidade→estoque, `RESERVADO`→reservado, virtual→disponivel, `CODVOL`→unidade.
  Coluna ausente no relatório = campo preservado (não zerado). `origem` do
  produto passa a `Sankhya` e o histórico registra a importação normalmente.
- Testes em `tests/test_sankhya.py` (xls BIFF + xlsx + csv + rejeição de arquivo fora do padrão).

## 5) Persistência
Diretório persistente: `%LOCALAPPDATA%\EstoqueDesktop\` (Windows). Sobrescrito por `ESTOQUE_DATA_DIR` e `ESTOQUE_DB_PATH` (testes).
Tabelas: `config`, `produtos`, `posicoes`, `normas`, `giro`, `carteira`, `historico_importacoes`, `historico_reposicoes`, `log_operacoes`. FKs com `ON DELETE CASCADE`. WAL + `synchronous=NORMAL`.

## 6) Serviços
- `estoque_service`: `calcular_reposicao`, `consolidar_posicoes`, `classificacao_abc_por_produto`, `indicadores_dashboard`. Usa override de estoque de segurança quando presente.
- `import_service`: análise+aplicação com união de códigos e placeholders.
- `export_service`: `.xlsx`/.csv` com cabeçalho estilizado (openpyxl). CSV usa `utf-8-sig` e separador `;`.
- `backup_service`: backup via `conn.backup()` SQLite.
- `bootstrap`: inicializa esquema + carga inicial se banco vazio (prefere a cópia com
  endereçamento, com fallback para a original). A cópia é gerada por
  `scripts/diagnostics/aplicar_enderecamento.py` a partir da original +
  `Testes_PLanilhas/ENDEREÇAMENTO PICKING.xlsx` (atualiza Controle/Entrada, replica
  fórmulas, preserva a original; testes golden continuam na original).

## 7) Testes
Testes localizados em `tests/` com fixtures isoladas (banco temporário). Golden fixtures em `tests/fixtures/*.csv` exportados da planilha original.
- `test_rules.py`: 17 fórmulas validadas
- `test_reposicao.py`: 2932 comparações (Controle), ABC (Giro), consolidados (atual/projetado)
- `test_import_and_db.py`: importação, validação, rollback, preservação manual, integridade
- `test_export.py`: exportação xlsx/csv + backup

Execução (a partir da raiz do repo): `$env:PYTHONUTF8=1; python -m pytest tests -q` → **25 passed**.

## 8) UI (PySide6)
Tema centralizado (`ui/tema.py`) com paleta sóbria. Componentes reutilizáveis (`ui/widgets.py`): cartões, indicadores, tabelas ordenáveis com `Qt.UserRole` para valores numéricos. Contexto compartilhado (`ui/contexto.py`). Páginas: Dashboard, Produtos, Importação, Reposição, Normas, Posições/Capacidade, Giro/ABC, Relatórios/Backup. MainWindow com sidebar + topo + stacked pages. Matplotlib embutido para gráficos ABC e top 10.
KPIs do Painel são clicáveis (drill-down com a lista dos produtos/posições + filtro próprio).
Tabelas de Reposição, Normas, Posições e Giro têm filtro instantâneo (insensível a maiúsculas/acentos), reaplicado a cada recarga.

## 9) Empacotamento
`estoque.spec`: Analysis+EXE+COLLECT, console=False (janela), UPX habilitado. Gerar: `pyinstaller estoque.spec` → `dist/GestaoEstoque/`. Dependências: PySide6, openpyxl, pandas, matplotlib.

## 10) Riscos/limitações conhecidas
- UI é funcional e completa; testes cobrem backend/regras. Não há testes automatizados da UI (fora escopo).
- PDF (solicitado "PDF if possible" em requisitos gerais) não foi implementado — exportações focam em `.xlsx`/`.csv`. Poderia ser adicionado via `reportlab`/`weasyhtml` se desejado.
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
