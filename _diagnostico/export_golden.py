import sys, os, csv
sys.stdout.reconfigure(encoding="utf-8")
import openpyxl
from openpyxl.utils import get_column_letter

XLSX = r"C:\Users\Pichau\Desktop\PLANILHA ATUALIZADA - COM ENTRADA DE PRODUTOS MANUAL.xlsm"
OUT = r"C:\Users\Pichau\Documents\Projeto Padrão\_diagnostico"
wbv = openpyxl.load_workbook(XLSX, data_only=True, keep_vba=True)

def export(sheet, header_row, first_data_row, last_row, cols, fname):
    ws = wbv[sheet]
    path = os.path.join(OUT, fname)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        for r in range(first_data_row, last_row+1):
            row = []
            for c in cols:
                row.append(ws.cell(row=r, column=c).value)
            w.writerow(row)
    print("wrote", fname, last_row-first_data_row+1, "rows")

# Controle de Reposicao: data rows 2..337, cols A..AO (1..41)
export("Controle de Reposição", 1, 2, 337, list(range(1,42)), "controle_expected.csv")
# Entrada: rows 4..802 cols A..L
export("Entrada de Produtos", 3, 4, 802, list(range(1,13)), "entrada_expected.csv")
# Giro: rows 2..286 cols A..P
export("Giro", 1, 2, 286, list(range(1,17)), "giro_expected.csv")
# Norma: rows 2..345 cols A..N
export("Norma para Transferência", 1, 2, 345, list(range(1,15)), "norma_expected.csv")
# Carteira: rows 3..353 cols A..C
export("Carteira", 2, 3, 353, list(range(1,4)), "carteira_expected.csv")
# Consolidado Posicoes: rows 2..82 cols A..D
export("Consolidado Posições", 1, 2, 82, list(range(1,5)), "consolidado_posicoes_expected.csv")
# Consolidado Projetado: rows 2..83 cols A..F
export("Consolidado Posições Projetado", 1, 2, 83, list(range(1,7)), "consolidado_projetado_expected.csv")
