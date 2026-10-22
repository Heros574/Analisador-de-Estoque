"""Testes de integração: cálculos de reposição conferem com a planilha Excel.

Compara os valores calculados a partir do banco SQLite (semeado com a planilha
original) com os valores que o Excel já havia calculado (valores em cache).
"""
import pytest

from gestao_estoque.services import estoque_service
from tests.conftest import ler_golden

# índices 0-based na linha do CSV de 'Controle de Reposição'
IDX = {
    "J": 9, "K": 10, "L": 11, "M": 12, "N": 13, "O": 14,
    "P": 15, "R": 17, "T": 19, "U": 20, "W": 22, "X": 23, "AA": 26, "AB": 27,
    "AO": 40,
}


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _isclose(a, b, tol=1e-6):
    if a is None or b is None:
        return False
    return abs(a - b) <= tol + 1e-6 * max(abs(a), abs(b))


@pytest.fixture(scope="module")
def golden_controle():
    linhas = ler_golden("controle_expected.csv")
    return {r[0].strip(): r for r in linhas if r and r[0].strip()}


def test_calculos_reposicao_conferem_com_excel(conexao, golden_controle):
    linhas = {l.codigo: l for l in estoque_service.calcular_reposicao(conexao)}
    comparacoes = {
        "J": lambda l: l.norma_palete,
        "L": lambda l: l.estoque_excedente,
        "M": lambda l: l.pallets_excedente if hasattr(l, "pallets_excedente")
        else _pallets_excedente(l),
        "N": lambda l: _pallets_arred(l),
        "O": lambda l: l.pallets_n0,
        "P": lambda l: l.capacidade_total_posicao,
        "R": lambda l: l.overloading,
        "T": lambda l: l.estoque_seguranca,
        "U": lambda l: l.deficit_pallet,
        "W": lambda l: l.sugestao_pallet,
        "X": lambda l: l.sugestao_volumes,
        "AA": lambda l: l.projecao_estoque,
        "AB": lambda l: l.volumes_pedido,
        "AO": lambda l: l.norma_transferencia,
    }

    conferidos = 0
    divergencias = []
    for cod, grow in golden_controle.items():
        linha = linhas.get(cod)
        if linha is None:
            continue
        for col, fn in comparacoes.items():
            esperado = _num(grow[IDX[col]])
            if esperado is None:
                continue  # Excel retornou erro (#N/A, #DIV/0!) -> ignorado
            calculado = fn(linha)
            conferidos += 1
            if not _isclose(calculado, esperado):
                divergencias.append((cod, col, calculado, esperado))
    assert conferidos > 2000, f"poucas comparações: {conferidos}"
    assert not divergencias, f"{len(divergencias)} divergências: {divergencias[:8]}"


def _pallets_excedente(l):
    from gestao_estoque.domain import rules as R
    return R.pallets_excedente(l.estoque, l.capacidade, l.norma_palete)


def _pallets_arred(l):
    from gestao_estoque.domain import rules as R
    return R.pallets_excedente_arredondado(l.estoque, l.capacidade, l.norma_palete)


def test_classificacao_abc_conferem(conexao):
    golden = {r[0].strip(): r[8].strip() for r in ler_golden("giro_expected.csv")
              if r and r[0].strip() and len(r) > 8}
    abc = estoque_service.classificacao_abc_por_produto(conexao)
    iguais = 0
    divergentes = []
    for cod, classe in golden.items():
        if not classe:
            continue
        calc = abc.get(cod, (0, 0, ""))[2]
        if calc == classe:
            iguais += 1
        else:
            divergentes.append((cod, calc, classe))
    assert iguais > 250
    # tolera eventuais empates de venda que mudam a ordem; reporta poucos
    assert len(divergentes) <= 5, divergentes


def test_consolidado_conferindo_totais(conexao):
    gold = ler_golden("consolidado_posicoes_expected.csv")
    por_posicao = {int(float(r[0])): r for r in gold if r and r[0].strip()}
    consolidado = {p.posicao: p for p in estoque_service.consolidar_posicoes(conexao)}
    conferidos = 0
    for pos, grow in por_posicao.items():
        p = consolidado.get(pos)
        if p is None:
            continue
        cap = _num(grow[1])
        uso = _num(grow[2])
        if cap is not None:
            conferidos += 1
            assert _isclose(p.capacidade_total, cap), (pos, p.capacidade_total, cap)
        if uso is not None and uso != 0:
            conferidos += 1
            assert _isclose(p.uso_total, uso), (pos, p.uso_total, uso)
    assert conferidos > 100


def test_indicadores_capacidade_fisica(conexao):
    """Capacidade física (paletes) distinta da capacidade das posições."""
    from gestao_estoque import config
    ind = estoque_service.indicadores_dashboard(conexao)
    linhas = estoque_service.calcular_reposicao(conexao)

    soma_pallets = sum(l.pallets_n0 for l in linhas)

    assert ind.paletes_capacidade_fisica == config.CAPACIDADE_FISICA_PALLETS == 648
    assert _isclose(ind.paletes_ocupados, soma_pallets)
    assert _isclose(ind.paletes_disponiveis,
                    max(648 - soma_pallets, 0.0))
    assert _isclose(ind.ocupacao_fisica, ind.paletes_ocupados / 648)

    # As duas noções de capacidade são independentes: a capacidade calculada
    # das posições (unidades) não é a capacidade física (paletes).
    assert ind.capacidade_total != ind.paletes_capacidade_fisica
    # Paletes ocupados não podem ser negativos.
    assert ind.paletes_ocupados >= 0
    assert ind.paletes_disponiveis >= 0


def test_indicador_estoque_excedente_demanda(conexao):
    """'Estoque excedente' = produtos com estoque virtual acima da demanda."""
    from gestao_estoque.domain import rules as R
    ind = estoque_service.indicadores_dashboard(conexao)
    linhas = estoque_service.calcular_reposicao(conexao)

    # Produtos fora das contas (sem saldo e sem venda) nao entram na contagem.
    esperado = sum(1 for l in linhas
                   if not l.fora_das_contas and l.estoque_acima_demanda > 0)
    assert ind.com_excedente_demanda == esperado

    for l in linhas:
        assert _isclose(
            l.estoque_acima_demanda,
            R.estoque_acima_demanda(l.estoque_virtual, l.estoque_seguranca))

    # É uma métrica distinta do excesso sobre a capacidade da posição.
    sobre_capacidade = sum(1 for l in linhas
                           if not l.fora_das_contas and l.estoque_excedente > 0)
    assert ind.com_excedente == sobre_capacidade
