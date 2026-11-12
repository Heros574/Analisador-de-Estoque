"""Leitor do arquivo ``Cadastro Produtos.xlsx`` (cadastro oficial de SKUs e status 2026).

Identifica os 976 SKUs cadastrados, incluindo:
- ``codigo`` (coluna COD / COD.)
- ``descricao`` (DESCRIÇÃO)
- ``unidade`` (UNID)
- ``pecas_por_unidade`` (PÇS)
- ``status_cadastro`` (STATUS: ATIVO, INATIVO, EXPORTAÇÃO, RACIONALIZAÇÃO)
- ``tipo_produto`` (TIPO)
- ``tercerizado`` (TERCERIZADO)
- ``pacote`` (PCT)
- ``cubagem_unitaria`` (Cubagem)
- ``peso_unitario`` (Peso)
- ``palete_cadastro`` (Palete)
- ``empresa`` (Empresa)
- ``grupo_produto`` (Grupo de Produto)
- ``fabrica`` (FÁBRICA)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re
import unicodedata
from typing import Any, Optional

from gestao_estoque.importers.numeros import limpar_texto as _txt, parse_numero as _num


def _norm(valor: Any) -> str:
    if valor is None:
        return ""
    s = unicodedata.normalize("NFD", str(valor))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[\s_\-./]+", "", s).upper()


def _cod(v: Any) -> Optional[str]:
    if v is None:
        return None
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    if isinstance(v, int):
        return str(v)
    s = str(v).strip()
    if s.endswith(".0") and s[:-2].isdigit():
        return s[:-2]
    return s or None


@dataclass
class ResultadoCadastroProdutos:
    produtos: list[dict[str, Any]] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    aba: str = ""
    detectado: bool = False
    contagem_status: dict[str, int] = field(default_factory=dict)


def _eh_cabecalho_cadastro(linha: list[Any]) -> bool:
    normais = {_norm(v) for v in linha if v is not None}
    tem_cod = "COD" in normais
    tem_desc = "DESCRICAO" in normais
    tem_status = "STATUS" in normais
    tem_fabrica_ou_grupo = bool(normais & {"FABRICA", "GRUPODEPRODUTO", "PALETE", "CUBAGEM"})
    return tem_cod and tem_desc and tem_status and tem_fabrica_ou_grupo


def detectar(caminho: str) -> bool:
    ext = Path(caminho).suffix.lower()
    if ext not in (".xlsx", ".xlsm"):
        return False
    try:
        import openpyxl
        wb = openpyxl.load_workbook(caminho, data_only=True, read_only=True)
        try:
            for nome in wb.sheetnames:
                ws = wb[nome]
                resetar = getattr(ws, "reset_dimensions", None)
                if resetar is not None:
                    resetar()
                for idx, row in enumerate(ws.iter_rows(max_row=10, values_only=True)):
                    if idx >= 10:
                        break
                    if _eh_cabecalho_cadastro(list(row)):
                        return True
            return False
        finally:
            wb.close()
    except Exception:
        return False


def ler_workbook(wb) -> ResultadoCadastroProdutos:
    res = ResultadoCadastroProdutos()
    aba_alvo = None
    header_idx = None
    linhas_aba: list[tuple[Any, ...]] = []

    for nome in wb.sheetnames:
        ws = wb[nome]
        resetar = getattr(ws, "reset_dimensions", None)
        if resetar is not None:
            resetar()
        todas = list(ws.iter_rows(values_only=True))
        for i, row in enumerate(todas[:10]):
            if _eh_cabecalho_cadastro(list(row)):
                aba_alvo = nome
                header_idx = i
                linhas_aba = todas
                break
        if aba_alvo is not None:
            break

    if aba_alvo is None or header_idx is None:
        return res

    res.aba = aba_alvo
    res.detectado = True
    cabecalho = [_norm(v) for v in linhas_aba[header_idx]]

    # Na planilha Cadastro Produtos.xlsx:
    # Col 0 = FÁBRICA, Col 1 = COD. (ex.: "10011."), Col 2 = COD (ex.: 10011)
    indices_cod = [i for i, nome_col in enumerate(cabecalho) if nome_col == "COD"]
    c_cod_limpo = indices_cod[-1] if indices_cod else 2
    c_cod_alt = indices_cod[0] if indices_cod else 1

    def _col_idx(*opcoes: str, default: int = -1) -> int:
        op_set = set(opcoes)
        for idx, nome_col in enumerate(cabecalho):
            if nome_col in op_set:
                return idx
        return default

    c_fabrica = _col_idx("FABRICA", default=0)
    c_desc = _col_idx("DESCRICAO", default=3)
    c_unid = _col_idx("UNID", "UNIDADE", default=4)
    c_pcs = _col_idx("PCS", "PECAS", default=5)
    c_status = _col_idx("STATUS", default=6)
    c_tipo = _col_idx("TIPO", default=7)
    c_terc = _col_idx("TERCERIZADO", "TERCEIRIZADO", default=8)
    c_pct = _col_idx("PCT", "PACOTE", default=9)
    c_cub = _col_idx("CUBAGEM", default=10)
    c_peso = _col_idx("PESO", default=11)
    c_palete = _col_idx("PALETE", default=12)
    c_empresa = _col_idx("EMPRESA", default=13)
    c_grupo = _col_idx("GRUPODEPRODUTO", "GRUPO", default=14)

    for row in linhas_aba[header_idx + 1:]:
        if not row or all(v is None or str(v).strip() == "" for v in row):
            continue

        def _get(c: int) -> Any:
            return row[c] if 0 <= c < len(row) else None

        cod = _cod(_get(c_cod_limpo))
        if not cod:
            bruto_alt = _cod(_get(c_cod_alt))
            if bruto_alt:
                cod = bruto_alt.rstrip(".")
        if not cod:
            continue

        status_raw = _txt(_get(c_status)).upper() or "ATIVO"
        res.contagem_status[status_raw] = res.contagem_status.get(status_raw, 0) + 1

        cub = _num(_get(c_cub))
        peso = _num(_get(c_peso))
        pal = _num(_get(c_palete))

        res.produtos.append({
            "codigo": cod,
            "descricao": _txt(_get(c_desc)),
            "unidade": _txt(_get(c_unid)).upper(),
            "pecas_por_unidade": float(_num(_get(c_pcs)) or 0.0),
            "status_cadastro": status_raw,
            "tipo_produto": _txt(_get(c_tipo)),
            "tercerizado": _txt(_get(c_terc)),
            "pacote": float(_num(_get(c_pct)) or 0.0),
            "cubagem_unitaria": float(cub) if cub is not None and cub > 0 else None,
            "peso_unitario": float(peso) if peso is not None and peso > 0 else None,
            "palete_cadastro": float(pal) if pal is not None and pal > 0 else None,
            "empresa": _txt(_get(c_empresa)),
            "grupo_produto": _txt(_get(c_grupo)),
            "fabrica": _txt(_get(c_fabrica)),
        })

    res.avisos.append(
        f"Cadastro de Produtos lido da aba '{res.aba}': {len(res.produtos)} SKUs "
        f"({', '.join(f'{k}: {v}' for k, v in sorted(res.contagem_status.items()))})."
    )
    return res
