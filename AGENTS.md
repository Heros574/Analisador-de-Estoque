# Instruções do projeto — Gestão de Estoque Desktop

Aplicativo **desktop** de gestão de estoque em **Python 3.12 + PySide6 + SQLite**,
derivado de uma planilha Excel. As regras de negócio são validadas contra os
valores cacheados da planilha original.

Consulte `docs/DOCUMENTACAO_TECNICA.md` (arquitetura, regras, migrações, testes)
e `docs/MANUAL_USO.md` (guia do usuário) antes de mudanças estruturais.

## Comandos

Sempre garanta UTF-8 no terminal (a base tem acentos):

```powershell
$env:PYTHONUTF8=1
python -m pytest tests -q          # suíte automatizada (rápida)
python -m pytest tests/test_rules.py -q
```

Instalação (apenas quando necessário e com aprovação):

```powershell
pip install -r requirements.txt
```

Gerar executável (opcional): `pyinstaller estoque.spec` → `dist/GestaoEstoque/`.

Atalho de equipe: `/estoque <tarefa>` (orquestrador + especialistas, ver abaixo).

## Arquitetura (camadas)

```
src/gestao_estoque/
├── config.py, main.py        # configuração e ponto de entrada
├── database/                 # connection.py, schema.py (SQLite)
├── domain/                   # models.py, rules.py  (regras de negócio)
├── repositories/             # acesso a dados por entidade
├── services/                 # orquestração (estoque, import, backup, bootstrap)
├── importers/                # excel_reader.py, sankhya_reader.py
├── exports/                  # export_service.py (.xlsx/.csv)
└── ui/                       # PySide6: main_window, tema, widgets, pages/
```

- **Regra de negócio fica em `domain/rules.py`** — não duplique fórmula na UI
  nem no serviço. Toda mudança de cálculo precisa de teste em `tests/`.
- Persistência: SQLite em `%LOCALAPPDATA%\EstoqueDesktop\`. Nunca aponte o app
  para um banco de produção durante testes.
- Importação **nunca executa macros VBA**; leitura via openpyxl/xlrd.

## Convenções

- Código e identificadores em português, seguindo o padrão existente.
- Preserve a separação de camadas; a UI não acessa o banco diretamente.
- Não reformate nem renomeie arquivos fora do escopo da tarefa.

## Dados e segurança (IMPORTANTE)

- **Nunca modifique a planilha original.** Trabalhe sempre com cópias.
  Originais em `data/samples/*.xlsm`.
- `scripts/diagnostics/dumps/` são artefatos gerados — não edite à mão.
- Não versione bancos `*.db`, logs ou saídas de build (já no `.gitignore`).
- Antes de commitar, rode `python -m pytest tests -q` e reporte o resultado.

## Equipe multiagente

Este projeto usa o orquestrador como agente padrão. Ele planeja e delega; quem
executa são os especialistas. Regras completas em `~/.config/opencode/TEAM.md`.

| Agente | Use para | Não pode |
|---|---|---|
| `orchestrator` | planejar, delegar, revisar entrega | editar arquivos |
| `explorer` | mapear código, dependências, docs | editar/executar |
| `developer` | implementar e rodar testes | commit/push/publish |
| `developer-alt` | fallback quando o `developer` falhar | commit/push/publish |
| `reviewer` | revisão de correção, segurança, arquitetura | editar/executar |
| `qa-engineer` | rodar testes e validar critérios | editar; comandos fora da allowlist |
| `ui-analyst` | analisar prints/capturas da interface | editar |

### Contrato de delegação

Toda tarefa delegada deve trazer: `TASK` (objetivo mensurável), `CONTEXT`,
`FILES` (arquivos-dono), `CONSTRAINTS`, `DONE WHEN` e `OUTPUT` (relatório curto).
Tarefas independentes vão em paralelo; **um único agente edita cada arquivo**;
no máximo **2 rodadas** de correção antes de reportar bloqueio.

### Fluxo padrão neste repositório

1. `explorer` mapeia o módulo afetado (`domain/`, `services/`, `ui/pages/`…).
2. `developer` implementa em escopo fechado e roda os testes do módulo.
3. `reviewer` e `qa-engineer` rodam em paralelo sobre o mesmo diff.
4. Falhas voltam ao `developer` com lista priorizada (máx. 2 rodadas).
5. O orquestrador só conclui com evidência: arquivos alterados + saída dos testes.

### Critérios de aceite do projeto

- Regra de negócio em `src/gestao_estoque/domain/rules.py`, com teste em `tests/`.
  A UI não calcula nem acessa o banco diretamente.
- Suíte: `$env:PYTHONUTF8=1; python -m pytest tests -q` (comando liberado para o QA).
- Planilhas em `data/samples/` e `Testes_PLanilhas/` são **somente leitura**;
  nunca edite o arquivo original, trabalhe com cópia.
- Não mascarar falha pré-existente nem apagar teste para "ficar verde".
- Nada de commit, push, publish ou deploy sem autorização explícita.

### Antes de atribuir regressão

Rode a suíte antes de editar e trate esse resultado como baseline; compare ao final.
Estado conhecido em 04/11/2026: `94 passed, 0 failed` (suíte toda verde). O painel
tem 12 indicadores (inclui os 2 de reposição e os 2 de "mais/menos vendido").
Não altere o WIP alheio para "ficar verde".
