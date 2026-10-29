"""Fachada da aplicação para o front-end web (React).

Cada método público corresponde a uma ação de tela e devolve estruturas
serializáveis em JSON (dicts/listas/strings/números). A fachada apenas
orquestra repositórios e serviços: **nenhuma regra de cálculo mora aqui** —
os números vêm de ``services/estoque_service.py`` e ``domain/rules.py``.

É Python puro (sem Qt), portanto testável diretamente com ``pytest``. A ponte
Qt (``ui/web/ponte.py``) só traduz chamadas JSON do JavaScript para cá.
"""
from __future__ import annotations

import math
import os
import sqlite3
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from gestao_estoque import config
from gestao_estoque.api import detalhes
from gestao_estoque.api.formatacao import (
    celula, fmt_data_hora, fmt_moeda, fmt_num, fmt_pct, tabela,
)
from gestao_estoque.atualizacao.canal import ErroAtualizacao
from gestao_estoque.atualizacao.servico import ServicoAtualizacao
from gestao_estoque.domain.models import NormaTransferencia, Produto
from gestao_estoque.exports import export_service
from gestao_estoque.importers.numeros import parse_numero
from gestao_estoque.repositories import (
    config_repo, giro_repo, historico_repo, norma_repo, produto_repo,
)
from gestao_estoque.services import backup_service, estoque_service, import_service

# Largura máxima do nome do produto exibido no valor do cartão de destaque.
LARGURA_NOME_CARTAO = 24

# Campos numéricos editáveis na ficha do produto (mesma ordem da UI clássica).
CAMPOS_NUM = [
    ("estoque", "Estoque"), ("reservado_oc", "Reservado OC"),
    ("reservado", "Reservado"), ("produzir", "Produzir"),
    ("disponivel", "Disponível (estoque virtual)"), ("faturado", "Faturado (venda/mês)"),
    ("estoque_fabalmgal", "Estoque FAB/AL/MG"), ("reservfabalmgal", "Reservado FAB/AL/MG"),
    ("dias_estoque", "Dias de estoque"),
]
CAMPOS_TEXTO = ["descricao", "unidade", "empresa"]
CAMPOS_OPCIONAIS = ["valor_unitario", "cubagem_unitaria"]

ESTRATEGIAS = [
    {"valor": "preservar_manual", "rotulo": "Preservar edições manuais (recomendado)"},
    {"valor": "atualizar", "rotulo": "Sobrescrever tudo com a planilha"},
    {"valor": "manter", "rotulo": "Manter cadastros existentes (importar só novos)"},
]

ORDENS_PRODUTOS = ["codigo", "descricao", "estoque", "disponivel", "dias_estoque", "carteira"]

# Metadados fixos dos doze indicadores, na ordem definida para a operação.
# ``tom`` é o nome do token de cor do design system (ver frontend/src/theme).
INDICADORES = [
    {"chave": "ocupacao", "titulo": "Ocupação atual", "unidade": "%",
     "legenda": "Uso ÷ capacidade das posições", "tom": "verde",
     "dica": "Uso total das posições dividido pela capacidade calculada das "
             "posições (unidades). Diferente da ocupação física em paletes."},
    {"chave": "ocupacao_projetada", "titulo": "Ocupação projetada", "unidade": "%",
     "legenda": "Com os pedidos confirmados", "tom": "queimada",
     "dica": "Ocupação das posições (unidades) considerando a projeção de "
             "estoque (pedidos confirmados). Não é a ocupação física."},
    {"chave": "pallets_ocupados", "titulo": "Pallets ocupados", "unidade": "paletes",
     "legenda": "Paletes efetivamente usados", "tom": "queimada",
     "dica": "Soma dos paletes ocupados pelas posições (Controle!O, 'Pallets')."},
    {"chave": "pallets_disponiveis", "titulo": "Pallets disponíveis", "unidade": "paletes",
     "legenda": "Capacidade física − ocupado", "tom": "verde",
     "dica": "Paletes ainda livres: capacidade física (648 = 90 piso + 558 "
             "gôndolas) menos os paletes ocupados."},
    {"chave": "venda", "titulo": "Venda média / mês", "unidade": "un./mês",
     "legenda": "Soma da venda média mensal", "tom": "marca",
     "dica": "Somatório da venda média mensal dos produtos com giro."},
    {"chave": "excedente", "titulo": "Estoque excedente", "unidade": "produtos",
     "legenda": "Estoque acima da demanda", "tom": "ambar",
     "dica": "Produtos cujo estoque virtual ultrapassa a demanda de cobertura "
             "(estoque de segurança = dias de estoque × giro diário)."},
    {"chave": "negativa", "titulo": "Disponibilidade negativa", "unidade": "produtos",
     "legenda": "Demanda maior que o disponível", "tom": "vermelho",
     "dica": "Produtos com estoque virtual (disponível) abaixo de zero."},
    {"chave": "ocupacao_fisica", "titulo": "Ocupação física", "unidade": "%",
     "legenda": "Ocupados ÷ capacidade física", "tom": "ambar",
     "dica": "Percentual da capacidade física do armazém (648 paletes) que está ocupado."},
    {"chave": "itens_deficit", "titulo": "Itens com déficit", "unidade": "itens",
     "legenda": "Abaixo da segurança, com saldo positivo", "tom": "vermelho",
     "dica": "Produtos com déficit de cobertura e disponibilidade >= 0. "
             "Saldo negativo é contado em 'Disponibilidade negativa'."},
    {"chave": "volumes_compra", "titulo": "Compra recomendada", "unidade": "un",
     "legenda": "Volume sugerido de reposição", "tom": "alerta",
     "dica": "Soma dos volumes de reposição sugeridos (unidades), "
             "conforme a classe ABC e a norma de transferência."},
    {"chave": "mais_vendido", "titulo": "Mais vendido (média/mês)", "unidade": "",
     "legenda": "", "tom": "verde", "destaque": True,
     "dica": "Produto com maior venda média mensal"},
    {"chave": "menos_vendido", "titulo": "Menos vendido (média/mês)", "unidade": "",
     "legenda": "", "tom": "vermelho", "destaque": True,
     "dica": "Produto com menor venda média mensal (entre os com giro)"},
]

# Layout do painel: destaques no topo (50% cada) e 10 indicadores em 4 + 3 + 3.
LAYOUT_PAINEL = {
    "destaques": ["mais_vendido", "menos_vendido"],
    "fileiras": [
        ["ocupacao", "ocupacao_projetada", "pallets_ocupados", "pallets_disponiveis"],
        ["venda", "excedente", "negativa"],
        ["ocupacao_fisica", "itens_deficit", "volumes_compra"],
    ],
}


class ErroFachada(Exception):
    """Erro de validação apresentado ao usuário (mensagem amigável)."""


def _mudou(a, b) -> bool:
    if a is None and b is None:
        return False
    try:
        return abs(float(a) - float(b)) > 1e-9
    except (TypeError, ValueError):
        return str(a) != str(b)


def _numero(valor, padrao: float = 0.0) -> float:
    if valor is None or valor == "":
        return padrao
    if isinstance(valor, (int, float)):
        return float(valor)
    n = parse_numero(str(valor))
    return padrao if n is None else float(n)


class Fachada:
    """Ponto único de acesso do front-end web aos serviços do aplicativo."""

    def __init__(self, conn: sqlite3.Connection, usuario: str = "operador",
                 atualizador: ServicoAtualizacao | None = None):
        self.conn = conn
        self.usuario = usuario
        self._previa = None
        self.atualizador = atualizador or ServicoAtualizacao()
        self._cache_painel: dict | None = None
        self._cache_ind = None
        self._cache_detalhes: dict[str, dict] = {}
        self._cache_reposicao: dict | None = None
        self._cache_produtos: dict[tuple[str, str], dict] = {}
        self._cache_normas: dict | None = None
        self._cache_posicoes: dict[bool, dict] = {}
        self._cache_giro: dict | None = None

    def _invalidar_cache(self) -> None:
        self._cache_painel = None
        self._cache_ind = None
        self._cache_detalhes.clear()
        self._cache_reposicao = None
        self._cache_produtos.clear()
        self._cache_normas = None
        self._cache_posicoes.clear()
        self._cache_giro = None

    # ------------------------------------------------------------------
    # Sistema
    # ------------------------------------------------------------------
    def info_sistema(self) -> dict:
        return {
            "titulo": config.APP_TITULO,
            "versao": config.APP_VERSAO,
            "banco": str(config.DB_PATH),
            "dados": str(config.DATA_DIR),
            "backups": str(config.BACKUP_DIR),
            "exportacoes": str(config.EXPORT_DIR),
            "logs": str(config.LOG_DIR),
        }

    # ------------------------------------------------------------------
    # Painel
    # ------------------------------------------------------------------
    def painel(self, forcar: bool = False) -> dict:
        if not forcar and self._cache_painel is not None:
            return self._cache_painel
        ind = estoque_service.indicadores_dashboard(self.conn)
        self._cache_ind = ind
        valores = {
            "ocupacao": fmt_pct(ind.ocupacao, 1),
            "ocupacao_projetada": fmt_pct(ind.ocupacao_projetada, 1),
            "pallets_ocupados": str(int(math.ceil(ind.paletes_ocupados))),
            "pallets_disponiveis": str(int(math.ceil(ind.paletes_disponiveis))),
            "venda": fmt_num(ind.total_venda_mes, 2),
            "excedente": fmt_num(ind.com_excedente_demanda),
            "negativa": fmt_num(ind.disponibilidade_negativa),
            "ocupacao_fisica": fmt_pct(ind.ocupacao_fisica, 1),
            "itens_deficit": fmt_num(ind.itens_com_deficit),
            "volumes_compra": fmt_num(ind.volumes_compra),
        }
        brutos = {
            "ocupacao": ind.ocupacao, "ocupacao_projetada": ind.ocupacao_projetada,
            "ocupacao_fisica": ind.ocupacao_fisica,
        }
        produtos = detalhes.produtos_por_codigo(self.conn)
        giros = sorted(giro_repo.mapa(self.conn).values(),
                       key=lambda g: g.venda_media_mes, reverse=True)

        indicadores = []
        for meta in INDICADORES:
            item = dict(meta)
            item.setdefault("destaque", False)
            chave = meta["chave"]
            if chave in ("mais_vendido", "menos_vendido"):
                giro = (giros[0] if chave == "mais_vendido" else giros[-1]) if giros else None
                if giro is None:
                    item.update(valor="—", legenda="Sem dados de giro", valor_completo="")
                else:
                    nome = detalhes.nome_produto(produtos.get(giro.codigo), giro.codigo)
                    exibido = (nome if len(nome) <= LARGURA_NOME_CARTAO
                               else nome[: LARGURA_NOME_CARTAO - 1] + "…")
                    item.update(valor=exibido, valor_completo=nome,
                                legenda=f"{fmt_num(giro.venda_media_mes, 2)} un./mês")
            else:
                item["valor"] = valores[chave]
                if chave in brutos:
                    item["fracao"] = brutos[chave]
            indicadores.append(item)

        self._cache_painel = {
            "faixa": self._faixa_atualizacao(ind.total_produtos),
            "indicadores": indicadores,
            "layout": LAYOUT_PAINEL,
            "abc": self._contagem_abc(),
            "top_vendas": [
                {"codigo": g.codigo,
                 "nome": detalhes.nome_produto(produtos.get(g.codigo), g.codigo),
                 "valor": g.venda_media_mes,
                 "valor_fmt": fmt_num(g.venda_media_mes, 2)}
                for g in giros[:10]
            ],
            "inconsistencias": list(ind.inconsistencias or []),
        }
        return self._cache_painel

    def _faixa_atualizacao(self, total_produtos: int) -> dict:
        registro = historico_repo.ultima_importacao(self.conn)
        carimbo = registro["data"] if registro is not None else produto_repo.ultima_atualizacao(self.conn)
        quando = fmt_data_hora(carimbo)
        faixa = {"produtos": fmt_num(total_produtos), "produtos_bruto": total_produtos}
        if quando is None:
            faixa.update(quando="Nenhuma atualização registrada ainda.",
                         detalhe="Importe uma planilha para começar", vazio=True)
            return faixa
        partes = []
        if registro is not None:
            arquivo = registro["arquivo"] or ""
            if registro["novos"]:
                partes.append(f"+{registro['novos']} novos")
            if registro["atualizados"]:
                partes.append(f"{registro['atualizados']} atualizados")
            if arquivo:
                partes.append(os.path.basename(arquivo))
        vintage = config_repo.obter(self.conn, config.CHAVE_VINTAGE)
        quando_vintage = fmt_data_hora(vintage) if vintage else None
        if quando_vintage:
            partes.append(f"extrato de {quando_vintage}")
        faixa.update(quando=quando, detalhe=" • ".join(partes), vazio=False)
        return faixa

    def _contagem_abc(self) -> dict:
        contagem = {"A": 0, "B": 0, "C": 0}
        for _, _, cls in estoque_service.classificacao_abc_por_produto(self.conn).values():
            if cls in contagem:
                contagem[cls] += 1
        return contagem

    def detalhe_indicador(self, chave: str) -> dict:
        if chave in self._cache_detalhes:
            return self._cache_detalhes[chave]
        try:
            if self._cache_ind is None:
                self._cache_ind = estoque_service.indicadores_dashboard(self.conn)
            res = detalhes.detalhe_indicador(self.conn, chave, ind=self._cache_ind)
            self._cache_detalhes[chave] = res
            return res
        except KeyError as e:
            raise ErroFachada(str(e)) from e

    def categoria_abc(self, classe: str) -> dict:
        """Somente os nomes dos produtos da categoria ABC (ordenados)."""
        classe = str(classe).upper()
        produtos = detalhes.produtos_por_codigo(self.conn)
        nomes = []
        for codigo, (_pct, _acc, cls) in estoque_service.classificacao_abc_por_produto(self.conn).items():
            if cls != classe:
                continue
            p = produtos.get(codigo)
            nomes.append(p.descricao if p and p.descricao else codigo)
        nomes.sort()
        return {"classe": classe, "nomes": nomes}

    # ------------------------------------------------------------------
    # Produtos
    # ------------------------------------------------------------------
    def listar_produtos(self, busca: str = "", ordem: str = "codigo") -> dict:
        if ordem not in ORDENS_PRODUTOS:
            ordem = "codigo"
        chave_cache = ((busca or "").strip(), ordem)
        if chave_cache in self._cache_produtos:
            return self._cache_produtos[chave_cache]
        produtos = produto_repo.listar(self.conn, busca=chave_cache[0],
                                       ordem=ordem, limite=5000)
        linhas = []
        for p in produtos:
            linhas.append([
                celula(p.codigo),
                celula(p.descricao),
                celula(p.unidade),
                celula(fmt_num(p.estoque), p.estoque),
                celula(fmt_num(p.reservado), p.reservado),
                celula(fmt_num(p.disponivel), p.disponivel,
                       "perigo" if p.disponivel < 0 else None),
                celula(fmt_num(p.faturado), p.faturado),
                celula(fmt_num(p.dias_estoque, 1), p.dias_estoque),
                celula(fmt_num(p.carteira, 2), p.carteira),
                celula(fmt_moeda(p.valor_unitario) if p.valor_unitario is not None else "",
                       p.valor_unitario or 0),
                celula(p.origem),
                celula(", ".join(sorted(p.manual_set)) or "—"),
            ])
        res = {
            **tabela(["Código", "Descrição", "Un.", "Estoque", "Reservado", "Disponível",
                      "Faturado/mês", "Dias est.", "Carteira", "Valor unit.", "Origem",
                      "Manual"], linhas),
            "total": len(produtos),
            "ordens": ORDENS_PRODUTOS,
        }
        self._cache_produtos[chave_cache] = res
        return res

    def campos_produto(self) -> dict:
        return {"numericos": [{"campo": c, "rotulo": r} for c, r in CAMPOS_NUM]}

    def obter_produto(self, codigo: str) -> dict | None:
        p = produto_repo.obter(self.conn, codigo)
        if p is None:
            return None
        dados = asdict(p)
        dados["manuais"] = sorted(p.manual_set)
        return dados

    def salvar_produto(self, dados: dict, codigo_original: str | None = None,
                       marcar_manual: bool = True) -> dict:
        """Cria/atualiza um produto (mesma semântica da ficha da UI clássica)."""
        codigo = str(dados.get("codigo") or "").strip()
        if not codigo:
            raise ErroFachada("Informe o código do produto.")
        if not str(dados.get("descricao") or "").strip():
            raise ErroFachada("Informe a descrição do produto.")
        novo = Produto(codigo=codigo)
        for campo in CAMPOS_TEXTO:
            setattr(novo, campo, str(dados.get(campo) or "").strip())
        for campo, _ in CAMPOS_NUM:
            setattr(novo, campo, _numero(dados.get(campo)))
        for campo in CAMPOS_OPCIONAIS:
            valor = dados.get(campo)
            setattr(novo, campo, None if valor in (None, "") else _numero(valor, None))

        original = produto_repo.obter(self.conn, codigo_original) if codigo_original else None
        if original and original.codigo != novo.codigo:
            # código alterado: renomear (exclui antigo e insere novo)
            produto_repo.excluir(self.conn, original.codigo)
        manuais: list[str] = []
        if marcar_manual and original is not None:
            for campo in CAMPOS_TEXTO + CAMPOS_OPCIONAIS + [c for c, _ in CAMPOS_NUM]:
                if _mudou(getattr(original, campo), getattr(novo, campo)):
                    manuais.append(campo)
        # A marca "sem saldo" vem da origem: só é removida quando o estoque
        # é informado à mão (aí o produto está no galpão).
        novo.sem_saldo = original.sem_saldo if original is not None else False
        if original is not None and _mudou(original.estoque, novo.estoque):
            novo.sem_saldo = False
        novo.origem = "Manual"
        novo.atualizado_em = datetime.now().isoformat(timespec="seconds")
        produto_repo.upsert(self.conn, novo, marcar_manual=manuais)
        self.conn.commit()
        self._invalidar_cache()
        return {"codigo": novo.codigo, "manuais": manuais}

    def excluir_produto(self, codigo: str) -> dict:
        codigo = str(codigo or "").strip()
        if not codigo:
            raise ErroFachada("Selecione um produto.")
        produto_repo.excluir(self.conn, codigo)
        self.conn.commit()
        self._invalidar_cache()
        return {"codigo": codigo}

    # ------------------------------------------------------------------
    # Importação
    # ------------------------------------------------------------------
    def estrategias_importacao(self) -> list:
        return ESTRATEGIAS

    def analisar_importacao(self, caminho: str) -> dict:
        if not caminho:
            raise ErroFachada("Escolha um arquivo primeiro.")
        previa = import_service.analisar(caminho, self.conn)
        self._previa = previa
        return {
            "arquivo": previa.arquivo,
            "origem": previa.origem,
            "emissao": (previa.data_emissao.strftime("%d/%m/%Y às %H:%M")
                        if previa.data_emissao else None),
            "abas": list(previa.abas),
            "problemas": list(previa.problemas),
            "avisos": list(previa.avisos),
            "duplicados": list(previa.duplicados[:50]),
            "invalidos": list(previa.invalidos[:50]),
            "n_novos": len(previa.novos),
            "n_existentes": len(previa.existentes),
            "n_duplicados": len(previa.duplicados),
            "n_invalidos": len(previa.invalidos),
            "total_produtos": previa.total_produtos,
            "total_posicoes": previa.total_posicoes,
            "total_normas": previa.total_normas,
            "total_giros": previa.total_giros,
            "total_carteira": previa.total_carteira,
            "pode_importar": not previa.problemas and bool(previa.novos or previa.existentes),
        }

    def aplicar_importacao(self, estrategia: str = "preservar_manual") -> dict:
        if self._previa is None:
            raise ErroFachada("Analise um arquivo antes de importar.")
        resumo = import_service.aplicar(self._previa, self.conn, estrategia=estrategia,
                                        usuario=self.usuario)
        self._previa = None
        self._invalidar_cache()
        return resumo

    def historico_importacoes(self) -> dict:
        linhas = []
        for h in historico_repo.listar_importacoes(self.conn, limite=100):
            linhas.append([
                celula(h["data"]),
                celula(h["arquivo"] or ""),
                celula(fmt_data_hora(h["data_emissao"], "%d/%m/%Y %H:%M") or "—"),
                celula(fmt_num(h["novos"]), h["novos"]),
                celula(fmt_num(h["atualizados"]), h["atualizados"]),
                celula(fmt_num(h["ignorados"]), h["ignorados"]),
                celula(fmt_num(h["invalidos"]), h["invalidos"]),
                celula(h["resumo"] or ""),
            ])
        return tabela(["Data", "Arquivo", "Emitido em", "Novos", "Atualizados", "Mantidos",
                       "Inválidos", "Resumo"], linhas)

    def apagar_importacoes(self) -> dict:
        contagens = import_service.apagar_todas_importacoes(self.conn, usuario=self.usuario)
        self._previa = None
        self._invalidar_cache()
        return {
            "removidos": sum(v for k, v in contagens.items() if k != "backup"),
            "backup": str(contagens.get("backup", "")),
        }

    # ------------------------------------------------------------------
    # Reposição
    # ------------------------------------------------------------------
    def reposicao(self) -> dict:
        if self._cache_reposicao is not None:
            return self._cache_reposicao
        todas = estoque_service.calcular_reposicao(self.conn)
        linhas = [l for l in todas if not l.fora_das_contas]
        fora = len(todas) - len(linhas)
        dados = []
        for l in linhas:
            tom_sug = None
            if l.sugestao_pallet > 0 or l.deficit_pallet > 0:
                tom_sug = "aviso"
            if l.alertas:
                tom_sug = "perigo"
            dados.append([
                celula(l.codigo),
                celula(l.descricao),
                celula(l.classificacao),
                celula(str(l.posicao) if l.posicao is not None else ""),
                celula(str(l.rua) if l.rua is not None else ""),
                celula(str(l.nivel) if l.nivel is not None else ""),
                celula(fmt_num(l.capacidade), l.capacidade),
                celula(fmt_num(l.norma_palete), l.norma_palete),
                celula(fmt_num(l.norma_transferencia), l.norma_transferencia),
                celula(fmt_num(l.estoque), l.estoque),
                celula(fmt_num(l.estoque_virtual), l.estoque_virtual,
                       "perigo" if l.estoque_virtual < 0 else None),
                celula(fmt_num(l.estoque_seguranca, 2), l.estoque_seguranca),
                celula(fmt_num(l.deficit_pallet, 3), l.deficit_pallet),
                celula(fmt_num(l.sugestao_pallet, 2), l.sugestao_pallet, tom_sug),
                celula(fmt_num(l.sugestao_volumes, 2), l.sugestao_volumes),
                celula(fmt_num(l.confirmacao_pallet), l.confirmacao_pallet),
                celula(fmt_num(l.projecao_estoque, 2), l.projecao_estoque),
                celula(fmt_num(l.volumes_pedido, 2), l.volumes_pedido),
                celula(fmt_num(l.cubagem_pedido, 2), l.cubagem_pedido),
                celula("; ".join(l.alertas) if l.alertas else "",
                       None, "perigo" if l.alertas else None),
            ])
        hist = []
        for h in historico_repo.listar_reposicoes(self.conn, limite=100):
            hist.append([
                celula(h["data"]),
                celula(h["codigo"]),
                celula(h["descricao"] or ""),
                celula(fmt_num(h["quantidade_pallet"], 2), h["quantidade_pallet"]),
                celula(fmt_num(h["quantidade_volumes"], 2), h["quantidade_volumes"]),
                celula(fmt_num(h["cubagem_m3"], 2), h["cubagem_m3"]),
                celula(fmt_num(h["valor"], 2), h["valor"]),
                celula(h["usuario"] or ""),
            ])
        self._cache_reposicao = {
            "linhas": tabela([
                "Código", "Descrição", "Classe", "Posição", "Rua", "Nível", "Capacidade",
                "Norma palete", "Norma transf.", "Estoque", "Disponível", "Est. seg.",
                "Déficit (pallet)", "Sugestão (pallet)", "Sugestão (vol)", "Confirmação",
                "Projeção", "Volumes pedido", "Cubagem (m³)", "Alertas"], dados),
            "historico": tabela(["Data", "Código", "Descrição", "Qtd. pallet", "Qtd. volumes",
                                 "Cubagem (m³)", "Valor", "Usuário"], hist),
            "total": len(linhas),
            "fora_das_contas": fora,
        }
        return self._cache_reposicao

    # ------------------------------------------------------------------
    # Normas
    # ------------------------------------------------------------------
    def normas(self) -> dict:
        if self._cache_normas is not None:
            return self._cache_normas
        produtos = detalhes.produtos_por_codigo(self.conn)
        linhas = []
        for n in norma_repo.listar(self.conn):
            p = produtos.get(n.codigo)
            linhas.append([
                celula(n.codigo),
                celula(p.descricao if p else ""),
                celula("Sim" if n.usar_personalizada else "Não", None,
                       "ok" if n.usar_personalizada else None),
                celula(fmt_num(n.norma_personalizada or 0), n.norma_personalizada or 0),
            ])
        self._cache_normas = tabela(
            ["Código", "Descrição", "Usa personalizada?", "Norma personalizada"],
            linhas)
        return self._cache_normas

    def obter_norma(self, codigo: str) -> dict:
        n = norma_repo.obter(self.conn, codigo) or NormaTransferencia(codigo)
        p = produto_repo.obter(self.conn, codigo)
        return {"codigo": codigo, "descricao": p.descricao if p else "",
                "usar_personalizada": bool(n.usar_personalizada),
                "norma_personalizada": n.norma_personalizada or 0}

    def salvar_norma(self, codigo: str, usar_personalizada: bool, valor) -> dict:
        if not codigo:
            raise ErroFachada("Selecione um produto.")
        n = NormaTransferencia(codigo)
        n.usar_personalizada = bool(usar_personalizada)
        n.norma_personalizada = _numero(valor) if n.usar_personalizada else None
        norma_repo.upsert(self.conn, n)
        self.conn.commit()
        self._invalidar_cache()
        return self.obter_norma(codigo)

    # ------------------------------------------------------------------
    # Posições / capacidade
    # ------------------------------------------------------------------
    def posicoes(self, projetado: bool = False) -> dict:
        chave = bool(projetado)
        if chave in self._cache_posicoes:
            return self._cache_posicoes[chave]
        cons = estoque_service.consolidar_posicoes(self.conn, projetado=chave)
        linhas = []
        for p in cons:
            uso = p.uso_projetado if projetado else p.uso_total
            ocup = p.ocupacao_projetada if projetado else p.ocupacao
            media = uso / p.n_produtos if p.n_produtos else 0
            linhas.append([
                celula(str(p.posicao)),
                celula(fmt_num(p.n_produtos), p.n_produtos),
                celula(fmt_num(p.capacidade_total), p.capacidade_total),
                celula(fmt_num(uso), uso),
                celula(fmt_pct(ocup, 1), ocup,
                       "perigo" if ocup > 1.0 else ("aviso" if ocup > 0.8 else "ok")),
                celula(fmt_num(p.pallets_uso), p.pallets_uso),
                celula(fmt_num(media, 1), media),
            ])
        total_cap = sum(c.capacidade_total for c in cons)
        total_uso = sum((c.uso_projetado if projetado else c.uso_total) for c in cons)
        cap_fis = float(config.CAPACIDADE_FISICA_PALLETS)
        total_pallets = sum(c.pallets_uso for c in cons)
        sufixo = "projetado" if projetado else "atual"
        res = {
            **tabela(["Posição", "Produtos", "Capacidade total",
                      "Uso projetado" if projetado else "Uso atual",
                      f"Ocupação {'projetada' if projetado else 'atual'} (%)",
                      "Pallets (projetado)" if projetado else "Pallets em uso",
                      "Média por produto"], linhas),
            "resumo": [
                {"rotulo": "Posições", "valor": fmt_num(len(cons))},
                {"rotulo": "Capacidade das posições", "valor": fmt_num(total_cap)},
                {"rotulo": f"Uso {sufixo}", "valor": fmt_num(total_uso)},
                {"rotulo": "Ocupação das posições",
                 "valor": fmt_pct(total_uso / total_cap if total_cap else 0, 1)},
                {"rotulo": "Capacidade física", "valor": f"{fmt_num(cap_fis, 0)} paletes"},
                {"rotulo": "Paletes em uso", "valor": fmt_num(total_pallets, 2)},
                {"rotulo": "Disponíveis", "valor": fmt_num(max(cap_fis - total_pallets, 0.0), 2)},
                {"rotulo": "Ocupação física",
                 "valor": fmt_pct(total_pallets / cap_fis if cap_fis else 0, 1)},
            ],
            "projetado": chave,
        }
        self._cache_posicoes[chave] = res
        return res

    # ------------------------------------------------------------------
    # Giro / ABC
    # ------------------------------------------------------------------
    def giro(self) -> dict:
        if self._cache_giro is not None:
            return self._cache_giro
        abc = estoque_service.classificacao_abc_por_produto(self.conn)
        produtos = detalhes.produtos_por_codigo(self.conn)
        giros = sorted(giro_repo.mapa(self.conn).values(),
                       key=lambda g: g.venda_media_mes, reverse=True)
        linhas = []
        for g in giros:
            p = produtos.get(g.codigo)
            pct, acc, cls = abc.get(g.codigo, (0, 0, ""))
            linhas.append([
                celula(g.codigo),
                celula(p.descricao if p else ""),
                celula(fmt_num(g.dias_estoque, 1), g.dias_estoque),
                celula(fmt_num(g.venda_media_mes, 2), g.venda_media_mes),
                celula(fmt_pct(pct), pct),
                celula(fmt_pct(acc), acc),
                celula(cls, None, {"A": "ok", "B": "aviso", "C": "perigo"}.get(cls)),
            ])
        self._cache_giro = {
            **tabela(["Código", "Descrição", "Dias estoque (Giro)", "Venda média/mês",
                      "%", "Acumulado", "Classe ABC"], linhas),
            "abc": self._contagem_abc(),
        }
        return self._cache_giro

    # ------------------------------------------------------------------
    # Exportação e backup
    # ------------------------------------------------------------------
    TIPOS_EXPORTACAO = {
        "produtos": "Produtos",
        "reposicao": "Reposição",
        "consolidado": "Consolidado de Posições",
        "consolidado_projetado": "Consolidado de Posições",
        "normas": "Normas de Transferência",
    }

    def nome_exportacao(self, tipo: str) -> str:
        return f"{tipo}_{datetime.now():%Y%m%d_%H%M%S}.xlsx"

    def exportar(self, tipo: str, caminho: str) -> dict:
        if tipo not in self.TIPOS_EXPORTACAO:
            raise ErroFachada(f"Tipo de exportação desconhecido: {tipo}")
        if not caminho:
            raise ErroFachada("Informe o arquivo de destino.")
        if tipo == "produtos":
            cab, dados = export_service.linhas_produtos(
                produto_repo.listar(self.conn, limite=100000))
        elif tipo == "reposicao":
            cab, dados = export_service.linhas_reposicao(
                [l for l in estoque_service.calcular_reposicao(self.conn)
                 if not l.fora_das_contas])
        elif tipo == "consolidado":
            cab, dados = export_service.linhas_consolidado(
                estoque_service.consolidar_posicoes(self.conn, projetado=False))
        elif tipo == "consolidado_projetado":
            cons = estoque_service.consolidar_posicoes(self.conn, projetado=True)
            cab = ["Posição", "Produtos", "Capacidade total", "Uso projetado",
                   "Ocupação projetada (%)"]
            dados = [[c.posicao, c.n_produtos, round(c.capacidade_total, 2),
                      round(c.uso_projetado, 2), round(c.ocupacao_projetada * 100, 2)]
                     for c in cons]
        else:  # normas
            produtos = detalhes.produtos_por_codigo(self.conn)
            cab = ["Código", "Descrição", "Usa personalizada", "Norma personalizada"]
            dados = [[n.codigo, (produtos[n.codigo].descricao if n.codigo in produtos else ""),
                      "SIM" if n.usar_personalizada else "NÃO", n.norma_personalizada or 0]
                     for n in norma_repo.listar(self.conn)]
        export_service.exportar_tabela(caminho, self.TIPOS_EXPORTACAO[tipo], cab, dados)
        return {"caminho": str(caminho), "linhas": len(dados)}

    def listar_backups(self) -> list:
        saida = []
        for p in backup_service.listar_backups():
            st = p.stat()
            saida.append({
                "nome": p.name,
                "data": datetime.fromtimestamp(st.st_mtime).strftime("%d/%m/%Y %H:%M"),
                "tamanho": f"{fmt_num(st.st_size / 1024 / 1024, 1)} MB",
            })
        return saida

    def criar_backup(self) -> dict:
        arq = backup_service.criar_backup(self.conn)
        return {"nome": Path(arq).name, "caminho": str(arq)}

    # ------------------------------------------------------------------
    # Atualização do sistema
    # ------------------------------------------------------------------
    def _enriquecer_status_atualizacao(self, st: dict) -> dict:
        st = dict(st)
        st["origem"] = self.atualizador.origem(self.conn)
        st["origem_padrao"] = config.ATUALIZACAO_URL_PADRAO
        st["verificar_ao_iniciar"] = self.atualizador.verificar_ao_iniciar(self.conn)
        return st

    def status_atualizacao(self) -> dict:
        return self._enriquecer_status_atualizacao(self.atualizador.status())

    def verificar_atualizacao(self, origem: str | None = None,
                              em_background: bool = False) -> dict:
        efetiva = (origem or "").strip() or self.atualizador.origem(self.conn)
        return self._enriquecer_status_atualizacao(
            self.atualizador.verificar(efetiva, em_background=bool(em_background)))

    def baixar_atualizacao(self) -> dict:
        return self._enriquecer_status_atualizacao(self.atualizador.baixar())

    def cancelar_atualizacao(self) -> dict:
        self.atualizador.cancelar()
        return self.status_atualizacao()

    def configurar_atualizacao(self, origem: str | None = None,
                               verificar_ao_iniciar: bool | None = None) -> dict:
        self.atualizador.configurar(
            self.conn, origem=origem, verificar_ao_iniciar=verificar_ao_iniciar)
        return self.status_atualizacao()

    def preparar_instalacao_atualizacao(self) -> Path:
        try:
            return self.atualizador.preparar_instalacao(self.conn)
        except ErroAtualizacao as e:
            raise ErroFachada(str(e)) from e

