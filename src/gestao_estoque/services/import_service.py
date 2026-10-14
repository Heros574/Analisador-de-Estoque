"""Serviço de importação para o banco local.

Formatos aceitos:

* **Planilha padrão Excel** (.xlsx/.xlsm com as abas Entrada de Produtos,
  Controle de Reposição, Norma para Transferência, Giro, Carteira e Plan1).
* **Estoque virtual Sankhya** (.xls/.xlsx/.xlsm/.csv com as colunas CODPROD,
  DESCRPROD, CODEMP, quantidades, RESERVADO e CODVOL). As linhas do mesmo
  produto são somadas; linhas cujo estoque não pertence à empresa
  (SITUACAO) são ignoradas.

Estratégias de conflito (para produtos já existentes, possivelmente editados
manualmente no aplicativo):

* ``preservar_manual`` (padrão): atualiza os dados importados, mas NÃO
  sobrescreve campos que o usuário marcou como manuais.
* ``atualizar``: a planilha passa a valer para todos os campos.
* ``manter``: produtos existentes não são alterados (importa só os novos).

A operação é transacional: qualquer erro crítico provoca rollback total.
"""
from __future__ import annotations

import os
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime

from gestao_estoque.database.connection import transacao
from gestao_estoque.domain.models import GiroProduto, NormaTransferencia, PosicaoEstoque, Produto
from gestao_estoque.importers import excel_reader, sankhya_reader
from gestao_estoque.services import backup_service
from gestao_estoque.repositories import (
    carteira_repo, config_repo, giro_repo, historico_repo, norma_repo,
    posicao_repo, produto_repo,
)

ESTRATEGIAS = ("preservar_manual", "atualizar", "manter")

# Tabelas esvaziadas pela limpeza total (filhas antes das pais por causa das FKs).
TABELAS_IMPORTACAO = ("posicoes", "normas", "giro", "carteira", "produtos",
                      "historico_importacoes")


@dataclass
class PreviaImportacao:
    arquivo: str = ""
    origem: str = "Excel"  # "Excel" (planilha padrão) ou "Sankhya" (estoque virtual)
    abas: list[str] = field(default_factory=list)
    problemas: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    novos: list[str] = field(default_factory=list)
    existentes: list[str] = field(default_factory=list)
    duplicados: list[str] = field(default_factory=list)
    invalidos: list[str] = field(default_factory=list)
    total_produtos: int = 0
    total_posicoes: int = 0
    total_normas: int = 0
    total_giros: int = 0
    total_carteira: int = 0
    _leitura: excel_reader.ResultadoLeitura | None = None

    @property
    def valido(self) -> bool:
        return not self.problemas and bool(self.novos or self.existentes)


def _tem_ancoras_sankhya(wb) -> bool:
    """Procura as âncoras CODPROD+DESCRPROD nas primeiras linhas das abas."""
    for nome in wb.sheetnames:
        ws = wb[nome]
        for i, linha in enumerate(ws.iter_rows(values_only=True)):
            if i >= sankhya_reader.MAX_LINHAS_CABECALHO:
                break
            if sankhya_reader._e_linha_cabecalho(list(linha)):
                return True
    return False


def _e_sankhya(caminho: str, ext: str) -> bool:
    """Detecta o padrão Sankhya em arquivos que têm leitor próprio (.csv/.xls)."""
    if ext in (".csv", ".xls"):
        return True  # só existem no fluxo Sankhya; as âncoras são validadas depois
    return False  # .xlsx/.xlsm: decide com o workbook já aberto em analisar()


def _carregar_sankhya(caminho: str, ext: str, previa: PreviaImportacao) -> bool:
    """Carrega o estoque virtual Sankhya na prévia. Retorna False se falhar."""
    previa.origem = "Sankhya"
    try:
        if ext == ".csv":
            previa.abas = ["csv"]
            produtos, avisos, aba = sankhya_reader.ler_csv(caminho)
        elif ext == ".xls":
            previa.abas = ["xls"]
            produtos, avisos, aba = sankhya_reader.ler_xls(caminho)
        else:
            wb = excel_reader.abrir(caminho)
            previa.abas = list(wb.sheetnames)
            try:
                produtos, avisos, aba = sankhya_reader.ler_workbook(wb)
            finally:
                wb.close()
    except Exception as e:  # arquivo corrompido etc.
        previa.problemas.append(f"Não foi possível abrir o arquivo: {e}")
        return False
    if not aba:
        previa.problemas.append(
            "Padrão Sankhya não reconhecido: cabeçalho com as colunas "
            "CODPROD e DESCRPROD não foi localizado no arquivo.")
        return False
    previa._leitura = excel_reader.ResultadoLeitura(
        produtos=produtos, avisos=avisos, abas_encontradas=previa.abas)
    previa.avisos = list(avisos)
    return True


def _classificar(conn: sqlite3.Connection, previa: PreviaImportacao) -> None:
    """Separa os produtos lidos em novos/existentes/duplicados/inválidos."""
    leitura = previa._leitura
    assert leitura is not None
    vistos = set()
    for p in leitura.produtos:
        cod = p["codigo"]
        if not p.get("descricao"):
            previa.invalidos.append(cod)
            continue
        if cod in vistos:
            previa.duplicados.append(cod)
            continue
        vistos.add(cod)
        if produto_repo.existe(conn, cod):
            previa.existentes.append(cod)
        else:
            previa.novos.append(cod)

    previa.total_produtos = len(leitura.produtos)
    previa.total_posicoes = len(leitura.posicoes)
    previa.total_normas = len(leitura.normas)
    previa.total_giros = len(leitura.giros)
    previa.total_carteira = len(leitura.carteira)


def analisar(caminho: str, conn: sqlite3.Connection) -> PreviaImportacao:
    """Lê o arquivo e monta uma prévia (não altera o banco)."""
    previa = PreviaImportacao(arquivo=os.path.basename(caminho))
    if not os.path.exists(caminho):
        previa.problemas.append(f"Arquivo não encontrado: {caminho}")
        return previa
    ext = os.path.splitext(caminho)[1].lower()
    if ext not in (".xlsx", ".xlsm", ".xls", ".csv"):
        previa.problemas.append("Formato não suportado. Use arquivos .xlsx, .xlsm, .xls ou .csv.")
        return previa

    if _e_sankhya(caminho, ext):
        if not _carregar_sankhya(caminho, ext, previa):
            return previa
        _classificar(conn, previa)
        return previa

    # .xlsx/.xlsm: abre uma única vez e reaproveita o workbook na
    # detecção de formato, na validação e na leitura.
    try:
        wb = excel_reader.abrir(caminho)
    except Exception as e:  # arquivo corrompido etc.
        previa.problemas.append(f"Não foi possível abrir o arquivo: {e}")
        return previa

    try:
        previa.abas = list(wb.sheetnames)
        if ("Entrada de Produtos" not in wb.sheetnames
                and _tem_ancoras_sankhya(wb)):
            previa.origem = "Sankhya"
            produtos, avisos, aba = sankhya_reader.ler_workbook(wb)
            if not aba:
                previa.problemas.append(
                    "Padrão Sankhya não reconhecido: cabeçalho com as colunas "
                    "CODPROD e DESCRPROD não foi localizado no arquivo.")
                return previa
            previa._leitura = excel_reader.ResultadoLeitura(
                produtos=produtos, avisos=avisos, abas_encontradas=previa.abas)
            previa.avisos = list(avisos)
            _classificar(conn, previa)
            return previa

        previa.problemas.extend(excel_reader.validar_estrutura(wb))
        # Segunda leitura em modo-fórmula: usada apenas para detectar células
        # digitadas manualmente (ex.: estoque de segurança com valor fixo).
        # Só é aberta quando há Controle de Reposição a inspecionar.
        wb_formulas = (excel_reader.abrir_formulas(caminho)
                       if "Controle de Reposição" in wb.sheetnames else None)
        try:
            leitura = excel_reader.ler(wb, wb_formulas)
        except Exception as e:
            previa.problemas.append(f"Erro ao ler os dados: {e}")
            return previa
        previa._leitura = leitura
        previa.avisos = list(leitura.avisos)

        _classificar(conn, previa)
        return previa
    finally:
        wb.close()


def aplicar(previa: PreviaImportacao, conn: sqlite3.Connection,
           estrategia: str = "preservar_manual",
           usuario: str = "") -> dict:
    """Aplica a importação no banco, de forma transacional.

    Retorna um resumo com contagens. Em caso de erro, faz rollback total.
    """
    if previa._leitura is None:
        raise ValueError("Prévia inválida: leia o arquivo com analisar() antes de aplicar().")
    if estrategia not in ESTRATEGIAS:
        raise ValueError(f"Estratégia inválida: {estrategia}")
    leitura = previa._leitura
    agora = datetime.now().isoformat(timespec="seconds")
    resumo = {"novos": 0, "atualizados": 0, "mantidos": 0, "posicoes": 0,
              "normas": 0, "giros": 0, "carteira": 0}

    produtos_planilha = {p["codigo"]: p for p in leitura.produtos}
    plan1 = leitura.plan1

    # Descrição de fallback para produtos que aparecem somente nas abas
    # auxiliares (Controle de Reposição, Giro, Norma, Carteira). Prioridade:
    # Plan1 > Giro > Norma > Posição > Carteira (processadas da menor para a
    # maior prioridade, sobrescrevendo quando há descrição não vazia).
    codigos_extra: dict[str, str] = {}
    for item in leitura.carteira:
        d = item.get("descricao")
        if d:
            codigos_extra[item["codigo"]] = d
    for item in leitura.posicoes:
        d = item.get("descricao")
        if d:
            codigos_extra[item["codigo"]] = d
    for item in leitura.normas:
        d = item.get("descricao")
        if d:
            codigos_extra[item["codigo"]] = d
    for item in leitura.giros:
        d = item.get("descricao")
        if d:
            codigos_extra[item["codigo"]] = d
    for cod, info in plan1.items():
        d = info.get("descricao")
        if d:
            codigos_extra[cod] = d

    def _novo_ou_atualizar(base: Produto, existente) -> None:
        base.origem = previa.origem
        base.atualizado_em = agora
        produto_repo.upsert(conn, base)
        if existente:
            resumo["atualizados"] += 1
        else:
            resumo["novos"] += 1

    with transacao(conn):
        for cod, dado in produtos_planilha.items():
            existente = produto_repo.obter(conn, cod)
            manual = existente.manual_set if existente else set()

            if existente and estrategia == "manter":
                resumo["mantidos"] += 1
            else:
                base = existente or Produto(codigo=cod)
                novos_valores = dict(
                    descricao=dado.get("descricao") or base.descricao,
                    unidade=dado.get("unidade") or base.unidade,
                    empresa=dado.get("empresa") or base.empresa,
                    estoque=dado.get("estoque", base.estoque),
                    reservado_oc=dado.get("reservado_oc", base.reservado_oc),
                    reservado=dado.get("reservado", base.reservado),
                    produzir=dado.get("produzir", base.produzir),
                    disponivel=dado.get("disponivel", base.disponivel),
                    faturado=dado.get("faturado", base.faturado),
                    estoque_fabalmgal=dado.get("estoque_fabalmgal", base.estoque_fabalmgal),
                    reservfabalmgal=dado.get("reservfabalmgal", base.reservfabalmgal),
                    carteira=base.carteira,
                    valor_unitario=base.valor_unitario,
                    cubagem_unitaria=base.cubagem_unitaria,
                    dias_estoque=base.dias_estoque,
                )
                # enriquecer com Plan1
                pl = plan1.get(cod)
                if pl:
                    if pl.get("valor_unitario") is not None:
                        novos_valores["valor_unitario"] = pl["valor_unitario"]
                    if pl.get("cubagem_unitaria") is not None:
                        novos_valores["cubagem_unitaria"] = pl["cubagem_unitaria"]

                # preservar campos manuais
                if estrategia == "preservar_manual" and manual:
                    for campo in manual:
                        if hasattr(base, campo):
                            novos_valores[campo] = getattr(base, campo)

                for k, v in novos_valores.items():
                    setattr(base, k, v)
                _novo_ou_atualizar(base, existente)

        # Produtos que só existem nas abas auxiliares: cria um cadastro mínimo
        # (a descrição vem da aba de maior prioridade disponível). Isso garante
        # que posições/giro/normas/carteira não sejam descartadas e que os
        # totais (ex.: Consolidação de Posições) confiram com a planilha.
        codigos_referenciados = set(codigos_extra)
        for fonte in (leitura.posicoes, leitura.normas, leitura.giros):
            codigos_referenciados.update(item["codigo"] for item in fonte)
        for cod in sorted(codigos_referenciados):
            if cod in produtos_planilha:
                continue
            existente = produto_repo.obter(conn, cod)
            if existente and estrategia == "manter":
                resumo["mantidos"] += 1
                continue
            base = existente or Produto(codigo=cod)
            if not base.descricao:
                base.descricao = codigos_extra.get(cod, "")
            _novo_ou_atualizar(base, existente)

        # Giro
        for g in leitura.giros:
            if not produto_repo.existe(conn, g["codigo"]):
                continue
            giro_repo.upsert(conn, GiroProduto(g["codigo"], g["dias_estoque"], g["venda_media_mes"]))
            # dias_estoque também no produto, para conveniência
            produto_repo.atualizar_campo(conn, g["codigo"], "dias_estoque", g["dias_estoque"])
            resumo["giros"] += 1

        # Posições
        for pos in leitura.posicoes:
            if not produto_repo.existe(conn, pos["codigo"]):
                continue
            posicao_repo.upsert(conn, PosicaoEstoque(
                id=None, codigo=pos["codigo"], und=pos["und"],
                rua=int(pos["rua"]) if pos["rua"] is not None else None,
                nivel=int(pos["nivel"]) if pos["nivel"] is not None else None,
                posicao=int(pos["posicao"]) if pos["posicao"] is not None else None,
                capacidade=pos["capacidade"], laco=pos["laco"], altura=pos["altura"],
                confirmacao_pedido_pallet=pos.get("confirmacao_pedido_pallet", 0.0),
                estoque_seguranca_manual=pos.get("estoque_seguranca_manual"),
            ))
            resumo["posicoes"] += 1

        # Normas
        for n in leitura.normas:
            if not produto_repo.existe(conn, n["codigo"]):
                continue
            norma_repo.upsert(conn, NormaTransferencia(
                n["codigo"], n["norma_personalizada"], n["usar_personalizada"]))
            resumo["normas"] += 1

        # Carteira
        for c in leitura.carteira:
            carteira_repo.upsert(conn, c["codigo"], c["descricao"], c["valor"])
            resumo["carteira"] += 1

        # Propaga valores da carteira para produtos
        for cod, valor in carteira_repo.mapa(conn).items():
            if produto_repo.existe(conn, cod):
                produto_repo.atualizar_campo(conn, cod, "carteira", valor)

        historico_repo.registrar_importacao(
            conn, previa.arquivo, resumo["novos"], resumo["atualizados"],
            resumo["mantidos"], len(previa.invalidos),
            f"Posições:{resumo['posicoes']} Normas:{resumo['normas']} "
            f"Giro:{resumo['giros']} Carteira:{resumo['carteira']}",
        )
        config_repo.registrar_log(conn, "INFO", "Importação concluída",
                                  f"{previa.arquivo} :: {resumo}")

    return resumo


def apagar_todas_importacoes(conn: sqlite3.Connection, usuario: str = "") -> dict:
    """Apaga todos os dados vindos de importações (produtos, posições, normas,
    giro, carteira e histórico de importações).

    Por segurança, cria um **backup automático** do banco antes de apagar.
    A exclusão é transacional; o histórico de reposições e o log de operações
    são preservados (o log registra a limpeza e o caminho do backup).
    """
    backup = backup_service.criar_backup(conn)
    contagens: dict = {}
    with transacao(conn):
        for tabela in TABELAS_IMPORTACAO:
            contagens[tabela] = conn.execute(f"SELECT COUNT(*) FROM {tabela}").fetchone()[0]
            conn.execute(f"DELETE FROM {tabela}")
        config_repo.registrar_log(
            conn, "ALERTA", "Todas as importações foram apagadas",
            f"usuario={usuario or '-'} backup={backup} removidos={contagens}")
    conn.execute("VACUUM")
    contagens["backup"] = str(backup)
    return contagens
