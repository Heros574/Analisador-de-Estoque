"""Janela dedicada de detalhes de um indicador e modal da classificação ABC.

Em vez de uma tela por indicador, há **uma única janela parametrizada**
(:class:`JanelaDetalheIndicador`): cada indicador do painel fornece uma
:class:`EspecificacaoDetalhe` — título, valor consolidado, critério de cálculo
e a tabela com os registros reais que originaram o número.

O modal :class:`JanelaCategoriaABC` é usado pelo gráfico ABC (interação
independente dos indicadores) e exibe **apenas os nomes** dos produtos de uma
categoria, sem qualquer outro dado.
"""
from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QVBoxLayout,
)

from gestao_estoque import config
from gestao_estoque.repositories import giro_repo, produto_repo
from gestao_estoque.services import estoque_service
from gestao_estoque.ui import tema
from gestao_estoque.ui.contexto import Contexto
from gestao_estoque.ui.widgets import (
    TabelaOrdenavel, criar_filtro, fmt_num, fmt_pct, item,
)

# Cada célula é ``(texto, valor)``: quando ``valor`` é numérico, a coluna é
# alinhada à direita e ordenada pelo número (via ``Qt.UserRole``).
Celula = tuple[str, float | None]


@dataclass(frozen=True)
class EspecificacaoDetalhe:
    chave: str
    titulo: str
    valor: str
    unidade: str
    criterio: str
    cabecalhos: tuple[str, ...]
    linhas: list[list[Celula]]


# ---------------------------------------------------------------------------
# Montagem dos detalhes (uma implementação parametrizada por indicador)
# ---------------------------------------------------------------------------

def nome_produto(produto, codigo: str) -> str:
    """Descrição do produto; sem descrição, o código (nunca vazio)."""
    return ((produto.descricao if produto and produto.descricao else "") or str(codigo))


def _produtos(ctx: Contexto) -> dict:
    return {p.codigo: p for p in produto_repo.listar(ctx.conn, limite=100000)}


def _cabecalho_posicoes(rotulo_uso: str) -> tuple[str, ...]:
    return ("Posição", "Produtos", "Capacidade total", rotulo_uso, "Ocupação")


def especificacao(ctx: Contexto, chave: str, ind=None) -> EspecificacaoDetalhe:
    """Monta a especificação de detalhe do indicador ``chave``."""
    if ind is None:
        ind = estoque_service.indicadores_dashboard(ctx.conn)

    if chave == "produtos":
        produtos = estoque_service.produtos_que_entram_nas_contas(ctx.conn)
        linhas = [[
            (p.codigo, None),
            (p.descricao or "(sem descrição)", None),
            (p.unidade or "", None),
            (fmt_num(p.estoque, 2), p.estoque),
            (fmt_num(p.disponivel, 2), p.disponivel),
        ] for p in produtos]
        return EspecificacaoDetalhe(
            chave, "Produtos cadastrados", fmt_num(ind.total_produtos), "produtos",
            "Total de produtos que entram nas contas do estoque (tabela "
            "'produtos'). Produtos sem saldo no galpão e sem venda registrada "
            "ficam de fora. Um registro por produto.",
            ("Código", "Descrição", "Unidade", "Estoque", "Disponível"),
            linhas,
        )

    if chave in ("ocupacao", "ocupacao_projetada"):
        projetado = chave == "ocupacao_projetada"
        cons = estoque_service.consolidar_posicoes(ctx.conn, projetado=projetado)
        linhas = []
        for c in cons:
            uso = c.uso_projetado if projetado else c.uso_total
            ocup = uso / c.capacidade_total if c.capacidade_total else 0.0
            linhas.append([
                (str(c.posicao), None),
                (fmt_num(c.n_produtos), c.n_produtos),
                (fmt_num(c.capacidade_total, 2), c.capacidade_total),
                (fmt_num(uso, 2), uso),
                (fmt_pct(ocup, 1), ocup),
            ])
        titulo = "Ocupação projetada" if projetado else "Ocupação atual"
        valor = fmt_pct(ind.ocupacao_projetada if projetado else ind.ocupacao, 1)
        return EspecificacaoDetalhe(
            chave, titulo, valor, "%",
            "Uso " + ("projetado (pedidos confirmados)" if projetado else "atual")
            + " dividido pela capacidade calculada das posições "
            "(Controle!P = capacidade + norma×3, na unidade de cada produto), "
            "somando todas as posições. NÃO é a ocupação física em paletes.",
            _cabecalho_posicoes("Uso projetado" if projetado else "Uso atual"),
            linhas,
        )

    if chave in ("pallets_ocupados", "ocupacao_fisica", "pallets_disponiveis"):
        cons = estoque_service.consolidar_posicoes(ctx.conn)
        linhas = []
        for c in cons:
            if c.pallets_uso <= 0:
                continue
            linhas.append([
                (str(c.posicao), None),
                (fmt_num(c.n_produtos), c.n_produtos),
                (fmt_num(c.pallets_uso, 2), c.pallets_uso),
                (fmt_num(c.capacidade_total, 2), c.capacidade_total),
                (fmt_pct(c.ocupacao, 1), c.ocupacao),
            ])
        cap_fis = float(config.CAPACIDADE_FISICA_PALLETS)
        composicao = (
            f"Capacidade física do armazém: {fmt_num(config.CAPACIDADE_PISO_PALLETS)} "
            f"no piso + {fmt_num(config.CAPACIDADE_GONDOLAS_PALLETS)} nas gôndolas "
            f"= {fmt_num(cap_fis)} paletes."
        )
        if chave == "pallets_disponiveis":
            titulo = "Pallets disponíveis"
            valor = fmt_num(ind.paletes_disponiveis, 2)
            criterio = (composicao + " Disponível = capacidade física − paletes "
                        "ocupados (Σ Controle!O), nunca negativo.")
        elif chave == "ocupacao_fisica":
            titulo = "Ocupação física"
            valor = fmt_pct(ind.ocupacao_fisica, 1)
            criterio = (composicao + " Ocupação física = paletes ocupados ÷ "
                        "capacidade física.")
        else:
            titulo = "Paletes ocupados"
            valor = fmt_num(ind.paletes_ocupados, 2)
            criterio = ("Soma dos paletes ocupados por posição (Σ Controle!O, "
                        "'Pallets').")
        return EspecificacaoDetalhe(
            chave, titulo, valor, "paletes", criterio,
            ("Posição", "Produtos", "Pallets em uso", "Capacidade total (un.)",
             "Ocupação das posições"),
            linhas,
        )

    if chave == "venda":
        giros = sorted(giro_repo.mapa(ctx.conn).values(),
                       key=lambda g: g.venda_media_mes, reverse=True)
        produtos = _produtos(ctx)
        linhas = []
        for g in giros:
            p = produtos.get(g.codigo)
            linhas.append([
                (g.codigo, None),
                ((p.descricao if p else "") or "(sem descrição)", None),
                (fmt_num(g.venda_media_mes, 2), g.venda_media_mes),
                (fmt_num(g.dias_estoque, 1), g.dias_estoque),
            ])
        return EspecificacaoDetalhe(
            chave, "Venda média por mês", fmt_num(ind.total_venda_mes, 2),
            "un./mês",
            "Somatório da venda média mensal de todos os produtos com giro "
            "(aba 'Giro').",
            ("Código", "Descrição", "Venda média/mês", "Dias estoque (Giro)"),
            linhas,
        )

    if chave in ("mais_vendido", "menos_vendido"):
        maior = chave == "mais_vendido"
        giros = sorted(giro_repo.mapa(ctx.conn).values(),
                       key=lambda g: g.venda_media_mes, reverse=maior)
        produtos = _produtos(ctx)
        linhas = []
        for g in giros:
            p = produtos.get(g.codigo)
            linhas.append([
                (g.codigo, None),
                ((p.descricao if p else "") or "(sem descrição)", None),
                (fmt_num(g.venda_media_mes, 2), g.venda_media_mes),
                (fmt_num(g.dias_estoque, 1), g.dias_estoque),
            ])
        titulo = ("Mais vendido (média/mês)" if maior
                  else "Menos vendido (média/mês)")
        valor = (nome_produto(produtos.get(giros[0].codigo), giros[0].codigo)
                 if giros else "—")
        ordem = "maior para o menor" if maior else "menor para o maior"
        criterio = (
            f"Produtos com giro (aba 'Giro') ordenados pela venda média mensal da "
            f"{ordem}; o valor acima é o produto do topo dessa ordem."
        )
        return EspecificacaoDetalhe(
            chave, titulo, valor, "", criterio,
            ("Código", "Descrição", "Venda média/mês", "Dias estoque (Giro)"),
            linhas,
        )

    if chave == "excedente":
        linhas_repo = estoque_service.calcular_reposicao(ctx.conn, incluir_sem_saldo=False)
        sel = [l for l in linhas_repo if l.estoque_acima_demanda > 0]
        sel.sort(key=lambda l: l.estoque_acima_demanda, reverse=True)
        linhas = [[
            (l.codigo, None),
            (l.descricao or "(sem descrição)", None),
            (fmt_num(l.estoque, 2), l.estoque),
            (fmt_num(l.estoque_virtual, 2), l.estoque_virtual),
            (fmt_num(l.estoque_seguranca, 2), l.estoque_seguranca),
            (fmt_num(l.estoque_acima_demanda, 2), l.estoque_acima_demanda),
        ] for l in sel]
        return EspecificacaoDetalhe(
            chave, "Estoque excedente", fmt_num(ind.com_excedente_demanda),
            "produtos",
            "Produtos cujo estoque virtual (disponível) ultrapassa a demanda de "
            "cobertura — o estoque de segurança (dias de estoque × giro diário). "
            "Sobra = MAX(disponível − estoque de segurança, 0).",
            ("Código", "Descrição", "Estoque", "Disponível",
             "Est. segurança (demanda)", "Sobra"),
            linhas,
        )

    if chave == "itens_deficit":
        linhas_repo = [l for l in estoque_service.calcular_reposicao(ctx.conn)
                       if not l.fora_das_contas and l.deficit_pallet > 0
                       and l.estoque_virtual >= 0]
        linhas_repo.sort(key=lambda l: l.deficit_pallet, reverse=True)
        linhas = [[
            (l.codigo, None),
            (l.descricao or "(sem descrição)", None),
            (l.classificacao or "", None),
            (fmt_num(l.estoque, 2), l.estoque),
            (fmt_num(l.estoque_virtual, 2), l.estoque_virtual),
            (fmt_num(l.estoque_seguranca, 2), l.estoque_seguranca),
            (fmt_num(l.deficit_pallet, 2), l.deficit_pallet),
            (fmt_num(l.sugestao_pallet, 2), l.sugestao_pallet),
        ] for l in linhas_repo]
        return EspecificacaoDetalhe(
            chave, "Itens com déficit", fmt_num(len(linhas)), "itens",
            "Produtos com estoque de segurança acima do disponível, ou seja, "
            "com déficit de paletes maior que zero, e disponibilidade (estoque "
            "virtual) maior ou igual a zero, conforme a aba 'Controle de "
            "Reposição'. Itens com disponibilidade negativa são contados no "
            "indicador 'Disponibilidade negativa'.",
            ("Código", "Descrição", "Classe", "Estoque", "Disponível",
             "Est. segurança", "Déficit (pallet)", "Sugestão (pallet)"),
            linhas,
        )

    if chave == "volumes_compra":
        linhas_repo = [l for l in estoque_service.calcular_reposicao(ctx.conn)
                       if not l.fora_das_contas and l.sugestao_volumes > 0]
        linhas_repo.sort(key=lambda l: l.sugestao_volumes, reverse=True)
        linhas = [[
            (l.codigo, None),
            (l.descricao or "(sem descrição)", None),
            (l.classificacao or "", None),
            (fmt_num(l.sugestao_pallet, 2), l.sugestao_pallet),
            (fmt_num(l.sugestao_volumes, 2), l.sugestao_volumes),
        ] for l in linhas_repo]
        total = sum(l.sugestao_volumes for l in linhas_repo)
        return EspecificacaoDetalhe(
            chave, "Compra recomendada", fmt_num(total), "un",
            "Soma dos volumes de reposição sugeridos (em unidades), conforme "
            "a aba 'Controle de Reposição'.",
            ("Código", "Descrição", "Classe", "Sugestão (pallet)",
             "Sugestão (vol)"),
            linhas,
        )

    if chave == "negativa":
        linhas_repo = estoque_service.calcular_reposicao(ctx.conn, incluir_sem_saldo=False)
        sel = [l for l in linhas_repo if l.estoque_virtual < 0]
        sel.sort(key=lambda l: l.estoque_virtual)
        linhas = [[
            (l.codigo, None),
            (l.descricao or "(sem descrição)", None),
            (fmt_num(l.estoque_virtual, 2), l.estoque_virtual),
            (fmt_num(l.estoque, 2), l.estoque),
        ] for l in sel]
        return EspecificacaoDetalhe(
            chave, "Disponibilidade negativa", fmt_num(ind.disponibilidade_negativa),
            "produtos",
            "Produtos com estoque virtual (disponível) abaixo de zero: a demanda "
            "supera o disponível.",
            ("Código", "Descrição", "Disponível", "Estoque"),
            linhas,
        )

    raise KeyError(f"Indicador sem detalhe: {chave}")


# ---------------------------------------------------------------------------
# Janela de detalhe (parametrizada)
# ---------------------------------------------------------------------------

class JanelaDetalheIndicador(QDialog):
    """Janela separada (não modal) com os registros que compõem um indicador."""

    def __init__(self, espec: EspecificacaoDetalhe, parent=None):
        super().__init__(parent)
        self.especificacao = espec
        self.setWindowTitle(f"Detalhe — {espec.titulo}")
        self.setModal(False)
        self.resize(760, 520)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)

        titulo = QLabel(espec.titulo)
        titulo.setObjectName("TituloCartao")
        lay.addWidget(titulo)

        # Valor consolidado + unidade.
        linha_valor = QHBoxLayout()
        linha_valor.setSpacing(6)
        self.valor = QLabel(espec.valor)
        self.valor.setObjectName("IndicadorValor")
        self.valor.setStyleSheet(f"color: {tema.MARCA};")
        linha_valor.addWidget(self.valor, 0, Qt.AlignBottom)
        self.unidade = QLabel(espec.unidade)
        self.unidade.setObjectName("IndicadorUnidade")
        linha_valor.addWidget(self.unidade, 0, Qt.AlignBottom)
        linha_valor.addStretch(1)
        self.total = QLabel(f"{len(espec.linhas)} registro(s)")
        self.total.setObjectName("SubtituloCartao")
        linha_valor.addWidget(self.total, 0, Qt.AlignBottom)
        lay.addLayout(linha_valor)

        criterio = QLabel(espec.criterio)
        criterio.setObjectName("SubtituloCartao")
        criterio.setWordWrap(True)
        lay.addWidget(criterio)

        # Tabela + filtro reutilizados dos componentes existentes.
        self.tabela = TabelaOrdenavel(list(espec.cabecalhos))
        self.filtro = criar_filtro(self.tabela, "Pesquisar nos registros…")
        lay.addWidget(self.filtro)

        self.vazio = QLabel("Nenhum registro para este indicador.")
        self.vazio.setObjectName("SubtituloCartao")
        self.vazio.setAlignment(Qt.AlignCenter)
        self.vazio.setVisible(not espec.linhas)
        lay.addWidget(self.vazio)

        self.tabela.setVisible(bool(espec.linhas))
        lay.addWidget(self.tabela, 1)

        self._preencher(espec.linhas)

        botoes = QDialogButtonBox(QDialogButtonBox.Close)
        botoes.setCenterButtons(True)
        botoes.rejected.connect(self.close)
        lay.addWidget(botoes)

    def _preencher(self, linhas: list[list[Celula]]) -> None:
        dados = []
        for linha in linhas:
            celulas = []
            for col, (texto, numero) in enumerate(linha):
                celulas.append(item(
                    texto, numero=numero,
                    alinhar_direita=numero is not None,
                    negrito=col == 0 and numero is None,
                ))
            dados.append(celulas)
        self.tabela.preencher(dados)


# ---------------------------------------------------------------------------
# Modal da classificação ABC (apenas nomes)
# ---------------------------------------------------------------------------

class JanelaCategoriaABC(QDialog):
    """Modal interno: somente os nomes dos produtos de uma categoria ABC."""

    def __init__(self, categoria: str, nomes: list[str], parent=None):
        super().__init__(parent)
        self.categoria = categoria
        self.nomes = nomes
        self.setWindowTitle(f"Classificação ABC — Categoria {categoria}")
        self.setModal(True)
        self.resize(520, 460)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)

        titulo = QLabel(f"Produtos da categoria {categoria}")
        titulo.setObjectName("TituloCartao")
        lay.addWidget(titulo)
        sub = QLabel(f"{len(nomes)} produto(s)")
        sub.setObjectName("SubtituloCartao")
        lay.addWidget(sub)

        tabela = TabelaOrdenavel(("Produto",))
        tabela.setVisible(bool(nomes))
        tabela.preencher([[item(nome)] for nome in nomes])
        lay.addWidget(tabela, 1)

        if not nomes:
            vazio = QLabel("Nenhum produto nesta categoria.")
            vazio.setObjectName("SubtituloCartao")
            vazio.setAlignment(Qt.AlignCenter)
            lay.addWidget(vazio)

        botoes = QDialogButtonBox(QDialogButtonBox.Close)
        botoes.setCenterButtons(True)
        botoes.rejected.connect(self.reject)
        lay.addWidget(botoes)
        self.tabela = tabela
