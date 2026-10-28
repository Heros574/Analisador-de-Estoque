# Gestão de Estoque Desktop

Aplicativo desktop completo para gestão de estoque, derivado da planilha Excel original. Desenvolvido em Python + PySide6 + SQLite, com regras de negócio 100% validadas contra a planilha.

## Características
- **Interface gráfica completa** (PySide6) com dashboard, CRUD, importação, reposição, normas, posições, giro/ABC, relatórios e backup
- **Painel moderno**: sidebar retrátil, **13 indicadores** (um dado por cartão, todos clicáveis) — Produtos cadastrados, Ocupação atual, Ocupação projetada, **Paletes ocupados**, **Paletes disponíveis**, Venda média/mês, **Estoque excedente**, Disponibilidade negativa, **Ocupação física** (capacidade do armazém: 648 paletes = 90 piso + 558 gôndolas), **Itens com déficit** e **Compra recomendada** (derivados da aba Controle de Reposição), Mais vendido (média/mês) e Menos vendido (média/mês). Clicar num indicador abre uma **janela dedicada** com o valor, os critérios e a tabela dos registros reais (busca/ordenação/filtro)
- **Importação segura** (planilha padrão .xlsx/.xlsm **ou estoque virtual Sankhya** .xls/.xlsx/.csv) sem execução de macros VBA; prévia + estratégias de conflito + transacional
- **Leitura consistente** com a inserção manual: números BR/US, sentinelas de erro tratadas como vazio, duplicados (primeira ocorrência) e linha sem descrição descartada
- **Regras validadas**: todas as fórmulas reproduzidas e testadas contra valores cacheados (2.932 comparações)
- **Persistência local**: SQLite em `%LOCALAPPDATA%\EstoqueDesktop\` (não perde dados ao atualizar executável)
- **Relatórios**: exportação .XLSX/.CSV
- **Backup automático/manual** via API SQLite
- **Padrão de dados em PDF**: `docs/padrao_insercao_importacao_dados.pdf`
- **Testes automatizados** (60 passando, 1 opcional ignorado), incluindo os cálculos das regras e as interações do painel (offscreen)

## Início rápido (Windows)
```cmd
pip install -r requirements.txt
INICIAR_WINDOWS.bat
```

Na primeira execução, se não encontrar a planilha, use **Importação > Escolher arquivo** e selecione `PLANILHA ATUALIZADA - COM ENTRADA DE PRODUTOS MANUAL _Original.xlsm`.

## Testes
```cmd
set PYTHONUTF8=1
python -m pytest tests -q
```

## Gerar executável (.exe)
```cmd
pip install pyinstaller
pyinstaller estoque.spec
# saída: dist/GestaoEstoque/GestaoEstoque.exe
```

## Documentação
- [docs/MANUAL_USO.md](docs/MANUAL_USO.md) – Guia do usuário
- [docs/DOCUMENTACAO_TECNICA.md](docs/DOCUMENTACAO_TECNICA.md) – Arquitetura, regras, migrações, testes
- [docs/padrao_insercao_importacao_dados.pdf](docs/padrao_insercao_importacao_dados.pdf) – Padrão oficial de inserção/importação de dados

## Estrutura
```
src/gestao_estoque/   # código-fonte (config, main, database, domain, repositories,
                      # services, importers, exports, ui)
tests/                # testes automatizados + golden fixtures (tests/fixtures)
scripts/diagnostics/  # utilitários de diagnóstico da planilha + dumps de referência
scripts/gerar_padrao_dados.py  # gera o PDF do padrão de dados
data/samples/         # planilha original + cópia com endereçamento (seed do app)
docs/                 # manual do usuário + documentação técnica + PDF do padrão de dados
```
Ver `docs/DOCUMENTACAO_TECNICA.md` para detalhes completos de camadas, modelos, repositórios, serviços e UI.

## Aviso
- **Nunca modifique a planilha original**. Sempre trabalhe com cópias.
- Os cálculos respeitam override manual da coluna T (estoque de segurança) quando digitado sem fórmula.
- Produtos referenciados apenas em abas auxiliares são criados automaticamente para manter integridade com os totais.
