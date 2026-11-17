"""Bootstrap do instalador NSIS: autoatualiza o Setup.exe via manifesto do GitHub.

Uso:
    python scripts/atualizar_instalador.py [--dry-run]

Em modo compilado (PyInstaller), o bootstrap fica ao lado do Setup.exe e pode
ser distribuido como ``AtualizadorSetup.exe``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlparse

# --- sys.path: raiz do repo e src ---
RAIZ_SCRIPT = Path(__file__).resolve().parents[1]
if str(RAIZ_SCRIPT) not in sys.path:
    sys.path.insert(0, str(RAIZ_SCRIPT))
if str(RAIZ_SCRIPT / "src") not in sys.path:
    sys.path.insert(0, str(RAIZ_SCRIPT / "src"))

from gestao_estoque import config  # noqa: E402
from gestao_estoque.atualizacao import canal, versao as v  # noqa: E402
from gestao_estoque.runtime_launcher import origem_atualizacao  # noqa: E402


def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def _mostrar_mensagem(titulo: str, texto: str) -> None:
    if not getattr(sys, "frozen", False):
        print(f"[{titulo}] {texto}", file=sys.stderr)
        return
    try:
        import tkinter
        from tkinter import messagebox

        root = tkinter.Tk()
        root.withdraw()
        messagebox.showinfo(titulo, texto)
        root.destroy()
    except Exception:  # noqa: BLE001
        print(f"[{titulo}] {texto}", file=sys.stderr)


def _ler_manifesto_bruto(origem: str, timeout: float = 10.0):
    try:
        fluxo, _ = canal._abrir(origem, timeout)
        with fluxo:
            bruto = fluxo.read(1024 * 1024)
        dados = json.loads(bruto.decode("utf-8-sig"))
        if not isinstance(dados, dict):
            return None, "Manifesto invalido."
        return dados, None
    except Exception as exc:  # noqa: BLE001
        return None, str(exc)


def _local_setups() -> list:
    base = _base_dir()
    return sorted(base.glob("GestaoEstoque-Setup-*.exe"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", dest="dry_run")
    args = parser.parse_args()

    origem = origem_atualizacao()
    dados, erro = _ler_manifesto_bruto(origem)
    versao_remota = None
    installer_url = None
    installer_sha = None
    if dados:
        versao_remota = dados.get("versao")
        installer_url = dados.get("instalador_url")
        installer_sha = dados.get("instalador_sha256")

    local = config.APP_VERSAO
    mais_nova = False
    if versao_remota:
        try:
            mais_nova = v.eh_mais_nova(str(versao_remota), local)
        except v.VersaoInvalida:
            mais_nova = False

    if args.dry_run:
        print(f"versao local: {local}")
        print(f"versao remota: {versao_remota}")
        print(f"mais nova: {mais_nova}")
        print(f"instalador_url: {installer_url}")
        print(f"instalador_sha256: {installer_sha}")
        print(f"setups locais: {[p.name for p in _local_setups()]}")
        return 0

    # Caso 1: ha atualizacao do instalador publicada
    hash_valido = (
        bool(installer_sha)
        and re.fullmatch(r"[0-9a-fA-F]{64}", str(installer_sha)) is not None
    )
    if mais_nova and installer_url and hash_valido:
        url_resolvida = canal.resolver_url(origem, str(installer_url))
        nome = Path(urlparse(str(url_resolvida)).path).name or "GestaoEstoque-Setup.exe"
        destino = Path(tempfile.gettempdir()) / nome
        try:
            canal.baixar(url_resolvida, destino, str(installer_sha), timeout=60)
        except Exception as exc:  # noqa: BLE001
            _mostrar_mensagem(
                "Atualizador",
                f"Falha ao baixar o instalador atualizado: {exc}\n"
                "Sera usado o instalador local, se disponivel.",
            )
        else:
            # hash conferido pelo canal.baixar; avisa SmartScreen e dispara /S
            print(
                "[Atualizador] Aviso: o Windows SmartScreen pode bloquear o "
                "instalador por nao ser assinado digitalmente."
            )
            try:
                subprocess.Popen([str(destino), "/S"], close_fds=True)
                print(f"Instalador atualizado iniciado: {destino}")
                return 0
            except Exception as exc:  # noqa: BLE001
                _mostrar_mensagem(
                    "Atualizador", f"Falha ao iniciar o instalador: {exc}"
                )

    # Caso 2: fallback para instalador local
    setups = _local_setups()
    if setups:
        setup = setups[-1]
        try:
            subprocess.Popen([str(setup), "/S"], close_fds=True)
            print(f"Instalador local iniciado: {setup}")
            return 0
        except Exception as exc:  # noqa: BLE001
            _mostrar_mensagem(
                "Atualizador", f"Falha ao iniciar o instalador local: {exc}"
            )
            return 1

    # Caso 3: nada disponivel
    if mais_nova:
        _mostrar_mensagem(
            "Atualizador",
            "Ha uma versao mais nova do instalador, mas nao foi possivel baixa-la "
            "e nao ha instalador local ao lado do atualizador.",
        )
    else:
        _mostrar_mensagem(
            "Atualizador",
            "Nenhuma atualizacao disponivel e nenhum instalador local encontrado.",
        )
    return 1


if __name__ == "__main__":
    sys.exit(main())
