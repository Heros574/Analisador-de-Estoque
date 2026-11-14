"""Imprime amostras de colunas (fórmula => valor) das abas de consolidados e Plan1.

Uso:
    python scripts/diagnostics/extract2.py [CAMINHO_PLANILHA]

Útil para conferir rapidamente o layout das abas auxiliares da planilha.
"""
from __future__ import annotations

import argparse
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


def resolver_planilha(arg: str | None) -> Path:
    for candidato in (arg, os.environ.get("ESTOQUE_EXCEL_INICIAL"), str(PLANILHA_PADRAO)):
        if candidato and Path(candidato).exists():
            return Path(candidato)
    raise SystemExit(
        "Planilha não encontrada. Informe o caminho como argumento, "
        "defina ESTOQUE_EXCEL_INICIAL ou coloque o arquivo em data/samples/."
    )


def cols(wb, wbv, sheet, rows, want=(1, 2, 3, 4, 5, 6)):
    from openpyxl.utils import get_column_letter

    ws = wb[sheet]
    wsv = wbv[sheet]
    print(f"\n##### {sheet} #####")
    for r in rows:
        parts = []
        for c in want:
            L = get_column_letter(c)
            f = ws.cell(r, c).value
            v = wsv.cell(r, c).value
            if f is None and v is None:
                continue
            if isinstance(f, str) and f.startswith("="):
                parts.append(f"{L}{r}={f} => {v!r}")
            else:
                parts.append(f"{L}{r}={v!r}")
        if parts:
            print(" | ".join(parts))


def main() -> None:
    ap = argparse.ArgumentParser(description="Amostra de colunas das abas auxiliares.")
    ap.add_argument("planilha", nargs="?", default=None, help="Caminho do .xlsm/.xlsx")
    args = ap.parse_args()

    import openpyxl

    xlsx = resolver_planilha(args.planilha)
    wb = openpyxl.load_workbook(xlsx, data_only=False, keep_vba=True)
    wbv = openpyxl.load_workbook(xlsx, data_only=True, keep_vba=True)

    print("========== CONSOLIDADO POSICOES col A-E rows 1-82 ==========")
    cols(wb, wbv, "Consolidado Posições", range(1, 83))
    print("\n========== CONSOLIDADO PROJETADO col A-F rows 1-83 ==========")
    cols(wb, wbv, "Consolidado Posições Projetado", range(1, 84))
    print("\n========== PLAN1 headers rows1-5 cols1-30 ==========")
    cols(wb, wbv, "Plan1", range(1, 6), want=tuple(range(1, 31)))
    print("\n========== PLAN1 sample rows 6-9 ==========")
    cols(wb, wbv, "Plan1", range(6, 10), want=tuple(range(1, 31)))


if __name__ == "__main__":
    main()
