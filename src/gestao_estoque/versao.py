"""Versão canônica do aplicativo — fonte única de verdade.

Todo lugar que precisa do número da versão lê daqui:

* ``config.APP_VERSAO`` reexporta :data:`VERSAO`;
* ``scripts/gerar_version_info.py`` gera ``installer/version_info.txt``
  (metadados do ``GestaoEstoque.exe``);
* ``scripts/build_instalador.ps1`` passa ``/DAPP_VERSION=<VERSAO>`` ao makensis
  e usa a versão no nome do setup;
* ``scripts/publicar_release.py`` grava ``VERSAO`` no ``manifest.json``.

Para lançar uma versão nova, altere **apenas** :data:`VERSAO` (mantenha a
atribuição no início da linha: o launcher procura exatamente ``VERSAO = "..."``).
"""

from __future__ import annotations

import re

VERSAO = "1.1.5"

# Nomes dos executáveis gerados pelo build (evitam literais espalhados).
EXE_APP = "GestaoEstoque"
EXE_LAUNCHER = "IniciarGestao"
EXE_ATUALIZADOR = "AtualizadorSetup"

_PADRAO = re.compile(r"^\d+\.\d+\.\d+$")


def normalizar(versao: str | None = None) -> str:
    """Valida e devolve a versão em ``MAJOR.MINOR.PATCH`` (aceita prefixo ``v``)."""
    texto = (versao or VERSAO).strip().lstrip("vV")
    if not _PADRAO.match(texto):
        raise ValueError(f"Versão inválida: {versao!r} (esperado MAJOR.MINOR.PATCH).")
    return texto


def partes(versao: str | None = None) -> tuple[int, int, int]:
    """Versão como tupla de inteiros: ``"1.1.0" -> (1, 1, 0)``."""
    return tuple(int(p) for p in normalizar(versao).split("."))  # type: ignore[return-value]


def partes_quatro(versao: str | None = None) -> tuple[int, int, int, int]:
    """Tupla de 4 inteiros usada em ``filevers``/``prodvers`` do Windows."""
    maior, menor, correcao = partes(versao)
    return (maior, menor, correcao, 0)


def texto_version_info(versao: str | None = None) -> str:
    """Conteúdo do ``version_info.txt`` (formato ``VSVersionInfo`` do PyInstaller)."""
    completa = normalizar(versao)
    tupla = partes_quatro(completa)
    return (
        "# -*- coding: utf-8 -*-\n"
        "# Metadados de versao exibidos nas Propriedades do GestaoEstoque.exe.\n"
        "# ARQUIVO GERADO por scripts/gerar_version_info.py a partir de\n"
        "# src/gestao_estoque/versao.py (fonte unica da versao). Nao edite a mao.\n"
        "VSVersionInfo(\n"
        "    ffi=FixedFileInfo(\n"
        f"        filevers={tupla},\n"
        f"        prodvers={tupla},\n"
        "        mask=0x3F,\n"
        "        flags=0x0,\n"
        "        OS=0x40004,\n"
        "        fileType=0x1,\n"
        "        subtype=0x0,\n"
        "        date=(0, 0),\n"
        "    ),\n"
        "    kids=[\n"
        "        StringFileInfo([\n"
        "            StringTable(\n"
        '                "040904B0",\n'
        "                [\n"
        '                    StringStruct("CompanyName", "Analisador de Estoque"),\n'
        '                    StringStruct("FileDescription", "Gestao de Estoque"),\n'
        f'                    StringStruct("FileVersion", "{completa}"),\n'
        '                    StringStruct("InternalName", "GestaoEstoque"),\n'
        '                    StringStruct("OriginalFilename", "GestaoEstoque.exe"),\n'
        '                    StringStruct("ProductName", "Gestao de Estoque"),\n'
        f'                    StringStruct("ProductVersion", "{completa}"),\n'
        "                ],\n"
        "            )\n"
        "        ]),\n"
        '        VarFileInfo([VarStruct("Translation", [1033, 1200])]),\n'
        "    ],\n"
        ")\n"
    )
