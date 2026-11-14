"""Aplica o endereçamento do galpão (PINCKING/AEREO + catálogo) numa CÓPIA da planilha base.

Uso:
    python scripts/diagnostics/aplicar_enderecamento.py [--base ...] [--enderecamento ...] [--saida ...]

Regras:
  * A planilha base original NUNCA é alterada (apenas lida); tudo é gravado na cópia.
  * Entrada de Produtos: acrescenta os produtos do catálogo (Planilha2) e do
    endereçamento que ainda não existem (estoques zerados).
  * Controle de Reposição: atualiza rua/nível/posição/laço/altura/und (e capacidade
    quando informada) nas linhas existentes — preferindo o endereço de PICKING —
    e acrescenta uma linha por endereço adicional, replicando as fórmulas da
    linha-modelo (com as referências de linha ajustadas).
  * Norma/Giro/Carteira/Plan1/Consolidados: intocados (calculam por VLOOKUP/SUMIF).
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))
from gestao_estoque import config  # noqa: E402

BASE_PADRAO = (
    config.localizar_amostra(config.EXCEL_PADRAO_NOMES[0])
    or RAIZ / "data" / "samples" / config.EXCEL_PADRAO_NOMES[0]
)
ENDERECO_PADRAO = RAIZ / "Testes_PLanilhas" / "ENDEREÇAMENTO PICKING.xlsx"
SAIDA_PADRAO = RAIZ / "data" / "samples" / "PLANILHA ATUALIZADA - COM ENDERECAMENTO.xlsm"

EMPRESA_COD, EMPRESA_NOME = 4, "VAN DISTRIBUIDORA DE PRODUTOS LTDA"

# Controle de Reposição: colunas de endereço (1-based).
C_UND, C_RUA, C_NIVEL, C_POS, C_CAP, C_LACO, C_ALT = 3, 4, 5, 6, 7, 8, 9
LINHA_MODELO = 2  # linha de dados cujas fórmulas são replicadas nas linhas novas


def _cod(v):
    if v is None:
        return None
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    s = str(v).strip()
    return s or None


def _txt(v):
    return "" if v is None else str(v).strip()


def _num(v):
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).replace(",", "."))
    except ValueError:
        return None


def _replicar(formula: str, origem: int, destino: int) -> str:
    """Replica a fórmula como o “arrastar para baixo” do Excel.

    Só as referências de célula relativas à linha de origem (ex.: A2, H2, !W2)
    são ajustadas; índices de coluna do VLOOKUP (,2,), intervalos absolutos
    ($A$2) e literais (0.5) ficam intactos.
    """
    return re.sub(rf"(?<!\$)([A-Za-z]{{1,3}}){origem}(?!\d)", rf"\g<1>{destino}", formula)


def _ler_enderecamento(wb):
    """Retorna ([linhas picking], [linhas aereo], {cod: descricao catalogo})."""
    def linhas(sn):
        ws = wb[sn]
        out = []
        for r in range(2, ws.max_row + 1):
            cod = _cod(ws.cell(r, 1).value)
            if not cod:
                continue
            out.append({
                "codigo": cod,
                "descricao": _txt(ws.cell(r, 2).value),
                "und": _txt(ws.cell(r, 3).value),
                "rua": _num(ws.cell(r, 4).value),
                "nivel": _num(ws.cell(r, 5).value),
                "posicao": _num(ws.cell(r, 6).value),
                "laco": _num(ws.cell(r, 7).value),
                "altura": _num(ws.cell(r, 8).value),
                "capacidade": _num(ws.cell(r, 10).value),
            })
        return out

    picking = linhas("PINCKING")
    aereo = linhas("AEREO")
    ws = wb["Planilha2"]
    catalogo = {}
    for r in range(2, ws.max_row + 1):
        cod = _cod(ws.cell(r, 1).value)
        desc = _txt(ws.cell(r, 2).value)
        if cod and desc and cod not in catalogo:
            catalogo[cod] = desc
    return picking, aereo, catalogo


def main() -> None:
    ap = argparse.ArgumentParser(description="Gera cópia da planilha base com endereçamento.")
    ap.add_argument("--base", default=str(BASE_PADRAO))
    ap.add_argument("--enderecamento", default=str(ENDERECO_PADRAO))
    ap.add_argument("--saida", default=str(SAIDA_PADRAO))
    args = ap.parse_args()

    import openpyxl

    base, ender, saida = Path(args.base), Path(args.enderecamento), Path(args.saida)
    for p in (base, ender):
        if not p.exists():
            raise SystemExit(f"Arquivo não encontrado: {p}")

    wb = openpyxl.load_workbook(base, data_only=False, keep_vba=True)
    we = openpyxl.load_workbook(ender, data_only=True)
    picking, aereo, catalogo = _ler_enderecamento(we)
    print(f"endereçamento: {len(picking)} linhas picking, {len(aereo)} linhas aéreo, "
          f"{len(catalogo)} produtos no catálogo")

    # ---------- 1) Entrada de Produtos: acrescentar produtos novos ----------
    ws_e = wb["Entrada de Produtos"]
    existentes_e = set()
    for r in range(4, ws_e.max_row + 1):
        c = _cod(ws_e.cell(r, 3).value)
        if c:
            existentes_e.add(c)
    faltantes: dict[str, str] = {}
    for cod, desc in catalogo.items():
        if cod not in existentes_e:
            faltantes[cod] = desc
    for aba in (picking, aereo):
        for item in aba:
            if item["codigo"] not in existentes_e and item["codigo"] not in faltantes:
                faltantes[item["codigo"]] = item["descricao"]
    r = ws_e.max_row + 1
    for cod in sorted(faltantes):
        ws_e.cell(r, 1).value = EMPRESA_COD
        ws_e.cell(r, 2).value = EMPRESA_NOME
        ws_e.cell(r, 3).value = int(cod) if cod.isdigit() else cod
        ws_e.cell(r, 4).value = faltantes[cod]
        r += 1
    total = ws_e.max_row - 3
    ws_e.cell(2, 2).value = f"Total de registros:{total}"
    print(f"Entrada: {len(faltantes)} produtos acrescentados (total {total})")
    if ws_e.max_row > 1000:
        print("AVISO: Entrada passou da linha 1000 — ampliar os VLOOKUPs $1000 do Controle/Giro!")

    # ---------- 2) Controle de Reposição: atualizar + acrescentar ----------
    ws_c = wb["Controle de Reposição"]
    linha_por_cod: dict[str, int] = {}
    for rr in range(2, ws_c.max_row + 1):
        c = _cod(ws_c.cell(rr, 1).value)
        if c and c not in linha_por_cod:
            linha_por_cod[c] = rr
    # fórmulas-modelo (linha 2)
    modelos = {}
    for cc in range(1, ws_c.max_column + 1):
        v = ws_c.cell(LINHA_MODELO, cc).value
        if isinstance(v, str) and v.startswith("="):
            modelos[cc] = v

    def aplicar_endereco(rr: int, item: dict) -> None:
        if item["und"]:
            ws_c.cell(rr, C_UND).value = item["und"]
        for col, chave in ((C_RUA, "rua"), (C_NIVEL, "nivel"), (C_POS, "posicao"),
                           (C_LACO, "laco"), (C_ALT, "altura")):
            if item[chave] is not None:
                v = item[chave]
                ws_c.cell(rr, col).value = int(v) if float(v).is_integer() else v
        if item["capacidade"] is not None:
            ws_c.cell(rr, C_CAP).value = item["capacidade"]

    atualizadas, acrescentadas = 0, 0
    contemplados = set()

    def nova_linha(item: dict) -> None:
        nonlocal acrescentadas
        rr = ws_c.max_row + 1
        ws_c.cell(rr, 1).value = int(item["codigo"]) if item["codigo"].isdigit() else item["codigo"]
        aplicar_endereco(rr, item)
        for cc, f in modelos.items():
            if cc == 1:
                continue
            ws_c.cell(rr, cc).value = _replicar(f, LINHA_MODELO, rr)
        acrescentadas += 1

    for item in picking + aereo:  # picking primeiro: endereço preferido na linha existente
        cod = item["codigo"]
        if cod in contemplados:
            nova_linha(item)
        elif cod in linha_por_cod:
            aplicar_endereco(linha_por_cod[cod], item)
            contemplados.add(cod)
            atualizadas += 1
        else:
            nova_linha(item)
            contemplados.add(cod)

    print(f"Controle: {atualizadas} linhas atualizadas, {acrescentadas} linhas acrescentadas "
          f"(total {ws_c.max_row - 1})")

    saida.parent.mkdir(parents=True, exist_ok=True)
    wb.save(saida)
    print("cópia gravada:", saida)


if __name__ == "__main__":
    main()
