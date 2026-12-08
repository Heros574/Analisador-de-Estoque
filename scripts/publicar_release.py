"""Empacota uma pasta ``dist/GestaoEstoque`` em ``.zip`` e gera o ``manifest.json``.

Uso (após rodar ``scripts\build_instalador.ps1``, que gera o ``dist/GestaoEstoque``
completo — ``GestaoEstoque.exe``, ``IniciarGestao.exe`` e ``AtualizadorSetup.exe``)::

    # A versão padrão é a canônica (src/gestao_estoque/versao.py).
    python scripts/publicar_release.py --notas "Melhorias no painel"

    # Anexando o instalador (Setup.exe) ao manifesto:
    python scripts/publicar_release.py --notas "Melhorias no painel" \
        --instalador dist/Instalador/GestaoEstoque-Setup-1.1.5.exe

Gera ``dist/release/GestaoEstoque-<versao>.zip`` e ``dist/release/manifest.json``
prontos para copiar para a pasta de rede ou anexar a uma release do GitHub.
Não publica nada automaticamente na rede nem no GitHub.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import zipfile
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]

# Versão canônica: importada de ``src/gestao_estoque/versao.py`` sem exigir que
# o pacote esteja instalado no ambiente.
_SRC = str(RAIZ / "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from gestao_estoque.versao import VERSAO as VERSAO_CANONICA  # noqa: E402
from gestao_estoque.versao import normalizar  # noqa: E402


def versao_canonica() -> str:
    """Devolve a versão canônica do aplicativo (fonte única da verdade)."""
    return VERSAO_CANONICA


def _sha256(caminho: Path) -> str:
    """SHA-256 hexadecimal do conteúdo de ``caminho``."""
    return hashlib.sha256(caminho.read_bytes()).hexdigest()


def empacotar(
    pasta_dist: Path,
    saida_dir: Path,
    versao: str,
    notas: str = "",
    minima_obrigatoria: str = "",
    url_base: str = "",
    instalador: Path | None = None,
) -> tuple[Path, Path]:
    if not (pasta_dist / "GestaoEstoque.exe").exists():
        raise FileNotFoundError(
            f"Executável não encontrado em {pasta_dist}. "
            "Rode `pyinstaller estoque.spec` primeiro."
        )
    saida_dir.mkdir(parents=True, exist_ok=True)
    nome_zip = f"GestaoEstoque-{versao}.zip"
    caminho_zip = saida_dir / nome_zip

    with zipfile.ZipFile(caminho_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for arq in sorted(pasta_dist.rglob("*")):
            if arq.is_file():
                rel = Path("GestaoEstoque") / arq.relative_to(pasta_dist)
                zf.write(arq, rel.as_posix())

    sha = _sha256(caminho_zip)
    url = f"{url_base.rstrip('/')}/{nome_zip}" if url_base else nome_zip
    manifesto = {
        "versao": versao,
        "url": url,
        "sha256": sha,
        "notas": notas,
        "minima_obrigatoria": minima_obrigatoria,
        "publicado_em": date.today().isoformat(),
    }
    if instalador is not None:
        nome_instalador = f"GestaoEstoque-Setup-{versao}.exe"
        destino_instalador = saida_dir / nome_instalador
        shutil.copy2(instalador, destino_instalador)
        url_instalador = (
            f"{url_base.rstrip('/')}/{nome_instalador}" if url_base else nome_instalador
        )
        manifesto["instalador_url"] = url_instalador
        manifesto["instalador_sha256"] = _sha256(destino_instalador)
    caminho_manifesto = saida_dir / "manifest.json"
    caminho_manifesto.write_text(
        json.dumps(manifesto, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return caminho_zip, caminho_manifesto


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--versao",
        default=versao_canonica(),
        help="Versão semântica (padrão: versão canônica do app)",
    )
    ap.add_argument("--notas", default="", help="Notas da versão")
    ap.add_argument("--minima", default="", help="Versão mínima obrigatória")
    ap.add_argument(
        "--url-base", default="", help="URL base onde o .zip ficará hospedado"
    )
    ap.add_argument(
        "--instalador", default="", help="Caminho do Setup.exe a anexar ao manifesto"
    )
    ap.add_argument("--dist", default=str(RAIZ / "dist" / "GestaoEstoque"))
    ap.add_argument("--saida", default=str(RAIZ / "dist" / "release"))
    args = ap.parse_args()

    try:
        versao = normalizar(args.versao)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc

    pasta_dist = Path(args.dist)
    # O instalador NSIS referencia IniciarGestao.exe; o fluxo completo é
    # scripts\build_instalador.ps1, que gera e valida os auxiliares.
    faltando = [
        nome
        for nome in ("IniciarGestao.exe", "AtualizadorSetup.exe")
        if not (pasta_dist / nome).is_file()
    ]
    if faltando:
        raise SystemExit(
            f"Pacote incompleto em {pasta_dist}: faltam {', '.join(faltando)}. "
            "Rode `scripts\\build_launcher.ps1` ou `scripts\\build_instalador.ps1` "
            "antes de publicar."
        )

    instalador: Path | None = Path(args.instalador) if args.instalador else None
    if instalador is not None and not instalador.is_file():
        raise SystemExit(f"Instalador não encontrado: {instalador}")

    zip_p, man_p = empacotar(
        pasta_dist,
        Path(args.saida),
        versao,
        notas=args.notas,
        minima_obrigatoria=args.minima,
        url_base=args.url_base,
        instalador=instalador,
    )
    print(f"Versao:    {versao}")
    print(f"Pacote:    {zip_p}")
    print(f"Manifesto: {man_p}")


if __name__ == "__main__":
    main()
