"""Launcher de desenvolvimento do app (substitui INICIAR_WINDOWS.bat).

Uso:
    python scripts/iniciar_app.py [--sem-verificar] [--so-verificar]
                                 [--atualizar-local] [args extras do app...]
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

# --- sys.path: raiz do repo e src (antes de importar gestao_estoque) ---
RAIZ_SCRIPT = Path(__file__).resolve().parents[1]
if str(RAIZ_SCRIPT) not in sys.path:
    sys.path.insert(0, str(RAIZ_SCRIPT))
if str(RAIZ_SCRIPT / "src") not in sys.path:
    sys.path.insert(0, str(RAIZ_SCRIPT / "src"))

from gestao_estoque import config  # noqa: E402
from gestao_estoque.atualizacao import canal, instalador, versao as v  # noqa: E402
from gestao_estoque.runtime_launcher import (  # noqa: E402
    aplicar_env,
    iniciar_app,
    ler_status_atualizacao,
    localizar_exe_app,
    origem_atualizacao,
)


def _raiz() -> Path:
    if getattr(sys, "frozen", False):
        cand = Path(sys.executable).resolve().parent
        if cand.name.lower() == "dist":
            cand = cand.parent
        return cand
    return RAIZ_SCRIPT


def _imprimir_status(st: dict) -> None:
    if not st.get("ok"):
        print(f"[atualizacao] Falha ao verificar: {st.get('erro')}")
        return
    local = st.get("versao_local")
    remota = st.get("versao_remota")
    if st.get("mais_nova"):
        print(f"[atualizacao] Nova versao disponivel: {remota} (local {local})")
    else:
        print(f"[atualizacao] Voce ja esta na versao mais recente ({local}).")
    if st.get("notas"):
        print(f"  Notas: {st['notas']}")


def _fallback_python(extras: list) -> int:
    if getattr(sys, "frozen", False):
        print("[launcher] Modo congelado: nao ha Python de fallback disponivel.")
        return 1
    python = shutil.which("python")
    if not python:
        print("[launcher] Python nao encontrado no PATH.")
        return 1
    env = dict(os.environ)
    src = str(_raiz() / "src")
    env["PYTHONPATH"] = src + (
        os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else ""
    )
    aplicar_env()
    for k in config.AMBIENTE_QT:
        env[k] = os.environ.get(k, env.get(k, ""))
    cmd = [python, "-m", "gestao_estoque.main"] + list(extras)
    print("[launcher] Executavel local nao encontrado; usando Python (fallback).")
    proc = subprocess.run(cmd, cwd=str(_raiz()), env=env)
    return proc.returncode


def _atualizar_versao_py(nova_versao: str) -> None:
    """Substitui apenas o literal da constante VERSAO em src/gestao_estoque/versao.py."""
    caminho = _raiz() / "src" / "gestao_estoque" / "versao.py"
    caminho.parent.mkdir(parents=True, exist_ok=True)
    if caminho.is_file():
        import re

        texto = caminho.read_text(encoding="utf-8")
        novo, n = re.subn(
            r"(^VERSAO\s*=\s*)(['\"])[^'\"]*(['\"])",
            lambda m: f"{m.group(1)}{m.group(2)}{nova_versao}{m.group(3)}",
            texto,
            count=1,
            flags=re.MULTILINE,
        )
        if n == 0:
            if texto and not texto.endswith("\n"):
                texto += "\n"
            novo = texto + f'VERSOES = "{nova_versao}"\n'.replace("VERSOES", "VERSAO")
        caminho.write_text(novo, encoding="utf-8")
    else:
        caminho.write_text(
            f'VERSOES = "{nova_versao}"\n'.replace("VERSOES", "VERSAO"),
            encoding="utf-8",
        )


def _atualizar_local(extras: list) -> int:
    if getattr(sys, "frozen", False):
        print(
            "[atualizar-local] Modo congelado nao suporta atualizacao local "
            "(nao ha src/versao.py para gravar)."
        )
        return 1

    raiz = _raiz()
    aplicar_env()

    st = ler_status_atualizacao()
    _imprimir_status(st)
    if not st.get("ok"):
        print("[atualizar-local] Nao foi possivel verificar a versao remota.")
        return 1
    if not st.get("mais_nova"):
        exe = localizar_exe_app(raiz)
        if exe is None:
            return _fallback_python(extras)
        iniciar_app(exe, extras)
        return 0

    versao_remota = st["versao_remota"]
    # baixar
    try:
        m = canal.ler_manifesto(origem_atualizacao())
    except Exception as exc:
        print(f"[atualizar-local] Falha ao ler manifesto: {exc}")
        return 1

    staging = raiz / "dist" / f".staging-{versao_remota}"
    app_dir = raiz / "dist" / "GestaoEstoque"
    old_dir = raiz / "dist" / "GestaoEstoque.old"
    zip_dest = raiz / "dist" / f".pacote-{versao_remota}.zip"

    backup_versao_path = raiz / "src" / "gestao_estoque" / "versao.py"
    backup_versao_conteudo = None
    if backup_versao_path.is_file():
        backup_versao_conteudo = backup_versao_path.read_text(encoding="utf-8")

    trocou_dir = False
    gravou_versao = False
    try:
        print(f"[atualizar-local] Baixando {versao_remota}...")
        canal.baixar(m.url, zip_dest, m.sha256)
        print("[atualizar-local] Extraindo...")
        # O zip pode ter uma pasta de topo (``GestaoEstoque/``): extrair_pacote
        # devolve a raiz que realmente contem o executavel.
        raiz_extraida = instalador.extrair_pacote(
            zip_dest, staging, "GestaoEstoque.exe"
        )

        if old_dir.exists():
            shutil.rmtree(old_dir)
        if app_dir.exists():
            app_dir.rename(old_dir)
            trocou_dir = True
        # move a raiz extraida -> app_dir
        if raiz_extraida.exists():
            raiz_extraida.rename(app_dir)
        # remove a pasta de staging (vazia quando o zip tinha pasta de topo)
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
        # grava versao
        _atualizar_versao_py(versao_remota)
        gravou_versao = True

        exe = localizar_exe_app(raiz)
        if exe is None:
            raise RuntimeError("Executavel nao encontrado apos a atualizacao.")
        print(f"[atualizar-local] Atualizado para {versao_remota}. Iniciando...")
        # sucesso: remove old_dir e zip
        if old_dir.exists():
            shutil.rmtree(old_dir, ignore_errors=True)
        zip_dest.unlink(missing_ok=True)
        iniciar_app(exe, extras)
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"[atualizar-local] Falha: {exc}")
        # revert
        try:
            if trocou_dir:
                if app_dir.exists():
                    shutil.rmtree(app_dir, ignore_errors=True)
                if old_dir.exists():
                    old_dir.rename(app_dir)
            if staging.exists():
                shutil.rmtree(staging, ignore_errors=True)
            if (trocou_dir or gravou_versao) and backup_versao_conteudo is not None:
                backup_versao_path.write_text(backup_versao_conteudo, encoding="utf-8")
            zip_dest.unlink(missing_ok=True)
        except Exception as exc2:  # noqa: BLE001
            print(f"[atualizar-local] Falha ao reverter: {exc2}")
        return 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sem-verificar", action="store_true", dest="sem_verificar")
    parser.add_argument("--so-verificar", action="store_true", dest="so_verificar")
    parser.add_argument(
        "--atualizar-local", action="store_true", dest="atualizar_local"
    )
    args, extras = parser.parse_known_args()

    aplicar_env()
    raiz = _raiz()

    if args.so_verificar:
        st = ler_status_atualizacao()
        _imprimir_status(st)
        return 0

    if args.atualizar_local:
        if getattr(sys, "frozen", False):
            print(
                "[atualizar-local] Modo congelado nao suporta atualizacao local "
                "(nao ha src/versao.py para gravar)."
            )
            return 1
        return _atualizar_local(extras)

    # modo padrao
    if not args.sem_verificar:
        st = ler_status_atualizacao()
        _imprimir_status(st)

    exe = localizar_exe_app(raiz)
    if exe is None:
        if (not getattr(sys, "frozen", False)) and shutil.which("python"):
            return _fallback_python(extras)
        print("[launcher] Executavel local nao encontrado e Python indisponivel.")
        return 1

    print(f"[launcher] Iniciando {exe} ...")
    proc = iniciar_app(exe, extras)
    # nao bloquear? Para paridade com .bat, aguardar
    return proc.wait()


if __name__ == "__main__":
    sys.exit(main())
