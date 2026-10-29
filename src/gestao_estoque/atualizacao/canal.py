"""Leitura do manifesto de atualização e download validado por SHA-256.

O canal pode ser uma URL ``http(s)://``, uma URL ``file://`` ou um caminho de
arquivo (inclusive pasta de rede UNC ``\\\\servidor\\pasta\\manifest.json``).

Formato do ``manifest.json``::

    {
      "versao": "1.1.0",
      "url": "GestaoEstoque-1.1.0.zip",      # absoluta ou relativa ao manifesto
      "sha256": "<hash hexadecimal do .zip>",
      "notas": "O que mudou nesta versão",
      "minima_obrigatoria": "1.0.0",          # opcional: abaixo disso é obrigatória
      "publicado_em": "2026-10-29"            # opcional
    }
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable, Optional

from gestao_estoque.atualizacao import versao as v

TIMEOUT_PADRAO = 10
_HEX64 = re.compile(r"^[0-9a-fA-F]{64}$")


class ErroAtualizacao(Exception):
    """Falha amigável do fluxo de atualização (rede, hash, manifesto…)."""


@dataclass
class Manifesto:
    versao: str
    url: str
    sha256: str
    notas: str = ""
    minima_obrigatoria: str = ""
    publicado_em: str = ""

    def obrigatoria_para(self, versao_local: str) -> bool:
        if not self.minima_obrigatoria:
            return False
        try:
            return v.comparar(versao_local, self.minima_obrigatoria) < 0
        except v.VersaoInvalida:
            return False

    def como_dict(self) -> dict:
        return asdict(self)


def _eh_url(origem: str) -> bool:
    return urllib.parse.urlparse(origem).scheme in ("http", "https", "file")


def _caminho_local(origem: str) -> Path:
    if origem.startswith("file:"):
        caminho = urllib.request.url2pathname(urllib.parse.urlparse(origem).path)
        return Path(caminho)
    return Path(origem)


def _abrir(origem: str, timeout: float):
    """Abre a origem para leitura binária; retorna ``(fluxo, tamanho|None)``."""
    if _eh_url(origem) and not origem.startswith("file:"):
        req = urllib.request.Request(origem, headers={"User-Agent": "GestaoEstoque-Updater"})
        resp = urllib.request.urlopen(req, timeout=timeout)  # noqa: S310 - http(s) apenas
        tamanho = resp.headers.get("Content-Length")
        return resp, (int(tamanho) if tamanho and tamanho.isdigit() else None)
    caminho = _caminho_local(origem)
    return open(caminho, "rb"), caminho.stat().st_size


def resolver_url(base: str, relativa: str) -> str:
    """Resolve a URL do pacote relativa ao local do manifesto."""
    if _eh_url(relativa) or os.path.isabs(relativa) or relativa.startswith("\\\\"):
        return relativa
    if _eh_url(base):
        return urllib.parse.urljoin(base, relativa)
    return str(_caminho_local(base).parent / relativa)


def ler_manifesto(origem: str, timeout: float = TIMEOUT_PADRAO) -> Manifesto:
    """Baixa e valida o manifesto. Levanta :class:`ErroAtualizacao` em falhas."""
    if not origem:
        raise ErroAtualizacao("Canal de atualização não configurado.")
    try:
        fluxo, _ = _abrir(origem, timeout)
        with fluxo:
            bruto = fluxo.read(1024 * 1024)  # manifesto é pequeno (limite 1 MB)
        dados = json.loads(bruto.decode("utf-8-sig"))
    except FileNotFoundError as e:
        raise ErroAtualizacao(f"Manifesto não encontrado: {origem}") from e
    except (OSError, ValueError) as e:
        raise ErroAtualizacao(f"Não foi possível ler o manifesto de atualização: {e}") from e

    if not isinstance(dados, dict):
        raise ErroAtualizacao("Manifesto inválido: conteúdo não é um objeto JSON.")
    faltando = [k for k in ("versao", "url", "sha256") if not dados.get(k)]
    if faltando:
        raise ErroAtualizacao(f"Manifesto inválido: campos ausentes {', '.join(faltando)}.")
    try:
        v.parse(dados["versao"])
    except v.VersaoInvalida as e:
        raise ErroAtualizacao(str(e)) from e
    if not _HEX64.match(str(dados["sha256"])):
        raise ErroAtualizacao("Manifesto inválido: sha256 deve ter 64 caracteres hexadecimais.")
    return Manifesto(
        versao=str(dados["versao"]),
        url=resolver_url(origem, str(dados["url"])),
        sha256=str(dados["sha256"]).lower(),
        notas=str(dados.get("notas") or ""),
        minima_obrigatoria=str(dados.get("minima_obrigatoria") or ""),
        publicado_em=str(dados.get("publicado_em") or ""),
    )


def sha256_arquivo(caminho: Path) -> str:
    h = hashlib.sha256()
    with open(caminho, "rb") as fh:
        for bloco in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(bloco)
    return h.hexdigest()


def baixar(url: str, destino: Path, sha256: str,
           progresso: Optional[Callable[[int, Optional[int]], None]] = None,
           timeout: float = 30, cancelado: Optional[Callable[[], bool]] = None) -> Path:
    """Baixa ``url`` para ``destino`` e confere o SHA-256.

    O arquivo é gravado como ``.parcial`` e só renomeado após o hash conferir;
    qualquer divergência apaga o arquivo e levanta :class:`ErroAtualizacao`.
    """
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    parcial = destino.with_suffix(destino.suffix + ".parcial")
    h = hashlib.sha256()
    baixado = 0
    try:
        fluxo, total = _abrir(url, timeout)
        with fluxo, open(parcial, "wb") as saida:
            while True:
                if cancelado and cancelado():
                    raise ErroAtualizacao("Download cancelado.")
                bloco = fluxo.read(256 * 1024)
                if not bloco:
                    break
                saida.write(bloco)
                h.update(bloco)
                baixado += len(bloco)
                if progresso:
                    progresso(baixado, total)
    except ErroAtualizacao:
        parcial.unlink(missing_ok=True)
        raise
    except OSError as e:
        parcial.unlink(missing_ok=True)
        raise ErroAtualizacao(f"Falha no download da atualização: {e}") from e

    if h.hexdigest().lower() != sha256.lower():
        parcial.unlink(missing_ok=True)
        raise ErroAtualizacao(
            "O pacote baixado não confere com o hash publicado (SHA-256). "
            "A atualização foi descartada por segurança.")
    if destino.exists():
        destino.unlink()
    shutil.move(str(parcial), str(destino))
    return destino
