"""Testes hermeticos do launcher e do runtime_launcher."""

from __future__ import annotations

import importlib.util
import os
import shutil
import sys
import zipfile
from pathlib import Path

import pytest

from gestao_estoque import config
from gestao_estoque import runtime_launcher
from gestao_estoque.atualizacao import canal

RAIZ = Path(__file__).resolve().parents[1]


def _carregar_iniciar_app():
    caminho = RAIZ / "scripts" / "iniciar_app.py"
    spec = importlib.util.spec_from_file_location("iniciar_app_mod", caminho)
    assert spec and spec.loader
    modulo = importlib.util.module_from_spec(spec)
    # Garante que a raiz do repo esteja no sys.path (como o script faz).
    for p in (str(RAIZ), str(RAIZ / "src")):
        if p not in sys.path:
            sys.path.insert(0, p)
    spec.loader.exec_module(modulo)
    return modulo


def test_origem_atualizacao_respeita_env(monkeypatch):
    url = "https://example.com/custom/manifest.json"
    monkeypatch.setenv("ESTOQUE_ATUALIZACAO_URL", url)
    assert runtime_launcher.origem_atualizacao() == url

    monkeypatch.delenv("ESTOQUE_ATUALIZACAO_URL", raising=False)
    assert runtime_launcher.origem_atualizacao() == config.ATUALIZACAO_URL_PADRAO


def test_aplicar_env_igual_config(monkeypatch):
    for chave in config.AMBIENTE_QT:
        monkeypatch.delenv(chave, raising=False)

    config.aplicar_ambiente_qt()
    esperado = {k: os.environ[k] for k in config.AMBIENTE_QT}

    for chave in config.AMBIENTE_QT:
        monkeypatch.delenv(chave, raising=False)

    runtime_launcher.aplicar_env()
    obtido = {k: os.environ[k] for k in config.AMBIENTE_QT}

    assert obtido == esperado


def test_resolver_url_absoluta():
    resultado = canal.resolver_url(
        "https://host/release/manifest.json",
        "GestaoEstoque-Setup-1.1.0.exe",
    )
    assert resultado == "https://host/release/GestaoEstoque-Setup-1.1.0.exe"


def test_atualizar_local_rollback(monkeypatch, tmp_path):
    mod = _carregar_iniciar_app()

    raiz = tmp_path
    app_dir = raiz / "dist" / "GestaoEstoque"
    app_dir.mkdir(parents=True)
    (app_dir / "GestaoEstoque.exe").write_bytes(b"old-binary")

    src_dir = raiz / "src" / "gestao_estoque"
    src_dir.mkdir(parents=True)
    versao_path = src_dir / "versao.py"
    versao_path.write_text('VERSAO = "1.0.0"\n', encoding="utf-8")

    monkeypatch.setattr(mod, "_raiz", lambda: raiz)

    monkeypatch.setattr(
        mod,
        "ler_status_atualizacao",
        lambda: {"ok": True, "mais_nova": True, "versao_remota": "1.1.0"},
    )

    class _Manifesto:
        url = "http://example.com/pkg.zip"
        sha256 = "0" * 64

    monkeypatch.setattr(mod.canal, "ler_manifesto", lambda *a, **k: _Manifesto())

    def fake_baixar(url, destino, sha, **kw):
        destino = Path(destino)
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(b"zip-bytes")
        return destino

    monkeypatch.setattr(mod.canal, "baixar", fake_baixar)

    def fake_extrair(zip_path, staging, exe_nome):
        staging = Path(staging)
        if staging.exists():
            shutil.rmtree(staging)
        staging.mkdir(parents=True)
        (staging / exe_nome).write_bytes(b"new-binary")
        return staging

    monkeypatch.setattr(mod.instalador, "extrair_pacote", fake_extrair)

    def falhar_versao(nova_versao):
        raise RuntimeError("falha-forçada")

    monkeypatch.setattr(mod, "_atualizar_versao_py", falhar_versao)
    monkeypatch.setattr(mod, "iniciar_app", lambda *a, **k: None)

    rc = mod._atualizar_local([])

    assert rc == 1
    assert app_dir.exists()
    assert (app_dir / "GestaoEstoque.exe").read_bytes() == b"old-binary"
    old_dir = raiz / "dist" / "GestaoEstoque.old"
    assert not old_dir.exists()
    assert versao_path.read_text(encoding="utf-8") == 'VERSAO = "1.0.0"\n'


def test_atualizar_local_sucesso_com_pasta_de_topo(monkeypatch, tmp_path):
    """Zip real com pasta de topo ``GestaoEstoque/`` deve atualizar sem rollback."""
    mod = _carregar_iniciar_app()

    raiz = tmp_path
    app_dir = raiz / "dist" / "GestaoEstoque"
    app_dir.mkdir(parents=True)
    (app_dir / "GestaoEstoque.exe").write_bytes(b"old-binary")

    src_dir = raiz / "src" / "gestao_estoque"
    src_dir.mkdir(parents=True)
    versao_path = src_dir / "versao.py"
    versao_path.write_text('VERSAO = "1.0.0"\n', encoding="utf-8")

    # Zip real no mesmo formato gerado por publicar_release.py.
    zip_origem = tmp_path / "pacote-origem.zip"
    with zipfile.ZipFile(zip_origem, "w") as zf:
        zf.writestr("GestaoEstoque/GestaoEstoque.exe", b"new-binary")

    monkeypatch.setattr(mod, "_raiz", lambda: raiz)

    monkeypatch.setattr(
        mod,
        "ler_status_atualizacao",
        lambda: {"ok": True, "mais_nova": True, "versao_remota": "1.1.0"},
    )

    class _Manifesto:
        url = "http://example.com/pkg.zip"
        sha256 = "0" * 64

    monkeypatch.setattr(mod.canal, "ler_manifesto", lambda *a, **k: _Manifesto())

    def fake_baixar(url, destino, sha, **kw):
        destino = Path(destino)
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(zip_origem, destino)
        return destino

    monkeypatch.setattr(mod.canal, "baixar", fake_baixar)

    chamadas = []

    def fake_iniciar(exe, extras=None, **kw):
        chamadas.append((Path(exe), list(extras or [])))

    monkeypatch.setattr(mod, "iniciar_app", fake_iniciar)

    rc = mod._atualizar_local([])

    assert rc == 0
    assert (app_dir / "GestaoEstoque.exe").read_bytes() == b"new-binary"
    assert versao_path.read_text(encoding="utf-8") == 'VERSAO = "1.1.0"\n'
    assert not (raiz / "dist" / "GestaoEstoque.old").exists()
    assert not (raiz / "dist" / ".pacote-1.1.0.zip").exists()
    assert not (raiz / "dist" / ".staging-1.1.0").exists()
    assert chamadas and chamadas[0][0] == app_dir / "GestaoEstoque.exe"
