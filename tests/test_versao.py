"""Testes da versão canônica, dos metadados de build e do ambiente do Qt.

Objetivo: garantir que a versão do aplicativo tenha uma única fonte
(``src/gestao_estoque/versao.py``) e que instalador/executável/manifesto leiam
dela, além de conferir que o ``GestaoEstoque.exe`` aplica as variáveis de
ambiente do ``INICIAR_WINDOWS.bat`` quando aberto fora do .bat.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from gestao_estoque import config
from gestao_estoque import versao as versao_app

RAIZ = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------
# 1) Fonte única da versão
# ---------------------------------------------------------------------------


def test_versao_canonica_alimenta_config():
    assert versao_app.VERSAO == config.APP_VERSAO
    assert re.fullmatch(r"\d+\.\d+\.\d+", versao_app.VERSAO)


def test_partes_e_partes_quatro():
    assert versao_app.partes("1.2.3") == (1, 2, 3)
    assert versao_app.partes("v1.2.3") == (1, 2, 3)
    assert versao_app.partes_quatro("1.2.3") == (1, 2, 3, 0)
    assert versao_app.partes_quatro() == versao_app.partes() + (0,)

    with pytest.raises(ValueError):
        versao_app.normalizar("abc")
    with pytest.raises(ValueError):
        versao_app.normalizar("1.2")


def test_texto_version_info_deriva_da_versao():
    texto = versao_app.texto_version_info("2.5.7")
    assert f"filevers={(2, 5, 7, 0)}" in texto
    assert f"prodvers={(2, 5, 7, 0)}" in texto
    assert 'StringStruct("FileVersion", "2.5.7")' in texto
    assert 'StringStruct("ProductVersion", "2.5.7")' in texto
    assert "VSVersionInfo(" in texto


def test_version_info_do_repo_esta_sincronizado():
    texto = (RAIZ / "installer" / "version_info.txt").read_text(encoding="utf-8")
    tupla = versao_app.partes_quatro()
    assert f"filevers={tupla}" in texto
    assert f"prodvers={tupla}" in texto
    assert f'StringStruct("FileVersion", "{versao_app.VERSAO}")' in texto


def test_metadados_secundarios_seguem_versao_canonica():
    pyproject = (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    achado = re.search(r'(?m)^version\s*=\s*"([^"]+)"', pyproject)
    assert achado and achado.group(1) == versao_app.VERSAO

    pkg = json.loads((RAIZ / "frontend" / "package.json").read_text(encoding="utf-8"))
    assert pkg["version"] == versao_app.VERSAO

    lock = json.loads((RAIZ / "frontend" / "package-lock.json").read_text(encoding="utf-8"))
    assert lock["version"] == versao_app.VERSAO
    assert lock["packages"][""]["version"] == versao_app.VERSAO


def test_nsi_default_version_esta_sincronizado():
    """O default de APP_VERSION no .nsi (build manual) segue a versão canônica."""
    texto = (RAIZ / "installer" / "GestaoEstoque.nsi").read_text(encoding="utf-8")
    achados = re.findall(r'!define\s+APP_VERSION\s+"([^"]+)"', texto)
    assert len(achados) == 1, (
        "installer/GestaoEstoque.nsi deve definir APP_VERSION uma vez"
    )
    assert achados[0] == versao_app.VERSAO


def test_gerar_version_info_grava_num_caminho_configuravel(tmp_path: Path):
    script = RAIZ / "scripts" / "gerar_version_info.py"
    saida = tmp_path / "sub" / "version_info.txt"
    proc = subprocess.run(
        [sys.executable, str(script), "--saida", str(saida)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=str(RAIZ),
    )
    assert proc.returncode == 0, proc.stderr
    assert saida.is_file()

    texto = saida.read_text(encoding="utf-8")
    assert f"filevers={versao_app.partes_quatro()}" in texto
    assert f'StringStruct("FileVersion", "{versao_app.VERSAO}")' in texto
    # Nada além do arquivo pedido é criado fora do repo.
    assert not (RAIZ / "version_info.txt").exists()


# ---------------------------------------------------------------------------
# 2) Manifesto de publicação (zip + instalador)
# ---------------------------------------------------------------------------


def _carregar_publicar_release():
    caminho = RAIZ / "scripts" / "publicar_release.py"
    spec = importlib.util.spec_from_file_location("publicar_release_mod", caminho)
    assert spec and spec.loader
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_publicar_release_usa_versao_canonica():
    modulo = _carregar_publicar_release()
    assert modulo.versao_canonica() == versao_app.VERSAO


def test_publicar_release_inclui_instalador_no_manifesto(tmp_path: Path):
    modulo = _carregar_publicar_release()
    dist = tmp_path / "dist" / "GestaoEstoque"
    dist.mkdir(parents=True)
    (dist / "GestaoEstoque.exe").write_bytes(b"exe-simulado")
    setup = tmp_path / "setup-original.exe"
    setup.write_bytes(b"setup-simulado")

    saida = tmp_path / "release"
    _, manifesto_path = modulo.empacotar(
        dist, saida, "9.9.9", notas="teste", instalador=setup
    )

    manifesto = json.loads(manifesto_path.read_text(encoding="utf-8"))
    for campo in (
        "versao",
        "url",
        "sha256",
        "notas",
        "minima_obrigatoria",
        "publicado_em",
    ):
        assert campo in manifesto  # campos antigos preservados
    assert manifesto["instalador_url"] == "GestaoEstoque-Setup-9.9.9.exe"
    assert len(manifesto["instalador_sha256"]) == 64
    copiado = saida / manifesto["instalador_url"]
    assert copiado.read_bytes() == b"setup-simulado"
    assert (saida / "GestaoEstoque-9.9.9.zip").is_file()


def test_publicar_release_sem_instalador_mantem_formato_antigo(tmp_path: Path):
    modulo = _carregar_publicar_release()
    dist = tmp_path / "dist" / "GestaoEstoque"
    dist.mkdir(parents=True)
    (dist / "GestaoEstoque.exe").write_bytes(b"exe")

    _, manifesto_path = modulo.empacotar(dist, tmp_path / "release", "9.9.9")
    manifesto = json.loads(manifesto_path.read_text(encoding="utf-8"))
    assert "instalador_url" not in manifesto
    assert "instalador_sha256" not in manifesto


def test_atualizar_instalador_dry_run_usa_origem_do_runtime(monkeypatch, capsys):
    """O bootstrap do instalador respeita ESTOQUE_ATUALIZACAO_URL."""
    caminho = RAIZ / "scripts" / "atualizar_instalador.py"
    spec = importlib.util.spec_from_file_location("atualizar_instalador_mod", caminho)
    assert spec and spec.loader
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)

    url = "https://example.com/custom/manifest.json"
    monkeypatch.setenv("ESTOQUE_ATUALIZACAO_URL", url)
    monkeypatch.setattr(sys, "argv", [str(caminho), "--dry-run"])

    origens = []

    def fake_manifesto(origem, timeout=10.0):
        origens.append(origem)
        return {"versao": versao_app.VERSAO}, None

    monkeypatch.setattr(modulo, "_ler_manifesto_bruto", fake_manifesto)

    assert modulo.main() == 0
    assert origens == [url]
    assert "versao local:" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# 3) Variáveis de ambiente do Qt (equivalentes ao INICIAR_WINDOWS.bat)
# ---------------------------------------------------------------------------


def test_aplicar_ambiente_qt_preenche_padroes(monkeypatch):
    monkeypatch.delenv("ESTOQUE_SEM_GPU", raising=False)
    for chave in config.AMBIENTE_QT:
        monkeypatch.delenv(chave, raising=False)

    config.aplicar_ambiente_qt()

    assert os.environ["PYTHONUTF8"] == "1"
    assert os.environ["QSG_RHI_BACKEND"] == "d3d11"
    flags = os.environ["QTWEBENGINE_CHROMIUM_FLAGS"]
    for flag in (
        "--use-gl=angle",
        "--use-angle=d3d11",
        "--enable-gpu-rasterization",
        "--num-raster-threads=4",
        "--disable-background-networking",
    ):
        assert flag in flags


def test_aplicar_ambiente_qt_fallback_sem_gpu(monkeypatch):
    monkeypatch.setenv("ESTOQUE_SEM_GPU", "1")
    for chave in config.AMBIENTE_QT:
        monkeypatch.delenv(chave, raising=False)

    config.aplicar_ambiente_qt()

    flags = os.environ["QTWEBENGINE_CHROMIUM_FLAGS"]
    assert "--disable-gpu" in flags
    assert "--disable-gpu-compositing" in flags


def test_aplicar_ambiente_qt_respeita_override(monkeypatch):
    monkeypatch.setenv("QSG_RHI_BACKEND", "opengl")
    monkeypatch.setenv("QTWEBENGINE_CHROMIUM_FLAGS", "--meu-flag")

    config.aplicar_ambiente_qt()

    assert os.environ["QSG_RHI_BACKEND"] == "opengl"
    assert os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] == "--meu-flag"


def test_main_aplica_ambiente_antes_de_importar_qt():
    texto = (RAIZ / "src" / "gestao_estoque" / "main.py").read_text(encoding="utf-8")
    pos_chamada = texto.index("aplicar_ambiente_qt()")
    pos_qt = texto.index("from PySide6.QtWidgets import QApplication")
    assert pos_chamada < pos_qt, (
        "main.py deve aplicar as variáveis de ambiente do Qt antes de importar PySide6"
    )
