"""Autenticação individual (e-mail + senha) e ciclo de vida da sessão.

O armazenamento do token é abstraído por :class:`TokenStore`: a UI decide se
usa memória, ``QSettings`` ou um cofre do Windows. Nenhuma implementação aqui
grava segredo em disco por conta própria.
"""
from __future__ import annotations

import base64
import json
import os
import time
from dataclasses import dataclass
from typing import Any, Mapping, Protocol

from .client import Resposta, Transporte, TransporteUrllib
from .config import ConfigSupabase
from .errors import ErroAutenticacao, ErroSupabase


def _exp_do_jwt(token: str) -> float | None:
    try:
        parte = token.split(".")[1]
        payload = parte + "=" * (-len(parte) % 4)
        dados = json.loads(base64.urlsafe_b64decode(payload).decode("utf-8"))
        exp = dados.get("exp")
        return float(exp) if exp is not None else None
    except Exception:
        return None


@dataclass
class Sessao:
    """Sessão autenticada do usuário."""

    access_token: str
    refresh_token: str | None = None
    expira_em: float = 0.0  # epoch (segundos)
    usuario_id: str | None = None
    email: str | None = None

    def exp_efetiva(self) -> float:
        candidatos = [v for v in (self.expira_em, _exp_do_jwt(self.access_token)) if v]
        return min(candidatos) if candidatos else 0.0

    def expirada(self, margem: float = 30.0) -> bool:
        exp = self.exp_efetiva()
        return bool(exp) and time.time() >= (exp - margem)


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


class TokenStoreDPAPI:
    """Persistência da sessão protegida pelo DPAPI do Windows (stdlib).

    O blob protegido é gravado em disco; apenas o mesmo usuário Windows
    consegue desprotegê-lo. Sem dependência externa.
    """

    def __init__(self, caminho: str | None = None) -> None:
        if caminho is None:
            base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
            caminho = os.path.join(base, "EstoqueDesktop", "token.dpapi")
        self._caminho = caminho

    def carregar(self) -> Sessao | None:
        if not os.path.exists(self._caminho):
            return None
        try:
            with open(self._caminho, "rb") as f:
                protegido = f.read()
            bruto = _dpapi_unprotect(protegido)
            dados = json.loads(bruto.decode("utf-8"))
            return Sessao(
                access_token=dados["access_token"],
                refresh_token=dados.get("refresh_token"),
                expira_em=float(dados.get("expira_em") or 0.0),
                usuario_id=dados.get("usuario_id"),
                email=dados.get("email"),
            )
        except Exception:
            return None

    def salvar(self, sessao: Sessao) -> None:
        os.makedirs(os.path.dirname(self._caminho), exist_ok=True)
        dados = {
            "access_token": sessao.access_token,
            "refresh_token": sessao.refresh_token,
            "expira_em": sessao.expira_em,
            "usuario_id": sessao.usuario_id,
            "email": sessao.email,
        }
        bruto = json.dumps(dados).encode("utf-8")
        protegido = _dpapi_protect(bruto)
        with open(self._caminho, "wb") as f:
            f.write(protegido)

    def limpar(self) -> None:
        try:
            os.remove(self._caminho)
        except FileNotFoundError:
            pass


def _dpapi_protect(dados: bytes) -> bytes:
    if os.name != "nt":
        raise RuntimeError("DPAPI disponível apenas no Windows.")
    import ctypes
    import ctypes.wintypes

    class _BLOB(ctypes.Structure):
        _fields_ = [("cbData", ctypes.wintypes.DWORD),
                    ("pbData", ctypes.POINTER(ctypes.c_byte))]

    buf = ctypes.create_string_buffer(dados)
    entrada = _BLOB(len(dados), ctypes.cast(buf, ctypes.POINTER(ctypes.c_byte)))
    saida = _BLOB()
    ok = ctypes.windll.crypt32.CryptProtectData(
        ctypes.byref(entrada), None, None, None, None, 0, ctypes.byref(saida))
    if not ok:
        raise OSError("CryptProtectData falhou.")
    resultado = ctypes.string_at(saida.pbData, saida.cbData)
    ctypes.windll.kernel32.LocalFree(saida.pbData)
    return resultado


def _dpapi_unprotect(dados: bytes) -> bytes:
    if os.name != "nt":
        raise RuntimeError("DPAPI disponível apenas no Windows.")
    import ctypes
    import ctypes.wintypes

    class _BLOB(ctypes.Structure):
        _fields_ = [("cbData", ctypes.wintypes.DWORD),
                    ("pbData", ctypes.POINTER(ctypes.c_byte))]

    buf = ctypes.create_string_buffer(dados)
    entrada = _BLOB(len(dados), ctypes.cast(buf, ctypes.POINTER(ctypes.c_byte)))
    saida = _BLOB()
    ok = ctypes.windll.crypt32.CryptUnprotectData(
        ctypes.byref(entrada), None, None, None, None, 0, ctypes.byref(saida))
    if not ok:
        raise OSError("CryptUnprotectData falhou.")
    resultado = ctypes.string_at(saida.pbData, saida.cbData)
    ctypes.windll.kernel32.LocalFree(saida.pbData)
    return resultado

class AuthClient:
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
        except ErroAutenticacao as exc:
            self.sair(local=True)
            raise ErroAutenticacao(
                "Sua sessão expirou. Faça login novamente.",
                status=exc.status,
                codigo=exc.codigo,
                detalhes=exc.detalhes or str(exc),
                dica=exc.dica,
            ) from exc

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
