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
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import QObject, Slot
from PySide6.QtWidgets import QApplication, QFileDialog, QWidget

from gestao_estoque import config
from gestao_estoque.api.fachada import ErroFachada, Fachada
from gestao_estoque.atualizacao import instalador


class PonteWeb(QObject):
    """Objeto registrado no ``QWebChannel`` sob o nome ``ponte``."""

    # Métodos da Fachada expostos diretamente ao JavaScript.
    _METODOS_FACHADA = {
        "info_sistema",
        "definir_criterio_abc",
        "painel",
        "ocupacao_galpao",
        "detalhe_indicador",
        "candidatos_compra_manual",
        "salvar_compra_manual",
        "confirmar_selecao_origem_compra",
        "remover_compra_sugerida",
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
        "vendas_por_grupo",
        "vendas_por_linha",
        "obter_ranking_vendas_categorias",
        "ranking_vendas_categorias",
    }

    def __init__(self, fachada: Fachada, janela: Optional[QWidget] = None,
                 ao_encerrar: Optional[Callable[[], None]] = None):
        super().__init__(janela)
        self.fachada = fachada
        self.janela = janela
        self._ao_encerrar = ao_encerrar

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
        return json.dumps(resposta, ensure_ascii=False)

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
