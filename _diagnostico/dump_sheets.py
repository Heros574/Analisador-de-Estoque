import sys, os
sys.stdout.reconfigure(encoding="utf-8")
import openpyxl
from openpyxl.utils import get_column_letter

XLSX = r"C:\Users\Pichau\Desktop\PLANILHA ATUALIZADA - COM ENTRADA DE PRODUTOS MANUAL.xlsm"
OUT = r"C:\Users\Pichau\Documents\Projeto Padrão\_diagnostico"

wb = openpyxl.load_workbook(XLSX, data_only=False, keep_vba=True)
wbv = openpyxl.load_workbook(XLSX, data_only=True, keep_vba=True)

def dump(sheet, max_rows=60, max_cols=95):
    ws = wb[sheet]
    wsv = wbv[sheet]
    lines = []
    lines.append("="*100)
    lines.append(f"SHEET: {sheet}  state={ws.sheet_state} dims={ws.dimensions}")
    lines.append("="*100)
    # merged
    if ws.merged_cells.ranges:
        lines.append("MERGED: " + ", ".join(str(r) for r in ws.merged_cells.ranges))
    # column widths
    lines.append("\n--- COLUMN WIDTHS ---")
    widths = []
    for c in range(1, min(ws.max_column, max_cols)+1):
        L = get_column_letter(c)
        w = ws.column_dimensions[L].width
        widths.append(f"{L}={w}")
    lines.append(" | ".join(widths))
    lines.append("\n--- ROWS (formula | value) ---")
    for r in range(1, min(ws.max_row, max_rows)+1):
        cells = []
        for c in range(1, min(ws.max_column, max_cols)+1):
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

for sheet in wb.sheetnames:
    try:
        txt = dump(sheet)
    except Exception as e:
        txt = f"ERROR dumping {sheet}: {e}"
    fn = os.path.join(OUT, f"sheet_{sheet.replace(' ','_').replace('ó','o').replace('ã','a').replace('ç','c').replace('õ','o')}.txt")
    with open(fn, "w", encoding="utf-8") as fh:
        fh.write(txt)
    print("wrote", fn, "len", len(txt))
