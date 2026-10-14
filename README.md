# Gestão de Estoque Desktop

Aplicativo desktop completo para gestão de estoque, derivado da planilha Excel original. Desenvolvido em Python + PySide6 + SQLite, com regras de negócio 100% validadas contra a planilha.

## Características
- **Interface gráfica completa** (PySide6) com dashboard, CRUD, importação, reposição, normas, posições, giro/ABC, relatórios e backup
- **Importação segura** (planilha padrão .xlsx/.xlsm **ou estoque virtual Sankhya** .xls/.xlsx/.csv) sem execução de macros VBA; prévia + estratégias de conflito + transacional
- **Regras validadas**: todas as fórmulas reproduzidas e testadas contra valores cacheados (2.932 comparações)
- **Persistência local**: SQLite em `%LOCALAPPDATA%\EstoqueDesktop\` (não perde dados ao atualizar executável)
- **Relatórios**: exportação .XLSX/.CSV
- **Backup automático/manual** via API SQLite
- **Testes automatizados** (30 testes passando)

## Início rápido (Windows)
```cmd
pip install -r requirements.txt
INICIAR_WINDOWS.bat
```

Na primeira execução, se não encontrar a planilha, use **Importação > Escolher arquivo** e selecione `PLANILHA ATUALIZADA - COM ENTRADA DE PRODUTOS MANUAL.xlsm`.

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

## Estrutura
```
src/gestao_estoque/   # código-fonte (config, main, database, domain, repositories,
                      # services, importers, exports, ui)
tests/                # testes automatizados + golden fixtures (tests/fixtures)
scripts/diagnostics/  # utilitários de diagnóstico da planilha + dumps de referência
data/samples/         # planilha original + cópia com endereçamento (seed do app)
docs/                 # manual do usuário + documentação técnica
```
Ver `docs/DOCUMENTACAO_TECNICA.md` para detalhes completos de camadas, modelos, repositórios, serviços e UI.

## Aviso
- **Nunca modifique a planilha original**. Sempre trabalhe com cópias.
- Os cálculos respeitam override manual da coluna T (estoque de segurança) quando digitado sem fórmula.
- Produtos referenciados apenas em abas auxiliares são criados automaticamente para manter integridade com os totais.
