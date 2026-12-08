"""Smoke test da API web opcional; skip quando FastAPI não está instalado."""

from __future__ import annotations

import pytest

from gestao_estoque import versao

pytest.importorskip("fastapi")

from gestao_estoque.api.web.main import app, root  # noqa: E402


def test_app_web_usa_versao_canonica():
    assert app.version == versao.VERSAO
    assert root()["versao"] == versao.VERSAO
