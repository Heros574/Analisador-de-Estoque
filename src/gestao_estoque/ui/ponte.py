"""Ponte QWebChannel entre o front-end React e a :class:`Fachada` Python.

Expõe um único objeto ``ponte`` no JavaScript com o slot ``chamar(metodo, argsJson)``
que retorna uma string JSON ``{"ok": true, "dados": ...}`` ou
``{"ok": false, "erro": "..."}``. Também oferece os diálogos nativos de arquivo
(abrir planilha, salvar exportação) e abertura de pastas no Explorer.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import QObject, QTimer, Signal, Slot
from PySide6.QtWidgets import QApplication, QFileDialog, QWidget

from gestao_estoque import config
from gestao_estoque.api.fachada import ErroFachada, Fachada
from gestao_estoque.atualizacao import instalador


class PonteWeb(QObject):
    """Objeto registrado no ``QWebChannel`` sob o nome ``ponte``."""

    # Métodos da Fachada expostos diretamente ao JavaScript.
    _METODOS_FACHADA = {
        "info_sistema",
        "recarregar_dados",
        "definir_criterio_abc",
        "painel",
        "ocupacao_galpao",
        "detalhe_indicador",
        "candidatos_compra_manual",
        "salvar_compra_manual",
        "confirmar_selecao_origem_compra",
        "remover_compra_sugerida",
        "confirmar_compra_sugerida",
        "cancelar_compra_confirmada",
        "categoria_abc",
        "listar_produtos",
        "campos_produto",
        "obter_produto",
        "salvar_produto",
        "excluir_produto",
        "estrategias_importacao",
        "tipos_importacao",
        "analisar_importacao",
        "aplicar_importacao",
        "historico_importacoes",
        "apagar_importacoes",
        "reposicao",
        "normas",
        "obter_norma",
        "salvar_norma",
        "posicoes",
        "giro",
        "exportar",
        "exportar_tabela_detalhe",
        "listar_backups",
        "criar_backup",
        "status_atualizacao",
        "verificar_atualizacao",
        "baixar_atualizacao",
        "cancelar_atualizacao",
        "configurar_atualizacao",
        "obter_configuracao_visual",
        "configurar_arredondamento_visual",
        "vendas_por_grupo",
        "vendas_por_linha",
        "obter_ranking_vendas_categorias",
        "ranking_vendas_categorias",
    }

    # Métodos que abrem diálogos nativos ou encerram o app (devem rodar na main thread do Qt).
    _METODOS_MAIN_THREAD = {
        "escolher_arquivo_importacao",
        "exportar_com_dialogo",
        "exportar_tabela_com_dialogo",
        "abrir_pasta_backups",
        "abrir_pasta_dados",
        "instalar_atualizacao",
    }

    # Métodos que alteram estado compartilhado da fachada (serializados via lock).
    _METODOS_MUTACAO = {
        "recarregar_dados",
        "definir_criterio_abc",
        "salvar_compra_manual",
        "confirmar_selecao_origem_compra",
        "remover_compra_sugerida",
        "confirmar_compra_sugerida",
        "cancelar_compra_confirmada",
        "salvar_produto",
        "excluir_produto",
        "analisar_importacao",
        "aplicar_importacao",
        "apagar_importacoes",
        "salvar_norma",
        "configurar_arredondamento_visual",
    }

    respostaPronta = Signal(str, str)

    def __init__(self, fachada: Fachada, janela: Optional[QWidget] = None,
                 ao_encerrar: Optional[Callable[[], None]] = None):
        super().__init__(janela)
        self.fachada = fachada
        self.janela = janela
        self._ao_encerrar = ao_encerrar
        self._pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="ponte-web")
        self._lock = threading.RLock()

    def despachar(self, metodo: str, kwargs: Optional[dict] = None) -> dict:
        """Executa ``metodo`` e devolve ``{"ok": bool, ...}`` (testável sem JS)."""
        kwargs = kwargs or {}
        try:
            if metodo == "escolher_arquivo_importacao":
                dados = self._escolher_arquivo_importacao()
            elif metodo == "exportar_com_dialogo":
                dados = self._exportar_com_dialogo(str(kwargs.get("tipo") or ""))
            elif metodo == "exportar_tabela_com_dialogo":
                dados = self._exportar_tabela_com_dialogo(
                    str(kwargs.get("titulo") or "Detalhamento"),
                    list(kwargs.get("cabecalhos") or []),
                    list(kwargs.get("linhas") or []),
                )
            elif metodo == "rop_analise":
                dados = self.fachada.rop_analise(**kwargs)
            elif metodo == "consumo_analise":
                dados = self.fachada.consumo_analise(**kwargs)
            elif metodo == "abrir_pasta_backups":
                dados = self._abrir_pasta(config.BACKUP_DIR)
            elif metodo == "abrir_pasta_dados":
                dados = self._abrir_pasta(config.DATA_DIR)
            elif metodo == "instalar_atualizacao":
                dados = self._instalar_atualizacao()
            elif metodo in self._METODOS_FACHADA:
                fn = getattr(self.fachada, metodo)
                dados = fn(**kwargs)
            else:
                return {"ok": False, "erro": f"Método desconhecido: {metodo}"}
            return {"ok": True, "dados": dados}
        except ErroFachada as e:
            return {"ok": False, "erro": str(e)}
        except Exception as e:  # pragma: no cover - proteção de fronteira
            return {"ok": False, "erro": f"Erro interno: {e}"}

    @Slot(str, str, result=str)
    def chamar(self, metodo: str, args_json: str = "{}") -> str:
        try:
            kwargs = json.loads(args_json) if args_json else {}
            if not isinstance(kwargs, dict):
                kwargs = {}
        except ValueError:
            return json.dumps({"ok": False, "erro": "Argumentos JSON inválidos."})
        resposta = self.despachar(metodo, kwargs)
        return json.dumps(resposta, ensure_ascii=False, separators=(",", ":"))

    @Slot(str, str, str)
    def chamarAsync(self, req_id: str, metodo: str, args_json: str = "{}") -> None:
        """Executa ``metodo`` sem travar a interface (thread worker quando seguro)."""
        try:
            kwargs = json.loads(args_json) if args_json else {}
            if not isinstance(kwargs, dict):
                kwargs = {}
        except ValueError:
            self.respostaPronta.emit(
                req_id, json.dumps({"ok": False, "erro": "Argumentos JSON inválidos."})
            )
            return

        # Diálogos nativos do Qt e conexões SQLite sem DadosOperacionais ficam na main thread
        # (via QTimer.singleShot(0) para devolver o controle ao event loop imediatamente).
        usar_main_thread = (
            metodo in self._METODOS_MAIN_THREAD
            or (self.fachada._dados is None and self.fachada.conn is not None)
        )
        if usar_main_thread:
            def _exec_main() -> None:
                resp = self.despachar(metodo, kwargs)
                self.respostaPronta.emit(req_id, json.dumps(resp, ensure_ascii=False, separators=(",", ":")))
            QTimer.singleShot(0, _exec_main)
            return

        def _exec_worker() -> None:
            if metodo in self._METODOS_MUTACAO:
                with self._lock:
                    resp = self.despachar(metodo, kwargs)
            else:
                resp = self.despachar(metodo, kwargs)
            self.respostaPronta.emit(req_id, json.dumps(resp, ensure_ascii=False, separators=(",", ":")))

        self._pool.submit(_exec_worker)

    # ------------------------------------------------------------------
    # Integrações nativas (diálogos do sistema operacional e atualização)
    # ------------------------------------------------------------------
    def _escolher_arquivo_importacao(self) -> dict:
        caminho, _ = QFileDialog.getOpenFileName(
            self.janela, "Selecionar arquivo de importação", "",
            "Arquivos suportados (*.xlsx *.xlsm *.xls *.csv);;"
            "Planilhas Excel (*.xlsx *.xlsm);;Sankhya (*.xls *.csv)")
        return {"caminho": caminho or None}

    def _exportar_com_dialogo(self, tipo: str) -> dict:
        sugestao = self.fachada.nome_exportacao(tipo)
        padrao = str(config.EXPORT_DIR / sugestao)
        caminho, _ = QFileDialog.getSaveFileName(
            self.janela, "Exportar relatório", padrao,
            "Excel (*.xlsx);;CSV (*.csv)")
        if not caminho:
            return {"cancelado": True, "caminho": None, "linhas": 0}
        res = self.fachada.exportar(tipo, caminho)
        res["cancelado"] = False
        return res

    def _exportar_tabela_com_dialogo(self, titulo: str, cabecalhos: list, linhas: list) -> dict:
        import re
        nome_limpo = re.sub(r'[\\/*?:"<>|]+', "-", titulo or "Detalhamento").strip()
        sugestao = f"{nome_limpo}.xlsx".replace(" ", "_")
        padrao = str(config.EXPORT_DIR / sugestao)
        caminho, _ = QFileDialog.getSaveFileName(
            self.janela, "Exportar detalhamento", padrao,
            "Excel (*.xlsx);;CSV (*.csv)")
        if not caminho:
            return {"cancelado": True, "caminho": None, "linhas": 0}
        res = self.fachada.exportar_tabela_detalhe(titulo, cabecalhos, linhas, caminho)
        res["cancelado"] = False
        return res

    @staticmethod
    def _abrir_pasta(pasta: Path) -> dict:
        pasta = Path(pasta)
        pasta.mkdir(parents=True, exist_ok=True)
        try:
            if sys.platform.startswith("win"):
                os.startfile(pasta)  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(pasta)])  # noqa: S603
            else:
                subprocess.Popen(["xdg-open", str(pasta)])  # noqa: S603
        except OSError:
            pass
        return {"caminho": str(pasta)}

    def _instalar_atualizacao(self) -> dict:
        script = self.fachada.preparar_instalacao_atualizacao()
        instalador.executar_script(script)
        if self._ao_encerrar:
            self._ao_encerrar()
        else:
            app = QApplication.instance()
            if app is not None:
                app.quit()
        return {"iniciado": True, "script": str(script)}
