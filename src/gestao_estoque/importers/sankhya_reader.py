"""Leitura do relatório de estoque virtual exportado do Sankhya (.xls / .xlsx / .csv).

O relatório do Sankhya não tem layout fixo de posições: ele traz linhas de
cabeçalho/título (ex.: dados de emissão) antes da linha de cabeçalho real e os
nomes das colunas podem variar entre versões/relatórios. Por isso a detecção é
feita por **âncoras** (colunas ``CODPROD`` + ``DESCRPROD``) e cada coluna é
identificada por uma tabela de **apelidos** normalizados
(maiúsculas, sem acentos, sem espaços/underscores).

Mapeamento confirmado para os campos do produto:
    CODPROD  -> codigo
    DESCRPROD -> descricao
    CODEMP   -> empresa
    ESTOQUE (coluna de quantidade) -> estoque
    RESERVADO -> reservado
    ESTOQUE VIRTUAL (quando existir) -> disponivel
    CODVOL   -> unidade

Linhas do mesmo produto (empresas/locais/parceiros distintos) são **somadas**.
Linhas cuja SITUACAO indica que o estoque não pertence à empresa são ignoradas
(e contabilizadas nos avisos).
"""
from __future__ import annotations

import csv
import io
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

# Índices de coluna resolvidos na linha de cabeçalho.
@dataclass
class ColunasSankhya:
    codigo: int = -1
    descricao: int = -1
    empresa: int = -1
    estoque: int = -1
    reservado: int = -1
    virtual: int = -1
    unidade: int = -1
    situacao: int = -1


# Apelidos (já normalizados) aceitos para cada campo.
APELIDOS: dict[str, set[str]] = {
    "codigo": {"CODPROD", "CODPRODUTO", "CODIGOPRODUTO", "CODIGO", "COD"},
    "descricao": {"DESCRPROD", "DESCRICAOPRODUTO", "DESCRICAO", "DESCRLPROD",
                  "PRODUTO", "NOMEPRODUTO", "DESCPROD"},
    "empresa": {"CODEMP", "CODEMPRESA", "EMPRESA", "CODIGOEMPRESA", "CODIGODAEMPRESA"},
    "estoque": {"ESTOQUE", "ESTOQUEFISICO", "ESTFISICO", "QTDEESTOQUE",
                "QTDESTOQUE", "QTD", "QTDADE", "QUANTIDADE", "SALDO",
                "SALDOESTOQUE", "ESTOQUEATUAL", "QTDATUAL"},
    "reservado": {"RESERVADO", "QTDRESERVADO", "QTDRSERVADA", "QTDDERESERVA",
                  "RESERVA", "ESTOQUERESERVADO", "QTDRESERVA"},
    "virtual": {"ESTOQUEVIRTUAL", "ESTVIRTUAL", "VIRTUAL", "DISPONIVEL",
                "ESTOQUEDISPONIVEL", "QTDDISPONIVEL", "SALDODISPONIVEL",
                "QTDEVIRTUAL", "ESTDISPONIVEL"},
    "unidade": {"CODVOL", "CODVOLUME", "VOL", "VOLUME", "UNIDADE", "UND",
                "UNID", "CODUNIDADE", "CODUN", "UN"},
    "situacao": {"SITUACAO", "SITUACAOESTOQUE", "STATUS", "SITUACAOLOCAL"},
}

# Máximo de linhas iniciais varridas à procura do cabeçalho (o relatório traz
# linhas de título/emissão antes dos nomes das colunas).
MAX_LINHAS_CABECALHO = 15


def normalizar_rotulo(valor: Any) -> str:
    """Normaliza um rótulo de coluna para comparação (sem acento/espaços)."""
    if valor is None:
        return ""
    texto = unicodedata.normalize("NFD", str(valor))
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    return re.sub(r"[\s_\-.]+", "", texto).upper()


def _txt(v: Any) -> str:
    return "" if v is None else str(v).strip()


def _txt_compacto(v: Any) -> str:
    """Texto curto para campos como empresa (4.0 -> "4")."""
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def _cod(v: Any) -> Optional[str]:
    """Normaliza o código do produto (remove '.0' de floats)."""
    if v is None:
        return None
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    s = str(v).strip()
    return s or None


_NUM_TOKEN = re.compile(r"[+-]?[\d.,]+")


def _num_br(v: Any) -> Optional[float]:
    """Converte número no padrão brasileiro ("1.234,56", "2,00000", "0,00 UN").

    Extrai o primeiro token numérico (ignora sufixos como a unidade) e resolve
    o separador decimal: com '.' e ',' usa a convenção BR (ponto = milhar);
    só com ',' assume decimal brasileiro; só com '.' assume decimal ponto.
    """
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    m = _NUM_TOKEN.search(str(v).strip())
    if not m:
        return None
    token = m.group(0)
    try:
        if "." in token and "," in token:
            return float(token.replace(".", "").replace(",", "."))
        if "," in token:
            return float(token.replace(",", "."))
        return float(token)
    except ValueError:
        return None


def _extrair_unidade(v: Any) -> str:
    """Extrai a sigla da unidade ("UN" de "UN" ou de "0,00 UN")."""
    if v is None:
        return ""
    if isinstance(v, (int, float)):
        return ""
    letras = re.findall(r"[A-Za-z]{1,6}", str(v))
    return letras[-1].upper() if letras else ""


def mapear_colunas(rotulos: list[str]) -> Optional[ColunasSankhya]:
    """Identifica as colunas pelos apelidos. Exige ao menos código+descrição."""
    cols = ColunasSankhya()
    for idx, rotulo in enumerate(rotulos):
        norm = normalizar_rotulo(rotulo)
        if not norm:
            continue
        for campo, apelidos in APELIDOS.items():
            if norm in apelidos and getattr(cols, campo) == -1:
                setattr(cols, campo, idx)
    if cols.codigo < 0 or cols.descricao < 0:
        return None
    return cols


def _e_linha_cabecalho(valores: list[Any]) -> bool:
    normais = {normalizar_rotulo(v) for v in valores}
    return bool(normais & APELIDOS["codigo"]) and bool(normais & APELIDOS["descricao"])


def ler_matriz(matriz: list[list[Any]], origem: str = "") -> tuple[list[dict], list[str], bool]:
    """Lê uma matriz (linhas x colunas) no padrão Sankhya.

    Retorna (produtos_agregados, avisos, detectado). ``detectado`` indica se a
    linha de cabeçalho Sankhya foi localizada.
    """
    header_idx: Optional[int] = None
    for i, linha in enumerate(matriz[:MAX_LINHAS_CABECALHO]):
        if _e_linha_cabecalho(linha):
            header_idx = i
            break
    if header_idx is None:
        return [], [], False

    cols = mapear_colunas([_txt(v) for v in matriz[header_idx]])
    if cols is None:  # não deveria ocorrer (âncoras já conferidas)
        return [], [], False

    agregados: dict[str, dict] = {}
    ordem: list[str] = []
    avisos: list[str] = []
    ignorados_situacao = 0
    sem_codigo = 0
    empresas: set[str] = set()

    for linha in matriz[header_idx + 1:]:
        get = (lambda c: linha[c] if 0 <= c < len(linha) else None)
        cod = _cod(get(cols.codigo))
        if not cod:
            # ignora linhas totalmente vazias em silêncio; conta as demais
            if any(_txt(v) for v in linha):
                sem_codigo += 1
            continue
        if cols.situacao >= 0:
            sit = normalizar_rotulo(get(cols.situacao))
            if sit and "NAOPERTENCE" in sit.replace(" ", ""):
                ignorados_situacao += 1
                continue
        descricao = _txt(get(cols.descricao))
        empresa = _txt_compacto(get(cols.empresa))
        unidade = _extrair_unidade(get(cols.unidade)) if cols.unidade >= 0 else ""
        estoque = _num_br(get(cols.estoque)) or 0.0 if cols.estoque >= 0 else 0.0
        reservado = _num_br(get(cols.reservado)) or 0.0 if cols.reservado >= 0 else 0.0
        virtual = _num_br(get(cols.virtual)) if cols.virtual >= 0 else None

        if cod not in agregados:
            # Apenas colunas presentes no relatório participam da agregação:
            # coluna ausente => campo não é tocado na aplicação.
            agg0: dict = {
                "codigo": cod, "descricao": descricao, "empresa": empresa,
                "unidade": unidade,
            }
            if cols.estoque >= 0:
                agg0["estoque"] = 0.0
            agg0["reservado_oc"] = 0.0
            if cols.reservado >= 0:
                agg0["reservado"] = 0.0
            agg0["produzir"] = 0.0
            if cols.virtual >= 0:
                agg0["disponivel"] = 0.0
            agg0["faturado"] = 0.0
            agg0["estoque_fabalmgal"] = 0.0
            agg0["reservfabalmgal"] = 0.0
            agregados[cod] = agg0
            ordem.append(cod)
        agg = agregados[cod]
        # soma por produto (várias empresas/locais/parceiros)
        if cols.estoque >= 0:
            agg["estoque"] += estoque
        if cols.reservado >= 0:
            agg["reservado"] += reservado
        if cols.virtual >= 0 and virtual is not None:
            agg["disponivel"] += virtual
        if descricao and not agg["descricao"]:
            agg["descricao"] = descricao
        if empresa:
            empresas.add(empresa)
            if not agg["empresa"]:
                agg["empresa"] = empresa
        if unidade and not agg["unidade"]:
            agg["unidade"] = unidade

    produtos = [agregados[c] for c in ordem]

    if ignorados_situacao:
        avisos.append(
            f"{ignorados_situacao} linha(s) ignorada(s): estoque não pertence à empresa (SITUACAO).")
    if sem_codigo:
        avisos.append(f"{sem_codigo} linha(s) sem código de produto ignorada(s).")
    if cols.estoque < 0 and cols.virtual < 0:
        avisos.append("Nenhuma coluna de quantidade (ESTOQUE/VIRTUAL) localizada: quantidades zeradas.")
    if cols.unidade < 0:
        avisos.append("Coluna de unidade (CODVOL) não localizada.")
    if origem:
        avisos.append(f"Origem: estoque virtual Sankhya ({origem}).")
    return produtos, avisos, True


def ler_workbook(wb) -> tuple[list[dict], list[str], str]:
    """Lê o relatório da primeira aba que contiver o cabeçalho Sankhya."""
    for nome in wb.sheetnames:
        ws = wb[nome]
        matriz = [list(linha) for linha in ws.iter_rows(values_only=True)]
        produtos, avisos, detectado = ler_matriz(matriz, origem=f"aba '{nome}'")
        if detectado:
            return produtos, avisos, nome
    return [], [], ""


def _adivinhar_delimitador(texto: str) -> str:
    primeira = texto.splitlines()[0] if texto.splitlines() else ""
    candidatos = {";": primeira.count(";"), ",": primeira.count(","),
                  "\t": primeira.count("\t")}
    return max(candidatos, key=candidatos.get)


def ler_csv(caminho_ou_bytes) -> tuple[list[dict], list[str], str]:
    """Lê o relatório em CSV (delimitador ; ou ,; encoding utf-8-sig/latin-1)."""
    if isinstance(caminho_ou_bytes, (bytes, bytearray)):
        bruto = bytes(caminho_ou_bytes)
    else:
        bruto = Path(caminho_ou_bytes).read_bytes()
    texto = None
    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            texto = bruto.decode(enc)
            break
        except (UnicodeDecodeError, ValueError):
            continue
    assert texto is not None
    matriz = list(csv.reader(io.StringIO(texto), delimiter=_adivinhar_delimitador(texto)))
    produtos, avisos, detectado = ler_matriz(matriz, origem="csv")
    return produtos, avisos, "csv" if detectado else ""


def _requer_xlrd():
    try:
        import xlrd  # noqa: F401
    except ImportError as e:
        raise ImportError(
            "Para importar arquivos .xls instale a dependência opcional: pip install xlrd") from e


def ler_xls(caminho: str) -> tuple[list[dict], list[str], str]:
    """Lê o relatório em .xls (formato BIFF, exportação clássica do Sankhya)."""
    _requer_xlrd()
    import xlrd
    rb = xlrd.open_workbook(caminho)
    for nome in rb.sheet_names():
        ws = rb.sheet_by_name(nome)
        matriz = [[ws.cell_value(r, c) for c in range(ws.ncols)] for r in range(ws.nrows)]
        produtos, avisos, detectado = ler_matriz(matriz, origem=f"aba '{nome}'")
        if detectado:
            return produtos, avisos, nome
    return [], [], ""


def detectar(caminho: str) -> bool:
    """Indica se o arquivo segue o padrão Sankhya (âncoras CODPROD+DESCRPROD)."""
    ext = Path(caminho).suffix.lower()
    try:
        if ext == ".csv":
            _, _, aba = ler_csv(caminho)
            return bool(aba)
        if ext == ".xls":
            _, _, aba = ler_xls(caminho)
            return bool(aba)
        import openpyxl
        wb = openpyxl.load_workbook(caminho, data_only=True, read_only=True)
        try:
            for nome in wb.sheetnames:
                ws = wb[nome]
                for i, linha in enumerate(ws.iter_rows(values_only=True)):
                    if i >= MAX_LINHAS_CABECALHO:
                        break
                    if _e_linha_cabecalho(list(linha)):
                        return True
            return False
        finally:
            wb.close()
    except Exception:
        return False
