"""Leitor do arquivo ``Faturamento 2026.xlsx`` (fonte oficial de demanda operacional 2026).

Regras implementadas (§1 e §3):
- Preserva todos os registros originais para auditoria e rastreabilidade.
- Identifica duplicidades exatas e marca ``duplicado = True`` para exclusão dos
  cálculos operacionais sem apagar o registro original.
- Identifica operações triangulares (coluna ``Triangular == 'Triangular'``) e
  marca ``triangular = True`` para exclusão dos cálculos operacionais.
- Valida o período: registros de anos anteriores a 2026 ou com data inválida
  são sinalizados com ``periodo_valido_2026 = False`` e reportados em ``inconsistencias``
  para não misturar históricos antigos com o faturamento de 2026.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
import re
import unicodedata
from typing import Any, Optional

from gestao_estoque import config
from gestao_estoque.domain.models import RegistroFaturamento
from gestao_estoque.importers.numeros import limpar_texto as _txt, parse_numero as _num

_MESES_PT = (
    "", "JAN", "FEV", "MAR", "ABR", "MAI", "JUN",
    "JUL", "AGO", "SET", "OUT", "NOV", "DEZ",
)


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


def _parse_data(v: Any, datemode: int = 0) -> Optional[date]:
    if v is None:
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        # Data serial do Excel (ex.: 46330.0 -> 2026-11-04 em .xls)
        if 20000 <= v <= 100000:
            base = date(1904, 1, 1) if datemode == 1 else date(1899, 12, 30)
            return base + timedelta(days=int(v))
        return None
    s = str(v).strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y %H:%M:%S"):
        try:
            return datetime.strptime(s[:19], fmt).date()
        except ValueError:
            continue
    return None


@dataclass
class ResultadoFaturamento2026:
    registros: list[RegistroFaturamento] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    inconsistencias: list[str] = field(default_factory=list)
    aba: str = ""
    detectado: bool = False
    total_linhas: int = 0
    total_duplicados: int = 0
    total_triangulares: int = 0
    total_triangulares_trimestre: int = 0
    volumes_triangulares_trimestre: float = 0.0
    volumes_operacionais_trimestre: float = 0.0
    valor_operacional_trimestre: float = 0.0
    skus_com_venda_trimestre: int = 0


def _eh_cabecalho_faturamento(linha: list[Any]) -> bool:
    normais = {_norm(v) for v in linha if v is not None}
    tem_cod = bool(normais & {"CODIGOPROD", "CODIGOPRODUTO", "CODPROD"})
    tem_qtd = bool(normais & {"QUANTIDADE", "QTD"})
    tem_val = bool(normais & {"VLRTOTALCIMPOSTO", "VLRTOTALSIMPOSTO", "VALORTOTAL"})
    tem_data_ou_nota = bool(normais & {"DATA", "NRONOTA", "NROUNICO"})
    return tem_cod and tem_qtd and tem_val and tem_data_ou_nota


def detectar(caminho: str) -> bool:
    ext = Path(caminho).suffix.lower()
    if ext == ".xls":
        try:
            return ler_xls(caminho).detectado
        except Exception:
            return False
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
                    if _eh_cabecalho_faturamento(list(row)):
                        return True
            return False
        finally:
            wb.close()
    except Exception:
        return False


def ler_xls(caminho: str, arquivo_origem: str = "", importado_em: str = "") -> ResultadoFaturamento2026:
    """Lê o relatório de faturamento em .xls (formato BIFF, exportação clássica do Sankhya)."""
    try:
        import xlrd
    except ImportError as e:
        raise ImportError(
            "Para importar arquivos .xls instale a dependência opcional: pip install xlrd"
        ) from e
    rb = xlrd.open_workbook(caminho)
    datemode = getattr(rb, "datemode", 0)
    for nome in rb.sheet_names():
        ws = rb.sheet_by_name(nome)
        linhas = [
            tuple(ws.cell_value(r, c) for c in range(ws.ncols))
            for r in range(ws.nrows)
        ]
        res = ler_matriz(
            linhas,
            aba=nome,
            arquivo_origem=arquivo_origem or Path(caminho).name,
            importado_em=importado_em,
            datemode=datemode,
        )
        if res.detectado:
            return res
    return ResultadoFaturamento2026()


def ler_workbook(wb, arquivo_origem: str = "", importado_em: str = "") -> ResultadoFaturamento2026:
    for nome in wb.sheetnames:
        ws = wb[nome]
        resetar = getattr(ws, "reset_dimensions", None)
        if resetar is not None:
            resetar()
        todas = list(ws.iter_rows(values_only=True))
        res = ler_matriz(
            todas,
            aba=nome,
            arquivo_origem=arquivo_origem,
            importado_em=importado_em,
            datemode=0,
        )
        if res.detectado:
            return res
    return ResultadoFaturamento2026()


def ler_matriz(
    linhas_aba: list[tuple[Any, ...]] | list[list[Any]],
    *,
    aba: str = "",
    arquivo_origem: str = "",
    importado_em: str = "",
    datemode: int = 0,
) -> ResultadoFaturamento2026:
    res = ResultadoFaturamento2026()
    header_idx = None

    for i, row in enumerate(linhas_aba[:10]):
        if _eh_cabecalho_faturamento(list(row)):
            header_idx = i
            break

    if header_idx is None:
        return res

    res.aba = aba
    res.detectado = True

    cabecalho = [_norm(v) for v in linhas_aba[header_idx]]

    def _col_idx(*opcoes: str, default: int = -1) -> int:
        op_set = set(opcoes)
        for idx, nome_col in enumerate(cabecalho):
            if nome_col in op_set:
                return idx
        return default

    c_mes = _col_idx("MES", "MESORIGEM", default=0)
    c_emp = _col_idx("EMP", "CODEMP", "CODIGOEMP", default=1)
    c_empresa = _col_idx("EMPRESA", default=2)
    # Exporta??es Sankhya podem come?ar em C?digo Emp. (sem coluna M?s): evita
    # ler o c?digo da empresa como "m?s".
    if c_mes == c_emp and c_mes >= 0:
        nome_mes = cabecalho[c_mes] if c_mes < len(cabecalho) else ""
        if nome_mes not in {"MES", "MESORIGEM"}:
            c_mes = -1
    c_unico = _col_idx("NROUNICO", default=3)
    c_nota = _col_idx("NRONOTA", default=4)
    c_data = _col_idx("DATA", default=5)
    c_cod_parc = _col_idx("CODIGOPARC", "CODPARC", default=6)
    c_parc = _col_idx("PARCEIRO", default=7)
    c_top = _col_idx("CODIGOTOP", "CODTOP", default=8)
    c_tipo_op = _col_idx("TIPODEOPERACAO", "TIPOOPERACAO", default=9)
    c_oc = _col_idx("ORDEMCARGA", default=10)
    c_cod_grp = _col_idx("CODIGOGRUPO", "CODGRUPO", default=11)
    c_grp = _col_idx("GRUPO", default=12)
    c_seq = _col_idx("SEQUENCIA", default=13)
    c_cod_prod = _col_idx("CODIGOPROD", "CODIGOPRODUTO", "CODPROD", default=14)
    c_prod = _col_idx("PRODUTO", "DESCRICAO", default=15)
    c_vol = _col_idx("VOLUME", "UNIDADE", "UNID", default=16)
    c_qtd = _col_idx("QUANTIDADE", "QTD", default=17)
    c_vlr_c = _col_idx("VLRTOTALCIMPOSTO", "VALORTOTALCIMPOSTO", default=18)
    c_ipi = _col_idx("VLRIPI", "VALORIPI", default=19)
    c_icms = _col_idx("VLRICMS", "VALORICMS", default=20)
    c_st = _col_idx("VLRST", "VALORST", default=21)
    c_vlr_s = _col_idx("VLRTOTALSIMPOSTO", "VALORTOTALSIMPOSTO", default=22)
    c_tri = _col_idx("TRIANGULAR", default=23)

    vistos: set[tuple[Any, ...]] = set()
    skus_trimestre: set[str] = set()
    dt_ini = date.fromisoformat(config.PERIODO_ESTATISTICO_INICIO)
    dt_fim = date.fromisoformat(config.PERIODO_ESTATISTICO_FIM)

    for offset, row in enumerate(linhas_aba[header_idx + 1:], start=header_idx + 2):
        if not row or all(v is None or str(v).strip() == "" for v in row):
            continue

        def _get(c: int) -> Any:
            return row[c] if 0 <= c < len(row) else None

        cod_prod = _cod(_get(c_cod_prod))
        if not cod_prod:
            continue

        dt = _parse_data(_get(c_data), datemode=datemode)
        if dt is None:
            res.inconsistencias.append(f"Linha {offset}: registro do SKU {cod_prod} sem data válida.")
            ano_reg = 0
            mes_reg = 0
            data_iso = ""
            valido_2026 = False
        else:
            ano_reg = dt.year
            mes_reg = dt.month
            data_iso = dt.isoformat()
            valido_2026 = (ano_reg == config.ANO_OPERACIONAL)
            if not valido_2026:
                res.inconsistencias.append(
                    f"Linha {offset}: registro do SKU {cod_prod} com data fora de 2026 ({data_iso})."
                )

        # Chave de duplicidade exata sobre todas as células da linha
        chave_dup = tuple(
            v.isoformat() if isinstance(v, (datetime, date)) else v
            for v in row[:24]
        )
        eh_duplicado = chave_dup in vistos
        if not eh_duplicado:
            vistos.add(chave_dup)

        tri_txt = _txt(_get(c_tri)).upper()
        eh_triangular = (tri_txt == "TRIANGULAR")

        qtd = float(_num(_get(c_qtd)) or 0.0)
        vlr_c = float(_num(_get(c_vlr_c)) or 0.0)
        vlr_s = float(_num(_get(c_vlr_s)) or 0.0)
        if vlr_c == 0.0 and vlr_s != 0.0:
            vlr_c = vlr_s

        mes_rot = _txt(_get(c_mes))
        if not mes_rot and 1 <= mes_reg <= 12:
            mes_rot = _MESES_PT[mes_reg]

        seq_val = _num(_get(c_seq))
        reg = RegistroFaturamento(
            linha_planilha=offset,
            mes_rotulo=mes_rot,
            ano=ano_reg,
            mes=mes_reg,
            data_faturamento=data_iso,
            empresa_cod=_cod(_get(c_emp)) or "",
            empresa_nome=_txt(_get(c_empresa)),
            nro_unico=_cod(_get(c_unico)) or "",
            nro_nota=_cod(_get(c_nota)) or "",
            codigo_parceiro=_cod(_get(c_cod_parc)) or "",
            parceiro=_txt(_get(c_parc)),
            codigo_top=_cod(_get(c_top)) or "",
            tipo_operacao=_txt(_get(c_tipo_op)),
            ordem_carga=_cod(_get(c_oc)) or "",
            codigo_grupo=_cod(_get(c_cod_grp)) or "",
            grupo=_txt(_get(c_grp)),
            sequencia=int(seq_val) if seq_val is not None else 0,
            codigo_produto=cod_prod,
            descricao_produto=_txt(_get(c_prod)),
            unidade_volume=_txt(_get(c_vol)).upper(),
            quantidade=qtd,
            valor_total_c_imposto=vlr_c,
            valor_ipi=float(_num(_get(c_ipi)) or 0.0),
            valor_icms=float(_num(_get(c_icms)) or 0.0),
            valor_st=float(_num(_get(c_st)) or 0.0),
            valor_total_s_imposto=vlr_s,
            triangular=eh_triangular,
            duplicado=eh_duplicado,
            periodo_valido_2026=valido_2026,
            arquivo_origem=arquivo_origem,
            importado_em=importado_em,
        )
        res.registros.append(reg)
        res.total_linhas += 1

        if eh_duplicado:
            res.total_duplicados += 1
        if eh_triangular:
            res.total_triangulares += 1

        no_trimestre = (dt is not None and dt_ini <= dt <= dt_fim and valido_2026)
        if no_trimestre and eh_triangular:
            res.total_triangulares_trimestre += 1
            res.volumes_triangulares_trimestre += qtd

        if no_trimestre and not eh_duplicado and not eh_triangular:
            res.volumes_operacionais_trimestre += qtd
            res.valor_operacional_trimestre += vlr_c
            if qtd > 0 or vlr_c > 0:
                skus_trimestre.add(cod_prod)

    res.skus_com_venda_trimestre = len(skus_trimestre)
    res.avisos.append(
        f"Faturamento 2026 lido da aba '{res.aba}': {res.total_linhas} registros preservados, "
        f"{res.total_duplicados} duplicidades exatas excluídas dos cálculos, "
        f"{res.total_triangulares_trimestre} operações triangulares no trimestre "
        f"({int(round(res.volumes_triangulares_trimestre))} volumes) excluídas da demanda operacional."
    )
    if res.inconsistencias:
        res.avisos.append(f"Atenção: {len(res.inconsistencias)} registro(s) fora do período de 2026 isolados.")
    return res
