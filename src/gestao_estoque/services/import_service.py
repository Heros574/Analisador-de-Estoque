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
TIPOS_IMPORTACAO = ("auto", "cadastro", "faturamento", "estoque")

# Tabelas esvaziadas pela limpeza total (filhas antes das pais por causa das FKs).
TABELAS_IMPORTACAO = (
    "demanda_2026", "faturamento_registros",
    "posicoes", "normas", "giro", "carteira", "produtos",
    "historico_importacoes",
)


@dataclass
class PreviaImportacao:
    arquivo: str = ""
    caminho: str = ""
    # "Excel", "Sankhya", "Faturamento2026" ou "CadastroProdutos"
    origem: str = "Excel"
    tipo_importacao: str = "auto"
    tabelas_destino: list[str] = field(default_factory=list)
    amostra_colunas: list[str] = field(default_factory=list)
    amostra_linhas: list[list] = field(default_factory=list)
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


def _popular_amostra_e_destino(previa: PreviaImportacao, limite: int = 50) -> None:
    """Preenche as tabelas de destino e até `limite` linhas de amostra para exibição na prévia."""
    if previa.origem == "CadastroProdutos" and previa._leitura_cadastro is not None:
        previa.tabelas_destino = ["produtos"]
        previa.amostra_colunas = [
            "Código", "Descrição", "Unid.", "Status", "Grupo", "Fábrica", "Palete", "Cubagem (m³)"
        ]
        previa.amostra_linhas = []
        vistos: set[str] = set()
        for p in previa._leitura_cadastro.produtos:
            cod = p["codigo"]
            if cod in vistos:
                continue
            vistos.add(cod)
            previa.amostra_linhas.append([
                cod,
                p.get("descricao") or "",
                p.get("unidade") or "",
                p.get("status_cadastro") or "ATIVO",
                p.get("grupo_produto") or "",
                p.get("fabrica") or "",
                p.get("palete_cadastro") if p.get("palete_cadastro") is not None else 0.0,
                p.get("cubagem_unitaria") if p.get("cubagem_unitaria") is not None else 0.0,
            ])
            if len(previa.amostra_linhas) >= limite:
                break
        return

    if previa.origem == "Faturamento2026" and previa._leitura_faturamento is not None:
        previa.tabelas_destino = ["faturamento_registros", "demanda_2026", "produtos"]
        previa.amostra_colunas = [
            "Data", "Nota", "Código", "Produto", "Unid.", "Quantidade", "Valor Total (R$)", "Classificação"
        ]
        previa.amostra_linhas = []
        for r in previa._leitura_faturamento.registros[:limite]:
            if r.duplicado:
                status_reg = "Duplicado (ignorado)"
            elif r.triangular:
                status_reg = "Triangular (isolado)"
            elif not r.periodo_valido_2026:
                status_reg = "Fora de 2026"
            else:
                status_reg = "Operacional"
            previa.amostra_linhas.append([
                r.data_faturamento or "—",
                r.nro_nota or r.nro_unico or "—",
                r.codigo_produto,
                r.descricao_produto or "",
                r.unidade_volume or "",
                float(r.quantidade or 0.0),
                float(r.valor_total_c_imposto or 0.0),
                status_reg,
            ])
        return

    if previa._leitura is not None:
        leitura = previa._leitura
        if previa.origem == "Sankhya":
            previa.tabelas_destino = ["produtos", "estoque_atual"]
        else:
            tabelas = ["produtos"]
            if leitura.posicoes:
                tabelas.append("posicoes")
            if leitura.normas:
                tabelas.append("normas")
            if leitura.giros:
                tabelas.append("giro")
            if leitura.carteira:
                tabelas.append("carteira")
            previa.tabelas_destino = tabelas

        previa.amostra_colunas = [
            "Código", "Descrição", "Unid.", "Empresa", "Estoque Físico", "Reservado", "Disponível", "Situação"
        ]
        previa.amostra_linhas = []
        efetivos = _produtos_efetivos(leitura)
        for cod, p in list(efetivos.items())[:limite]:
            sem_saldo = bool(p.get("sem_saldo"))
            previa.amostra_linhas.append([
                cod,
                p.get("descricao") or "",
                p.get("unidade") or "",
                p.get("empresa") or "",
                0.0 if sem_saldo else float(p.get("estoque") or 0.0),
                float(p.get("reservado") or 0.0),
                0.0 if sem_saldo else float(p.get("disponivel") or 0.0),
                "Sem saldo no galpão" if sem_saldo else "Com saldo",
            ])


def _preencher_previa_faturamento(
    previa: PreviaImportacao,
    leitura_fat: faturamento_reader.ResultadoFaturamento2026,
    conn,
    cliente_supabase=None,
) -> None:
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
    _popular_amostra_e_destino(previa)


def _preencher_previa_cadastro(
    previa: PreviaImportacao,
    leitura_cad: cadastro_reader.ResultadoCadastroProdutos,
    conn,
    cliente_supabase=None,
) -> None:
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
    _popular_amostra_e_destino(previa)


def analisar(
    caminho: str,
    conn,
    cliente_supabase=None,
    tipo_importacao: str = "auto",
) -> PreviaImportacao:
    """Lê o arquivo e monta uma prévia (não altera o banco).

    ``tipo_importacao`` pode ser:
    - ``"auto"``: detecta automaticamente pelo formato e cabeçalhos;
    - ``"cadastro"``: exige planilha de Cadastro de Novos Produtos;
    - ``"faturamento"``: exige planilha de Produtos Faturados;
    - ``"estoque"``: exige planilha de Estoque (Sankhya ou Planilha Padrão do galpão).
    """
    tipo_norm = (tipo_importacao or "auto").strip().lower()
    if tipo_norm not in TIPOS_IMPORTACAO:
        tipo_norm = "auto"

    previa = PreviaImportacao(
        arquivo=os.path.basename(caminho),
        caminho=caminho,
        tipo_importacao=tipo_norm,
    )
    if not os.path.exists(caminho):
        previa.problemas.append(f"Arquivo não encontrado: {caminho}")
        return previa
    ext = os.path.splitext(caminho)[1].lower()
    if ext not in (".xlsx", ".xlsm", ".xls", ".csv"):
        previa.problemas.append("Formato não suportado. Use arquivos .xlsx, .xlsm, .xls ou .csv.")
        return previa

    if _e_sankhya(caminho, ext):
        if ext == ".xls":
            # Exportações do Sankhya em .xls podem ser tanto Estoque Virtual
            # quanto Produtos Faturados.
            if tipo_norm == "cadastro":
                previa.problemas.append(
                    "O tipo 'Cadastro de novos produtos' exige um arquivo Excel (.xlsx/.xlsm), "
                    "mas foi selecionado um arquivo '.xls'."
                )
                return previa
            try:
                leitura_fat_xls = faturamento_reader.ler_xls(caminho, arquivo_origem=previa.arquivo)
            except Exception as e:
                previa.problemas.append(f"Não foi possível abrir o arquivo: {e}")
                return previa
            if tipo_norm == "faturamento":
                if not leitura_fat_xls.detectado:
                    previa.problemas.append(
                        "O arquivo selecionado não possui o formato de 'Produtos faturados' "
                        "(esperadas colunas de Código do Produto, Quantidade, Valor Total e Data/Nota)."
                    )
                    return previa
                previa.abas = [leitura_fat_xls.aba or "xls"]
                _preencher_previa_faturamento(previa, leitura_fat_xls, conn, cliente_supabase)
                return previa
            if leitura_fat_xls.detectado:
                if tipo_norm == "estoque":
                    previa.problemas.append(
                        "Este arquivo é de 'Produtos faturados', mas o seletor está em 'Estoque'. "
                        "Mude o tipo de importação para 'Produtos faturados' ou 'Automático'."
                    )
                    return previa
                previa.abas = [leitura_fat_xls.aba or "xls"]
                _preencher_previa_faturamento(previa, leitura_fat_xls, conn, cliente_supabase)
                return previa
        elif tipo_norm in ("cadastro", "faturamento"):
            rotulo = (
                "Cadastro de novos produtos"
                if tipo_norm == "cadastro"
                else "Produtos faturados"
            )
            previa.problemas.append(
                f"O tipo '{rotulo}' exige um arquivo Excel (.xlsx/.xlsm/.xls), "
                f"mas foi selecionado um arquivo '{ext}' (padrão de Estoque Sankhya)."
            )
            return previa
        if not _carregar_sankhya(caminho, ext, previa):
            return previa
        _classificar(conn, previa, cliente_supabase=cliente_supabase)
        _popular_amostra_e_destino(previa)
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

        # --- Modo explícito: Cadastro de novos produtos ---
        if tipo_norm == "cadastro":
            leitura_cad = cadastro_reader.ler_workbook(wb)
            if not leitura_cad.detectado:
                previa.problemas.append(
                    "O arquivo selecionado não possui o formato de 'Cadastro de novos produtos' "
                    "(esperadas colunas COD, DESCRIÇÃO, STATUS e FÁBRICA/GRUPO/PALETE/CUBAGEM)."
                )
                return previa
            _preencher_previa_cadastro(previa, leitura_cad, conn, cliente_supabase)
            return previa

        # --- Modo explícito: Produtos faturados ---
        if tipo_norm == "faturamento":
            leitura_fat = faturamento_reader.ler_workbook(wb, arquivo_origem=previa.arquivo)
            if not leitura_fat.detectado:
                previa.problemas.append(
                    "O arquivo selecionado não possui o formato de 'Produtos faturados' "
                    "(esperadas colunas de Código do Produto, Quantidade, Valor Total e Data/Nota)."
                )
                return previa
            _preencher_previa_faturamento(previa, leitura_fat, conn, cliente_supabase)
            return previa

        # --- Modo explícito: Estoque (estado atual do galpão) ---
        if tipo_norm == "estoque":
            if "Entrada de Produtos" not in wb.sheetnames:
                if faturamento_reader.ler_workbook(wb, arquivo_origem=previa.arquivo).detectado:
                    previa.problemas.append(
                        "Este arquivo é de 'Produtos faturados', mas o seletor está em 'Estoque'. "
                        "Mude o tipo de importação para 'Produtos faturados' ou 'Automático'."
                    )
                    return previa
                if cadastro_reader.ler_workbook(wb).detectado:
                    previa.problemas.append(
                        "Este arquivo é de 'Cadastro de novos produtos', mas o seletor está em 'Estoque'. "
                        "Mude o tipo de importação para 'Cadastro de novos produtos' ou 'Automático'."
                    )
                    return previa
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
                    _popular_amostra_e_destino(previa)
                    return previa
                previa.problemas.append(
                    "O arquivo selecionado não possui o formato de 'Estoque' "
                    "(esperada aba 'Entrada de Produtos' ou relatório Sankhya com CODPROD e DESCRPROD)."
                )
                return previa

        # --- Modo automático ("auto") ou Estoque com "Entrada de Produtos" ---
        if "Entrada de Produtos" not in wb.sheetnames:
            # 1) Verifica se é Faturamento 2026
            leitura_fat = faturamento_reader.ler_workbook(wb, arquivo_origem=previa.arquivo)
            if leitura_fat.detectado:
                _preencher_previa_faturamento(previa, leitura_fat, conn, cliente_supabase)
                return previa

            # 2) Verifica se é Cadastro Produtos 2026
            leitura_cad = cadastro_reader.ler_workbook(wb)
            if leitura_cad.detectado:
                _preencher_previa_cadastro(previa, leitura_cad, conn, cliente_supabase)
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
                _popular_amostra_e_destino(previa)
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
        _popular_amostra_e_destino(previa)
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

    caminho_real = previa.caminho or previa.arquivo
    try:
        with open(caminho_real, "rb") as f:
            h = hashlib.sha256(f.read()).hexdigest()
    except Exception:
        h = hashlib.sha256(
            f"{previa.arquivo}:{datetime.now().isoformat()}".encode()
        ).hexdigest()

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
        desc_por_sku: dict[str, tuple[str, str]] = {}
        for r in leitura_fat.registros:
            if r.codigo_produto not in desc_por_sku and getattr(r, "descricao_produto", ""):
                desc_por_sku[r.codigo_produto] = (
                    r.descricao_produto,
                    getattr(r, "unidade_volume", "") or "",
                )
        cods = sorted({r.codigo_produto for r in leitura_fat.registros})
        for cod in cods:
            mf = manual_por_sku.get(cod, "")
            desc_fat, unid_fat = desc_por_sku.get(cod, ("", ""))
            base_existente = existentes.get(cod)
            produtos_payload.append({
                "codigo": cod,
                "descricao": (base_existente.descricao if base_existente and base_existente.descricao else (desc_fat or cod)),
                "unidade": (base_existente.unidade if base_existente and base_existente.unidade else unid_fat),
                "status": (base_existente.status_cadastro if base_existente and base_existente.status_cadastro else "ATIVO"),
                "_manual_fields": mf,
            })
        def _int_ou_none(v):
            if v is None or str(v).strip() == "":
                return None
            try:
                return int(float(str(v).strip()))
            except (TypeError, ValueError):
                return None

        def _texto_ou_none(v):
            if v is None:
                return None
            s = str(v).strip()
            return s or None

        for r in leitura_fat.registros:
            if not getattr(r, "periodo_valido_2026", True):
                continue
            produto_sku = getattr(r, "codigo_produto", None) or getattr(r, "codigo", None) or getattr(r, "produto_sku", None)
            sku_int = _int_ou_none(produto_sku)
            if sku_int is None:
                continue
            faturamento_payload.append({
                "mes_origem": _texto_ou_none(getattr(r, "mes_rotulo", None) or getattr(r, "mes_origem", None)),
                # empresa_id ? FK no Supabase; o "C?digo Emp." do Sankhya (ex.: 4) n?o
                # ? o mesmo ID cadastrado no banco. Mant?m o padr?o operacional (15)
                # quando n?o houver um ID expl?cito de empresa no payload.
                "empresa_id": _int_ou_none(getattr(r, "empresa_id", None)) or 15,
                "numero_unico": _texto_ou_none(getattr(r, "nro_unico", None) or getattr(r, "numero_unico", None)),
                "numero_nota": _texto_ou_none(getattr(r, "nro_nota", None) or getattr(r, "numero_nota", None)),
                "data_faturamento": str(getattr(r, "data_faturamento", "")),
                "parceiro_id": _int_ou_none(getattr(r, "codigo_parceiro", None) or getattr(r, "parceiro_id", None)),
                "parceiro_nome": _texto_ou_none(getattr(r, "parceiro", None) or getattr(r, "parceiro_nome", None)),
                "codigo_top": _int_ou_none(getattr(r, "codigo_top", None)),
                "tipo_operacao": _texto_ou_none(getattr(r, "tipo_operacao", None)),
                "ordem_carga": _int_ou_none(getattr(r, "ordem_carga", None)),
                "grupo_faturamento_id": _int_ou_none(getattr(r, "codigo_grupo", None) or getattr(r, "grupo_faturamento_id", None)),
                "grupo_faturamento_nome": _texto_ou_none(getattr(r, "grupo", None) or getattr(r, "grupo_faturamento_nome", None)),
                "sequencia": _int_ou_none(getattr(r, "sequencia", None)) or 0,
                "produto_sku": sku_int,
                "produto_nome_origem": _texto_ou_none(getattr(r, "descricao_produto", None) or getattr(r, "produto_nome", None) or getattr(r, "descricao", None)),
                "volume": _texto_ou_none(getattr(r, "unidade_volume", None) or getattr(r, "volume", None)) or "",
                "quantidade": float(getattr(r, "quantidade", None) or 0),
                "valor_total_com_imposto": float(getattr(r, "valor_total_c_imposto", None) or 0),
                "valor_ipi": float(getattr(r, "valor_ipi", None) or 0),
                "valor_icms": float(getattr(r, "valor_icms", None) or 0),
                "valor_st": float(getattr(r, "valor_st", None) or 0),
                "valor_total_sem_imposto": float(getattr(r, "valor_total_s_imposto", None) or 0),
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
            dado_p = produtos_planilha.get(cod, {})
            base_desc = dado_p.get("descricao") or codigos_extra.get(cod, "")
            base_unid = dado_p.get("unidade") or ""
            mf = manual_por_sku.get(cod, "")
            produtos_payload.append({
                "codigo": cod,
                "descricao": base_desc,
                "unidade": base_unid,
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

    payload_exec = {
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
    }
    try:
        resultado = rw.importar_execucao(payload_exec)
    except Exception as exc:
        if "empresa" not in str(exc).lower():
            raise
        # Fallback caso o servidor Supabase ainda esteja com a versão antiga de
        # rpc_importar_execucao (08_importacao_completa.sql, que referenciava a
        # coluna inexistente "produtos.empresa"): cadastra/atualiza produtos via
        # rpc_salvar_produto e registra a execução com p_produtos vazio.
        fb_novos = 0
        fb_atualizados = 0
        fb_mantidos = 0
        for p_item in produtos_payload:
            cod = str(p_item["codigo"])
            existente_p = existentes.get(cod)
            if existente_p is not None and estrategia == "manter":
                fb_mantidos += 1
                continue
            if existente_p is not None and previa.origem in ("Sankhya", "Faturamento2026"):
                # Em importações de saldo/faturamento, preserva os atributos
                # cadastrais dos SKUs já existentes em produtos.
                fb_atualizados += 1
                continue
            manual_set = existente_p.manual_set if existente_p else set()
            preserve = (estrategia == "preservar_manual" and bool(manual_set))
            desc_val = (
                existente_p.descricao
                if (preserve and "descricao" in manual_set and existente_p)
                else (p_item.get("descricao") or (existente_p.descricao if existente_p else ""))
            )
            unid_val = (
                existente_p.unidade
                if (preserve and "unidade" in manual_set and existente_p)
                else (p_item.get("unidade") or (existente_p.unidade if existente_p else ""))
            )
            status_val = (
                existente_p.status_cadastro
                if (preserve and "status" in manual_set and existente_p)
                else (p_item.get("status") or (existente_p.status_cadastro if existente_p else "ATIVO"))
            )
            tipo_val = p_item.get("tipo") or (existente_p.tipo_produto if existente_p else "")
            terc_val = (
                bool(p_item["terceirizado"])
                if "terceirizado" in p_item
                else (bool(existente_p.tercerizado) if existente_p else False)
            )
            pecas_val = (
                float(p_item["pecas"])
                if p_item.get("pecas") is not None
                else (float(existente_p.pecas_por_unidade or 0.0) if existente_p else 0.0)
            )
            cub_val = (
                p_item["cubagem"]
                if p_item.get("cubagem") is not None
                else (existente_p.cubagem_unitaria if existente_p else None)
            )
            peso_val = (
                p_item["peso"]
                if p_item.get("peso") is not None
                else (existente_p.peso_unitario if existente_p else None)
            )
            pal_val = (
                p_item["palete"]
                if p_item.get("palete") is not None
                else (existente_p.palete_cadastro if existente_p else None)
            )
            rw.salvar_produto(
                sku=int(cod),
                descricao=desc_val,
                unidade=unid_val,
                status=status_val,
                tipo=tipo_val,
                terceirizado=terc_val,
                pecas=pecas_val,
                cubagem=cub_val,
                peso=peso_val,
                palete=pal_val,
                empresa_id=15,
                grupo_produto_id=p_item.get("grupo_produto_id"),
            )
            if existente_p is not None:
                fb_atualizados += 1
            else:
                fb_novos += 1

        resultado = rw.importar_execucao({**payload_exec, "p_produtos": []})
        if isinstance(resultado, dict):
            resultado["novos"] = fb_novos
            resultado["atualizados"] = fb_atualizados
            resultado["mantidos"] = fb_mantidos

    # Snapshot de estoque (Sankhya): grava em estoque_atual via RPC separada.
    # A empresa operacional do estoque/faturamento atual e 15.
    if previa.origem == "Sankhya" and previa._leitura is not None:
        estoque_payload = []
        efetivos_sankhya = _produtos_efetivos(previa._leitura)
        for item in efetivos_sankhya.values():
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

