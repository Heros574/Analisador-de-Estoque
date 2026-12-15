"""Cliente PostgREST com transporte injetável.

Regras:
- somente ``GET``/``POST``/``PATCH``/``DELETE`` sobre ``/rest/v1`` e
  ``POST`` sobre ``/auth/v1``;
- a chave publicável vai em ``apikey``; o token do usuário (quando existe) vai
  em ``Authorization``;
- nenhuma credencial privilegiada é aceita (ver ``config.ConfigSupabase``).
"""
from __future__ import annotations

import http.client
import json
import ssl
import threading
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Iterator, Mapping, Protocol, Sequence

from .config import ConfigSupabase
from .errors import (
    ErroAutenticacao,
    ErroConflito,
    ErroNaoEncontrado,
    ErroPermissao,
    ErroRede,
    ErroSupabase,
)

PAGINA_PADRAO = 1000


@dataclass
class Resposta:
    """Resposta HTTP crua, independente de biblioteca."""

    status: int
    cabecalhos: dict[str, str] = field(default_factory=dict)
    corpo: bytes = b""

    def json(self) -> Any:
        if not self.corpo:
            return None
        return json.loads(self.corpo.decode("utf-8"))

    def cabecalho(self, nome: str) -> str | None:
        alvo = nome.lower()
        for chave, valor in self.cabecalhos.items():
            if chave.lower() == alvo:
                return valor
        return None


class Transporte(Protocol):
    """Contrato mínimo de transporte HTTP."""

    def enviar(
        self,
        metodo: str,
        url: str,
        cabecalhos: Mapping[str, str],
        corpo: bytes | None,
        timeout: float,
    ) -> Resposta: ...


class TransporteUrllib:
    """Transporte padrão usando ``http.client`` com keep-alive por thread (stdlib)."""

    def __init__(self) -> None:
        self._local = threading.local()
        self._ssl_ctx = ssl.create_default_context()

    def _obter_conexao(
        self, esquema: str, host: str, porta: int | None, timeout: float
    ) -> http.client.HTTPConnection:
        chave = (esquema, host, porta)
        conns: dict[tuple[str, str, int | None], http.client.HTTPConnection] = getattr(
            self._local, "conns", None
        )
        if conns is None:
            conns = {}
            self._local.conns = conns
        conn = conns.get(chave)
        if conn is not None:
            conn.timeout = timeout
            return conn
        if esquema == "https":
            conn = http.client.HTTPSConnection(
                host, porta, timeout=timeout, context=self._ssl_ctx
            )
        else:
            conn = http.client.HTTPConnection(host, porta, timeout=timeout)
        conns[chave] = conn
        return conn

    def _descartar_conexao(self, esquema: str, host: str, porta: int | None) -> None:
        conns = getattr(self._local, "conns", None)
        if not conns:
            return
        conn = conns.pop((esquema, host, porta), None)
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass

    def enviar(
        self,
        metodo: str,
        url: str,
        cabecalhos: Mapping[str, str],
        corpo: bytes | None,
        timeout: float,
    ) -> Resposta:
        partes = urllib.parse.urlsplit(url)
        esquema = partes.scheme.lower()
        host = partes.hostname or ""
        porta = partes.port
        caminho = partes.path or "/"
        if partes.query:
            caminho = f"{caminho}?{partes.query}"

        headers = dict(cabecalhos)
        headers.setdefault("Connection", "keep-alive")

        # Tenta reutilizar a conexão keep-alive; se fechada pelo servidor, reconecta 1x.
        for tentativa in range(2):
            conn = self._obter_conexao(esquema, host, porta, timeout)
            try:
                conn.request(metodo, caminho, body=corpo, headers=headers)
                resp = conn.getresponse()
                dados = resp.read()
                resp_headers = dict(resp.getheaders())
                status = resp.status
                if resp.will_close:
                    self._descartar_conexao(esquema, host, porta)
                return Resposta(status=status, cabecalhos=resp_headers, corpo=dados)
            except (
                http.client.RemoteDisconnected,
                http.client.BadStatusLine,
                http.client.CannotSendRequest,
                ConnectionResetError,
                BrokenPipeError,
            ) as exc:
                self._descartar_conexao(esquema, host, porta)
                if tentativa == 0:
                    continue
                raise ErroRede(f"Falha de rede ao acessar {url}: {exc}") from exc
            except (
                urllib.error.URLError,
                TimeoutError,
                OSError,
                http.client.HTTPException,
            ) as exc:
                self._descartar_conexao(esquema, host, porta)
                raise ErroRede(f"Falha de rede ao acessar {url}: {exc}") from exc
        raise ErroRede(f"Falha de rede ao acessar {url}")


def _texto(valor: Any) -> str:
    if isinstance(valor, bool):
        return "true" if valor else "false"
    if valor is None:
        return "null"
    return str(valor)


def _param_filtro(coluna: str, valor: Any) -> tuple[str, str]:
    """Converte ``coluna -> valor`` em par de query string do PostgREST.

    Aceita:
    - escalar               -> ``coluna=eq.valor``
    - ``None``              -> ``coluna=is.null``
    - par ``("gte", "10")`` -> ``coluna=gte.10``
    - lista/tupla de valores-> ``coluna=in.(a,b,c)`` via ``("in", [...])``
    - ``"and"``/``"or"``    -> expressão composta crua, ex.:
      ``("and", "data.gte.X,data.lte.Y")`` -> ``and=(data.gte.X,data.lte.Y)``
    """
    if coluna in {"and", "or"} and isinstance(valor, str):
        return coluna, f"({valor})"
    if isinstance(valor, (tuple, list)) and len(valor) == 2 and isinstance(valor[0], str):
        operador, conteudo = valor
        if operador == "in" and isinstance(conteudo, (list, tuple, set)):
            itens = ",".join(_texto(v) for v in conteudo)
            return coluna, f"in.({itens})"
        return coluna, f"{operador}.{_texto(conteudo)}"
    if valor is None:
        return coluna, "is.null"
    return coluna, f"eq.{_texto(valor)}"


class ClienteSupabase:
    """Acesso a tabelas, views e funções RPC do projeto."""

    def __init__(
        self,
        config: ConfigSupabase,
        *,
        transporte: Transporte | None = None,
        token: Callable[[], str | None] | str | None = None,
        renovar_token: Callable[[], Any] | None = None,
        timeout: float = 30.0,
        tentativas: int = 2,
    ) -> None:
        self._config = config
        self._transporte = transporte or TransporteUrllib()
        self._token = token
        self._renovar_token = renovar_token
        self._timeout = timeout
        self._tentativas = max(1, tentativas)

    # ------------------------------------------------------------------
    # Infra
    # ------------------------------------------------------------------
    def _token_atual(self) -> str | None:
        if callable(self._token):
            return self._token()
        return self._token

    def _cabecalhos(self, extra: Mapping[str, str] | None = None) -> dict[str, str]:
        token = self._token_atual()
        cabecalhos = {
            "apikey": self._config.chave,
            "Authorization": f"Bearer {token or self._config.chave}",
            "Accept": "application/json",
        }
        if extra:
            cabecalhos.update(extra)
        return cabecalhos

    def _url(self, caminho: str, params: Mapping[str, Any] | None) -> str:
        base = f"{self._config.url_rest}/{caminho.lstrip('/')}"
        if not params:
            return base
        itens: list[tuple[str, str]] = []
        for chave, valor in params.items():
            if isinstance(valor, (list, tuple)) and not (
                len(valor) == 2 and isinstance(valor[0], str)
            ):
                itens.extend((chave, _texto(v)) for v in valor)
            elif isinstance(valor, set):
                itens.extend((chave, _texto(v)) for v in valor)
            else:
                itens.append((chave, _texto(valor)))
        return f"{base}?{urllib.parse.urlencode(itens)}"

    @staticmethod
    def _token_expirado_na_resposta(resposta: Resposta) -> bool:
        try:
            corpo = resposta.json()
        except (ValueError, UnicodeDecodeError):
            return False
        if not isinstance(corpo, dict):
            return False
        texto = " ".join(
            str(corpo.get(chave) or "")
            for chave in ("message", "error_description", "msg", "error", "details")
        ).lower()
        codigo = str(
            corpo.get("code") or corpo.get("error_code") or ""
        ).lower()
        return (
            "jwt expired" in texto
            or "token is expired" in texto
            or "invalid jwt" in texto
            or codigo in {"invalid_token", "session_expired"}
        )

    def _requisitar(
        self,
        metodo: str,
        caminho: str,
        *,
        params: Mapping[str, Any] | None = None,
        corpo: Any = None,
        cabecalhos: Mapping[str, str] | None = None,
        url_completa: str | None = None,
        timeout: float | None = None,
    ) -> Resposta:
        url = url_completa or self._url(caminho, params)
        dados = None
        if corpo is not None:
            dados = json.dumps(corpo, default=str).encode("utf-8")
            cabecalhos = {**(cabecalhos or {}), "Content-Type": "application/json"}

        ultimo_erro: Exception | None = None
        renovado = False
        tentativas_restantes = self._tentativas
        timeout_efetivo = self._timeout if timeout is None else timeout
        while tentativas_restantes > 0:
            tentativas_restantes -= 1
            try:
                resposta = self._transporte.enviar(
                    metodo, url, self._cabecalhos(cabecalhos), dados, timeout_efetivo
                )
            except ErroRede as exc:
                ultimo_erro = exc
                if tentativas_restantes > 0:
                    continue
                raise
            if resposta.status >= 500 and tentativas_restantes > 0:
                ultimo_erro = ErroSupabase(
                    f"Erro {resposta.status} do servidor", status=resposta.status
                )
                continue
            if (
                resposta.status == 401
                and not renovado
                and self._renovar_token is not None
                and self._token_expirado_na_resposta(resposta)
            ):
                self._renovar_token()
                renovado = True
                tentativas_restantes += 1
                continue
            return resposta
        raise ultimo_erro or ErroRede("Falha desconhecida de transporte")

    @staticmethod
    def _erro(resposta: Resposta) -> ErroSupabase:
        corpo: Any = None
        mensagem = f"HTTP {resposta.status}"
        codigo = None
        detalhes = None
        dica = None
        try:
            corpo = resposta.json()
        except (ValueError, UnicodeDecodeError):
            corpo = None
        if isinstance(corpo, dict):
            mensagem = str(corpo.get("message") or corpo.get("error_description") or mensagem)
            codigo = corpo.get("code")
            detalhes = corpo.get("details")
            dica = corpo.get("hint")
        elif isinstance(corpo, str) and corpo:
            mensagem = corpo
        kwargs = {
            "status": resposta.status,
            "codigo": codigo,
            "detalhes": detalhes,
            "dica": dica,
        }
        if resposta.status == 401 or codigo in {"invalid_grant", "invalid_token"}:
            return ErroAutenticacao(mensagem, **kwargs)
        if resposta.status == 403 or codigo in {"42501", "insufficient_privilege"}:
            return ErroPermissao(mensagem, **kwargs)
        if resposta.status == 404:
            return ErroNaoEncontrado(mensagem, **kwargs)
        if resposta.status == 409 or codigo in {"23505", "23503"}:
            return ErroConflito(mensagem, **kwargs)
        return ErroSupabase(mensagem, **kwargs)

    @staticmethod
    def _prefer(resposta: Resposta) -> int | None:
        faixa = resposta.cabecalho("Content-Range")
        if not faixa or "/" not in faixa:
            return None
        total = faixa.rsplit("/", 1)[-1].strip()
        return int(total) if total.isdigit() else None

    # ------------------------------------------------------------------
    # Leitura
    # ------------------------------------------------------------------
    def selecionar(
        self,
        tabela: str,
        *,
        colunas: str | Sequence[str] = "*",
        filtros: Mapping[str, Any] | None = None,
        ordem: str | Sequence[str] | None = None,
        limite: int | None = None,
        deslocamento: int | None = None,
        contar: bool = False,
    ) -> list[dict[str, Any]] | tuple[list[dict[str, Any]], int | None]:
        if not isinstance(colunas, str):
            colunas = ",".join(colunas)
        params: dict[str, Any] = {"select": colunas}
        if filtros:
            for coluna, valor in filtros.items():
                chave, expressao = _param_filtro(coluna, valor)
                params[chave] = expressao
        if ordem:
            params["order"] = ordem if isinstance(ordem, str) else ",".join(ordem)
        if limite is not None:
            params["limit"] = limite
        if deslocamento:
            params["offset"] = deslocamento

        cabecalhos = {"Prefer": "count=exact"} if contar else None
        resposta = self._requisitar(
            "GET", tabela, params=params, cabecalhos=cabecalhos
        )
        if resposta.status >= 300:
            raise self._erro(resposta)
        dados = resposta.json() or []
        if contar:
            return dados, self._prefer(resposta)
        return dados

    def selecionar_tudo(
        self,
        tabela: str,
        *,
        colunas: str | Sequence[str] = "*",
        filtros: Mapping[str, Any] | None = None,
        ordem: str | Sequence[str] | None = None,
        pagina: int = PAGINA_PADRAO,
    ) -> Iterator[dict[str, Any]]:
        """Itera todas as linhas, contornando o limite de linhas do PostgREST."""
        deslocamento = 0
        while True:
            lote = self.selecionar(
                tabela,
                colunas=colunas,
                filtros=filtros,
                ordem=ordem,
                limite=pagina,
                deslocamento=deslocamento,
            )
            assert isinstance(lote, list)
            yield from lote
            if len(lote) < pagina:
                break
            deslocamento += pagina

    # ------------------------------------------------------------------
    # Escrita
    # ------------------------------------------------------------------
    def inserir(
        self,
        tabela: str,
        registros: Mapping[str, Any] | Sequence[Mapping[str, Any]],
        *,
        retornar: bool = True,
        upsert: bool = False,
        conflito: str | None = None,
    ) -> list[dict[str, Any]]:
        prefer = ["return=representation" if retornar else "return=minimal"]
        if upsert:
            prefer.append("resolution=merge-duplicates")
        params = {"on_conflict": conflito} if conflito else None
        resposta = self._requisitar(
            "POST",
            tabela,
            params=params,
            corpo=registros,
            cabecalhos={"Prefer": ",".join(prefer)},
        )
        if resposta.status >= 300:
            raise self._erro(resposta)
        return resposta.json() or []

    def atualizar(
        self,
        tabela: str,
        valores: Mapping[str, Any],
        filtros: Mapping[str, Any],
        *,
        retornar: bool = True,
    ) -> list[dict[str, Any]]:
        if not filtros:
            raise ValueError("Atualização sem filtro é proibida.")
        prefer = "return=representation" if retornar else "return=minimal"
        params = {c: _param_filtro(c, v)[1] for c, v in filtros.items()}
        resposta = self._requisitar(
            "PATCH",
            tabela,
            params=params,
            corpo=valores,
            cabecalhos={"Prefer": prefer},
        )
        if resposta.status >= 300:
            raise self._erro(resposta)
        return resposta.json() or []

    def remover(self, tabela: str, filtros: Mapping[str, Any]) -> int | None:
        if not filtros:
            raise ValueError("Remoção sem filtro é proibida.")
        params = {c: _param_filtro(c, v)[1] for c, v in filtros.items()}
        resposta = self._requisitar(
            "DELETE",
            tabela,
            params=params,
            cabecalhos={"Prefer": "count=exact,return=minimal"},
        )
        if resposta.status >= 300:
            raise self._erro(resposta)
        return self._prefer(resposta)

    def rpc(
        self,
        funcao: str,
        payload: Mapping[str, Any] | None = None,
        *,
        timeout: float | None = None,
    ) -> Any:
        resposta = self._requisitar(
            "POST",
            f"rpc/{funcao}",
            corpo=dict(payload or {}),
            cabecalhos={"Prefer": "return=representation"},
            timeout=timeout,
        )
        if resposta.status >= 300:
            raise self._erro(resposta)
        return resposta.json()
