"""Ponto de entrada do aplicativo desktop (PySide6).

Inicializa o banco, garante carga inicial dos dados a partir da planilha e
lança a janela principal. O banco de dados é armazenado em diretório
persistente do usuário (ver ``app.config``).
"""
import sys
from PySide6.QtWidgets import QApplication, QMessageBox

from app import config
from app.database.connection import connect
from app.services import bootstrap
from app.ui import tema
from app.ui.contexto import Contexto
from app.ui.main_window import MainWindow


def main() -> None:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setApplicationName(config.APP_TITULO)
    app.setApplicationVersion(config.APP_VERSAO)
    app.setStyleSheet(tema.QSS)

    try:
        conn = connect()
        conn = bootstrap.inicializar_aplicacao(conn)
    except Exception as e:
        QMessageBox.critical(None, "Erro ao inicializar",
                             f"Não foi possível inicializar o aplicativo:\n\n{e}")
        sys.exit(1)

    ctx = Contexto(conn=conn)
    janela = MainWindow(ctx)
    janela.show()

    try:
        app.exec()
    finally:
        conn.close()


if __name__ == "__main__":
    main()
