"""Orquestração do fluxo de atualização (estado consultável pelo front-end).

Estados: ``ocioso`` → ``verificando`` → ``atualizado`` | ``disponivel`` →
``baixando`` → ``pronto`` → ``instalando``; ``erro`` em qualquer falha.

O download roda numa *thread* (sem tocar no SQLite); o front consulta
:meth:`ServicoAtualizacao.status` periodicamente para exibir o progresso.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from pathlib import Path
from typing import Optional

from gestao_estoque import config
from gestao_estoque.atualizacao import instalador
from gestao_estoque.atualizacao import versao as v
from gestao_estoque.atualizacao.canal import ErroAtualizacao, Manifesto, baixar, ler_manifesto
from gestao_estoque.repositories import config_repo


class ServicoAtualizacao:
    def __init__(self, versao_local: str = config.APP_VERSAO):
        self.versao_local = versao_local
        self._trava = threading.Lock()
        self._estado = "ocioso"
        self._mensagem = ""
        self._manifesto: Optional[Manifesto] = None
        self._baixado = 0
        self._total: Optional[int] = None
        self._pacote: Optional[Path] = None
        self._thread: Optional[threading.Thread] = None
        self._cancelar = False

    # ------------------------------------------------------------------
    # Configuração (canal e verificação automática)
    # ------------------------------------------------------------------
    @staticmethod
    def origem(conn: Optional[sqlite3.Connection]) -> str:
        """Canal efetivo: variável de ambiente > configuração salva > padrão."""
        env = os.environ.get("ESTOQUE_ATUALIZACAO_URL")
        if env:
            return env
        if conn is not None:
            salvo = config_repo.obter(conn, config.CHAVE_ATUALIZACAO_URL)
            if salvo:
                return salvo
        return config.ATUALIZACAO_URL_PADRAO

    @staticmethod
    def verificar_ao_iniciar(conn: Optional[sqlite3.Connection]) -> bool:
        if conn is None:
            return True
        return config_repo.obter(conn, config.CHAVE_ATUALIZACAO_AUTO, "1") != "0"

    @staticmethod
    def configurar(conn: sqlite3.Connection, origem: Optional[str] = None,
                   verificar_ao_iniciar: Optional[bool] = None) -> None:
        if origem is not None:
            config_repo.definir(conn, config.CHAVE_ATUALIZACAO_URL, origem.strip())
        if verificar_ao_iniciar is not None:
            config_repo.definir(conn, config.CHAVE_ATUALIZACAO_AUTO,
                                "1" if verificar_ao_iniciar else "0")
        conn.commit()

    # ------------------------------------------------------------------
    def status(self) -> dict:
        with self._trava:
            m = self._manifesto
            falha = self._falha_anterior()
            return {
                "estado": self._estado,
                "mensagem": self._mensagem,
                "versao_local": self.versao_local,
                "versao_remota": m.versao if m else None,
                "notas": m.notas if m else "",
                "publicado_em": m.publicado_em if m else "",
                "obrigatoria": bool(m and m.obrigatoria_para(self.versao_local)),
                "baixado": self._baixado,
                "total": self._total,
                "progresso": (self._baixado / self._total) if self._total else None,
                "instalavel": instalador.executando_empacotado(),
                "falha_anterior": falha,
            }

    def _falha_anterior(self) -> Optional[str]:
        """Se uma atualização anterior foi revertida, informa a versão."""
        pendente = instalador.arquivo_pendente()
        if not pendente.exists():
            return None
        try:
            alvo = json.loads(pendente.read_text(encoding="utf-8")).get("versao")
            if alvo and v.eh_mais_nova(alvo, self.versao_local):
                return alvo
        except (OSError, ValueError, v.VersaoInvalida):
            return None
        return None

    def _definir(self, estado: str, mensagem: str = "") -> None:
        with self._trava:
            self._estado = estado
            self._mensagem = mensagem

    # ------------------------------------------------------------------
    def verificar(self, origem: str, em_background: bool = False) -> dict:
        """Lê o manifesto e informa se há versão mais nova."""
        if self._estado in ("verificando", "baixando", "instalando"):
            return self.status()
        self._definir("verificando", "Verificando atualizações…")
        if em_background:
            t = threading.Thread(target=self._executar_verificacao,
                                 args=(origem,), daemon=True)
            t.start()
            return self.status()
        self._executar_verificacao(origem)
        return self.status()

    def _executar_verificacao(self, origem: str) -> None:
        try:
            manifesto = ler_manifesto(origem)
        except ErroAtualizacao as e:
            self._definir("erro", str(e))
            return
        with self._trava:
            self._manifesto = manifesto
            self._baixado, self._total, self._pacote = 0, None, None
        if v.eh_mais_nova(manifesto.versao, self.versao_local):
            self._definir("disponivel", f"Nova versão {manifesto.versao} disponível.")
        else:
            self._definir("atualizado", "Você já está usando a versão mais recente.")

    def baixar(self) -> dict:
        """Inicia o download em segundo plano (consultar :meth:`status`)."""
        manifesto = None
        with self._trava:
            if self._estado == "baixando":
                pass
            elif self._manifesto is None or self._estado not in ("disponivel", "erro"):
                self._mensagem = "Verifique se há atualização antes de baixar."
            elif not v.eh_mais_nova(self._manifesto.versao, self.versao_local):
                self._mensagem = "Você já está usando a versão mais recente."
            else:
                self._estado, self._mensagem = "baixando", "Baixando atualização…"
                self._baixado, self._total, self._cancelar = 0, None, False
                manifesto = self._manifesto
        if manifesto is not None:
            self._thread = threading.Thread(target=self._executar_download,
                                            args=(manifesto,), daemon=True)
            self._thread.start()
        return self.status()

    def _executar_download(self, manifesto: Manifesto) -> None:
        destino = instalador.dir_atualizacoes() / "pacotes" / f"GestaoEstoque-{manifesto.versao}.zip"

        def progresso(baixado: int, total: Optional[int]) -> None:
            with self._trava:
                self._baixado, self._total = baixado, total

        try:
            pacote = baixar(manifesto.url, destino, manifesto.sha256, progresso,
                            cancelado=lambda: self._cancelar)
        except ErroAtualizacao as e:
            self._definir("erro", str(e))
            return
        with self._trava:
            self._pacote = pacote
        self._definir("pronto", "Atualização baixada e verificada. Pronta para instalar.")

    def cancelar(self) -> None:
        self._cancelar = True

    def aguardar_download(self, timeout: Optional[float] = None) -> None:
        if self._thread is not None:
            self._thread.join(timeout)

    # ------------------------------------------------------------------
    def preparar_instalacao(self, conn: Optional[sqlite3.Connection]) -> Path:
        """Backup do banco + extração + script. Devolve o script a executar."""
        from gestao_estoque.services import backup_service

        with self._trava:
            if self._estado != "pronto" or self._pacote is None or self._manifesto is None:
                raise ErroAtualizacao("Nenhuma atualização pronta para instalar.")
            pacote, versao = self._pacote, self._manifesto.versao
        if not instalador.executando_empacotado():
            raise ErroAtualizacao(
                "A instalação automática só funciona no executável (GestaoEstoque.exe). "
                "Em modo desenvolvimento, atualize pelo Git.")
        backup = backup_service.criar_backup(conn) if conn is not None else None
        script = instalador.preparar(versao, pacote, backup)
        self._definir("instalando", "Instalando… o aplicativo será reiniciado.")
        return script
