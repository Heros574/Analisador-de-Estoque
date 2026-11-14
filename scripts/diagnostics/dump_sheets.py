"""Despeja fórmulas e valores cacheados de todas as abas em arquivos .txt.

Uso:
    python scripts/diagnostics/dump_sheets.py [CAMINHO_PLANILHA] [--max-rows N] [--max-cols N]

Os dumps são gravados em ``scripts/diagnostics/dumps/sheet_<Aba>.txt``
e servem como referência da estrutura original da planilha.
"""
from __future__ import annotations

import argparse
import os
import sys
import unicodedata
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
OUT_PADRAO = Path(__file__).resolve().parent / "dumps"


def resolver_planilha(arg: str | None) -> Path:
    for candidato in (arg, os.environ.get("ESTOQUE_EXCEL_INICIAL"), str(PLANILHA_PADRAO)):
        if candidato and Path(candidato).exists():
            return Path(candidato)
    raise SystemExit(
        "Planilha não encontrada. Informe o caminho como argumento, "
        "defina ESTOQUE_EXCEL_INICIAL ou coloque o arquivo em data/samples/."
    )


def normalizar(nome: str) -> str:
    base = "".join(
        c for c in unicodedata.normalize("NFD", nome) if unicodedata.category(c) != "Mn"
    )
    return base.replace(" ", "_")


def dump(wb, wbv, sheet: str, max_rows: int, max_cols: int) -> str:
    from openpyxl.utils import get_column_letter

    ws = wb[sheet]
    wsv = wbv[sheet]
    lines = []
    lines.append("=" * 100)
    lines.append(f"SHEET: {sheet}  state={ws.sheet_state} dims={ws.dimensions}")
    lines.append("=" * 100)
    # merged
    if ws.merged_cells.ranges:
        lines.append("MERGED: " + ", ".join(str(r) for r in ws.merged_cells.ranges))
    # column widths
    lines.append("\n--- COLUMN WIDTHS ---")
    widths = []
    for c in range(1, min(ws.max_column, max_cols) + 1):
        L = get_column_letter(c)
        w = ws.column_dimensions[L].width
        widths.append(f"{L}={w}")
    lines.append(" | ".join(widths))
    lines.append("\n--- ROWS (formula | value) ---")
    for r in range(1, min(ws.max_row, max_rows) + 1):
        cells = []
        for c in range(1, min(ws.max_column, max_cols) + 1):
            L = get_column_letter(c)
            f = ws.cell(row=r, column=c).value
            v = wsv.cell(row=r, column=c).value
            if f is None and v is None:
                continue
            if isinstance(f, str) and f.startswith("="):
                cells.append(f"{L}{r}: {f}  => {v!r}")
            else:
                cells.append(f"{L}{r}: {v!r}")
        if cells:
            lines.append(f"[row {r}]")
            for x in cells:
                lines.append("   " + str(x))
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description="Despeja abas da planilha em .txt de referência.")
    ap.add_argument("planilha", nargs="?", default=None, help="Caminho do .xlsm/.xlsx")
    ap.add_argument("--max-rows", type=int, default=60)
    ap.add_argument("--max-cols", type=int, default=95)
    ap.add_argument("--out", default=str(OUT_PADRAO), help="Diretório de saída dos dumps")
    args = ap.parse_args()

    import openpyxl

    xlsx = resolver_planilha(args.planilha)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    wb = openpyxl.load_workbook(xlsx, data_only=False, keep_vba=True)
    wbv = openpyxl.load_workbook(xlsx, data_only=True, keep_vba=True)

    for sheet in wb.sheetnames:
        try:
            txt = dump(wb, wbv, sheet, args.max_rows, args.max_cols)
        except Exception as e:
            txt = f"ERROR dumping {sheet}: {e}"
        fn = out / f"sheet_{normalizar(sheet)}.txt"
        fn.write_text(txt, encoding="utf-8")
        print("wrote", fn, "len", len(txt))


if __name__ == "__main__":
    main()
