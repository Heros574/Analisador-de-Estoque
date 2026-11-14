"""Exporta os "golden fixtures" (valores cacheados) da planilha para CSV.

Uso:
    python scripts/diagnostics/export_golden.py [CAMINHO_PLANILHA] [--out DIR]

Os intervalos (aba, linhas, colunas) reproduzem o layout conhecido da
planilha original. A saída padrão é ``tests/fixtures/``.
"""
from __future__ import annotations

import argparse
import csv
import os
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))
from gestao_estoque import config  # noqa: E402

PLANILHA_PADRAO = (
    config.localizar_amostra(config.EXCEL_PADRAO_NOMES[0])
    or RAIZ / "data" / "samples" / config.EXCEL_PADRAO_NOMES[0]
)
OUT_PADRAO = RAIZ / "tests" / "fixtures"

# (aba, primeira_linha_dados, ultima_linha, colunas_1based, arquivo)
EXPORTS = [
    ("Controle de Reposição", 2, 337, list(range(1, 42)), "controle_expected.csv"),
    ("Entrada de Produtos", 4, 802, list(range(1, 13)), "entrada_expected.csv"),
    ("Giro", 2, 286, list(range(1, 17)), "giro_expected.csv"),
    ("Norma para Transferência", 2, 345, list(range(1, 15)), "norma_expected.csv"),
    ("Carteira", 3, 353, list(range(1, 4)), "carteira_expected.csv"),
    ("Consolidado Posições", 2, 82, list(range(1, 5)), "consolidado_posicoes_expected.csv"),
    ("Consolidado Posições Projetado", 2, 83, list(range(1, 7)), "consolidado_projetado_expected.csv"),
]


def resolver_planilha(arg: str | None) -> Path:
    for candidato in (arg, os.environ.get("ESTOQUE_EXCEL_INICIAL"), str(PLANILHA_PADRAO)):
        if candidato and Path(candidato).exists():
            return Path(candidato)
    raise SystemExit(
        "Planilha não encontrada. Informe o caminho como argumento, "
        "defina ESTOQUE_EXCEL_INICIAL ou coloque o arquivo em data/samples/."
    )


def export(wbv, out: Path, sheet: str, first_data_row: int, last_row: int, cols: list[int], fname: str) -> None:
    ws = wbv[sheet]
    path = out / fname
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        for r in range(first_data_row, last_row + 1):
            w.writerow([ws.cell(row=r, column=c).value for c in cols])
    print("wrote", fname, last_row - first_data_row + 1, "rows")


def main() -> None:
    ap = argparse.ArgumentParser(description="Exporta golden fixtures da planilha para CSV.")
    ap.add_argument("planilha", nargs="?", default=None, help="Caminho do .xlsm/.xlsx")
    ap.add_argument("--out", default=str(OUT_PADRAO), help="Diretório de saída dos CSVs")
    args = ap.parse_args()

    import openpyxl

    xlsx = resolver_planilha(args.planilha)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    wbv = openpyxl.load_workbook(xlsx, data_only=True, keep_vba=True)
    for sheet, first, last, cols, fname in EXPORTS:
        export(wbv, out, sheet, first, last, cols, fname)


if __name__ == "__main__":
    main()
