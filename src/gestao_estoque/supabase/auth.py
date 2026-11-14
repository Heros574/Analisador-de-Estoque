"""Autenticação individual (e-mail + senha) e ciclo de vida da sessão.

O armazenamento do token é abstraído por :class:`TokenStore`: a UI decide se
usa memória, ``QSettings`` ou um cofre do Windows. Nenhuma implementação aqui
grava segredo em disco por conta própria.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Mapping, Protocol

from .client import Resposta, Transporte, TransporteUrllib
from .config import ConfigSupabase
from .errors import ErroAutenticacao, ErroSupabase


@dataclass
class Sessao:
    """Sessão autenticada do usuário."""

    access_token: str
    refresh_token: str | None = None
    expira_em: float = 0.0  # epoch (segundos)
    usuario_id: str | None = None
    email: str | None = None

    def expirada(self, margem: float = 30.0) -> bool:
        return bool(self.expira_em) and time.time() >= (self.expira_em - margem)


class TokenStore(Protocol):
    """Persistência opaca da sessão."""

    def carregar(self) -> Sessao | None: ...

    def salvar(self, sessao: Sessao) -> None: ...

    def limpar(self) -> None: ...


class ArmazenamentoEmMemoria:
    """Implementação volátil (padrão e testes)."""

    def __init__(self, sessao: Sessao | None = None) -> None:
        self._sessao = sessao

    def carregar(self) -> Sessao | None:
        return self._sessao

    def salvar(self, sessao: Sessao) -> None:
        self._sessao = sessao

    def limpar(self) -> None:
        self._sessao = None


class AuthClient:
    """Login, renovação e logout contra ``/auth/v1``."""

    def __init__(
        self,
        config: ConfigSupabase,
        *,
        armazenamento: TokenStore | None = None,
        transporte: Transporte | None = None,
        timeout: float = 30.0,
    ) -> None:
        self._config = config
        self._armazenamento = armazenamento or ArmazenamentoEmMemoria()
        self._transporte = transporte or TransporteUrllib()
        self._timeout = timeout
        self._sessao = self._armazenamento.carregar()

    # ------------------------------------------------------------------
    @property
    def sessao(self) -> Sessao | None:
        return self._sessao

    @property
    def autenticado(self) -> bool:
        return self._sessao is not None

    def token(self) -> str | None:
        """Token válido para o cabeçalho ``Authorization`` (renova se preciso)."""
        if self._sessao is None:
            return None
        if self._sessao.expirada():
            self.renovar()
        return self._sessao.access_token if self._sessao else None

    # ------------------------------------------------------------------
    def _post(self, caminho: str, corpo: Mapping[str, Any], token: str | None = None) -> Resposta:
        cabecalhos = {
            "apikey": self._config.chave,
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Authorization": f"Bearer {token or self._config.chave}",
        }
        url = f"{self._config.url_auth}/{caminho.lstrip('/')}"
        import json

        return self._transporte.enviar(
            "POST", url, cabecalhos, json.dumps(corpo).encode("utf-8"), self._timeout
        )

    def _sessao_da_resposta(self, resposta: Resposta) -> Sessao:
        if resposta.status >= 300:
            dados = {}
            try:
                dados = resposta.json() or {}
            except ValueError:
                dados = {}
            mensagem = (
                dados.get("error_description")
                or dados.get("msg")
                or dados.get("message")
                or f"Falha de autenticação (HTTP {resposta.status})"
            )
            raise ErroAutenticacao(mensagem, status=resposta.status)
        dados = resposta.json() or {}
        usuario = dados.get("user") or {}
        expira_em = dados.get("expires_at")
        if expira_em is None:
            expira_em = time.time() + float(dados.get("expires_in") or 3600)
        return Sessao(
            access_token=dados["access_token"],
            refresh_token=dados.get("refresh_token"),
            expira_em=float(expira_em),
            usuario_id=usuario.get("id"),
            email=usuario.get("email"),
        )

    def _guardar(self, sessao: Sessao) -> Sessao:
        self._sessao = sessao
        self._armazenamento.salvar(sessao)
        return sessao

    # ------------------------------------------------------------------
    def entrar(self, email: str, senha: str) -> Sessao:
        if not email or not senha:
            raise ErroAutenticacao("Informe e-mail e senha.")
        resposta = self._post(
            "token?grant_type=password", {"email": email, "password": senha}
        )
        return self._guardar(self._sessao_da_resposta(resposta))

    def renovar(self) -> Sessao:
        if self._sessao is None or not self._sessao.refresh_token:
            raise ErroAutenticacao("Sessão expirada: faça login novamente.")
        resposta = self._post(
            "token?grant_type=refresh_token",
            {"refresh_token": self._sessao.refresh_token},
        )
        try:
            return self._guardar(self._sessao_da_resposta(resposta))
        except ErroAutenticacao:
            self.sair(local=True)
            raise

    def sair(self, *, local: bool = False) -> None:
        if not local and self._sessao is not None:
            try:
                self._post("logout", {}, token=self._sessao.access_token)
            except ErroSupabase:
                pass  # logout remoto é best-effort
        self._sessao = None
        self._armazenamento.limpar()

    def recuperar_senha(self, email: str) -> None:
        resposta = self._post("recover", {"email": email})
        if resposta.status >= 300:
            raise ErroAutenticacao(
                "Não foi possível enviar o e-mail de recuperação.",
                status=resposta.status,
            )
