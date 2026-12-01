"""Dependências injetáveis para o backend web.

Instancia a Fachada com o cliente Supabase autenticado (somente leitura).
Usa login de usuário para obter token JWT com permissões RLS.
"""
from __future__ import annotations

import os
from functools import lru_cache
from typing import Any, Optional

from fastapi import Depends

from gestao_estoque import config
from gestao_estoque.api.fachada import Fachada
from gestao_estoque.supabase import AuthClient, ClienteSupabase, ConfigSupabase

# Credenciais lidas de variaveis de ambiente; nenhuma credencial fica no codigo.
SB_EMAIL = os.getenv("ESTOQUE_SB_EMAIL", "")
SB_PASS = os.getenv("ESTOQUE_SB_PASSWORD", "")


@lru_cache()
def _supabase_config() -> ConfigSupabase:
    return ConfigSupabase(config.SUPABASE_URL, config.SUPABASE_PUBLISHABLE_KEY)


def _autenticar() -> tuple[Any, Any]:
    """Obtem token do usuario autenticado (DPAPI) ou das variaveis de ambiente."""
    from gestao_estoque.supabase import TokenStoreDPAPI

    cfg = _supabase_config()
    store = TokenStoreDPAPI()
    auth = AuthClient(cfg, armazenamento=store)
    if auth.autenticado:
        return (auth.token, auth.renovar)

    if SB_EMAIL and SB_PASS:
        auth = AuthClient(cfg)
        auth.entrar(SB_EMAIL, SB_PASS)
        return (auth.token, auth.renovar)

    raise RuntimeError(
        "Nenhuma sessao Supabase disponivel. Autentique-se pelo desktop "
        "ou defina ESTOQUE_SB_EMAIL/ESTOQUE_SB_PASSWORD."
    )


def get_cliente_supabase(token: Optional[str] = None) -> ClienteSupabase:
    """Retorna um cliente Supabase autenticado com token JWT do usuário."""
    cfg = _supabase_config()
    if token:
        cliente = ClienteSupabase(cfg, token=token)
    else:
        token_jwt, renovar = _autenticar()
        cliente = ClienteSupabase(cfg, token=token_jwt, renovar_token=renovar)
    return cliente


def get_fachada(cliente: ClienteSupabase = Depends(get_cliente_supabase)) -> Fachada:
    """Retorna uma Fachada configurada com dados do Supabase."""
    from gestao_estoque.services.dados import carregar_supabase

    dados = carregar_supabase(cliente)
    return Fachada(
        conn=None,
        usuario="operador_web",
        dados=dados,
        cliente_supabase=cliente,
    )