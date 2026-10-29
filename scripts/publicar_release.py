"""Empacota uma pasta ``dist/GestaoEstoque`` em ``.zip`` e gera o ``manifest.json``.

Uso (após rodar ``pyinstaller estoque.spec``)::

    python scripts/publicar_release.py --versao 1.1.0 --notas "Melhorias no painel"

Gera ``dist/release/GestaoEstoque-<versao>.zip`` e ``dist/release/manifest.json``
prontos para copiar para a pasta de rede ou anexar a uma release do GitHub.
Não publica nada automaticamente na rede nem no GitHub.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import zipfile
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]


def empacotar(pasta_dist: Path, saida_dir: Path, versao: str,
              notas: str = "", minima_obrigatoria: str = "",
              url_base: str = "") -> tuple[Path, Path]:
    if not (pasta_dist / "GestaoEstoque.exe").exists():
        raise FileNotFoundError(
            f"Executável não encontrado em {pasta_dist}. "
            "Rode `pyinstaller estoque.spec` primeiro.")
    saida_dir.mkdir(parents=True, exist_ok=True)
    nome_zip = f"GestaoEstoque-{versao}.zip"
    caminho_zip = saida_dir / nome_zip

    with zipfile.ZipFile(caminho_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for arq in sorted(pasta_dist.rglob("*")):
            if arq.is_file():
                rel = Path("GestaoEstoque") / arq.relative_to(pasta_dist)
                zf.write(arq, rel.as_posix())

    sha = hashlib.sha256(caminho_zip.read_bytes()).hexdigest()
    url = f"{url_base.rstrip('/')}/{nome_zip}" if url_base else nome_zip
    manifesto = {
        "versao": versao,
        "url": url,
        "sha256": sha,
        "notas": notas,
        "minima_obrigatoria": minima_obrigatoria,
        "publicado_em": date.today().isoformat(),
    }
    caminho_manifesto = saida_dir / "manifest.json"
    caminho_manifesto.write_text(
        json.dumps(manifesto, ensure_ascii=False, indent=2), encoding="utf-8")
    return caminho_zip, caminho_manifesto


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--versao", required=True, help="Versão semântica (ex.: 1.1.0)")
    ap.add_argument("--notas", default="", help="Notas da versão")
    ap.add_argument("--minima", default="", help="Versão mínima obrigatória")
    ap.add_argument("--url-base", default="", help="URL base onde o .zip ficará hospedado")
    ap.add_argument("--dist", default=str(RAIZ / "dist" / "GestaoEstoque"))
    ap.add_argument("--saida", default=str(RAIZ / "dist" / "release"))
    args = ap.parse_args()

    zip_p, man_p = empacotar(
        Path(args.dist), Path(args.saida), args.versao,
        notas=args.notas, minima_obrigatoria=args.minima, url_base=args.url_base)
    print(f"Pacote:    {zip_p}")
    print(f"Manifesto: {man_p}")


if __name__ == "__main__":
    main()
