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
    FATURADO (quando existir) -> faturado
    CODVOL   -> unidade

Linhas do mesmo produto (empresas/locais/parceiros distintos) são **somadas**.
Linhas cuja SITUACAO indica que o estoque não pertence à empresa são ignoradas
(e contabilizadas nos avisos).

Célula de estoque **vazia** significa "produto sem saldo no galpão": o valor
entra zerado, mas a marca ``sem_saldo`` é gravada para que o produto possa ser
desconsiderado nas contas (ver ``import_service``).

A data/hora de emissão do relatório (cabeçalho "Emissão:20/10/2026 11:42:16") é
extraída e devolvida em ``LeituraSankhya.emissao``: é o *vintage* do extrato, ou
seja, de quando saem os dados.
"""
from __future__ import annotations

import csv
import io
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, NamedTuple, Optional

from gestao_estoque.importers.numeros import celula_vazia as _vazia
from gestao_estoque.importers.numeros import limpar_texto as _txt, parse_numero as _num_br

# Índices de coluna resolvidos na linha de cabeçalho.
@dataclass
class ColunasSankhya:
    codigo: int = -1
    descricao: int = -1
    empresa: int = -1
    estoque: int = -1
    reservado: int = -1
    virtual: int = -1
    faturado: int = -1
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
    "faturado": {"FATURADO", "FATURAMENTO", "QTDFATURADO", "VENDAS",
                 "VENDATOTAL", "VALORVENDIDO"},
    "unidade": {"CODVOL", "CODVOLUME", "VOL", "VOLUME", "UNIDADE", "UND",
                "UNID", "CODUNIDADE", "CODUN", "UN"},
    "situacao": {"SITUACAO", "SITUACAOESTOQUE", "STATUS", "SITUACAOLOCAL"},
}

# Máximo de linhas iniciais varridas à procura do cabeçalho (o relatório traz
# linhas de título/emissão antes dos nomes das colunas).
MAX_LINHAS_CABECALHO = 15

# Cabeçalho do relatório do ERP com a data/hora de emissão, ex.:
# "Emissão:20/10/2026 11:42:16" (com ou sem hora).
RE_EMISSAO = re.compile(
    r"emiss[aã]o\s*:?\s*(\d{1,2}/\d{1,2}/\d{4})(?:\s+(\d{1,2}:\d{2}(?::\d{2})?))?",
    re.IGNORECASE,
)


class LeituraSankhya(NamedTuple):
    """Resultado da leitura de um relatório no padrão Sankhya.

    ``produtos``  produtos agregados por código;
    ``avisos``    observações da leitura;
    ``aba``       aba/origem de onde vieram os produtos;
    ``detectado`` True quando a linha de cabeçalho Sankhya foi localizada;
    ``emissao``   data/hora de emissão do relatório (vintage do extrato).
    """

    produtos: list[dict]
    avisos: list[str]
    aba: str = ""
    detectado: bool = False
    emissao: Optional[datetime] = None


def extrair_emissao(matriz: list[list[Any]]) -> Optional[datetime]:
    """Extrai a data/hora de emissão do relatório (cabeçalho "Emissão: ...").

    Procura nas primeiras linhas (antes do cabeçalho de colunas) e devolve
    ``None`` quando o relatório não traz essa informação.
    """
    for linha in matriz[:MAX_LINHAS_CABECALHO]:
        for valor in linha:
            texto = _txt(valor)
            if not texto:
                continue
            achado = RE_EMISSAO.search(texto)
            if not achado:
                continue
            try:
                emissao = datetime.strptime(achado.group(1), "%d/%m/%Y")
            except ValueError:
                continue
            hora = achado.group(2)
            if hora:
                for formato in ("%H:%M:%S", "%H:%M"):
                    try:
                        parte = datetime.strptime(hora, formato)
                    except ValueError:
                        continue
                    emissao = emissao.replace(hour=parte.hour, minute=parte.minute,
                                              second=parte.second)
                    break
            return emissao
    return None


def normalizar_rotulo(valor: Any) -> str:
    """Normaliza um rótulo de coluna para comparação (sem acento/espaços)."""
    if valor is None:
        return ""
    texto = unicodedata.normalize("NFD", str(valor))
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    return re.sub(r"[\s_\-.]+", "", texto).upper()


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


def ler_matriz(matriz: list[list[Any]], origem: str = "") -> LeituraSankhya:
    """Lê uma matriz (linhas x colunas) no padrão Sankhya.

    Retorna um :class:`LeituraSankhya`; ``detectado`` indica se a linha de
    cabeçalho Sankhya foi localizada.
    """
    header_idx: Optional[int] = None
    for i, linha in enumerate(matriz[:MAX_LINHAS_CABECALHO]):
        if _e_linha_cabecalho(linha):
            header_idx = i
            break
    if header_idx is None:
        return LeituraSankhya([], [], aba=origem)

    cols = mapear_colunas([_txt(v) for v in matriz[header_idx]])
    if cols is None:  # não deveria ocorrer (âncoras já conferidas)
        return LeituraSankhya([], [], aba=origem)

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
        estoque_bruto = get(cols.estoque) if cols.estoque >= 0 else None
        estoque = _num_br(estoque_bruto) or 0.0 if cols.estoque >= 0 else 0.0
        reservado = _num_br(get(cols.reservado)) or 0.0 if cols.reservado >= 0 else 0.0
        virtual = _num_br(get(cols.virtual)) if cols.virtual >= 0 else None
        faturado = _num_br(get(cols.faturado)) if cols.faturado >= 0 else None

        if cod not in agregados:
            # Apenas colunas presentes no relatório participam da agregação:
            # coluna ausente => campo não é tocado na aplicação.
            agg0: dict = {
                "codigo": cod, "descricao": descricao, "empresa": empresa,
                "unidade": unidade,
            }
            if cols.estoque >= 0:
                agg0["estoque"] = 0.0
                # parte de "sem saldo": só é desfeito se alguma linha do
                # mesmo produto trouxer estoque preenchido.
                agg0["sem_saldo"] = True
            agg0["reservado_oc"] = 0.0
            if cols.reservado >= 0:
                agg0["reservado"] = 0.0
            agg0["produzir"] = 0.0
            if cols.virtual >= 0:
                agg0["disponivel"] = 0.0
            if cols.faturado >= 0:
                agg0["faturado"] = 0.0
            agg0["estoque_fabalmgal"] = 0.0
            agg0["reservfabalmgal"] = 0.0
            agregados[cod] = agg0
            ordem.append(cod)
        agg = agregados[cod]
        # soma por produto (várias empresas/locais/parceiros)
        if cols.estoque >= 0:
            agg["estoque"] += estoque
            if not _vazia(estoque_bruto):
                agg["sem_saldo"] = False
        if cols.reservado >= 0:
            agg["reservado"] += reservado
        if cols.virtual >= 0 and virtual is not None:
            agg["disponivel"] += virtual
        if cols.faturado >= 0 and faturado is not None:
            agg["faturado"] += faturado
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
    return LeituraSankhya(produtos, avisos, aba=origem, detectado=True,
                          emissao=extrair_emissao(matriz))


def ler_workbook(wb) -> LeituraSankhya:
    """Lê o relatório da primeira aba que contiver o cabeçalho Sankhya."""
    for nome in wb.sheetnames:
        ws = wb[nome]
        matriz = [list(linha) for linha in ws.iter_rows(values_only=True)]
        leitura = ler_matriz(matriz, origem=f"aba '{nome}'")
        if leitura.detectado:
            return leitura._replace(aba=nome)
    return LeituraSankhya()


def _adivinhar_delimitador(texto: str) -> str:
    primeira = texto.splitlines()[0] if texto.splitlines() else ""
    candidatos = {";": primeira.count(";"), ",": primeira.count(","),
                  "\t": primeira.count("\t")}
    return max(candidatos, key=candidatos.get)


def ler_csv(caminho_ou_bytes) -> LeituraSankhya:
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
    leitura = ler_matriz(matriz, origem="csv")
    return leitura._replace(aba="csv" if leitura.detectado else "")


def _requer_xlrd():
    try:
        import xlrd  # noqa: F401
    except ImportError as e:
        raise ImportError(
            "Para importar arquivos .xls instale a dependência opcional: pip install xlrd") from e


def ler_xls(caminho: str) -> LeituraSankhya:
    """Lê o relatório em .xls (formato BIFF, exportação clássica do Sankhya)."""
    _requer_xlrd()
    import xlrd
    rb = xlrd.open_workbook(caminho)
    for nome in rb.sheet_names():
        ws = rb.sheet_by_name(nome)
        matriz = [[ws.cell_value(r, c) for c in range(ws.ncols)] for r in range(ws.nrows)]
        leitura = ler_matriz(matriz, origem=f"aba '{nome}'")
        if leitura.detectado:
            return leitura._replace(aba=nome)
    return LeituraSankhya()


def detectar(caminho: str) -> bool:
    """Indica se o arquivo segue o padrão Sankhya (âncoras CODPROD+DESCRPROD)."""
    ext = Path(caminho).suffix.lower()
    try:
        if ext == ".csv":
            return ler_csv(caminho).detectado
        if ext == ".xls":
            return ler_xls(caminho).detectado
        import openpyxl
        wb = openpyxl.load_workbook(caminho, data_only=True, read_only=True)
        try:
            for nome in wb.sheetnames:
                ws = wb[nome]
                # A exportação do ERP grava <dimension ref="A1"/> (dimensão
                # incorreta). Sem o reset, o openpyxl considera a planilha
                # com uma única linha e o cabeçalho nunca é encontrado.
                resetar = getattr(ws, "reset_dimensions", None)
                if resetar is not None:
                    resetar()
                for i, linha in enumerate(ws.iter_rows(max_row=MAX_LINHAS_CABECALHO,
                                                        values_only=True)):
                    if i >= MAX_LINHAS_CABECALHO:
                        break
                    if _e_linha_cabecalho(list(linha)):
                        return True
            return False
        finally:
            wb.close()
    except Exception:
        return False
