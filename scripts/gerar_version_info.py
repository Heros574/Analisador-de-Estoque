"""Gera o ``installer/version_info.txt`` a partir da versão canônica.

A versão vive só em ``src/gestao_estoque/versao.py`` (``VERSAO``); este script
apenas materializa o arquivo de metadados que o PyInstaller embute no
``GestaoEstoque.exe``.

Uso::

    python scripts/gerar_version_info.py
    python scripts/gerar_version_info.py --saida C:\\temp\\version_info.txt
    python scripts/gerar_version_info.py --versao 1.2.0 --saida saida.txt

Por padrão escreve em ``installer/version_info.txt``. O caminho de saída é
configurável para permitir testar sem sujar o repositório.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
SAIDA_PADRAO = RAIZ / "installer" / "version_info.txt"


def _modulo_versao():
    """Importa ``gestao_estoque.versao`` mesmo sem PYTHONPATH=src."""
    src = str(RAIZ / "src")
    if src not in sys.path:
        sys.path.insert(0, src)
    from gestao_estoque import versao

    return versao


def gerar(saida: Path = SAIDA_PADRAO, versao: str | None = None) -> Path:
    """Escreve o ``VSVersionInfo`` em ``saida`` e devolve o caminho gravado."""
    modulo = _modulo_versao()
    destino = Path(saida)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(
        modulo.texto_version_info(versao), encoding="utf-8", newline="\n"
    )
    return destino


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--saida",
        default=str(SAIDA_PADRAO),
        help="Arquivo de destino (padrão: installer/version_info.txt)",
    )
    ap.add_argument(
        "--versao",
        default=None,
        help="Versão a usar (padrão: a canônica de gestao_estoque.versao)",
    )
    args = ap.parse_args()

    modulo = _modulo_versao()
    caminho = gerar(Path(args.saida), args.versao)
    print(f"version_info: {caminho} (versao {modulo.normalizar(args.versao)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
