import sys, json, zipfile, os
sys.stdout.reconfigure(encoding="utf-8")
import openpyxl

XLSX = r"C:\Users\Pichau\Desktop\PLANILHA ATUALIZADA - COM ENTRADA DE PRODUTOS MANUAL.xlsm"

print("="*80)
print("FILE:", XLSX)
print("SIZE:", os.path.getsize(XLSX), "bytes")
print("="*80)

# Inspect zip contents (macros etc.)
with zipfile.ZipFile(XLSX) as z:
    print("\n--- ZIP CONTENTS ---")
    for n in z.namelist():
        print(" ", n)

print("\n--- VBA PROJECT PRESENT ---")
with zipfile.ZipFile(XLSX) as z:
    vba = [n for n in z.namelist() if n.lower().endswith("vbaProject.bin".lower())]
    print(vba)

# load with data_only=False to see formulas
wb = openpyxl.load_workbook(XLSX, data_only=False, keep_vba=True, read_only=False)

print("\n--- SHEETS ---")
for ws in wb.worksheets:
    print(f"  name={ws.title!r:45} state={ws.sheet_state:8} dims={ws.dimensions:20} max_row={ws.max_row} max_col={ws.max_column}")

print("\n--- DEFINED NAMES ---")
try:
    for name, dn in wb.defined_names.items():
        print(f"  {name} -> {dn.value}")
except Exception as e:
    print("  err", e)
