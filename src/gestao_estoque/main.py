"""Ponto de entrada do aplicativo desktop (PySide6 + React via QtWebEngine).

Inicializa o banco, garante carga inicial dos dados a partir da planilha,
confirma eventual atualização recém-aplicada e lança a janela principal.
Use ``--ui-classica`` (ou ``ESTOQUE_UI_CLASSICA=1``) para abrir a interface
de widgets PySide6 original.
"""
import os
import sys

# Evita tela preta do QtWebEngine/Chromium em GPUs/drivers Windows que falham
# ao criar o contexto compartilhado GLES3/DirectComposition ("Failed to create
# shared context for virtualization"), mantendo o compositor do Qt em Direct3D11
# para que a janela continue fluida.
os.environ.setdefault("QSG_RHI_BACKEND", "d3d11")
os.environ.setdefault(
    "QTWEBENGINE_CHROMIUM_FLAGS",
    "--disable-gpu --disable-gpu-compositing --disable-smooth-scrolling "
    "--disable-software-rasterizer --num-raster-threads=4 "
    "--disable-extensions --disable-background-networking --log-level=3",
)

from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from gestao_estoque import config  # noqa: E402
from gestao_estoque.atualizacao import instalador  # noqa: E402
from gestao_estoque.database.connection import connect  # noqa: E402
from gestao_estoque.services import bootstrap  # noqa: E402
from gestao_estoque.ui import tema  # noqa: E402
from gestao_estoque.ui.contexto import Contexto  # noqa: E402


def _usar_ui_classica(argv: list[str]) -> bool:
    if "--ui-classica" in argv:
        return True
    if os.environ.get("ESTOQUE_UI_CLASSICA", "").strip() in ("1", "true", "sim"):
        return True
    return False


def main() -> None:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setApplicationName(config.APP_TITULO)
    app.setApplicationVersion(config.APP_VERSAO)
    app.setStyleSheet(tema.QSS)

    try:
        conn = connect()
        conn = bootstrap.inicializar_aplicacao(conn)
        instalador.confirmar_inicializacao(config.APP_VERSAO)
    except Exception as e:
        QMessageBox.critical(None, "Erro ao inicializar",
                             f"Não foi possível inicializar o aplicativo:\n\n{e}")
        sys.exit(1)

    ctx = Contexto(conn=conn)
    if _usar_ui_classica(sys.argv):
        from gestao_estoque.ui.main_window import MainWindow
        janela = MainWindow(ctx)
    else:
        from gestao_estoque.ui.janela_web import JanelaWeb, localizar_index_web
        if localizar_index_web() is not None or os.environ.get("ESTOQUE_DEV_URL"):
            janela = JanelaWeb(ctx)
        else:
            from gestao_estoque.ui.main_window import MainWindow
            janela = MainWindow(ctx)
    janela.show()

    try:
        app.exec()
    finally:
        conn.close()


if __name__ == "__main__":
    main()
