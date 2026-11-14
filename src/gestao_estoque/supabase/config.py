"""Configuração de conexão com o Supabase.

A URL e a **chave publicável** vêm do ambiente (ou de ``QSettings`` na UI) e
nunca são versionadas. A chave ``service_role`` é proibida aqui: o app fala
apenas como ``anon``/``authenticated``.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

URL_PADRAO = "https://amhqvmnqtdcdrxgcijzt.supabase.co"

VAR_URL = "ESTOQUE_SUPABASE_URL"
VAR_CHAVE = "ESTOQUE_SUPABASE_ANON_KEY"


@dataclass(frozen=True)
class ConfigSupabase:
    """Endereço do projeto e chave publicável."""

    url: str
    chave: str

    def __post_init__(self) -> None:
        if not self.url.startswith("https://"):
            raise ValueError("A URL do Supabase deve usar https://")
        if "service_role" in self.chave:
            raise ValueError(
                "A chave service_role é proibida no aplicativo. Use a publishable/anon."
            )

    @property
    def url_rest(self) -> str:
        return f"{self.url.rstrip('/')}/rest/v1"

    @property
    def url_auth(self) -> str:
        return f"{self.url.rstrip('/')}/auth/v1"


def config_do_ambiente() -> ConfigSupabase | None:
    """Lê a configuração das variáveis de ambiente, ou ``None`` se incompleta."""
    url = os.environ.get(VAR_URL) or URL_PADRAO
    chave = os.environ.get(VAR_CHAVE, "").strip()
    if not chave:
        return None
    return ConfigSupabase(url=url, chave=chave)
