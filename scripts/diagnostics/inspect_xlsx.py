"""Inspeciona a planilha de origem (.xlsm/.xlsx): ZIP, VBA, abas e nomes definidos.

Uso:
    python scripts/diagnostics/inspect_xlsx.py [CAMINHO_PLANILHA]

Sem argumentos, usa ``data/samples/<planilha padrão>`` ou a variável
de ambiente ``ESTOQUE_EXCEL_INICIAL``.
"""
from __future__ import annotations

import argparse
import os
import sys
import zipfile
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


def resolver_planilha(arg: str | None) -> Path:
    for candidato in (arg, os.environ.get("ESTOQUE_EXCEL_INICIAL"), str(PLANILHA_PADRAO)):
        if candidato and Path(candidato).exists():
            return Path(candidato)
    raise SystemExit(
        "Planilha não encontrada. Informe o caminho como argumento, "
        "defina ESTOQUE_EXCEL_INICIAL ou coloque o arquivo em data/samples/."
    )


def main() -> None:
    ap = argparse.ArgumentParser(description="Inspeciona estrutura da planilha de estoque.")
    ap.add_argument("planilha", nargs="?", default=None, help="Caminho do .xlsm/.xlsx")
    args = ap.parse_args()

    import openpyxl

    xlsx = resolver_planilha(args.planilha)
    print("=" * 80)
    print("FILE:", xlsx)
    print("SIZE:", xlsx.stat().st_size, "bytes")
    print("=" * 80)

    # Inspect zip contents (macros etc.)
    with zipfile.ZipFile(xlsx) as z:
        print("\n--- ZIP CONTENTS ---")
        for n in z.namelist():
            print(" ", n)

    print("\n--- VBA PROJECT PRESENT ---")
    with zipfile.ZipFile(xlsx) as z:
        vba = [n for n in z.namelist() if n.lower().endswith("vbaproject.bin")]
        print(vba)

    # load with data_only=False to see formulas
    wb = openpyxl.load_workbook(xlsx, data_only=False, keep_vba=True, read_only=False)

    print("\n--- SHEETS ---")
    for ws in wb.worksheets:
        print(
            f"  name={ws.title!r:45} state={ws.sheet_state:8} "
            f"dims={ws.dimensions:20} max_row={ws.max_row} max_col={ws.max_column}"
        )

    print("\n--- DEFINED NAMES ---")
    try:
        for name, dn in wb.defined_names.items():
            print(f"  {name} -> {dn.value}")
    except Exception as e:
        print("  err", e)


if __name__ == "__main__":
    main()
