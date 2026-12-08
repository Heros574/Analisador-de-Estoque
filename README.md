# Gestão de Estoque Desktop

Aplicativo desktop completo para gestão de estoque, derivado da planilha Excel original. Desenvolvido em Python + PySide6 + React + SQLite, com regras de negócio 100% validadas contra a planilha.

## Características
- **Interface gráfica moderna em React + TypeScript** (hospedada via `PySide6.QtWebEngine` + `QWebChannel`; opção `--ui-classica` preserva os widgets PySide6 originais) com dashboard, CRUD, importação, reposição, normas, posições, giro/ABC, relatórios, backup e **atualizações automáticas**
- **Painel moderno**: sidebar retrátil, **12 indicadores** (um dado por cartão, todos clicáveis) — Ocupação atual, Ocupação projetada, **Paletes ocupados**, **Paletes disponíveis**, Venda média/mês, **Estoque excedente**, Disponibilidade negativa, **Ocupação física** (capacidade do armazém: 648 paletes = 90 piso + 558 gôndolas), **Itens com déficit** e **Compra recomendada** (derivados da aba Controle de Reposição), Mais vendido (média/mês) e Menos vendido (média/mês). A contagem de **produtos ativos** (cadastrados que entram nas contas) aparece como número compacto na faixa de última atualização. Clicar num indicador abre uma **janela dedicada** com o valor, os critérios e a tabela dos registros reais (busca/ordenação/filtro)
- **Importação segura** (planilha padrão .xlsx/.xlsm **ou estoque virtual Sankhya** .xls/.xlsx/.csv) sem execução de macros VBA; prévia + estratégias de conflito + transacional
- **Leitura consistente** com a inserção manual: números BR/US, sentinelas de erro tratadas como vazio, duplicados (primeira ocorrência) e linha sem descrição descartada
- **Regras validadas**: todas as fórmulas reproduzidas e testadas contra valores cacheados (2.932 comparações)
- **Persistência local**: SQLite em `%LOCALAPPDATA%\EstoqueDesktop\` (não perde dados ao atualizar executável)
- **Atualização automática do sistema**: verificação de `manifest.json` (GitHub Releases ou pasta de rede), download com validação SHA-256 obrigatória, backup prévio do banco e script de troca atômica com *rollback* automático
- **Relatórios**: exportação .XLSX/.CSV
- **Backup automático/manual** via API SQLite
- **Padrão de dados em PDF**: `docs/padrao_insercao_importacao_dados.pdf`
- **Testes automatizados** (94 passando), incluindo cálculos das regras, fachada de aplicação, atualizador e interações do painel (offscreen)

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

## Gerar executável (.exe), instalador e pacote de atualização
```cmd
powershell -ExecutionPolicy Bypass -File scripts\build_instalador.ps1 -MakeZip
```

O script recompila o frontend React, gera o executável one-folder com PyInstaller
e compila o instalador NSIS. Saídas principais:

- `dist\GestaoEstoque\GestaoEstoque.exe` (pasta portátil autocontida)
- `dist\Instalador\GestaoEstoque-Setup-1.1.4.exe` (instalador por usuário)
- `dist\release\GestaoEstoque-1.1.4.zip` + `manifest.json` (atualização automática)

O instalador requer `makensis.exe` (NSIS 3.x) no `PATH` ou na variável
`MAKENSIS`. Para gerar apenas o executável, use
`python -m PyInstaller --noconfirm --clean estoque.spec`.

## API web opcional
```cmd
pip install -r requirements-web.txt
uvicorn gestao_estoque.api.web.main:app --reload --port 8000
```
A API web não é necessária para o aplicativo desktop; é um dashboard de consulta separado.

## Documentação
- [docs/MANUAL_USO.md](docs/MANUAL_USO.md) – Guia do usuário
- [docs/DOCUMENTACAO_TECNICA.md](docs/DOCUMENTACAO_TECNICA.md) – Arquitetura, regras, migrações, testes
- [docs/padrao_insercao_importacao_dados.pdf](docs/padrao_insercao_importacao_dados.pdf) – Padrão oficial de inserção/importação de dados

## Estrutura
```
frontend/             # SPA React + TypeScript + Vite (compila para src/gestao_estoque/ui/web/)
src/gestao_estoque/   # código-fonte (config, main, api, atualizacao, database, domain,
                      # repositories, services, importers, exports, ui)
tests/                # testes automatizados + golden fixtures (tests/fixtures)
scripts/diagnostics/  # utilitários de diagnóstico da planilha + dumps de referência
scripts/gerar_padrao_dados.py  # gera o PDF do padrão de dados
scripts/publicar_release.py    # gera .zip + manifest.json (SHA-256) para atualização
data/samples/         # planilha original + cópia com endereçamento (seed do app)
docs/                 # manual do usuário + documentação técnica + PDF do padrão de dados
```
Ver `docs/DOCUMENTACAO_TECNICA.md` para detalhes completos de camadas, modelos, repositórios, serviços e UI.

## Aviso
- **Nunca modifique a planilha original**. Sempre trabalhe com cópias.
- Os cálculos respeitam override manual da coluna T (estoque de segurança) quando digitado sem fórmula.
- Produtos referenciados apenas em abas auxiliares são criados automaticamente para manter integridade com os totais.
