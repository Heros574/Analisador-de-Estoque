"""Exportação de relatórios para .xlsx e .csv."""
from __future__ import annotations

import csv
import os
from datetime import datetime
from typing import Iterable, Sequence

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

CABECALHO_FILL = PatternFill("solid", fgColor="1F3B57")
CABECALHO_FONT = Font(color="FFFFFF", bold=True)


def _titulo_aba(nome: str) -> str:
    invalidos = set('[]:*?/\\')
    limpo = "".join(c for c in nome if c not in invalidos)
    return (limpo or "Relatorio")[:31]


def exportar_tabela(caminho: str, titulo: str, cabecalhos: Sequence[str],
                    linhas: Iterable[Sequence]) -> str:
    """Exporta uma tabela para .xlsx ou .csv conforme a extensão do caminho."""
    ext = os.path.splitext(caminho)[1].lower()
    os.makedirs(os.path.dirname(os.path.abspath(caminho)), exist_ok=True)
    if ext == ".csv":
        with open(caminho, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh, delimiter=";")
            w.writerow([titulo])
            w.writerow([f"Gerado em {datetime.now():%d/%m/%Y %H:%M}"])
            w.writerow(list(cabecalhos))
            for linha in linhas:
                w.writerow(list(linha))
        return caminho

    wb = Workbook()
    ws = wb.active
    ws.title = _titulo_aba(titulo)
    ws.append([titulo])
    ws.append([f"Gerado em {datetime.now():%d/%m/%Y %H:%M}"])
    ws.append(list(cabecalhos))
    for c in range(1, len(cabecalhos) + 1):
        cell = ws.cell(row=3, column=c)
        cell.fill = CABECALHO_FILL
        cell.font = CABECALHO_FONT
        cell.alignment = Alignment(horizontal="center")
    for linha in linhas:
        ws.append(list(linha))
    for i, cab in enumerate(cabecalhos, start=1):
        # largura aproximada
        largura = max(len(str(cab)) + 2, 12)
        ws.column_dimensions[ws.cell(row=3, column=i).column_letter].width = largura
    wb.save(caminho)
    return caminho


# ---------------------------------------------------------------------------
# Relatórios específicos
# ---------------------------------------------------------------------------

def linhas_reposicao(linhas) -> tuple[list[str], list[list]]:
    cab = ["Código", "Descrição", "Classe", "Posição", "Estoque", "Disponível",
           "Estoque seg.", "Déficit (pallet)", "Norma transf.", "Sugestão (pallet)",
           "Sugestão (volumes)", "Peso total (kg)", "Volume total (m³)",
           "Projeção estoque", "Observações"]
    dados = []
    for l in linhas:
        dados.append([
            l.codigo, l.descricao, l.classificacao, l.posicao, l.estoque,
            l.estoque_virtual, round(l.estoque_seguranca, 2), round(l.deficit_pallet, 3),
            l.norma_transferencia, round(l.sugestao_pallet, 2),
            round(l.sugestao_volumes, 2),
            round(getattr(l, "peso_total_sugerido", 0.0), 3),
            round(getattr(l, "volume_total_sugerido", 0.0), 4),
            round(l.projecao_estoque, 2),
            "; ".join(l.alertas),
        ])
    return cab, dados


def linhas_consolidado(posicoes) -> tuple[list[str], list[list]]:
    cab = ["Posição", "Produtos", "Capacidade total", "Uso atual",
           "Ocupação atual (%)", "Uso projetado", "Ocupação projetada (%)"]
    dados = []
    for p in posicoes:
        dados.append([
            p.posicao, p.n_produtos, round(p.capacidade_total, 2),
            round(p.uso_total, 2), round(p.ocupacao * 100, 2),
            round(p.uso_projetado, 2), round(p.ocupacao_projetada * 100, 2),
        ])
    return cab, dados


def linhas_produtos(produtos) -> tuple[list[str], list[list]]:
    cab = ["Código", "Descrição", "Unidade", "Estoque", "Reservado",
           "Disponível", "Faturado (venda/mês)", "Dias estoque",
           "Valor unitário", "Cubagem unitária", "Origem", "Atualizado em"]
    dados = []
    for p in produtos:
        dados.append([
            p.codigo, p.descricao, p.unidade, p.estoque, p.reservado,
            p.disponivel, p.faturado, p.dias_estoque, p.valor_unitario,
            p.cubagem_unitaria, p.origem, p.atualizado_em,
        ])
    return cab, dados
