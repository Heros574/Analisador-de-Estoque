"""Testes unitários das regras de negócio extraídas da planilha."""
import math

from gestao_estoque import config
from gestao_estoque.domain import rules as R


def test_norma_palete_laco_vezes_altura():
    # Controle!J = H * I
    assert R.norma_palete(13, 3) == 39          # produto 28032
    assert R.norma_palete(34, 4) == 136         # produto 38210
    assert R.norma_palete(0, 0) == 0


def test_norma_transferencia_precedencia_personalizada():
    # Se usar personalizada == True, ela tem precedência sobre a padrão.
    assert R.norma_transferencia_usada(True, 161, 253) == 161
    assert R.norma_transferencia_usada(False, 161, 253) == 253
    # Personalizada nula ao ser usada -> 0
    assert R.norma_transferencia_usada(True, None, 253) == 0


def test_fora_das_contas_somente_sem_saldo_e_sem_venda():
    # Estoque vazio (sem_saldo) e sem venda => fora das contas.
    assert R.fora_das_contas(True, 0, 0) is True
    assert R.fora_das_contas(True, None, None) is True
    # Estoque vazio, mas com venda => continua contando (alimenta a reposição).
    assert R.fora_das_contas(True, 3, 0) is False
    assert R.fora_das_contas(True, 0, 2.5) is False
    # Estoque preenchido (inclusive zero explícito) => sempre conta.
    assert R.fora_das_contas(False, 0, 0) is False
    assert R.fora_das_contas(False, 0, 0) is False


def test_estoque_seguranca():
    # Controle!T = Dias de estoque * Estoque/dia
    assert R.estoque_seguranca(20, 165.8) == 20 * 165.8
    assert R.estoque_seguranca(None, 10) == 0


def test_dias_estoque_giro():
    # Venda média/mês = 4974; estoque/dia = 4974/30
    assert R.giro_diario(4974) == 4974 / 30
    assert R.giro_diario(0) == 0


def test_classificacao_abc():
    assert R.classificacao_abc(0.10) == "A"
    assert R.classificacao_abc(0.49) == "A"
    assert R.classificacao_abc(0.50) == "B"
    assert R.classificacao_abc(0.79) == "B"
    assert R.classificacao_abc(0.80) == "C"
    assert R.classificacao_abc(0.99) == "C"


def test_estoque_excedente_e_pallets():
    # L = max(K-G,0)
    assert R.estoque_excedente(39, 30) == 9
    assert R.estoque_excedente(10, 30) == 0
    # M = L/J ; N = ROUNDUP(M)
    assert math.isclose(R.pallets_excedente(39, 30, 136), 9 / 136)
    assert R.pallets_excedente_arredondado(39, 30, 136) == 1
    # O (pallets): K/G > 1 -> 1 + K/J
    assert math.isclose(R.pallets_n0(39, 30, 136), 1 + 39 / 136)


def test_capacidade_total_posicao():
    # P = G + J*3
    assert R.capacidade_total_posicao(10, 39) == 10 + 39 * 3
    assert R.capacidade_total_posicao(30, 136) == 30 + 136 * 3


def test_estoque_acima_demanda():
    # Sobra sobre a demanda de cobertura = MAX(V - T, 0); complementa o déficit.
    assert R.estoque_acima_demanda(100, 40) == 60
    assert R.estoque_acima_demanda(40, 100) == 0
    assert R.estoque_acima_demanda(40, 40) == 0
    # Sem demanda configurada (T=0), qualquer estoque positivo é sobra.
    assert R.estoque_acima_demanda(5, 0) == 5
    assert R.estoque_acima_demanda(0, 0) == 0
    # Estoque virtual negativo nunca é sobra.
    assert R.estoque_acima_demanda(-5, 0) == 0
    assert R.estoque_acima_demanda(None, None) == 0


def test_overloading():
    # Nível 0 -> excesso sobre capacidade
    assert R.overloading(0, 24, 30, 720) == 6
    assert R.overloading(0, 30, 24, 100) == 0
    # Nível != 0 -> excesso sobre a norma p/ palete
    assert R.overloading(2, 30, 50, 20) == 30
    assert R.overloading(1, 30, 15, 20) == 0


def test_deficit_e_sugestao_pallet():
    # U = max(T-V,0)/norma
    assert math.isclose(R.estoque_deficitario_pallet(100, 40, 20), 3.0)
    assert R.estoque_deficitario_pallet(40, 100, 20) == 0
    assert R.estoque_deficitario_pallet(100, 40, 0) == 0  # norma inválida

    # U >= 0.5 -> ROUNDUP(U)
    assert R.sugestao_pallet(2.3, "C", 10, 100, 40) == 3
    # classe A, norma_palete > estoque_seg -> U
    assert R.sugestao_pallet(0.4, "A", 30, 20, 10) == 0.4
    # classe A, norma_palete <= estoque_seg -> 0
    assert R.sugestao_pallet(0.4, "A", 10, 20, 10) == 0
    # disponível negativo + classe C -> U
    assert R.sugestao_pallet(0.3, "C", 10, 20, -5) == 0.3
    # disponível negativo + classe B -> 0
    assert R.sugestao_pallet(0.3, "B", 10, 20, -5) == 0
    # classe B, T < J e U>0.1 -> U
    assert R.sugestao_pallet(0.2, "B", 30, 20, 10) == 0.2
    # classe B, U<=0.1 -> 0
    assert R.sugestao_pallet(0.05, "B", 30, 20, 10) == 0


def test_projecao_volumes_cubagem():
    assert R.sugestao_volumes(2, 120) == 240
    assert R.peso_total_sugerido(240, 2.5) == 600.0
    assert R.peso_total_sugerido(240, None) == 0.0
    assert R.volume_total_sugerido(240, 0.015) == 3.6
    assert R.volume_total_sugerido(240, None) == 0.0
    assert R.volumes_pedido(1, 39) == 39
    assert R.projecao_estoque(1, 39, 100) == 139
    assert R.cubagem_pedido(1, 39, 0.0111) == round(39 * 0.0111, 2)


def test_ocupacao_posicao():
    assert R.ocupacao_posicao(50, 100) == 0.5
    assert R.ocupacao_posicao(50, 0) == 0


def test_tratamento_valores_invalidos_none():
    # None e textos são tratados como 0 (sem exceção)
    assert R.norma_palete(None, None) == 0
    assert R.estoque_excedente(None, None) == 0
    assert R.sugestao_pallet(None, "", None, None, None) == 0


def test_capacidade_fisica_armazem():
    # Capacidade física operacional: piso 90 + gôndolas 558 = 648 paletes.
    assert config.CAPACIDADE_PISO_PALLETS == 90
    assert config.CAPACIDADE_GONDOLAS_PALLETS == 558
    assert config.CAPACIDADE_FISICA_PALLETS == 648
    assert (config.CAPACIDADE_PISO_PALLETS + config.CAPACIDADE_GONDOLAS_PALLETS
            == config.CAPACIDADE_FISICA_PALLETS)
