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
