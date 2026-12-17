import math
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from gestao_estoque import config
from gestao_estoque.api import formatacao as F
from gestao_estoque.api.fachada import Fachada
from gestao_estoque.database.schema import inicializar


def test_arredondamento_visual_desligado_mantem_formato_atual():
    F.configurar_arredondamento_visual(False)
    assert F.fmt_num(1.234, 2) == "1,23"
    assert F.fmt_moeda(10.999) == "R$ 11,00"
    assert F.fmt_pct(0.1234, 1) == "12,3 %"


def test_arredondamento_visual_espaco_para_cima_e_dinheiro_para_baixo():
    F.configurar_arredondamento_visual(True)
    try:
        # Espaço/quantidades: arredonda para cima para inteiro
        assert F.fmt_num(1.231, 2) == "2"
        assert F.fmt_num(12.4, 1) == "13"
        assert F.fmt_num(12.0, 2) == "12"
        assert F.fmt_num(1234.56, 2) == "1.235"
        assert F.fmt_num(1.001, 0) == "2"
        # Dinheiro: arredonda para baixo para real inteiro
        assert F.fmt_moeda(10.999) == "R$ 10,00"
        assert F.fmt_moeda(1500.89) == "R$ 1.500,00"
        assert F.fmt_moeda(10.0) == "R$ 10,00"
        # Percentual não força arredondamento visual
        assert F.fmt_pct(0.1234, 1) == "12,3 %"
    finally:
        F.configurar_arredondamento_visual(False)


def test_arredondamento_visual_casos_de_borda_precisao():
    F.configurar_arredondamento_visual(True)
    try:
        # Ruído binário clássico em inteiros exatos não sobe indevidamente
        assert F.fmt_num(0.1 + 0.2 + 0.7, 2) == "1"
        # Valores monetários altos exatos não perdem 1 real por erro de ULP
        assert F.fmt_moeda(1_234_567.00) == "R$ 1.234.567,00"
        assert F.fmt_moeda(1_234_567.89) == "R$ 1.234.567,00"
        # Negativos e normalização de -0,00
        assert F.fmt_num(-1.239, 2) == "-1"
        assert F.fmt_num(-0.001, 2) == "0"
        assert F.fmt_moeda(-0.0) == "R$ 0,00"
        # Valores não finitos não lançam exceção
        assert F.fmt_num(math.inf, 2) == "inf"
        assert F.fmt_num(math.nan, 2) == "nan"
    finally:
        F.configurar_arredondamento_visual(False)


def test_fachada_persiste_preferencia_arredondamento_visual_sqlite():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    inicializar(conn)
    try:
        fachada = Fachada(conn)
        assert fachada.obter_configuracao_visual() == {"arredondamento_visual": False}

        res = fachada.configurar_arredondamento_visual(True)
        assert res == {"arredondamento_visual": True}
        assert F.arredondamento_visual_ativo() is True

        # Nova instância sobre o mesmo banco recarrega a preferência salva
        F.configurar_arredondamento_visual(False)
        fachada2 = Fachada(conn)
        assert fachada2.obter_configuracao_visual() == {"arredondamento_visual": True}
        assert F.arredondamento_visual_ativo() is True

        fachada2.configurar_arredondamento_visual(False)
        assert F.arredondamento_visual_ativo() is False
    finally:
        F.configurar_arredondamento_visual(False)
        conn.close()


def test_fachada_persiste_preferencia_arredondamento_visual_sem_sqlite(tmp_path, monkeypatch):
    arq = tmp_path / "config_visual.json"
    monkeypatch.setattr(config, "ARQUIVO_CONFIG_VISUAL", arq)
    try:
        fachada = Fachada(None)
        assert fachada.obter_configuracao_visual() == {"arredondamento_visual": False}

        fachada.configurar_arredondamento_visual(True)
        assert arq.is_file()
        assert F.arredondamento_visual_ativo() is True

        F.configurar_arredondamento_visual(False)
        fachada2 = Fachada(None)
        assert fachada2.obter_configuracao_visual() == {"arredondamento_visual": True}
        assert F.arredondamento_visual_ativo() is True

        fachada2.configurar_arredondamento_visual(False)
        assert F.arredondamento_visual_ativo() is False
    finally:
        F.configurar_arredondamento_visual(False)
