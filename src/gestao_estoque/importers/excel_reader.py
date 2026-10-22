"""Leitura controlada de arquivos Excel (.xlsx / .xlsm).

Importante: NÃO executamos macros VBA. Lemos apenas os valores das células via
``openpyxl`` em modo somente-dados, ignorando qualquer código embutido.
"""
from __future__ import annotations

import io
from dataclasses import dataclass, field
from typing import Any, Optional

from gestao_estoque.importers.numeros import celula_vazia as _vazia
from gestao_estoque.importers.numeros import limpar_texto as _txt, parse_numero as _num

# Rótulos (e coluna onde aparecem) usados para localizar o cabeçalho de cada aba.
# A aba 'Entrada de Produtos' tem o código do produto na coluna C; as demais na A.
CABECALHOS = {
    "entrada": ("Cód. Prod.", 3),
    "controle": ("Código Produto", 1),
    "norma": ("Código Produto", 1),
    "giro": ("Código Produto", 1),
    "carteira": ("Código Produto", 1),
    "plan1": ("Código Produto", 1),
}

ABAS = {
    "entrada": "Entrada de Produtos",
    "controle": "Controle de Reposição",
    "norma": "Norma para Transferência",
    "giro": "Giro",
    "carteira": "Carteira",
    "plan1": "Plan1",
}


class ArquivoInvalido(Exception):
    pass


@dataclass
class ResultadoLeitura:
    produtos: list[dict] = field(default_factory=list)
    posicoes: list[dict] = field(default_factory=list)
    normas: list[dict] = field(default_factory=list)
    giros: list[dict] = field(default_factory=list)
    carteira: list[dict] = field(default_factory=list)
    plan1: dict[str, dict] = field(default_factory=dict)
    avisos: list[str] = field(default_factory=list)
    abas_encontradas: list[str] = field(default_factory=list)


def abrir(caminho_ou_bytes) -> openpyxl.Workbook:
    """Abre o workbook em modo somente-dados, sem executar macros."""
    import openpyxl  # lazy: acelera a abertura do aplicativo

    if isinstance(caminho_ou_bytes, (bytes, bytearray)):
        return openpyxl.load_workbook(io.BytesIO(caminho_ou_bytes), data_only=True)
    return openpyxl.load_workbook(caminho_ou_bytes, data_only=True)


def abrir_formulas(caminho: str) -> Optional[openpyxl.Workbook]:
    """Abre o workbook em modo de fórmulas (para detectar células manuais).

    Usado apenas para identificar quais células são fórmulas e quais foram
    digitadas manualmente. Nunca avalia nem executa macros.
    """
    import openpyxl  # lazy: acelera a abertura do aplicativo

    try:
        return openpyxl.load_workbook(caminho, data_only=False)
    except Exception:
        return None


def _achar_cabecalho(ws, rotulo, coluna: int = 1, max_linhas: int = 12) -> Optional[int]:
    for r in range(1, min(ws.max_row, max_linhas) + 1):
        v = ws.cell(row=r, column=coluna).value
        if v is not None and str(v).strip() == rotulo:
            return r
    return None


def _cod(v: Any) -> Optional[str]:
    """Normaliza o código do produto (remove '.0' de floats)."""
    if v is None:
        return None
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    s = str(v).strip()
    return s or None


def validar_estrutura(wb: openpyxl.Workbook) -> list[str]:
    """Verifica a presença das abas e cabeçalhos esperados.

    Retorna a lista de problemas encontrados (vazia se estiver tudo certo).
    """
    problemas = []
    from openpyxl.utils import get_column_letter
    for chave, nome in ABAS.items():
        if nome in wb.sheetnames:
            ws = wb[nome]
            rotulo, coluna = CABECALHOS[chave]
            if _achar_cabecalho(ws, rotulo, coluna) is None:
                problemas.append(
                    f"A aba '{nome}' existe, mas o cabeçalho esperado "
                    f"('{rotulo}' na coluna {get_column_letter(coluna)}) não foi localizado."
                )
    if "Entrada de Produtos" not in wb.sheetnames:
        problemas.append("Aba obrigatória ausente: 'Entrada de Produtos'.")
    return problemas


def _es_formula(v: Any) -> bool:
    return isinstance(v, str) and v.startswith("=")


def ler(wb: openpyxl.Workbook, wb_formulas: Optional[openpyxl.Workbook] = None) -> ResultadoLeitura:
    """Lê os dados relevantes do workbook para dicionários.

    As colunas de descrição/venda nas abas são fórmulas VLOOKUP sobre a
    Entrada. Quando o arquivo foi (re)gerado sem passar pelo Excel, essas
    células não têm valor cacheado (``None``); nesse caso o VLOOKUP é refeito
    aqui em Python sobre os dados já lidos da Entrada.
    """
    res = ResultadoLeitura(abas_encontradas=list(wb.sheetnames))

    # --- Entrada de Produtos -> produtos
    if "Entrada de Produtos" in wb.sheetnames:
        ws = wb["Entrada de Produtos"]
        h = _achar_cabecalho(ws, *CABECALHOS["entrada"]) or 3
        for r in range(h + 1, ws.max_row + 1):
            cod = _cod(ws.cell(r, 3).value)
            if not cod:
                continue
            estoque_bruto = ws.cell(r, 5).value
            res.produtos.append({
                "codigo": cod,
                "empresa": _txt(ws.cell(r, 2).value),
                "descricao": _txt(ws.cell(r, 4).value),
                "estoque": _num(estoque_bruto) or 0.0,
                # célula de estoque vazia = produto sem saldo no galpão
                "sem_saldo": _vazia(estoque_bruto),
                "estoque_fabalmgal": _num(ws.cell(r, 6).value) or 0.0,
                "reservado_oc": _num(ws.cell(r, 7).value) or 0.0,
                "reservado": _num(ws.cell(r, 8).value) or 0.0,
                "produzir": _num(ws.cell(r, 9).value) or 0.0,
                "disponivel": _num(ws.cell(r, 10).value) or 0.0,
                "faturado": _num(ws.cell(r, 11).value) or 0.0,
                "reservfabalmgal": _num(ws.cell(r, 12).value) or 0.0,
            })

    # Índice da Entrada para os fallbacks de VLOOKUP (descrição/faturado).
    entrada_por_cod = {p["codigo"]: p for p in res.produtos}

    # --- Controle de Reposição -> posições
    if "Controle de Reposição" in wb.sheetnames:
        ws = wb["Controle de Reposição"]
        wsf = wb_formulas["Controle de Reposição"] if wb_formulas and "Controle de Reposição" in wb_formulas.sheetnames else None
        h = _achar_cabecalho(ws, *CABECALHOS["controle"]) or 1
        for r in range(h + 1, ws.max_row + 1):
            cod = _cod(ws.cell(r, 1).value)
            if not cod:
                continue
            # Coluna T (20) -> normalmente fórmula; se for valor digitado à mão,
            # tratamos como override manual do estoque de segurança.
            seg_manual = None
            if wsf is not None and not _es_formula(wsf.cell(r, 20).value):
                seg_manual = _num(ws.cell(r, 20).value)
            res.posicoes.append({
                "codigo": cod,
                "descricao": _txt(ws.cell(r, 2).value) or entrada_por_cod.get(cod, {}).get("descricao", ""),
                "und": _txt(ws.cell(r, 3).value),
                "rua": _num(ws.cell(r, 4).value),
                "nivel": _num(ws.cell(r, 5).value),
                "posicao": _num(ws.cell(r, 6).value),
                "capacidade": _num(ws.cell(r, 7).value) or 0.0,
                "laco": _num(ws.cell(r, 8).value) or 0.0,
                "altura": _num(ws.cell(r, 9).value) or 0.0,
                "confirmacao_pedido_pallet": _num(ws.cell(r, 25).value) or 0.0,
                "estoque_seguranca_manual": seg_manual,
            })

    # --- Norma para Transferência -> normas
    if "Norma para Transferência" in wb.sheetnames:
        ws = wb["Norma para Transferência"]
        h = _achar_cabecalho(ws, *CABECALHOS["norma"]) or 1
        for r in range(h + 1, ws.max_row + 1):
            cod = _cod(ws.cell(r, 1).value)
            if not cod:
                continue
            usar = _txt(ws.cell(r, 8).value).upper().startswith("SIM")
            res.normas.append({
                "codigo": cod,
                "descricao": _txt(ws.cell(r, 2).value),
                "norma_personalizada": _num(ws.cell(r, 7).value),
                "usar_personalizada": usar,
            })

    # --- Giro
    if "Giro" in wb.sheetnames:
        ws = wb["Giro"]
        h = _achar_cabecalho(ws, *CABECALHOS["giro"]) or 1
        for r in range(h + 1, ws.max_row + 1):
            cod = _cod(ws.cell(r, 1).value)
            if not cod:
                continue
            venda = _num(ws.cell(r, 5).value)
            if venda is None:
                venda = entrada_por_cod.get(cod, {}).get("faturado", 0.0) or 0.0
            res.giros.append({
                "codigo": cod,
                "descricao": _txt(ws.cell(r, 2).value) or entrada_por_cod.get(cod, {}).get("descricao", ""),
                "dias_estoque": _num(ws.cell(r, 3).value) or 0.0,
                "venda_media_mes": venda,
            })

    # --- Carteira
    if "Carteira" in wb.sheetnames:
        ws = wb["Carteira"]
        h = _achar_cabecalho(ws, *CABECALHOS["carteira"]) or 2
        for r in range(h + 1, ws.max_row + 1):
            cod = _cod(ws.cell(r, 1).value)
            if not cod:
                continue
            res.carteira.append({
                "codigo": cod,
                "descricao": _txt(ws.cell(r, 2).value),
                "valor": _num(ws.cell(r, 3).value) or 0.0,
            })

    # --- Plan1 (valor unitário / cubagem)
    if "Plan1" in wb.sheetnames:
        ws = wb["Plan1"]
        h = _achar_cabecalho(ws, *CABECALHOS["plan1"]) or 3
        for r in range(h + 1, ws.max_row + 1):
            cod = _cod(ws.cell(r, 1).value)
            if not cod:
                continue
            res.plan1[cod] = {
                "descricao": _txt(ws.cell(r, 2).value),
                "valor_unitario": _num(ws.cell(r, 24).value),
                "cubagem_unitaria": _num(ws.cell(r, 25).value),
            }

    if not res.produtos:
        res.avisos.append("Nenhum produto foi encontrado na aba 'Entrada de Produtos'.")
    return res
