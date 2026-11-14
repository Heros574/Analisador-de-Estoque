"""Configuração de testes: banco temporário isolado e dados da planilha."""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

# Deve ser definido ANTES de importar gestao_estoque.config.
_TMP = tempfile.mkdtemp(prefix="estoque_test_")
os.environ["ESTOQUE_DATA_DIR"] = _TMP
os.environ["ESTOQUE_DB_PATH"] = str(Path(_TMP) / "estoque.db")

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

import pytest  # noqa: E402

from gestao_estoque import config  # noqa: E402
from gestao_estoque.database import schema  # noqa: E402
from gestao_estoque.database.connection import connect  # noqa: E402
from gestao_estoque.services import bootstrap, import_service  # noqa: E402

DADOS = RAIZ / "tests" / "fixtures"
# Fonte única de verdade do nome do golden (src/gestao_estoque/config.py).
# O resolvedor aceita tanto o layout plano quanto o layout em subpastas.
_EXCEL = config.localizar_amostra(config.EXCEL_PADRAO_NOMES[0])
EXCEL = _EXCEL if _EXCEL is not None else RAIZ / "data" / "samples" / config.EXCEL_PADRAO_NOMES[0]


def ler_golden(nome: str) -> list[list[str]]:
    import csv
    with open(DADOS / nome, encoding="utf-8") as fh:
        return list(csv.reader(fh))


@pytest.fixture(scope="session")
def excel_path() -> Path:
    if not EXCEL.exists():
        pytest.skip(f"Planilha de teste não encontrada: {EXCEL}")
    return EXCEL


@pytest.fixture(scope="session")
def template_db(excel_path) -> Path:
    """Cria um banco já semeado e o materializa num arquivo único (template)."""
    tmp = Path(tempfile.mkdtemp(prefix="estoque_template_"))
    db = tmp / "template.db"
    conn = schema.inicializar(connect(db))
    previa = import_service.analisar(str(excel_path), conn)
    assert previa.valido, previa.problemas
    import_service.aplicar(previa, conn, estrategia="atualizar")
    conn.commit()
    # materializa consistência em arquivo único
    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    out = tmp / "template_clean.db"
    conn.execute(f"VACUUM INTO '{out.as_posix()}'")
    conn.close()
    return out


@pytest.fixture()
def conexao(template_db, tmp_path):
    db = tmp_path / "estoque.db"
    shutil.copy(template_db, db)
    conn = connect(db)
    yield conn
    conn.close()


@pytest.fixture()
def conexao_vazia(tmp_path):
    db = tmp_path / "vazio.db"
    conn = schema.inicializar(connect(db))
    yield conn
    conn.close()
