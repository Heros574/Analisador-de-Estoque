"""Testes do carregamento opcional do arquivo .env (config.carregar_env)."""
from __future__ import annotations

import os

from gestao_estoque import config


def test_leitor_simples_nao_sobrescreve_ambiente(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text(
        "# comentário\n"
        "\n"
        "ESTOQUE_TESTE_A=valor_a\n"
        'ESTOQUE_TESTE_B="com aspas"\n'
        "export ESTOQUE_TESTE_C=exportado\n"
        "ESTOQUE_TESTE_JA_DEFINIDA=do_arquivo\n"
        "linha_invalida_sem_igual\n",
        encoding="utf-8",
    )
    for chave in ("ESTOQUE_TESTE_A", "ESTOQUE_TESTE_B", "ESTOQUE_TESTE_C"):
        monkeypatch.delenv(chave, raising=False)
    monkeypatch.setenv("ESTOQUE_TESTE_JA_DEFINIDA", "do_sistema")

    config._ler_env_simples(env)

    assert os.environ["ESTOQUE_TESTE_A"] == "valor_a"
    assert os.environ["ESTOQUE_TESTE_B"] == "com aspas"
    assert os.environ["ESTOQUE_TESTE_C"] == "exportado"
    assert os.environ["ESTOQUE_TESTE_JA_DEFINIDA"] == "do_sistema"
    for chave in ("ESTOQUE_TESTE_A", "ESTOQUE_TESTE_B", "ESTOQUE_TESTE_C"):
        monkeypatch.delenv(chave, raising=False)


def test_carregar_env_usa_caminho_explicito(tmp_path, monkeypatch):
    env = tmp_path / "custom.env"
    env.write_text("ESTOQUE_TESTE_EXPLICITO=ok\n", encoding="utf-8")
    monkeypatch.setenv("ESTOQUE_ENV_FILE", str(env))
    monkeypatch.delenv("ESTOQUE_TESTE_EXPLICITO", raising=False)

    assert config.carregar_env() == env
    assert os.environ["ESTOQUE_TESTE_EXPLICITO"] == "ok"
    monkeypatch.delenv("ESTOQUE_TESTE_EXPLICITO", raising=False)


def test_carregar_env_ausente_retorna_none(tmp_path, monkeypatch):
    monkeypatch.setenv("ESTOQUE_ENV_FILE", str(tmp_path / "nao_existe.env"))
    assert config.carregar_env() is None


def test_testes_continuam_isolados_do_banco_real():
    # conftest define o banco temporário antes do .env ser lido: o .env não vence.
    assert "estoque_test_" in str(config.DB_PATH)
