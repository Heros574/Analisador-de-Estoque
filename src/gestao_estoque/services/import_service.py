"""Serviço de importação para o banco local.

Formatos aceitos:

* **Planilha padrão Excel** (.xlsx/.xlsm com as abas Entrada de Produtos,
  Controle de Reposição, Norma para Transferência, Giro, Carteira e Plan1).
* **Estoque virtual Sankhya** (.xls/.xlsx/.xlsm/.csv com as colunas CODPROD,
  DESCRPROD, CODEMP, quantidades, RESERVADO e CODVOL). As linhas do mesmo
  produto são somadas; linhas cujo estoque não pertence à empresa
  (SITUACAO) são ignoradas.
* **Faturamento 2026** (``Faturamento 2026.xlsx``): fonte oficial da demanda
  operacional 2026 (com deduplicação exata, isolamento de triangulares e
  preservação integral para auditoria).
* **Cadastro de Produtos 2026** (``Cadastro Produtos.xlsx``): cadastro oficial
  dos 976 SKUs com status (ATIVO, INATIVO, EXPORTAÇÃO, RACIONALIZAÇÃO),
  cubagem, paletização e grupo de produto.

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
from typing import Optional

from gestao_estoque import config
from gestao_estoque.database.connection import transacao
from gestao_estoque.domain.models import GiroProduto, NormaTransferencia, PosicaoEstoque, Produto
from gestao_estoque.importers import (
    cadastro_reader, excel_reader, faturamento_reader, sankhya_reader,
)
from gestao_estoque.importers.numeros import limpar_texto
from gestao_estoque.services import backup_service
from gestao_estoque.repositories import (
    carteira_repo, config_repo, faturamento_repo, giro_repo, historico_repo,
    norma_repo, posicao_repo, produto_repo,
)

ESTRATEGIAS = ("preservar_manual", "atualizar", "manter")

# Tabelas esvaziadas pela limpeza total (filhas antes das pais por causa das FKs).
TABELAS_IMPORTACAO = (
    "demanda_2026", "faturamento_registros",
    "posicoes", "normas", "giro", "carteira", "produtos",
    "historico_importacoes",
)


@dataclass
class PreviaImportacao:
    arquivo: str = ""
    # "Excel", "Sankhya", "Faturamento2026" ou "CadastroProdutos"
    origem: str = "Excel"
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
    total_faturamento: int = 0
    # data/hora de emissao do extrato do ERP (vintage dos dados)
    data_emissao: Optional[datetime] = None
    _leitura: excel_reader.ResultadoLeitura | None = None
    _leitura_faturamento: faturamento_reader.ResultadoFaturamento2026 | None = None
    _leitura_cadastro: cadastro_reader.ResultadoCadastroProdutos | None = None

    @property
    def valido(self) -> bool:
        return not self.problemas and bool(
            self.novos or self.existentes or self.total_faturamento > 0
        )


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
            leitura = sankhya_reader.ler_csv(caminho)
        elif ext == ".xls":
            previa.abas = ["xls"]
            leitura = sankhya_reader.ler_xls(caminho)
        else:
            wb = excel_reader.abrir(caminho)
            previa.abas = list(wb.sheetnames)
            try:
                leitura = sankhya_reader.ler_workbook(wb)
            finally:
                wb.close()
    except Exception as e:  # arquivo corrompido etc.
        previa.problemas.append(f"Não foi possível abrir o arquivo: {e}")
        return False
    if not leitura.detectado:
        previa.problemas.append(
            "Padrão Sankhya não reconhecido: cabeçalho com as colunas "
            "CODPROD e DESCRPROD não foi localizado no arquivo.")
        return False
    previa._leitura = excel_reader.ResultadoLeitura(
        produtos=leitura.produtos, avisos=leitura.avisos,
        abas_encontradas=previa.abas)
    previa.avisos = list(leitura.avisos)
    previa.data_emissao = leitura.emissao
    return True


def _descricoes_auxiliares(leitura) -> dict[str, str]:
    """Descrições vindas das abas auxiliares, por prioridade crescente.

    Prioridade (a última não vazia prevalece):
    Carteira < Posição < Norma < Giro < Plan1. Sentinelas de erro de fórmula do
    Excel (``#N/A``, ``#REF!`` etc.) são tratadas como vazias.
    """
    mapa: dict[str, str] = {}
    for fonte in (leitura.carteira, leitura.posicoes, leitura.normas, leitura.giros):
        for item in fonte:
            d = limpar_texto(item.get("descricao"))
            if d:
                mapa[item["codigo"]] = d
    for cod, info in leitura.plan1.items():
        d = limpar_texto(info.get("descricao"))
        if d:
            mapa[cod] = d
    return mapa


def _produtos_efetivos(leitura) -> dict[str, dict]:
    """Produtos da Entrada que serão realmente importados.

    Regras (alinhadas à inserção manual, que exige código **e** descrição):

    * a **primeira ocorrência** de um código prevalece; linhas duplicadas são
      ignoradas (contabilizadas na prévia);
    * descrição vazia/erro do Excel é recuperada das abas auxiliares;
    * sem descrição em lugar nenhum, a linha é **inválida** e não é importada.
    """
    extras = _descricoes_auxiliares(leitura)
    efetivos: dict[str, dict] = {}
    for p in leitura.produtos:
        cod = p["codigo"]
        if cod in efetivos:
            continue  # duplicado: a primeira ocorrência vence
        desc = limpar_texto(p.get("descricao")) or extras.get(cod, "")
        if not desc:
            continue  # inválido: sem descrição em nenhuma aba
        dado = dict(p)
        dado["descricao"] = desc
        efetivos[cod] = dado
    return efetivos


def _codigos_auxiliares(leitura) -> dict[str, str]:
    """Códigos só referenciados em abas auxiliares, com descrição disponível."""
    extras = _descricoes_auxiliares(leitura)
    codigos = set(extras)
    for fonte in (leitura.posicoes, leitura.normas, leitura.giros, leitura.carteira):
        codigos.update(item["codigo"] for item in fonte)
    return {c: extras[c] for c in codigos if extras.get(c)}


def _classificar(conn, previa: PreviaImportacao, cliente_supabase=None) -> None:
    """Separa os produtos lidos em novos/existentes/duplicados/inválidos.

    A classificação espelha exatamente o que ``aplicar`` fará: as mesmas linhas
    válidas/duplicadas/inválidas, incluindo os produtos que só aparecem nas
    abas auxiliares.
    """
    leitura = previa._leitura
    assert leitura is not None
    efetivos = _produtos_efetivos(leitura)

    # Duplicados e inválidos da aba Entrada (na ordem das linhas).
    vistos: set[str] = set()
    for p in leitura.produtos:
        cod = p["codigo"]
        if cod in vistos:
            previa.duplicados.append(cod)
            continue
        vistos.add(cod)
        if cod not in efetivos:
            previa.invalidos.append(cod)

    _existentes_sb = None
    if cliente_supabase is not None:
        from gestao_estoque.repositories.supabase_cadastro import RepositorioProdutos
        _existentes_sb = set(RepositorioProdutos(cliente_supabase).carregar({}).keys())

    def classificar_cod(cod: str) -> None:
        if _existentes_sb is not None:
            if cod in _existentes_sb:
                previa.existentes.append(cod)
            else:
                previa.novos.append(cod)
        elif produto_repo.existe(conn, cod):
            previa.existentes.append(cod)
        else:
            previa.novos.append(cod)

    for cod in efetivos:
        classificar_cod(cod)
    for cod in sorted(_codigos_auxiliares(leitura)):
        if cod not in efetivos:
            classificar_cod(cod)

    previa.total_produtos = len(leitura.produtos)
    previa.total_posicoes = len(leitura.posicoes)
    previa.total_normas = len(leitura.normas)
    previa.total_giros = len(leitura.giros)
    previa.total_carteira = len(leitura.carteira)

    # Regra de negócio: estoque vazio = produto sem saldo no galpão. Sem venda
    # registrada, ele fica fora das contas (indicadores e reposição).
    vendas = {g["codigo"]: (g.get("venda_media_mes") or 0.0) for g in leitura.giros}
    if cliente_supabase is None:
        if faturamento_repo.tem_demanda_2026(conn):
            for cod, d in faturamento_repo.mapa(conn).items():
                vendas[cod] = d.venda_media_mes_qtd
        else:
            for cod, g in giro_repo.mapa(conn).items():
                vendas.setdefault(cod, g.venda_media_mes)
    sem_saldo = [cod for cod, p in efetivos.items() if p.get("sem_saldo")]
    # mesmo critério da regra (rules.fora_das_contas): sem faturado e sem giro.
    sem_saldo_sem_venda = [
        c for c in sem_saldo
        if not (efetivos[c].get("faturado") or 0) and not vendas.get(c)
    ]
    if sem_saldo:
        previa.avisos.append(
            f"{len(sem_saldo)} produto(s) vieram sem saldo no galpão "
            "(célula de estoque vazia).")
    if sem_saldo_sem_venda:
        previa.avisos.append(
            f"{len(sem_saldo_sem_venda)} desses produto(s) não têm venda "
            "registrada e ficarão fora das contas (indicadores e reposição).")

    # Vintage: avisa quando o extrato é mais antigo que os dados já carregados.
    if cliente_supabase is None:
        _avisar_vintage(conn, previa)


def _formatar_emissao(momento: datetime) -> str:
    """Data/hora de emissão em texto amigável (dd/mm/aaaa às hh:mm)."""
    return momento.strftime("%d/%m/%Y às %H:%M")


def _avisar_vintage(conn: sqlite3.Connection, previa: PreviaImportacao) -> None:
    """Avisa quando o extrato é mais antigo que os dados já carregados.

    O *vintage* é a data/hora de emissão do relatório do ERP. Importar um
    extrato mais antigo substitui os dados atuais por dados anteriores.
    """
    if previa.data_emissao is None:
        return
    atual = config_repo.obter(conn, config.CHAVE_VINTAGE)
    if not atual:
        return
    try:
        data_atual = datetime.fromisoformat(atual)
    except ValueError:
        return
    if previa.data_emissao < data_atual:
        previa.avisos.append(
            f"Atenção: este relatório foi emitido em "
            f"{_formatar_emissao(previa.data_emissao)}, mas os dados atuais são "
            f"de {_formatar_emissao(data_atual)}. Importar substitui os dados "
            "mais novos por dados mais antigos.")


def analisar(caminho: str, conn, cliente_supabase=None) -> PreviaImportacao:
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
        _classificar(conn, previa, cliente_supabase=cliente_supabase)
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
        if "Entrada de Produtos" not in wb.sheetnames:
            # 1) Verifica se é Faturamento 2026
            leitura_fat = faturamento_reader.ler_workbook(wb, arquivo_origem=previa.arquivo)
            if leitura_fat.detectado:
                previa.origem = "Faturamento2026"
                previa._leitura_faturamento = leitura_fat
                previa.avisos = list(leitura_fat.avisos)
                previa.total_faturamento = leitura_fat.total_linhas
                cods_unicos = sorted({r.codigo_produto for r in leitura_fat.registros})
                previa.total_produtos = len(cods_unicos)
                existentes_sb = None
                if cliente_supabase is not None:
                    from gestao_estoque.repositories.supabase_cadastro import RepositorioProdutos
                    existentes_sb = set(RepositorioProdutos(cliente_supabase).carregar({}).keys())
                for cod in cods_unicos:
                    if cliente_supabase is not None:
                        if cod in existentes_sb:
                            previa.existentes.append(cod)
                        else:
                            previa.novos.append(cod)
                    elif produto_repo.existe(conn, cod):
                        previa.existentes.append(cod)
                    else:
                        previa.novos.append(cod)
                return previa

            # 2) Verifica se é Cadastro Produtos 2026
            leitura_cad = cadastro_reader.ler_workbook(wb)
            if leitura_cad.detectado:
                previa.origem = "CadastroProdutos"
                previa._leitura_cadastro = leitura_cad
                previa.avisos = list(leitura_cad.avisos)
                previa.total_produtos = len(leitura_cad.produtos)
                vistos_cad: set[str] = set()
                existentes_sb2 = None
                if cliente_supabase is not None:
                    from gestao_estoque.repositories.supabase_cadastro import RepositorioProdutos
                    existentes_sb2 = set(RepositorioProdutos(cliente_supabase).carregar({}).keys())
                for p in leitura_cad.produtos:
                    cod = p["codigo"]
                    if cod in vistos_cad:
                        previa.duplicados.append(cod)
                        continue
                    vistos_cad.add(cod)
                    if cliente_supabase is not None:
                        if cod in existentes_sb2:
                            previa.existentes.append(cod)
                        else:
                            previa.novos.append(cod)
                    elif produto_repo.existe(conn, cod):
                        previa.existentes.append(cod)
                    else:
                        previa.novos.append(cod)
                return previa

            # 3) Verifica se é Estoque Virtual Sankhya
            if _tem_ancoras_sankhya(wb):
                previa.origem = "Sankhya"
                leitura = sankhya_reader.ler_workbook(wb)
                if not leitura.detectado:
                    previa.problemas.append(
                        "Padrão Sankhya não reconhecido: cabeçalho com as colunas "
                        "CODPROD e DESCRPROD não foi localizado no arquivo.")
                    return previa
                previa._leitura = excel_reader.ResultadoLeitura(
                    produtos=leitura.produtos, avisos=leitura.avisos,
                    abas_encontradas=previa.abas)
                previa.avisos = list(leitura.avisos)
                previa.data_emissao = leitura.emissao
                _classificar(conn, previa, cliente_supabase=cliente_supabase)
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

        _classificar(conn, previa, cliente_supabase=cliente_supabase)
        return previa
    finally:
        wb.close()


def _aplicar_cadastro_produtos(
    previa: PreviaImportacao,
    conn: sqlite3.Connection,
    estrategia: str,
    agora: str,
) -> dict:
    leitura_cad = previa._leitura_cadastro
    assert leitura_cad is not None
    resumo = {
        "novos": 0, "atualizados": 0, "mantidos": 0,
        "posicoes": 0, "normas": 0, "giros": 0, "carteira": 0,
        "faturamento": 0,
    }
    vistos: set[str] = set()
    with transacao(conn):
        for dado in leitura_cad.produtos:
            cod = dado["codigo"]
            if cod in vistos:
                continue
            vistos.add(cod)
            existente = produto_repo.obter(conn, cod)
            manual = existente.manual_set if existente else set()
            if existente and estrategia == "manter":
                resumo["mantidos"] += 1
                continue
            if existente is None:
                # Produto novo vindo apenas do cadastro: sem saldo informado no galpão
                base = Produto(codigo=cod, sem_saldo=True)
            else:
                base = existente

            novos_valores = dict(
                descricao=dado.get("descricao") or base.descricao,
                unidade=dado.get("unidade") or base.unidade,
                empresa=dado.get("empresa") or base.empresa,
                status_cadastro=dado.get("status_cadastro") or base.status_cadastro or "ATIVO",
                fabrica=dado.get("fabrica") or base.fabrica,
                tipo_produto=dado.get("tipo_produto") or base.tipo_produto,
                tercerizado=dado.get("tercerizado") or base.tercerizado,
                pecas_por_unidade=dado.get("pecas_por_unidade", base.pecas_por_unidade),
                pacote=dado.get("pacote", base.pacote),
                cubagem_unitaria=(
                    dado["cubagem_unitaria"]
                    if dado.get("cubagem_unitaria") is not None
                    else base.cubagem_unitaria
                ),
                peso_unitario=(
                    dado["peso_unitario"]
                    if dado.get("peso_unitario") is not None
                    else base.peso_unitario
                ),
                palete_cadastro=(
                    dado["palete_cadastro"]
                    if dado.get("palete_cadastro") is not None
                    else base.palete_cadastro
                ),
                grupo_produto=dado.get("grupo_produto") or base.grupo_produto,
            )
            if estrategia == "preservar_manual" and manual:
                for campo in manual:
                    if hasattr(base, campo):
                        novos_valores[campo] = getattr(base, campo)

            for k, v in novos_valores.items():
                setattr(base, k, v)
            base.atualizado_em = agora
            if not existente:
                base.origem = "CadastroProdutos"
            produto_repo.upsert(conn, base)
            if existente:
                resumo["atualizados"] += 1
            else:
                resumo["novos"] += 1

        if faturamento_repo.contar_registros_faturamento(conn) > 0:
            faturamento_repo.reconstruir_demanda_2026(conn)

        historico_repo.registrar_importacao(
            conn, previa.arquivo, resumo["novos"], resumo["atualizados"],
            resumo["mantidos"], len(previa.invalidos),
            f"Cadastro Produtos 2026: {resumo['novos']} novos, {resumo['atualizados']} atualizados",
        )
        config_repo.registrar_log(
            conn, "INFO", "Importação de Cadastro Produtos concluída",
            f"{previa.arquivo} :: {resumo}",
        )
    return resumo


def _aplicar_faturamento_2026(
    previa: PreviaImportacao,
    conn: sqlite3.Connection,
    estrategia: str,
    agora: str,
) -> dict:
    leitura_fat = previa._leitura_faturamento
    assert leitura_fat is not None
    resumo = {
        "novos": 0, "atualizados": 0, "mantidos": 0,
        "posicoes": 0, "normas": 0, "giros": 0, "carteira": 0,
        "faturamento": 0,
    }
    with transacao(conn):
        # Garante que todos os SKUs presentes no faturamento existam na tabela produtos
        info_por_sku: dict[str, tuple[str, str, str]] = {}
        for r in leitura_fat.registros:
            if r.codigo_produto not in info_por_sku and r.descricao_produto:
                info_por_sku[r.codigo_produto] = (
                    r.descricao_produto,
                    r.unidade_volume,
                    r.empresa_nome or r.empresa_cod,
                )

        for cod, (desc, und, emp) in info_por_sku.items():
            existente = produto_repo.obter(conn, cod)
            if existente is None:
                novo_p = Produto(
                    codigo=cod,
                    descricao=desc,
                    unidade=und,
                    empresa=emp,
                    sem_saldo=True,
                    status_cadastro="ATIVO",
                    origem="Faturamento2026",
                    atualizado_em=agora,
                )
                produto_repo.upsert(conn, novo_p)
                resumo["novos"] += 1
            else:
                resumo["atualizados"] += 1

        n_reg = faturamento_repo.substituir_registros_faturamento(
            conn, leitura_fat.registros, arquivo_origem=previa.arquivo
        )
        resumo["faturamento"] = n_reg
        demandas = faturamento_repo.reconstruir_demanda_2026(conn)
        resumo["giros"] = len(demandas)

        historico_repo.registrar_importacao(
            conn, previa.arquivo, resumo["novos"], resumo["atualizados"],
            resumo["mantidos"], len(previa.invalidos),
            f"Faturamento 2026: {n_reg} registros ({leitura_fat.total_duplicados} dup, "
            f"{leitura_fat.total_triangulares_trimestre} triangulares trim.)",
        )
        config_repo.registrar_log(
            conn, "INFO", "Importação de Faturamento 2026 concluída",
            f"{previa.arquivo} :: {resumo}",
        )
    return resumo


def aplicar(previa: PreviaImportacao, conn,
           estrategia: str = "preservar_manual",
           usuario: str = "",
           cliente_supabase=None) -> dict:
    """Aplica a importação no banco, de forma transacional.

    Retorna um resumo com contagens. Em caso de erro, faz rollback total.
    """
    if cliente_supabase is not None:
        return _aplicar_supabase(previa, cliente_supabase, estrategia, usuario)
    if estrategia not in ESTRATEGIAS:
        raise ValueError(f"Estratégia inválida: {estrategia}")
    agora = datetime.now().isoformat(timespec="seconds")

    if previa.origem == "CadastroProdutos" and previa._leitura_cadastro is not None:
        return _aplicar_cadastro_produtos(previa, conn, estrategia, agora)
    if previa.origem == "Faturamento2026" and previa._leitura_faturamento is not None:
        return _aplicar_faturamento_2026(previa, conn, estrategia, agora)

    if previa._leitura is None:
        raise ValueError("Prévia inválida: leia o arquivo com analisar() antes de aplicar().")
    leitura = previa._leitura
    resumo = {"novos": 0, "atualizados": 0, "mantidos": 0, "posicoes": 0,
              "normas": 0, "giros": 0, "carteira": 0}

    produtos_planilha = _produtos_efetivos(leitura)
    plan1 = leitura.plan1

    # Descrição de fallback para produtos que aparecem somente nas abas
    # auxiliares (Controle de Reposição, Giro, Norma, Carteira). A prioridade é
    # definida em _descricoes_auxiliares (Carteira < Posição < Norma < Giro < Plan1).
    codigos_extra = _descricoes_auxiliares(leitura)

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
                    # "sem saldo" vem da célula de estoque vazia na origem
                    sem_saldo=bool(dado.get("sem_saldo", base.sem_saldo)),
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
                    if "estoque" in manual:
                        # estoque informado à mão => produto no galpão
                        novos_valores["sem_saldo"] = False

                for k, v in novos_valores.items():
                    setattr(base, k, v)
                _novo_ou_atualizar(base, existente)

        # Produtos que só existem nas abas auxiliares: cria um cadastro mínimo
        # (a descrição vem da aba de maior prioridade disponível). Isso garante
        # que posições/giro/normas/carteira não sejam descartadas e que os
        # totais (ex.: Consolidação de Posições) confiram com a planilha.
        # Códigos sem nenhuma descrição não são criados (mesma regra da
        # inserção manual: descrição é obrigatória).
        for cod in sorted(_codigos_auxiliares(leitura)):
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

        # Giro (preservado como histórico/auditoria; se houver faturamento 2026,
        # os cálculos operacionais usam exclusivamente demanda_2026)
        for g in leitura.giros:
            if not produto_repo.existe(conn, g["codigo"]):
                continue
            giro_repo.upsert(conn, GiroProduto(g["codigo"], g["dias_estoque"], g["venda_media_mes"]))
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

        if faturamento_repo.contar_registros_faturamento(conn) > 0:
            faturamento_repo.reconstruir_demanda_2026(conn)

        emissao = (previa.data_emissao.isoformat(timespec="minutes")
                   if previa.data_emissao else None)
        historico_repo.registrar_importacao(
            conn, previa.arquivo, resumo["novos"], resumo["atualizados"],
            resumo["mantidos"], len(previa.invalidos),
            f"Posições:{resumo['posicoes']} Normas:{resumo['normas']} "
            f"Giro:{resumo['giros']} Carteira:{resumo['carteira']}",
            data_emissao=emissao,
        )
        if emissao:
            # vintage dos dados: de quando é o extrato importado por último
            config_repo.definir(conn, config.CHAVE_VINTAGE, emissao)
        config_repo.registrar_log(conn, "INFO", "Importação concluída",
                                  f"{previa.arquivo} :: {resumo}")

    return resumo


def apagar_todas_importacoes(conn: sqlite3.Connection, usuario: str = "") -> dict:
    """Apaga todos os dados vindos de importações (produtos, posições, normas,
    giro, carteira, faturamento 2026 e histórico de importações).

    Por segurança, cria um **backup automático** do banco antes de apagar.
    A exclusão é transacional; o histórico de reposições e o log de operações
    são preservados (o log registra a limpeza e o caminho do backup).
    """
    backup = backup_service.criar_backup(conn)
    contagens: dict = {}
    with transacao(conn):
        for tabela in TABELAS_IMPORTACAO:
            try:
                contagens[tabela] = conn.execute(f"SELECT COUNT(*) FROM {tabela}").fetchone()[0]
                conn.execute(f"DELETE FROM {tabela}")
            except sqlite3.OperationalError:
                contagens[tabela] = 0
        config_repo.registrar_log(
            conn, "ALERTA", "Todas as importações foram apagadas",
            f"usuario={usuario or '-'} backup={backup} removidos={contagens}")
    conn.execute("VACUUM")
    contagens["backup"] = str(backup)
    return contagens


def _aplicar_supabase(previa: PreviaImportacao, cliente_supabase, estrategia: str, usuario: str) -> dict:
    """Aplica a importação no Supabase via RPC transacional (lote)."""
    import hashlib

    from gestao_estoque.repositories.supabase_cadastro import RepositorioProdutos
    from gestao_estoque.repositories.supabase_escrita import RepositorioEscrita

    rw = RepositorioEscrita(cliente_supabase)
    repo_prod = RepositorioProdutos(cliente_supabase)

    try:
        with open(previa.arquivo, "rb") as f:
            h = hashlib.sha256(f.read()).hexdigest()
    except Exception:
        h = hashlib.sha256(previa.arquivo.encode()).hexdigest()

    existentes = repo_prod.carregar({})
    manual_por_sku = {sku: (p.manual_fields if hasattr(p, "manual_fields") else "") for sku, p in existentes.items()}

    resumo = {
        "novos": 0, "atualizados": 0, "mantidos": 0, "posicoes": 0,
        "normas": 0, "giros": 0, "carteira": 0, "faturamento": 0,
        "faturamento_inseridos": 0, "faturamento_duplicados": 0,
        "faturamento_triangulares": 0,
    }

    produtos_payload = []
    posicoes_payload = []
    normas_payload = []
    giro_payload = []
    carteira_payload = []
    faturamento_payload = []

    if previa.origem == "CadastroProdutos" and previa._leitura_cadastro is not None:
        leitura_cad = previa._leitura_cadastro
        vistos = set()
        for dado in leitura_cad.produtos:
            cod = dado["codigo"]
            if cod in vistos:
                continue
            vistos.add(cod)
            mf = manual_por_sku.get(cod, "")
            produtos_payload.append({
                "codigo": cod,
                "descricao": dado.get("descricao") or "",
                "unidade": dado.get("unidade") or "",
                "status": dado.get("status_cadastro") or "ATIVO",
                "tipo": dado.get("tipo_produto") or "",
                "terceirizado": bool(dado.get("tercerizado")),
                "pecas": dado.get("pecas_por_unidade", 0.0),
                "cubagem": dado.get("cubagem_unitaria"),
                "peso": dado.get("peso_unitario"),
                "palete": dado.get("palete_cadastro"),
                "grupo_produto_id": None,
                "_manual_fields": mf,
            })

    elif previa.origem == "Faturamento2026" and previa._leitura_faturamento is not None:
        leitura_fat = previa._leitura_faturamento
        cods = sorted({r.codigo_produto for r in leitura_fat.registros})
        for cod in cods:
            mf = manual_por_sku.get(cod, "")
            produtos_payload.append({
                "codigo": cod,
                "descricao": cod,
                "status": "ATIVO",
                "_manual_fields": mf,
            })
        for r in leitura_fat.registros:
            faturamento_payload.append({
                "mes_origem": getattr(r, "mes_origem", None),
                "empresa_id": getattr(r, "empresa_id", 15),
                "numero_unico": getattr(r, "numero_unico", None),
                "numero_nota": getattr(r, "numero_nota", None),
                "data_faturamento": str(getattr(r, "data_faturamento", "")),
                "parceiro_id": getattr(r, "parceiro_id", None),
                "codigo_top": getattr(r, "codigo_top", None),
                "tipo_operacao": getattr(r, "tipo_operacao", None),
                "ordem_carga": getattr(r, "ordem_carga", None),
                "grupo_faturamento_id": getattr(r, "grupo_faturamento_id", None),
                "sequencia": getattr(r, "sequencia", None),
                "produto_sku": int(r.codigo_produto),
                "produto_nome_origem": getattr(r, "produto_nome", None),
                "volume": getattr(r, "volume", 0),
                "quantidade": getattr(r, "quantidade", 0),
                "valor_total_com_imposto": getattr(r, "valor_total_com_imposto", 0),
                "valor_ipi": getattr(r, "valor_ipi", 0),
                "valor_icms": getattr(r, "valor_icms", 0),
                "valor_st": getattr(r, "valor_st", 0),
                "valor_total_sem_imposto": getattr(r, "valor_total_sem_imposto", 0),
                "triangular": bool(getattr(r, "triangular", False)),
            })

    else:
        if previa._leitura is None:
            raise ValueError("Prévia inválida.")
        leitura = previa._leitura
        produtos_planilha = _produtos_efetivos(leitura)
        codigos_extra = _descricoes_auxiliares(leitura)
        vistos = set()
        for cod in sorted(set(list(produtos_planilha.keys()) + list(codigos_extra.keys()))):
            if cod in vistos:
                continue
            vistos.add(cod)
            base_desc = produtos_planilha.get(cod, {}).get("descricao") or codigos_extra.get(cod, "")
            mf = manual_por_sku.get(cod, "")
            produtos_payload.append({
                "codigo": cod,
                "descricao": base_desc,
                "_manual_fields": mf,
            })
        for pos in leitura.posicoes:
            posicoes_payload.append({
                "codigo": pos["codigo"],
                "rua": int(pos["rua"]) if pos.get("rua") is not None else 0,
                "nivel": int(pos["nivel"]) if pos.get("nivel") is not None else 0,
                "posicao": int(pos["posicao"]) if pos.get("posicao") is not None else 0,
                "capacidade": pos.get("capacidade", 0.0),
                "und": pos.get("und", ""),
                "confirmacao": pos.get("confirmacao_pedido_pallet", 0.0),
                "es_manual": pos.get("estoque_seguranca_manual"),
                "laco": pos.get("laco", 0.0),
                "altura": pos.get("altura", 0.0),
                "norma_transferencia": None,
                "usar_personalizada": False,
                "uso_por_pallet": pos.get("uso_por_pallet", 4.0),
            })
        for n in leitura.normas:
            normas_payload.append({
                "codigo": n["codigo"],
                "und": "",
                "laco": 0.0,
                "altura": 0.0,
                "norma_transferencia": n.get("norma_personalizada"),
                "usar_personalizada": bool(n.get("usar_personalizada")),
                "uso_por_pallet": 4.0,
            })
        for g in leitura.giros:
            giro_payload.append({"codigo": g["codigo"]})
        for c in leitura.carteira:
            carteira_payload.append({"codigo": c["codigo"]})

    resultado = rw.importar_execucao({
        "p_arquivo": previa.arquivo,
        "p_origem": previa.origem,
        "p_hash": h,
        "p_estrategia": estrategia,
        "p_usuario": usuario,
        "p_produtos": produtos_payload,
        "p_posicoes": posicoes_payload,
        "p_normas": normas_payload,
        "p_giros": giro_payload,
        "p_carteira": carteira_payload,
        "p_faturamento": faturamento_payload,
    })

    # Snapshot de estoque (Sankhya): grava em estoque_atual via RPC separada.
    # A empresa operacional do estoque/faturamento atual e 15.
    if previa.origem == "Sankhya" and previa._leitura is not None:
        estoque_payload = []
        for item in previa._leitura.produtos:
            estoque_payload.append({
                "empresa_id": 15,
                "produto_sku": int(item["codigo"]),
                "estoque": None if item.get("sem_saldo") else float(item.get("estoque") or 0.0),
                "reservado": float(item.get("reservado") or 0.0),
                "disponivel": float(item.get("disponivel") or 0.0),
                "faturado_periodo": float(item.get("faturado") or 0.0),
                "data_referencia": (
                    previa.data_emissao.date().isoformat()
                    if previa.data_emissao is not None
                    else datetime.now().date().isoformat()
                ),
                "atualizado_em": datetime.now().isoformat(timespec="seconds"),
                "fonte": previa.arquivo,
                "em_transito": 0.0,
            })
        if estoque_payload:
            rw.importar_estoque_lote(estoque_payload)

    if resultado.get("ok"):
        resumo["novos"] = resultado.get("novos", 0)
        resumo["atualizados"] = resultado.get("atualizados", 0)
        resumo["mantidos"] = resultado.get("mantidos", 0)
        resumo["posicoes"] = resultado.get("posicoes", 0)
        resumo["normas"] = resultado.get("normas", 0)
        resumo["faturamento"] = resultado.get("faturamento_inseridos", 0)
        resumo["faturamento_inseridos"] = resultado.get("faturamento_inseridos", 0)
        resumo["faturamento_duplicados"] = resultado.get("faturamento_duplicados", 0)
        resumo["faturamento_triangulares"] = resultado.get("faturamento_triangulares", 0)

    return resumo

