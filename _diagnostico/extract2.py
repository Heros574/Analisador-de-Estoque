import sys, os, zipfile, re
sys.stdout.reconfigure(encoding="utf-8")
import openpyxl
from openpyxl.utils import get_column_letter

XLSX = r"C:\Users\Pichau\Desktop\PLANILHA ATUALIZADA - COM ENTRADA DE PRODUTOS MANUAL.xlsm"
wb = openpyxl.load_workbook(XLSX, data_only=False, keep_vba=True)
wbv = openpyxl.load_workbook(XLSX, data_only=True, keep_vba=True)

def cols(sheet, rows, want=(1,2,3,4,5,6)):
    ws = wb[sheet]; wsv = wbv[sheet]
    print(f"\n##### {sheet} #####")
    for r in rows:
        parts=[]
        for c in want:
            L=get_column_letter(c)
            f=ws.cell(r,c).value; v=wsv.cell(r,c).value
            if f is None and v is None: continue
            if isinstance(f,str) and f.startswith("="):
                parts.append(f"{L}{r}={f} => {v!r}")
            else:
                parts.append(f"{L}{r}={v!r}")
        if parts: print(" | ".join(parts))

print("========== CONSOLIDADO POSICOES col A-E rows 1-82 ==========")
cols("Consolidado Posições", range(1,83))
print("\n========== CONSOLIDADO PROJETADO col A-F rows 1-83 ==========")
cols("Consolidado Posições Projetado", range(1,84))
print("\n========== PLAN1 headers rows1-5 cols1-30 ==========")
cols("Plan1", range(1,6), want=tuple(range(1,31)))
print("\n========== PLAN1 sample rows 6-9 ==========")
cols("Plan1", range(6,10), want=tuple(range(1,31)))
