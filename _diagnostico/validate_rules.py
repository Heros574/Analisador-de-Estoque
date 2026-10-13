import sys, os, csv, math
sys.path.insert(0, r"C:\Users\Pichau\Documents\Projeto Padrão\estoque_desktop")
sys.stdout.reconfigure(encoding="utf-8")
from app.domain import rules as R

OUT = r"C:\Users\Pichau\Documents\Projeto Padrão\_diagnostico"

def load(fn):
    with open(os.path.join(OUT, fn), encoding="utf-8") as fh:
        return list(csv.reader(fh))

def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None

controle = load("controle_expected.csv")
giro = load("giro_expected.csv")

classif = {}
for row in giro:
    if row and row[0].strip():
        classif[row[0].strip()] = row[8].strip() if len(row) > 8 else ""

mismatch = {}
checked = 0
skipped = 0
def close(a, b, tol=1e-6):
    if a is None or b is None: return False
    return abs(a-b) <= tol + 1e-6*max(abs(a),abs(b))

for row in controle:
    cod = row[0].strip()
    if not cod: continue
    G=num(row[6]); H=num(row[7]); I=num(row[8]); J=num(row[9]); K=num(row[10])
    E=num(row[4]); T=num(row[19]); V=num(row[21]); AO=num(row[40]); Y=num(row[24])
    cls = classif.get(cod, "")
    if J is None or K is None: 
        skipped+=1; continue
    # expected
    exp_L=num(row[11]); exp_M=num(row[12]); exp_N=num(row[13]); exp_O=num(row[14])
    exp_P=num(row[15]); exp_R=num(row[17]); exp_U=num(row[20]); exp_W=num(row[22])
    exp_X=num(row[23]); exp_AA=num(row[26]); exp_AB=num(row[27])
    tests = {
        "L": (R.estoque_excedente(K,G), exp_L),
        "M": (R.pallets_excedente(K,G,J), exp_M),
        "N": (R.pallets_excedente_arredondado(K,G,J), exp_N),
        "O": (R.pallets_n0(K,G,J), exp_O),
        "P": (R.capacidade_total_posicao(G,J), exp_P),
        "R": (R.overloading(E,G,K,J), exp_R),
        "U": (R.estoque_deficitario_pallet(T,V,AO), exp_U),
        "W": (R.sugestao_pallet(exp_U, cls, J, T, V), exp_W),
        "X": (R.sugestao_volumes(exp_W, AO), exp_X),
        "AA": (R.projecao_estoque(Y, AO, V), exp_AA),
        "AB": (R.volumes_pedido(Y, J), exp_AB),
    }
    for name,(calc,exp) in tests.items():
        if exp is None:  # Excel error (#N/A etc.)
            skipped+=1
            continue
        checked+=1
        if not close(calc, exp):
            mismatch.setdefault(name, []).append((cod, calc, exp))

print("checked:", checked, "skipped(None/erro):", skipped)
if mismatch:
    for name, lst in mismatch.items():
        print(f"  MISMATCH {name}: {len(lst)} exemplos. primeiros: {lst[:4]}")
else:
    print("TODOS OS CALCULOS CONFEREM COM A PLANILHA")
