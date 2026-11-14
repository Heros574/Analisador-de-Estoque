"""Exceções da camada Supabase.

A ideia é traduzir respostas HTTP/PostgREST em erros do domínio do app, para
que serviços e UI nunca precisem inspecionar status code.
"""
from __future__ import annotations

from typing import Any


class ErroSupabase(RuntimeError):
    """Falha genérica na comunicação com o Supabase."""

    def __init__(
        self,
        mensagem: str,
        *,
        status: int | None = None,
        codigo: str | None = None,
        detalhes: Any = None,
        dica: str | None = None,
    ) -> None:
        super().__init__(mensagem)
        self.status = status
        self.codigo = codigo
        self.detalhes = detalhes
        self.dica = dica


class ErroRede(ErroSupabase):
    """Falha de transporte (DNS, timeout, conexão recusada)."""


class ErroAutenticacao(ErroSupabase):
    """Credenciais inválidas ou token ausente/expirado (HTTP 401)."""


class ErroPermissao(ErroSupabase):
    """Usuário autenticado sem permissão (HTTP 403 ou código 42501)."""


class ErroNaoEncontrado(ErroSupabase):
    """Recurso inexistente (HTTP 404)."""


class ErroConflito(ErroSupabase):
    """Violação de unicidade/chave estrangeira (HTTP 409 ou código 23505)."""
