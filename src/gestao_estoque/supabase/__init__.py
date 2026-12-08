"""Cliente HTTP mínimo para Supabase (PostgREST + Auth).

Sem dependências novas: usa apenas a biblioteca padrão. O transporte é
injetável para permitir testes sem rede.
"""
from __future__ import annotations

from .auth import AuthClient, Sessao, TokenStore, ArmazenamentoEmMemoria, TokenStoreDPAPI
from .client import ClienteSupabase, Resposta, Transporte, TransporteUrllib
from .config import ConfigSupabase, config_do_ambiente
from .errors import (
    ErroAutenticacao,
    ErroConflito,
    ErroNaoEncontrado,
    ErroPermissao,
    ErroRede,
    ErroSupabase,
    mensagem_amigavel,
)

__all__ = [
    "AuthClient",
    "ArmazenamentoEmMemoria",
    "ClienteSupabase",
    "ConfigSupabase",
    "ErroAutenticacao",
    "ErroConflito",
    "ErroNaoEncontrado",
    "ErroPermissao",
    "ErroRede",
    "ErroSupabase",
    "Resposta",
    "Sessao",
    "TokenStore",
    "TokenStoreDPAPI",
    "Transporte",
    "TransporteUrllib",
    "config_do_ambiente",
    "mensagem_amigavel",
]
