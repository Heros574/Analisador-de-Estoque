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
from gestao_estoque.domain import rules as R
from gestao_estoque.api.formatacao import (
    celula, fmt_data_hora, fmt_moeda, fmt_num, fmt_pct, tabela,
)
from gestao_estoque.atualizacao.canal import ErroAtualizacao
from gestao_estoque.atualizacao.servico import ServicoAtualizacao
from gestao_estoque.domain.models import NormaTransferencia, Produto
from gestao_estoque.exports import export_service
from gestao_estoque.importers.numeros import parse_numero
from gestao_estoque.repositories import (
    config_repo, faturamento_repo, giro_repo, historico_repo, norma_repo, produto_repo,
)
from gestao_estoque.services import backup_service, estoque_service, import_service
from gestao_estoque.services.dados import DadosOperacionais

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

TIPOS_IMPORTACAO = [
    {
        "valor": "auto",
        "rotulo": "Detectar automaticamente",
        "descricao": "Identifica o tipo de planilha pelas abas e colunas",
        "tabelas": ["produtos", "posicoes", "normas", "faturamento_registros", "demanda_2026"],
    },
    {
        "valor": "cadastro",
        "rotulo": "Cadastro de novos produtos",
        "descricao": "Cadastra/atualiza SKUs, status, cubagem, paletização e grupo",
        "tabelas": ["produtos"],
    },
    {
        "valor": "faturamento",
        "rotulo": "Produtos faturados",
        "descricao": "Registra notas faturadas e recalcula demanda 2026 / Curva ABC",
        "tabelas": ["faturamento_registros", "demanda_2026", "produtos"],
    },
    {
        "valor": "estoque",
        "rotulo": "Estoque",
        "descricao": "Atualiza o estado atual do galpão (saldos Sankhya ou planilha com posições/normas)",
        "tabelas": ["produtos", "estoque_atual", "posicoes", "normas"],
    },
]

ORDENS_PRODUTOS = ["codigo", "descricao", "estoque", "disponivel", "dias_estoque", "carteira"]

# Metadados fixos dos indicadores, na ordem definida para a operação.
# A ocupação do galpão não é mais um cartão: ela é representada pelo donut da
# seção de gráficos (``ocupacao_galpao``), evitando informação duplicada.
# ``tom`` é o nome do token de cor do design system (ver frontend/src/theme).
INDICADORES = [
    {"chave": "venda", "titulo": "Venda média / mês", "unidade": "un./mês",
     "legenda": "Soma da venda média mensal", "tom": "marca",
     "dica": "Somatório da venda média mensal dos produtos com demanda."},
    {"chave": "excedente", "titulo": "Estoque excedente", "unidade": "produtos",
     "legenda": "Estoque acima da demanda", "tom": "ambar",
     "dica": "Produtos cujo estoque virtual ultrapassa a demanda de cobertura "
             "(estoque de segurança / ponto de ressuprimento)."},
    {"chave": "negativa", "titulo": "Disponibilidade negativa", "unidade": "produtos",
     "legenda": "Demanda maior que o disponível", "tom": "vermelho",
     "dica": "Produtos com estoque virtual (disponível) ou físico abaixo de zero."},
    {"chave": "itens_deficit", "titulo": "Itens com déficit", "unidade": "itens",
     "legenda": "Abaixo da segurança, com saldo positivo", "tom": "vermelho",
     "dica": "Produtos com déficit de cobertura e disponibilidade >= 0. "
             "Saldo negativo é contado em 'Disponibilidade negativa'."},
    {"chave": "volumes_compra", "titulo": "Compra recomendada", "unidade": "un",
     "legenda": "Volume sugerido de reposição", "tom": "alerta",
     "dica": "Soma dos volumes de reposição sugeridos (unidades), "
             "conforme a demanda, ROP e a norma de transferência."},
    {"chave": "mais_vendido", "titulo": "Mais vendido (média/mês)", "unidade": "",
     "legenda": "", "tom": "verde", "destaque": True,
     "dica": "Produto com maior venda média mensal"},
    {"chave": "menos_vendido", "titulo": "Menos vendido (média/mês)", "unidade": "",
     "legenda": "", "tom": "vermelho", "destaque": True,
     "dica": "Produto com menor venda média mensal (entre os com venda)"},
]

# Layout do painel: destaques no topo (50% cada) e os demais em 3 + 2.
LAYOUT_PAINEL = {
    "destaques": ["mais_vendido", "menos_vendido"],
    "fileiras": [
        ["venda", "excedente", "negativa"],
        ["itens_deficit", "volumes_compra"],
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

    def __init__(self, conn = None, usuario: str = "operador",
                 atualizador: ServicoAtualizacao | None = None,
                 dados: Any = None, cliente_supabase: Any = None):
        self.conn = conn
        self.usuario = usuario
        self._previa = None
        self._dados = dados
        self._cliente_supabase = cliente_supabase
        self.atualizador = atualizador or ServicoAtualizacao()
        self._cache_painel: dict | None = None
        self._cache_ind = None
        self._cache_detalhes: dict[str, dict] = {}
        self._cache_reposicao: dict | None = None
        self._cache_produtos: dict[tuple[str, str], dict] = {}
        self._cache_normas: dict | None = None
        self._cache_posicoes: dict[bool, dict] = {}
        self._cache_giro: dict | None = None
        self._cache_rop: dict[str, dict] = {}
        self._cache_consumo: dict[str, dict] = {}
        self._cache_ranking: dict | None = None
        self._carregar_preferencia_arredondamento()

    def _carregar_preferencia_arredondamento(self) -> None:
        ativo = False
        if self.conn is not None:
            try:
                ativo = (config_repo.obter(self.conn, "arredondamento_visual", "0") or "0") == "1"
            except Exception:
                ativo = False
        else:
            try:
                import json as _json
                arq = config.ARQUIVO_CONFIG_VISUAL
                if arq.is_file():
                    dados = _json.loads(arq.read_text(encoding="utf-8"))
                    ativo = bool(dados.get("arredondamento_visual", False))
            except Exception:
                ativo = False
        try:
            from gestao_estoque.api import formatacao as _fmt
            _fmt.configurar_arredondamento_visual(ativo)
        except Exception:
            pass

    def obter_configuracao_visual(self) -> dict:
        from gestao_estoque.api import formatacao as _fmt
        return {
            "arredondamento_visual": _fmt.arredondamento_visual_ativo(),
        }

    def configurar_arredondamento_visual(self, ativo: bool = False) -> dict:
        from gestao_estoque.api import formatacao as _fmt
        val = bool(ativo)
        _fmt.configurar_arredondamento_visual(val)
        if self.conn is not None:
            try:
                config_repo.definir(self.conn, "arredondamento_visual", "1" if val else "0")
                self.conn.commit()
            except Exception:
                pass
        else:
            try:
                import json as _json
                arq = config.ARQUIVO_CONFIG_VISUAL
                arq.parent.mkdir(parents=True, exist_ok=True)
                arq.write_text(
                    _json.dumps({"arredondamento_visual": val}, ensure_ascii=False),
                    encoding="utf-8",
                )
            except Exception:
                pass
        self._invalidar_cache()
        return self.obter_configuracao_visual()

    def _fonte(self):
        return self._dados if self._dados is not None else self.conn

    def _usa_2026(self) -> bool:
        f = self._fonte()
        if isinstance(f, DadosOperacionais):
            return bool(f.usa_demanda_2026)
        try:
            return bool(faturamento_repo.tem_demanda_2026(f))
        except Exception:
            return False

    def _invalidar_cache(self) -> None:
        self._cache_painel = None
        self._cache_ind = None
        self._cache_detalhes.clear()
        self._cache_reposicao = None
        self._cache_produtos.clear()
        self._cache_normas = None
        self._cache_posicoes.clear()
        self._cache_giro = None
        self._cache_rop.clear()
        self._cache_consumo.clear()
        self._cache_ranking = None

    # ------------------------------------------------------------------
    # Sistema e Seletor ABC (Volume / Valor)
    # ------------------------------------------------------------------
    def info_sistema(self) -> dict:
        fonte = self._fonte()
        modo = True
        try:
            modo = faturamento_repo.tem_demanda_2026(fonte)
        except Exception:
            modo = True if self._dados is not None else False
        banco = "Supabase" if self._dados is not None else str(config.DB_PATH)
        return {
            "titulo": config.APP_TITULO,
            "versao": config.APP_VERSAO,
            "banco": banco,
            "dados": str(config.DATA_DIR),
            "backups": str(config.BACKUP_DIR),
            "exportacoes": str(config.EXPORT_DIR),
            "logs": str(config.LOG_DIR),
            "criterio_abc": estoque_service.obter_criterio_abc(fonte),
            "modo_2026": modo,
        }

    def definir_criterio_abc(self, criterio: str) -> dict:
        """Alterna o seletor da Curva ABC entre 'volume' (padrão) e 'valor' (§5)."""
        try:
            if self._dados is not None and self._cliente_supabase is not None:
                from gestao_estoque.repositories.supabase_escrita import RepositorioEscrita
                RepositorioEscrita(self._cliente_supabase).definir_criterio_abc(criterio)
                self._dados.criterio_abc = criterio
                novo = criterio
            else:
                novo = estoque_service.definir_criterio_abc(self._fonte(), criterio)
        except ValueError as e:
            raise ErroFachada(str(e)) from e
        self._invalidar_cache()
        return {"criterio_abc": novo}

    def recarregar_dados(self) -> dict:
        """Recarrega os dados do banco (Supabase ou SQLite) e limpa todos os caches."""
        if self._cliente_supabase is not None:
            from gestao_estoque.services.dados import carregar_supabase
            self._dados = carregar_supabase(self._cliente_supabase)
        self._invalidar_cache()
        return {
            "ok": True,
            "atualizado_em": datetime.now().isoformat(timespec="seconds"),
        }

    # ------------------------------------------------------------------
    # Painel
    # ------------------------------------------------------------------
    def painel(self, forcar: bool = False, criterio_abc: str | None = None) -> dict:
        if criterio_abc:
            estoque_service.definir_criterio_abc(self._fonte(), criterio_abc)
            self._invalidar_cache()
        if not forcar and self._cache_painel is not None:
            return self._cache_painel

        crit = estoque_service.obter_criterio_abc(self._fonte())
        modo_2026 = self._usa_2026()
        ind = estoque_service.indicadores_dashboard(self._fonte(), criterio_abc=crit)
        self._cache_ind = ind

        venda_fmt = (
            fmt_moeda(ind.total_venda_mes)
            if (modo_2026 and crit == "valor")
            else fmt_num(ind.total_venda_mes, 2)
        )
        valores = {
            "ocupacao": fmt_pct(ind.ocupacao, 1),
            "ocupacao_projetada": fmt_pct(ind.ocupacao_projetada, 1),
            "pallets_ocupados": str(int(math.ceil(ind.paletes_ocupados))),
            "pallets_disponiveis": str(int(math.ceil(ind.paletes_disponiveis))),
            "venda": venda_fmt,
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
        produtos = detalhes.produtos_por_codigo(self._fonte())
        if modo_2026:
            giros = estoque_service.listar_curva_abc(self._fonte(), criterio=crit, incluir_sem_venda=False)
        else:
            if isinstance(self._fonte(), DadosOperacionais):
                giros = []
            else:
                giros = sorted(giro_repo.mapa(self._fonte()).values(),
                                   key=lambda g: g.venda_media_mes, reverse=True)

        indicadores = []
        for meta in INDICADORES:
            item = dict(meta)
            item.setdefault("destaque", False)
            chave = meta["chave"]
            if chave == "venda" and modo_2026 and crit == "valor":
                item["unidade"] = "R$/mês"
            if chave in ("mais_vendido", "menos_vendido"):
                giro = (giros[0] if chave == "mais_vendido" else giros[-1]) if giros else None
                if giro is None:
                    item.update(valor="—", legenda="Sem dados de giro", valor_completo="")
                else:
                    nome = detalhes.nome_produto(produtos.get(giro.codigo), giro.codigo)
                    if modo_2026:
                        item.update(
                            valor=f"SKU {giro.codigo}",
                            valor_completo=f"SKU {giro.codigo}",
                            codigo=giro.codigo,
                            legenda=(
                                f"{fmt_moeda(giro.venda_media_mes)} / mês ({fmt_num(giro.qtd_trimestre / 3.0, 1)} un./mês)"
                                if crit == "valor"
                                else f"{fmt_num(giro.venda_media_mes, 2)} un./mês"
                            ),
                        )
                    else:
                        item.update(valor=f"SKU {giro.codigo}", valor_completo=f"SKU {giro.codigo}",
                                    codigo=giro.codigo,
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
            "criterio_abc": crit,
            "modo_2026": modo_2026,
            "ocupacao_galpao": self._ocupacao_galpao_dict(ind),
            "abc": self._contagem_abc(criterio=crit),
            "resumo_2026": (self._fonte().resumo_auditoria if isinstance(self._fonte(), DadosOperacionais) else faturamento_repo.resumo_auditoria(self._fonte())) if modo_2026 else {"ativo": False},
            "top_vendas": [
                {
                    "codigo": g.codigo,
                    "nome": detalhes.nome_produto(produtos.get(g.codigo), g.codigo),
                    "valor": g.venda_media_mes,
                    "valor_fmt": (
                        fmt_moeda(g.venda_media_mes)
                        if (modo_2026 and crit == "valor")
                        else fmt_num(g.venda_media_mes, 2)
                    ),
                    "classe": g.classificacao,
                }
                for g in giros[:10]
            ],
            "inconsistencias": list(ind.inconsistencias or []),
        }
        return self._cache_painel

    @staticmethod
    def _ocupacao_galpao_dict(ind) -> dict:
        """Resumo da ocupação física + mensagem amigável de inconsistência."""
        resumo = estoque_service.resumo_ocupacao_galpao(ind)
        if resumo.get("negativo"):
            resumo["mensagem"] = (
                "Ocupação física inválida: valor negativo de paletes ocupados. "
                "Verifique os dados de posições do galpão."
            )
        elif resumo["inconsistente"]:
            resumo["mensagem"] = (
                "Ocupação acima da capacidade física: "
                f"{fmt_num(resumo['excedente'], 1)} palete(s) além dos "
                f"{fmt_num(resumo['capacidade_total'])} disponíveis."
            )
        else:
            resumo["mensagem"] = ""
        return resumo

    def ocupacao_galpao(self) -> dict:
        """Ocupação física do galpão em paletes (fonte única do donut)."""
        crit = estoque_service.obter_criterio_abc(self._fonte())
        if self._cache_ind is None:
            self._cache_ind = estoque_service.indicadores_dashboard(
                self._fonte(), criterio_abc=crit)
        return self._ocupacao_galpao_dict(self._cache_ind)

    def _faixa_atualizacao(self, total_produtos: int) -> dict:
        fonte = self._fonte()
        registro = None
        if isinstance(fonte, DadosOperacionais) and self._cliente_supabase is not None:
            try:
                rows = self._cliente_supabase.selecionar(
                    "historico_importacoes", colunas="*", limite=1, ordem="id.desc")
                registro = rows[0] if rows else None
            except Exception:
                registro = None
        else:
            try:
                registro = historico_repo.ultima_importacao(fonte)
            except Exception:
                registro = None

        carimbo = None
        if registro is not None:
            if isinstance(registro, dict):
                carimbo = registro.get("data_inicio") or registro.get("criado_em") or registro.get("data")
            else:
                try:
                    carimbo = registro["data_inicio"] if "data_inicio" in registro.keys() else (
                        registro["data"] if "data" in registro.keys() else None)
                except Exception:
                    carimbo = None
        if carimbo is None and isinstance(fonte, DadosOperacionais):
            carimbo = fonte.carimbo
        elif carimbo is None:
            try:
                carimbo = produto_repo.ultima_atualizacao(fonte)
            except Exception:
                carimbo = None

        quando = fmt_data_hora(carimbo)
        faixa = {"produtos": fmt_num(total_produtos), "produtos_bruto": total_produtos}
        if quando is None:
            faixa.update(quando="Nenhuma atualização registrada ainda.",
                         detalhe="Importe uma planilha para começar", vazio=True)
            return faixa
        partes = []
        if registro is not None:
            if isinstance(registro, dict):
                arquivo = registro.get("arquivo") or ""
                novos = registro.get("novos") or 0
                atualizados = registro.get("atualizados") or 0
            else:
                arquivo = registro["arquivo"] or ""
                novos = registro["novos"] or 0
                atualizados = registro["atualizados"] or 0
            if novos:
                partes.append(f"+{novos} novos")
            if atualizados:
                partes.append(f"{atualizados} atualizados")
            if arquivo:
                partes.append(os.path.basename(arquivo))
        vintage = None
        if not isinstance(fonte, DadosOperacionais):
            try:
                vintage = config_repo.obter(fonte, config.CHAVE_VINTAGE)
            except Exception:
                vintage = None
        quando_vintage = fmt_data_hora(vintage) if vintage else None
        if quando_vintage:
            partes.append(f"extrato de {quando_vintage}")
        if self._usa_2026():
            partes.append("Demanda 2026 (Ago–Out)")
        faixa.update(quando=quando, detalhe=" • ".join(partes), vazio=False)
        return faixa

    def _contagem_abc(self, criterio: str | None = None) -> dict:
        contagem = {"A": 0, "B": 0, "C": 0}
        if self._usa_2026():
            for g in estoque_service.listar_curva_abc(self._fonte(), criterio=criterio, incluir_sem_venda=False):
                if g.classificacao in contagem:
                    contagem[g.classificacao] += 1
            return contagem
        for _, _, cls in estoque_service.classificacao_abc_por_produto(self._fonte(), criterio=criterio).values():
            if cls in contagem:
                contagem[cls] += 1
        return contagem

    def detalhe_indicador(self, chave: str, forcar: bool = False) -> dict:
        if forcar:
            self._invalidar_cache()
        elif chave in self._cache_detalhes:
            return self._cache_detalhes[chave]
        try:
            crit = estoque_service.obter_criterio_abc(self._fonte())
            if self._cache_ind is None:
                self._cache_ind = estoque_service.indicadores_dashboard(self._fonte(), criterio_abc=crit)
            res = detalhes.detalhe_indicador(self._fonte(), chave, ind=self._cache_ind, criterio_abc=crit)
            self._cache_detalhes[chave] = res
            return res
        except KeyError as e:
            raise ErroFachada(str(e)) from e

    def candidatos_compra_manual(self) -> dict:
        """Lista de itens com déficit que não entram automaticamente em Compra recomendada,
        para a janela onde o usuário pode escolher quais incluir em Compra recomendada.
        """
        crit = estoque_service.obter_criterio_abc(self._fonte())
        itens = estoque_service.listar_candidatos_compra_manual(self._fonte(), criterio_abc=crit)
        selecionados = [c["codigo"] for c in itens if c.get("selecionado")]
        return {
            "itens": itens,
            "selecionados": selecionados,
            "total": len(itens),
            "criterio_abc": crit,
        }

    def salvar_compra_manual(self, codigos: list[str] | None = None) -> dict:
        """Define os SKUs com déficit que o usuário escolheu incluir em Compra recomendada."""
        salvos = estoque_service.definir_skus_compra_manual(self._fonte(), list(codigos or []))
        self._invalidar_cache()
        return {
            "selecionados": salvos,
            "total_selecionados": len(salvos),
        }

    def confirmar_selecao_origem_compra(
        self,
        origem: str,
        codigos_selecionados: list[str] | None = None,
        codigos_universo: list[str] | None = None,
    ) -> dict:
        """Confirma a seleção de itens para Compra recomendada a partir da janela de
        Itens com déficit (``itens_deficit``) ou Disponibilidade negativa (``negativa``).
        """
        res = estoque_service.confirmar_selecao_origem_compra(
            self._fonte(),
            origem=str(origem or "itens_deficit"),
            codigos_selecionados=list(codigos_selecionados or []),
            codigos_universo_origem=(list(codigos_universo) if codigos_universo is not None else None),
        )
        self._invalidar_cache()
        return res

    def remover_compra_sugerida(self, codigo: str) -> dict:
        """Remove um item de Compra recomendada (voltando seu estado para não selecionado na tabela de origem)."""
        res = estoque_service.remover_sku_compra_sugerida(self._fonte(), str(codigo or ""))
        self._invalidar_cache()
        return res

    def confirmar_compra_sugerida(self, codigo: str) -> dict:
        """Confirma uma compra sugerida, registra como Concluído em Compras Confirmadas e remove de Sugeridos."""
        crit = estoque_service.obter_criterio_abc(self._fonte())
        try:
            res = estoque_service.confirmar_compra_sugerida(
                self._fonte(),
                str(codigo or ""),
                criterio_abc=crit,
            )
        except ValueError as e:
            raise ErroFachada(str(e)) from e
        self._invalidar_cache()
        return res

    def cancelar_compra_confirmada(self, codigo: str, confirmado_em: str = "") -> dict:
        """Cancela uma compra confirmada e devolve o SKU para sua lista de origem."""
        try:
            res = estoque_service.cancelar_compra_confirmada(
                self._fonte(),
                str(codigo or ""),
                confirmado_em=str(confirmado_em or ""),
            )
        except ValueError as e:
            raise ErroFachada(str(e)) from e
        self._invalidar_cache()
        return res

    def categoria_abc(self, classe: str, criterio: str | None = None) -> dict:
        """Produtos da categoria ABC (ordenados), com código SKU e descrição."""
        classe = str(classe).upper()
        crit = estoque_service.obter_criterio_abc(self._fonte(), criterio)
        produtos = detalhes.produtos_por_codigo(self._fonte())
        nomes = []
        itens = []
        if self._usa_2026():
            for g in estoque_service.listar_curva_abc(self._fonte(), criterio=crit, incluir_sem_venda=False):
                if g.classificacao != classe:
                    continue
                p = produtos.get(g.codigo)
                desc = p.descricao if p and p.descricao else g.codigo
                nomes.append(desc)
                itens.append({
                    "codigo": g.codigo,
                    "descricao": desc,
                    "status_cadastro": g.status_cadastro,
                    "venda_media_mes": g.venda_media_mes,
                    "percentual": g.percentual,
                    "acumulado": g.acumulado,
                })
        else:
            for codigo, (pct, acc, cls) in estoque_service.classificacao_abc_por_produto(self._fonte(), criterio=crit).items():
                if cls != classe:
                    continue
                p = produtos.get(codigo)
                desc = p.descricao if p and p.descricao else codigo
                nomes.append(desc)
                itens.append({"codigo": codigo, "descricao": desc, "percentual": pct, "acumulado": acc})
        nomes.sort()
        return {"classe": classe, "criterio_abc": crit, "nomes": nomes, "itens": itens}

    # ------------------------------------------------------------------
    # Produtos
    # ------------------------------------------------------------------
    def listar_produtos(self, busca: str = "", ordem: str = "codigo") -> dict:
        if ordem not in ORDENS_PRODUTOS:
            ordem = "codigo"
        chave_cache = ((busca or "").strip(), ordem)
        if chave_cache in self._cache_produtos:
            return self._cache_produtos[chave_cache]
        fonte = self._fonte()
        if isinstance(fonte, DadosOperacionais):
            busca_l = (chave_cache[0] or "").strip().lower()
            produtos = list(fonte.produtos.values())
            if busca_l:
                produtos = [p for p in produtos
                            if busca_l in (p.codigo or "").lower()
                            or busca_l in (p.descricao or "").lower()]
            if ordem == "descricao":
                produtos.sort(key=lambda p: (p.descricao or "").lower())
            elif ordem == "estoque":
                produtos.sort(key=lambda p: p.estoque, reverse=True)
            else:
                produtos.sort(key=lambda p: p.codigo)
            produtos = produtos[:5000]
        else:
            produtos = produto_repo.listar(fonte, busca=chave_cache[0],
                                           ordem=ordem, limite=5000)
        linhas = []
        for p in produtos:
            est_txt = "Sem saldo" if p.sem_saldo else fmt_num(p.estoque)
            disp_txt = "Sem saldo" if p.sem_saldo else fmt_num(p.disponivel)
            tom_est = "aviso" if p.sem_saldo else ("perigo" if p.estoque < 0 else None)
            tom_disp = "aviso" if p.sem_saldo else ("perigo" if p.disponivel < 0 else None)
            linhas.append([
                celula(p.codigo),
                celula(p.descricao),
                celula(p.unidade),
                celula(est_txt, p.estoque, tom_est),
                celula(fmt_num(p.reservado), p.reservado, "perigo" if p.reservado < 0 else None),
                celula(disp_txt, p.disponivel, tom_disp),
                celula(fmt_num(p.faturado), p.faturado),
                celula(fmt_num(p.dias_estoque, 1), p.dias_estoque),
                celula(fmt_num(p.carteira, 2), p.carteira),
                celula(fmt_moeda(p.valor_unitario) if p.valor_unitario is not None else "",
                       p.valor_unitario or 0),
                celula(f"{p.origem} ({p.status_cadastro})" if p.status_cadastro and p.status_cadastro != "ATIVO" else p.origem),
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
        p = produto_repo.obter(self._fonte(), codigo)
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
        if self._dados is not None and self._cliente_supabase is not None:
            from gestao_estoque.repositories.supabase_escrita import RepositorioEscrita
            rw = RepositorioEscrita(self._cliente_supabase)
            rw.salvar_produto(
                sku=int(codigo),
                descricao=str(dados.get("descricao") or "").strip(),
                unidade=str(dados.get("unidade") or "").strip(),
                status="ATIVO",
                cubagem=_numero(dados.get("cubagem_unitaria")) if dados.get("cubagem_unitaria") not in (None, "") else None,
                peso=_numero(dados.get("peso_unitario")) if dados.get("peso_unitario") not in (None, "") else None,
                palete=_numero(dados.get("palete_cadastro")) if dados.get("palete_cadastro") not in (None, "") else None,
            )
            self._invalidar_cache()
            return {"codigo": codigo, "manuais": []}
        novo = Produto(codigo=codigo)
        for campo in CAMPOS_TEXTO:
            setattr(novo, campo, str(dados.get(campo) or "").strip())
        for campo, _ in CAMPOS_NUM:
            setattr(novo, campo, _numero(dados.get(campo)))
        for campo in CAMPOS_OPCIONAIS:
            valor = dados.get(campo)
            setattr(novo, campo, None if valor in (None, "") else _numero(valor, None))

        original = produto_repo.obter(self.conn, codigo_original) if codigo_original else None
        if original:
            novo.status_cadastro = original.status_cadastro
            novo.fabrica = original.fabrica
            novo.tipo_produto = original.tipo_produto
            novo.tercerizado = original.tercerizado
            novo.pecas_por_unidade = original.pecas_por_unidade
            novo.pacote = original.pacote
            novo.peso_unitario = original.peso_unitario
            novo.palete_cadastro = original.palete_cadastro
            novo.grupo_produto = original.grupo_produto
            novo.lead_time_dias = original.lead_time_dias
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
        if self._dados is not None and self._cliente_supabase is not None:
            from gestao_estoque.repositories.supabase_escrita import RepositorioEscrita
            RepositorioEscrita(self._cliente_supabase).excluir_produto(int(codigo))
            self._invalidar_cache()
            return {"codigo": codigo}
        produto_repo.excluir(self.conn, codigo)
        self.conn.commit()
        self._invalidar_cache()
        return {"codigo": codigo}

    # ------------------------------------------------------------------
    # Importação
    # ------------------------------------------------------------------
    def estrategias_importacao(self) -> list:
        return ESTRATEGIAS

    def tipos_importacao(self) -> list:
        return TIPOS_IMPORTACAO

    @staticmethod
    def _formatar_amostra_previa(previa: import_service.PreviaImportacao) -> dict:
        if not previa.amostra_colunas or not previa.amostra_linhas:
            return tabela([], [])
        linhas_fmt = []
        for row in previa.amostra_linhas:
            celulas_row = []
            for idx, val in enumerate(row):
                col_nome = previa.amostra_colunas[idx] if idx < len(previa.amostra_colunas) else ""
                if isinstance(val, (int, float)):
                    if "R$" in col_nome or "Valor" in col_nome:
                        celulas_row.append(celula(fmt_moeda(val), float(val)))
                    elif "Cubagem" in col_nome:
                        celulas_row.append(celula(fmt_num(val, 4), float(val)))
                    else:
                        dec = 2 if isinstance(val, float) and not float(val).is_integer() else 0
                        celulas_row.append(celula(fmt_num(val, dec), float(val)))
                else:
                    txt = str(val) if val is not None else ""
                    tom = None
                    if txt in ("Operacional", "Com saldo", "ATIVO"):
                        tom = "ok"
                    elif txt in ("Duplicado (ignorado)", "Triangular (isolado)", "Sem saldo no galpão", "INATIVO"):
                        tom = "aviso"
                    elif txt == "Fora de 2026":
                        tom = "perigo"
                    celulas_row.append(celula(txt, None, tom))
            linhas_fmt.append(celulas_row)
        return tabela(previa.amostra_colunas, linhas_fmt)

    def analisar_importacao(self, caminho: str, tipo_importacao: str = "auto") -> dict:
        if not caminho:
            raise ErroFachada("Escolha um arquivo primeiro.")
        previa = import_service.analisar(
            caminho,
            self.conn,
            cliente_supabase=self._cliente_supabase,
            tipo_importacao=tipo_importacao,
        )
        self._previa = previa
        return {
            "arquivo": previa.arquivo,
            "origem": previa.origem,
            "tipo_importacao": previa.tipo_importacao,
            "tabelas_destino": list(previa.tabelas_destino),
            "amostra": self._formatar_amostra_previa(previa),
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
            "total_faturamento": previa.total_faturamento,
            "pode_importar": previa.valido,
        }

    def aplicar_importacao(self, estrategia: str = "preservar_manual") -> dict:
        if self._previa is None:
            raise ErroFachada("Analise um arquivo antes de importar.")
        resumo = import_service.aplicar(self._previa, self.conn, estrategia=estrategia,
                                        usuario=self.usuario,
                                        cliente_supabase=self._cliente_supabase)
        self._previa = None
        if self._dados is not None and self._cliente_supabase is not None:
            from gestao_estoque.services.dados import carregar_supabase
            self._dados = carregar_supabase(self._cliente_supabase)
        self._invalidar_cache()
        return resumo

    def historico_importacoes(self) -> dict:
        linhas = []
        if self._cliente_supabase is not None and self.conn is None:
            try:
                registros = self._cliente_supabase.selecionar(
                    "historico_importacoes", colunas="*", limite=100, ordem="id.desc"
                )
            except Exception:
                registros = []
            for h in registros:
                dt_iso = h.get("data_inicio") or h.get("criado_em") or ""
                novos = int(h.get("novos") or 0)
                atualizados = int(h.get("atualizados") or 0)
                mantidos = int(h.get("mantidos") or 0)
                pos = int(h.get("total_posicoes") or 0)
                norm = int(h.get("total_normas") or 0)
                fat = int(h.get("faturamento_inseridos") or h.get("total_faturamento") or 0)
                partes_res = [f"Origem: {h.get('origem') or '-'}"]
                if pos or norm:
                    partes_res.append(f"Posições:{pos} Normas:{norm}")
                if fat:
                    partes_res.append(f"Faturamento:{fat}")
                if h.get("erro"):
                    partes_res.append(f"Erro: {h['erro']}")
                linhas.append([
                    celula(fmt_data_hora(dt_iso, "%d/%m/%Y %H:%M") or str(dt_iso)),
                    celula(h.get("arquivo") or ""),
                    celula("—"),
                    celula(fmt_num(novos), novos),
                    celula(fmt_num(atualizados), atualizados),
                    celula(fmt_num(mantidos), mantidos),
                    celula("0", 0),
                    celula(" • ".join(partes_res)),
                ])
            return tabela(["Data", "Arquivo", "Emitido em", "Novos", "Atualizados", "Mantidos",
                           "Inválidos", "Resumo"], linhas)

        for h in historico_repo.listar_importacoes(self._fonte(), limite=100):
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
        if self.conn is None:
            raise ErroFachada(
                "Limpeza de importações indisponível no modo Supabase: "
                "os dados ficam no servidor."
            )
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
    def reposicao(self, criterio_abc: str | None = None, forcar: bool = False) -> dict:
        criterio_atual = estoque_service.obter_criterio_abc(self._fonte())
        if forcar:
            if self._dados is not None and self._cliente_supabase is not None:
                from gestao_estoque.services.dados import carregar_supabase
                from gestao_estoque.supabase.errors import ErroSupabase, mensagem_amigavel

                try:
                    novos_dados = carregar_supabase(self._cliente_supabase)
                except ErroSupabase as e:
                    raise ErroFachada(mensagem_amigavel(e)) from e
                novos_dados.criterio_abc = criterio_abc or criterio_atual
                self._dados = novos_dados
            self._invalidar_cache()
        if criterio_abc:
            try:
                estoque_service.definir_criterio_abc(self._fonte(), criterio_abc)
            except ValueError as e:
                raise ErroFachada(str(e)) from e
            self._invalidar_cache()
        if not forcar and self._cache_reposicao is not None:
            return self._cache_reposicao
        fonte = self._fonte()
        crit = estoque_service.obter_criterio_abc(fonte)
        modo_2026 = self._usa_2026()
        todas = estoque_service.calcular_reposicao(fonte, criterio_abc=crit)
        linhas = [l for l in todas if not l.fora_das_contas]
        fora = len(todas) - len(linhas)
        dados = []
        detalhes_2026 = {}
        for l in linhas:
            tom_sug = None
            if l.sugestao_pallet > 0 or l.deficit_pallet > 0:
                tom_sug = "aviso"
            if l.alertas:
                tom_sug = "perigo"
            est_txt = "Sem saldo" if l.sem_saldo else fmt_num(l.estoque)
            disp_txt = "Sem saldo" if l.sem_saldo else fmt_num(l.estoque_virtual)
            tom_est = "aviso" if l.sem_saldo else ("perigo" if l.estoque < 0 else None)
            tom_disp = "aviso" if l.sem_saldo else ("perigo" if l.estoque_virtual < 0 else None)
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
                celula(est_txt, l.estoque, tom_est),
                celula(disp_txt, l.estoque_virtual, tom_disp),
                celula(fmt_num(l.estoque_seguranca, 2), l.estoque_seguranca),
                celula(fmt_num(l.deficit_pallet, 3), l.deficit_pallet),
                celula(fmt_num(l.sugestao_pallet, 2), l.sugestao_pallet, tom_sug),
                celula(fmt_num(l.sugestao_volumes, 2), l.sugestao_volumes),
                celula(fmt_num(l.peso_total_sugerido, 2), l.peso_total_sugerido),
                celula(fmt_num(l.volume_total_sugerido, 3), l.volume_total_sugerido),
                celula(fmt_num(l.confirmacao_pallet), l.confirmacao_pallet),
                celula(fmt_num(l.projecao_estoque, 2), l.projecao_estoque),
                celula(fmt_num(l.volumes_pedido, 2), l.volumes_pedido),
                celula(fmt_num(l.cubagem_pedido, 2), l.cubagem_pedido),
                celula("; ".join(l.alertas) if l.alertas else "",
                       None, "perigo" if l.alertas else None),
            ])
            detalhes_2026[l.codigo] = {
                "codigo": l.codigo,
                "descricao": l.descricao,
                "status_cadastro": l.status_cadastro,
                "estado_estoque": l.estado_estoque,
                "sem_saldo": l.sem_saldo,
                "demanda_media_diaria": round(l.demanda_media_diaria, 4),
                "desvio_padrao_diario": round(l.desvio_padrao_diario, 4),
                "dias_com_venda": l.dias_com_venda,
                "dias_sem_venda": l.dias_sem_venda,
                "demanda_intermitente": l.demanda_intermitente,
                "lead_time_dias": l.lead_time_dias,
                "estoque_seguranca": round(l.estoque_seguranca, 2),
                "ponto_ressuprimento": round(l.ponto_ressuprimento, 2),
                "estoque_alvo": round(l.estoque_alvo, 2),
                "posicao_estoque": round(l.posicao_estoque, 2),
                "necessidade_reposicao_volumes": round(l.necessidade_reposicao_volumes, 2),
                "peso_total_sugerido": round(l.peso_total_sugerido, 3),
                "volume_total_sugerido": round(l.volume_total_sugerido, 4),
                "classe_abc_volume": l.classe_abc_volume,
                "classe_abc_valor": l.classe_abc_valor,
                "qtd_vendida_trimestre": round(l.qtd_vendida_trimestre, 2),
                "valor_vendido_trimestre": round(l.valor_vendido_trimestre, 2),
                "elegivel_transferencia": l.elegivel_transferencia,
                "motivo_bloqueio_transferencia": l.motivo_bloqueio_transferencia,
            }
        hist = []
        if isinstance(fonte, sqlite3.Connection):
            for h in historico_repo.listar_reposicoes(fonte, limite=100):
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
                "Déficit (pallet)", "Sugestão (pallet)", "Sugestão (vol)",
                "Peso total (kg)", "Volume total (m³)", "Confirmação",
                "Projeção", "Volumes pedido", "Cubagem (m³)", "Alertas"], dados),
            "historico": tabela(["Data", "Código", "Descrição", "Qtd. pallet", "Qtd. volumes",
                                 "Cubagem (m³)", "Valor", "Usuário"], hist),
            "total": len(linhas),
            "fora_das_contas": fora,
            "criterio_abc": crit,
            "modo_2026": modo_2026,
            "detalhes_2026": detalhes_2026,
        }
        return self._cache_reposicao

    # ------------------------------------------------------------------
    # Normas
    # ------------------------------------------------------------------
    def _listar_normas(self) -> list[NormaTransferencia]:
        fonte = self._fonte()
        if isinstance(fonte, DadosOperacionais):
            return sorted(fonte.normas.values(), key=lambda n: n.codigo)
        return norma_repo.listar(fonte)

    def normas(self) -> dict:
        if self._cache_normas is not None:
            return self._cache_normas
        produtos = detalhes.produtos_por_codigo(self._fonte())
        linhas = []
        for n in self._listar_normas():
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
        cod = str(codigo or "").strip()
        fonte = self._fonte()
        if isinstance(fonte, DadosOperacionais):
            n = fonte.normas.get(cod) or NormaTransferencia(cod)
            p = fonte.produtos.get(cod)
        else:
            n = norma_repo.obter(fonte, cod) or NormaTransferencia(cod)
            p = produto_repo.obter(fonte, cod)
        return {"codigo": cod, "descricao": p.descricao if p else "",
                "usar_personalizada": bool(n.usar_personalizada),
                "norma_personalizada": n.norma_personalizada or 0}

    def salvar_norma(self, codigo: str, usar_personalizada: bool, valor) -> dict:
        cod = str(codigo or "").strip()
        if not cod:
            raise ErroFachada("Selecione um produto.")
        usar = bool(usar_personalizada)
        norma_val = _numero(valor) if usar else None
        if self._dados is not None and self._cliente_supabase is not None:
            from gestao_estoque.repositories.supabase_escrita import RepositorioEscrita
            from gestao_estoque.repositories.supabase_posicoes import RepositorioPosicoes
            from gestao_estoque.supabase.errors import ErroSupabase, mensagem_amigavel

            try:
                sku_int = int(cod)
            except ValueError as e:
                raise ErroFachada(f"Código de produto inválido: {cod}") from e
            try:
                pos = RepositorioPosicoes(self._cliente_supabase).obter(cod)
                if pos is None:
                    pos = self._dados.posicoes.get(cod)
                if pos is None:
                    raise ErroFachada("Produto sem posição cadastrada.")
                rw = RepositorioEscrita(self._cliente_supabase)
                rw.salvar_posicao(
                    sku=sku_int,
                    rua=pos.rua or 0,
                    nivel=pos.nivel or 0,
                    posicao=pos.posicao or 0,
                    capacidade=pos.capacidade,
                    und=pos.und,
                    confirmacao=pos.confirmacao_pedido_pallet,
                    es_manual=pos.estoque_seguranca_manual,
                    laco=pos.laco,
                    altura=pos.altura,
                    norma_transferencia=norma_val,
                    usar_personalizada=usar,
                    uso_por_pallet=pos.uso_por_pallet,
                )
            except ErroSupabase as e:
                raise ErroFachada(mensagem_amigavel(e)) from e
            normas_atual = dict(self._dados.normas)
            normas_atual[cod] = NormaTransferencia(
                codigo=cod,
                norma_personalizada=norma_val,
                usar_personalizada=usar,
            )
            self._dados.normas = normas_atual
            self._invalidar_cache()
            return self.obter_norma(cod)
        if isinstance(self._fonte(), DadosOperacionais):
            normas_atual = dict(self._dados.normas)
            normas_atual[cod] = NormaTransferencia(
                codigo=cod,
                norma_personalizada=norma_val,
                usar_personalizada=usar,
            )
            self._dados.normas = normas_atual
            self._invalidar_cache()
            return self.obter_norma(cod)
        n = NormaTransferencia(cod)
        n.usar_personalizada = usar
        n.norma_personalizada = norma_val
        norma_repo.upsert(self.conn, n)
        self.conn.commit()
        self._invalidar_cache()
        return self.obter_norma(cod)

    # ------------------------------------------------------------------
    # Posições / capacidade
    # ------------------------------------------------------------------
    def posicoes(self, projetado: bool = False) -> dict:
        chave = bool(projetado)
        if chave in self._cache_posicoes:
            return self._cache_posicoes[chave]
        cons = estoque_service.consolidar_posicoes(self._fonte(), projetado=chave)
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
    def giro(self, criterio_abc: str | None = None) -> dict:
        if criterio_abc:
            estoque_service.definir_criterio_abc(self._fonte(), criterio_abc)
            self._invalidar_cache()
        if self._cache_giro is not None:
            return self._cache_giro
        crit = estoque_service.obter_criterio_abc(self._fonte())
        modo_2026 = self._usa_2026()
        produtos = detalhes.produtos_por_codigo(self._fonte())

        if modo_2026:
            giros = estoque_service.listar_curva_abc(self._fonte(), criterio=crit, incluir_sem_venda=False)
            linhas = []
            for g in giros:
                p = produtos.get(g.codigo)
                cls = g.classificacao
                linhas.append([
                    celula(str(g.ranking), g.ranking),
                    celula(g.codigo),
                    celula(p.descricao if p else ""),
                    celula(g.status_cadastro, None, "aviso" if g.status_cadastro != "ATIVO" else None),
                    celula(fmt_num(g.qtd_trimestre, 2), g.qtd_trimestre),
                    celula(fmt_moeda(g.valor_trimestre), g.valor_trimestre),
                    celula(fmt_num(g.demanda_media_diaria, 2), g.demanda_media_diaria),
                    celula(fmt_num(g.desvio_padrao_diario, 2), g.desvio_padrao_diario),
                    celula(
                        f"{g.dias_sem_venda}/92" + (" (Interm.)" if g.demanda_intermitente else ""),
                        g.dias_sem_venda,
                        "aviso" if g.demanda_intermitente else None,
                    ),
                    celula(fmt_pct(g.percentual), g.percentual),
                    celula(fmt_pct(g.acumulado), g.acumulado),
                    celula(cls, None, {"A": "ok", "B": "aviso", "C": "perigo"}.get(cls)),
                    celula(f"Vol:{g.classe_abc_volume} | Val:{g.classe_abc_valor}"),
                ])
            self._cache_giro = {
                **tabela(
                    [
                        "Rank", "Código", "Descrição", "Status", "Volume Trim. (un)",
                        "Valor Trim. (R$)", "Demanda/dia", "Desvio (σ)", "Dias s/ venda",
                        "%", "Acumulado", f"Classe ({crit.capitalize()})", "Vol vs Val",
                    ],
                    linhas,
                ),
                "abc": self._contagem_abc(criterio=crit),
                "criterio_abc": crit,
                "modo_2026": True,
                "resumo_2026": (self._fonte().resumo_auditoria if isinstance(self._fonte(), DadosOperacionais) else faturamento_repo.resumo_auditoria(self._fonte())),
            }
            return self._cache_giro

        abc = estoque_service.classificacao_abc_por_produto(self._fonte())
        if isinstance(self._fonte(), DadosOperacionais):
            giros = []
        else:
            giros = sorted(giro_repo.mapa(self._fonte()).values(),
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
            "criterio_abc": crit,
            "modo_2026": False,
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
            fonte = self._fonte()
            if isinstance(fonte, DadosOperacionais):
                produtos_exp = list(fonte.produtos.values())
            else:
                produtos_exp = produto_repo.listar(fonte, limite=100000)
            cab, dados = export_service.linhas_produtos(produtos_exp)
        elif tipo == "reposicao":
            cab, dados = export_service.linhas_reposicao(
                [l for l in estoque_service.calcular_reposicao(self._fonte())
                 if not l.fora_das_contas])
        elif tipo == "consolidado":
            cab, dados = export_service.linhas_consolidado(
                estoque_service.consolidar_posicoes(self._fonte(), projetado=False))
        elif tipo == "consolidado_projetado":
            cons = estoque_service.consolidar_posicoes(self._fonte(), projetado=True)
            cab = ["Posição", "Produtos", "Capacidade total", "Uso projetado",
                   "Ocupação projetada (%)"]
            dados = [[c.posicao, c.n_produtos, round(c.capacidade_total, 2),
                      round(c.uso_projetado, 2), round(c.ocupacao_projetada * 100, 2)]
                     for c in cons]
        else:  # normas
            produtos = detalhes.produtos_por_codigo(self._fonte())
            cab = ["Código", "Descrição", "Usa personalizada", "Norma personalizada"]
            dados = [[n.codigo, (produtos[n.codigo].descricao if n.codigo in produtos else ""),
                      "SIM" if n.usar_personalizada else "NÃO", n.norma_personalizada or 0]
                     for n in self._listar_normas()]
        export_service.exportar_tabela(caminho, self.TIPOS_EXPORTACAO[tipo], cab, dados)
        return {"caminho": str(caminho), "linhas": len(dados)}

    def exportar_tabela_detalhe(
        self,
        titulo: str,
        cabecalhos: list,
        linhas: list,
        caminho: str,
    ) -> dict:
        """Exporta a tabela de detalhamento de um indicador (ou categoria ABC) para .xlsx/.csv."""
        if not caminho:
            raise ErroFachada("Informe o arquivo de destino.")
        dados = []
        for linha in (linhas or []):
            row = []
            for cel in linha:
                if isinstance(cel, dict):
                    val = cel.get("v")
                    row.append(val if val is not None else (cel.get("t") or ""))
                elif isinstance(cel, (list, tuple)) and len(cel) >= 2:
                    row.append(cel[1] if cel[1] is not None else (cel[0] or ""))
                else:
                    row.append(cel if cel is not None else "")
            dados.append(row)
        export_service.exportar_tabela(caminho, titulo or "Detalhamento", list(cabecalhos or []), dados)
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
        if self.conn is None:
            raise ErroFachada(
                "Backup do banco local indisponível: no modo Supabase os dados "
                "ficam no servidor. Use o backup do Supabase."
            )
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

    def rop_analise(self, criterio_abc: str | None = None) -> dict:
        """Análise Ponto de Ressuprimento (ROP).

        Retorna por produto:
        - rop: valor calculado (média_diária × lead_time_dias + estoque_seguranca)
        - estoque_atual: estoque disponível/físico
        - abaixo_rop: estoque < rop
        - acima_rop: estoque > rop
        - deficit: rop - estoque (quando negativo)
        - status: 'abaixo', 'acima' ou 'no_limite' (estoque ≈ rop ± margem)

        No nível agregado (retornado no topo do dict):
        - ativo: se dados 2026 estão disponíveis
        - produtos_abaixo: quantidade de produtos com estoque < ROP
        - produtos_acima: quantidade de produtos com estoque > ROP
        - deficit_total: soma dos déficits dos produtos abaixo do ROP
        """
        fonte = self._fonte()
        usa_2026 = isinstance(fonte, DadosOperacionais) and getattr(fonte, "usa_demanda_2026", False)
        if not usa_2026:
            return {
                "ativo": False,
                "produtos_abaixo": 0,
                "produtos_acima": 0,
                "deficit_total": 0.0,
                "itens": [],
            }

        crit = estoque_service.obter_criterio_abc(fonte)
        if crit in self._cache_rop:
            return self._cache_rop[crit]
        linhas = estoque_service.calcular_reposicao(fonte, criterio_abc=crit)

        itens = []
        produtos_abaixo = 0
        produtos_acima = 0
        deficit_total = 0.0
        rops: list[float] = []

        for l in linhas:
            if l.fora_das_contas:
                continue
            estoque_atual = l.posicao_estoque if hasattr(l, "posicao_estoque") else (
                l.estoque_virtual if hasattr(l, "estoque_virtual") else getattr(l, "estoque", 0.0)
            )
            rop_sku = float(getattr(l, "ponto_ressuprimento", 0.0) or 0.0)
            rop_arredondado = math.ceil(rop_sku)
            rops.append(rop_sku)

            if estoque_atual < rop_sku:
                produtos_abaixo += 1
                deficit = max(0.0, rop_arredondado - estoque_atual)
                deficit_total += deficit
                status = "abaixo"
                abaixo = True
                acima = False
            elif estoque_atual > rop_sku:
                produtos_acima += 1
                deficit = 0.0
                status = "acima"
                abaixo = False
                acima = True
            else:
                deficit = 0.0
                status = "no_limite"
                abaixo = False
                acima = False

            itens.append({
                "codigo": l.codigo,
                "descricao": l.descricao or "",
                "estoque_atual": estoque_atual,
                "rop_calculado": rop_arredondado,
                "abaixo_rop": abaixo,
                "acima_rop": acima,
                "deficit": round(deficit, 2),
                "status": status,
            })

        rop_medio = (sum(rops) / len(rops)) if rops else 0.0
        res = {
            "ativo": True,
            "produtos_abaixo": produtos_abaixo,
            "produtos_acima": produtos_acima,
            "deficit_total": round(deficit_total, 2),
            "itens": itens,
            "rop_estimado": rop_medio,
            "criterio": crit,
        }
        self._cache_rop[crit] = res
        return res

    def obter_ranking_vendas_categorias(self) -> dict:
        """Ranking (Top 10) de vendas por linha e por grupo."""
        if self._cache_ranking is not None:
            return self._cache_ranking
        fonte = self._fonte()
        usa_2026 = isinstance(fonte, DadosOperacionais) and getattr(
            fonte, "usa_demanda_2026", False
        )
        from gestao_estoque.services import ranking_vendas as _rv

        if not usa_2026 or self._cliente_supabase is None:
            vazio = _rv._vazio()
            return {
                "ativo": False,
                "erro": None,
                "linhas": {"quantidade": dict(vazio), "valor": dict(vazio)},
                "grupos": {"quantidade": dict(vazio), "valor": dict(vazio)},
            }

        try:
            from gestao_estoque.repositories.supabase_ranking_vendas import (
                RepositorioRankingVendas,
            )

            rows = RepositorioRankingVendas(
                self._cliente_supabase
            ).buscar_ranking_vendas_categorias()
            erro = None
        except Exception as exc:
            rows = None
            erro = str(exc)

        if erro is not None:
            vazio = _rv._vazio()
            return {
                "ativo": False,
                "erro": erro,
                "linhas": {"quantidade": dict(vazio), "valor": dict(vazio)},
                "grupos": {"quantidade": dict(vazio), "valor": dict(vazio)},
            }

        resultado = _rv.obter_ranking_vendas_categorias(rows=rows)
        resultado["erro"] = None
        self._cache_ranking = resultado
        return resultado

    def ranking_vendas_categorias(self) -> dict:
        return self.obter_ranking_vendas_categorias()

    def vendas_por_grupo(self) -> dict:
        resultado = self.obter_ranking_vendas_categorias()
        if not resultado.get("ativo"):
            return {"ativo": False, "itens": [], "total": 0.0}
        grupos = resultado["grupos"]["valor"]
        return {
            "ativo": True,
            "itens": grupos.get("itens", []),
            "total": grupos.get("total_valor", grupos.get("total", 0.0)),
        }

    def vendas_por_linha(self) -> dict:
        resultado = self.obter_ranking_vendas_categorias()
        if not resultado.get("ativo"):
            return {"ativo": False, "itens": [], "total": 0.0}
        linhas = resultado["linhas"]["valor"]
        return {
            "ativo": True,
            "itens": linhas.get("itens", []),
            "total": linhas.get("total_valor", linhas.get("total", 0.0)),
        }

    def consumo_analise(self, criterio_abc: str | None = None) -> dict:
        """Análise Média de Consumo.

        A análise operacional considera apenas produtos ATIVOS. A média diária
        geral é a média aritmética das médias individuais dos SKUs incluídos.
        O consumo diário total (soma / 92) é informado separadamente.
        """
        fonte = self._fonte()
        usa_2026 = isinstance(fonte, DadosOperacionais) and getattr(fonte, "usa_demanda_2026", False)
        if not usa_2026:
            return {
                "ativo": False,
                "media_diaria_geral": 0.0,
                "media_diaria_total": 0.0,
                "qtd_total_vendida": 0.0,
                "produtos_sem_historico": 0,
                "produtos_necessitam_reposicao": 0,
                "itens": [],
            }

        crit_cache = estoque_service.obter_criterio_abc(fonte, criterio_abc)
        if crit_cache in self._cache_consumo:
            return self._cache_consumo[crit_cache]

        itens = []
        media_diaria_geral = 0.0
        qtd_total_vendida = 0.0
        produtos_sem_historico = 0
        produtos_necessitam_reposicao = 0
        total_produtos_analisados = 0

        demandas: dict = fonte.demandas if isinstance(fonte, DadosOperacionais) else {}
        produtos: dict = fonte.produtos if isinstance(fonte, DadosOperacionais) else {}

        # Usa diretamente os totais trimestrais já calculados em ``fonte.demandas``,
        # evitando baixar novamente milhares de linhas do Supabase a cada clique.
        qtd_por_sku: dict[str, float] = {}
        for sku_d, d_obj in demandas.items():
            q_trim = float(getattr(d_obj, "qtd_trimestre", 0.0) or 0.0)
            if q_trim > 0:
                qtd_por_sku[sku_d] = q_trim

        for sku, produto in produtos.items():
            status_cad = str(getattr(produto, "status_cadastro", "") or "").strip().upper()
            if status_cad != "ATIVO":
                continue

            total_produtos_analisados += 1
            d = demandas.get(sku)
            qtd_vendida = float(qtd_por_sku.get(sku, getattr(d, "qtd_trimestre", 0.0) or 0.0))

            if d is not None and getattr(d, "demanda_media_diaria", 0.0):
                md = float(d.demanda_media_diaria)
            else:
                md = round(qtd_vendida / config.DIAS_TRIMESTRE_2026, 4) if qtd_vendida > 0 else 0.0

            media_diaria_geral += md

            estoque_atual = 0.0
            if getattr(produto, "estoque", None) is not None:
                estoque_atual = float(produto.estoque)
            elif getattr(produto, "disponivel", None) is not None:
                estoque_atual = float(produto.disponivel)

            cobertura_dias = round(estoque_atual / md, 2) if md > 0 else 0.0

            if qtd_vendida == 0:
                produtos_sem_historico += 1
                status = "zero" if estoque_atual == 0 else "suficiente"
            elif md == 0:
                status = "suficiente"
            elif estoque_atual <= 0:
                status = "negativo"
            elif estoque_atual < md * config.MESES_TRIMESTRE_2026:
                status = "insuficiente"
                produtos_necessitam_reposicao += 1
            else:
                status = "suficiente"

            itens.append({
                "codigo": sku,
                "descricao": getattr(produto, "descricao", sku),
                "qtd_vendida_trimestre": round(qtd_vendida, 2),
                "media_diaria": md,
                "desvio_padrao": float(getattr(d, "desvio_padrao_diario", 0.0) or 0.0),
                "coeficiente_variacao": round(
                    (float(getattr(d, "desvio_padrao_diario", 0.0) or 0.0) / md * 100.0)
                    if md > 0 else 0.0,
                    1,
                ),
                "cobertura_dias": cobertura_dias,
                "status": status,
            })

        if total_produtos_analisados > 0:
            media_diaria_geral = round(media_diaria_geral / total_produtos_analisados, 4)
        else:
            media_diaria_geral = 0.0

        qtd_total_vendida = round(sum(qtd_por_sku.values()), 2)
        media_diaria_total = round(qtd_total_vendida / config.DIAS_TRIMESTRE_2026, 4) if qtd_total_vendida > 0 else 0.0

        res = {
            "ativo": True,
            "media_diaria_geral": media_diaria_geral,
            "media_diaria_total": media_diaria_total,
            "qtd_total_vendida": qtd_total_vendida,
            "produtos_sem_historico": produtos_sem_historico,
            "produtos_necessitam_reposicao": produtos_necessitam_reposicao,
            "itens": itens,
        }
        self._cache_consumo[crit_cache] = res
        return res

    def configurar_atualizacao(self, origem: str | None = None,
                               verificar_ao_iniciar: bool | None = None) -> dict:
        if self.conn is None:
            raise ErroFachada(
                "Configuração de atualização não pode ser salva no modo Supabase. "
                "Use a variável de ambiente ESTOQUE_ATUALIZACAO_URL."
            )
        self.atualizador.configurar(
            self.conn, origem=origem, verificar_ao_iniciar=verificar_ao_iniciar)
        return self.status_atualizacao()

    def preparar_instalacao_atualizacao(self) -> Path:
        try:
            return self.atualizador.preparar_instalacao(self.conn)
        except ErroAtualizacao as e:
            raise ErroFachada(str(e)) from e
