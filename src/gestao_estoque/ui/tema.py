"""Tema visual do aplicativo (paleta de cores e folha de estilo QSS).

Mantém um visual sóbrio e consistente em todas as telas: barra lateral escura,
área de conteúdo clara e cartões brancos com destaque nas métricas.
"""
from __future__ import annotations

# --- Paleta ---------------------------------------------------------------
AZUL_ESCURO = "#1F3B57"
AZUL_ESCURO_2 = "#162B3F"
AZUL = "#2E86DE"
AZUL_CLARO = "#E8F1FB"
CINZA_FUNDO = "#F4F6F9"
CINZA_BORDA = "#D9E0E8"
CINZA_TEXTO = "#33434F"
CINZA_SUAVE = "#6B7A88"
BRANCO = "#FFFFFF"
VERDE = "#27AE60"
VERDE_CLARO = "#E8F7EE"
LARANJA = "#E67E22"
LARANJA_CLARO = "#FDF1E4"
VERMELHO = "#E74C3C"
VERMELHO_CLARO = "#FCEBE9"
ROXO = "#8E44AD"

FONTE = "Segoe UI"

QSS = f"""
* {{
    font-family: "{FONTE}", "Calibri", sans-serif;
    font-size: 10pt;
    color: {CINZA_TEXTO};
}}

QMainWindow, QWidget#PaginaFundo {{
    background: {CINZA_FUNDO};
}}

/* ---------- Barra lateral ---------- */
QFrame#BarraLateral {{
    background: {AZUL_ESCURO};
    border: none;
}}
QLabel#Logotipo {{
    color: {BRANCO};
    font-size: 15pt;
    font-weight: 700;
    padding: 18px 18px 6px 18px;
}}
QLabel#SubtituloApp {{
    color: #9FB6CB;
    font-size: 8.5pt;
    padding: 0 18px 14px 18px;
}}
QPushButton#MenuBotao {{
    color: #D6E1EC;
    background: transparent;
    border: none;
    border-left: 3px solid transparent;
    text-align: left;
    padding: 10px 16px;
    font-size: 10pt;
}}
QPushButton#MenuBotao:hover {{
    background: {AZUL_ESCURO_2};
    color: {BRANCO};
}}
QPushButton#MenuBotao:checked {{
    background: {AZUL_ESCURO_2};
    color: {BRANCO};
    border-left: 3px solid {AZUL};
    font-weight: 600;
}}

/* ---------- Barra superior ---------- */
QFrame#BarraTopo {{
    background: {BRANCO};
    border-bottom: 1px solid {CINZA_BORDA};
}}
QLabel#TituloPagina {{
    font-size: 15pt;
    font-weight: 700;
    color: {AZUL_ESCURO};
}}
QLabel#SubtituloPagina {{
    color: {CINZA_SUAVE};
    font-size: 9pt;
}}
QLabel#InfoConexao {{
    color: {CINZA_SUAVE};
    font-size: 8.5pt;
}}

/* ---------- Cartões ---------- */
QFrame#Cartao {{
    background: {BRANCO};
    border: 1px solid {CINZA_BORDA};
    border-radius: 8px;
}}
QLabel#TituloCartao {{
    font-size: 11pt;
    font-weight: 700;
    color: {AZUL_ESCURO};
}}
QLabel#SubtituloCartao {{
    color: {CINZA_SUAVE};
    font-size: 8.5pt;
}}
QLabel#IndicadorTitulo {{
    color: {CINZA_SUAVE};
    font-size: 8.5pt;
    font-weight: 600;
    text-transform: uppercase;
}}
QLabel#IndicadorValor {{
    font-size: 22pt;
    font-weight: 800;
}}
QLabel#IndicadorSub {{
    color: {CINZA_SUAVE};
    font-size: 8pt;
}}

/* ---------- Botões ---------- */
QPushButton {{
    background: {BRANCO};
    border: 1px solid {CINZA_BORDA};
    border-radius: 6px;
    padding: 7px 14px;
    color: {CINZA_TEXTO};
}}
QPushButton:hover {{
    background: {AZUL_CLARO};
    border-color: {AZUL};
}}
QPushButton:disabled {{
    color: #A9B4BF;
    background: #F0F2F5;
}}
QPushButton#Primario {{
    background: {AZUL};
    border: 1px solid {AZUL};
    color: {BRANCO};
    font-weight: 600;
}}
QPushButton#Primario:hover {{
    background: #2472BF;
}}
QPushButton#Perigo {{
    background: {BRANCO};
    border: 1px solid {VERMELHO};
    color: {VERMELHO};
}}
QPushButton#Perigo:hover {{
    background: {VERMELHO_CLARO};
}}

/* ---------- Entradas ---------- */
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit {{
    background: {BRANCO};
    border: 1px solid {CINZA_BORDA};
    border-radius: 6px;
    padding: 6px 8px;
    min-height: 18px;
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
    border-color: {AZUL};
}}
QComboBox::drop-down {{ border: none; width: 22px; }}

/* ---------- Tabelas ---------- */
QTableView, QTableWidget {{
    background: {BRANCO};
    border: 1px solid {CINZA_BORDA};
    border-radius: 6px;
    gridline-color: #EDF1F5;
    selection-background-color: {AZUL_CLARO};
    selection-color: {CINZA_TEXTO};
    alternate-background-color: #FAFBFD;
}}
QHeaderView::section {{
    background: #EEF3F8;
    color: {AZUL_ESCURO};
    padding: 7px 8px;
    border: none;
    border-right: 1px solid {CINZA_BORDA};
    border-bottom: 1px solid {CINZA_BORDA};
    font-weight: 600;
}}
QTableCornerButton::section {{ background: #EEF3F8; border: none; }}

/* ---------- Diversos ---------- */
QTabWidget::pane {{ border: 1px solid {CINZA_BORDA}; border-radius: 6px; background: {BRANCO}; }}
QTabBar::tab {{
    background: #E7ECF2; border: 1px solid {CINZA_BORDA}; border-bottom: none;
    padding: 7px 16px; border-top-left-radius: 6px; border-top-right-radius: 6px;
    margin-right: 2px; color: {CINZA_SUAVE};
}}
QTabBar::tab:selected {{ background: {BRANCO}; color: {AZUL_ESCURO}; font-weight: 600; }}

QScrollBar:vertical {{ background: transparent; width: 11px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #C4CED9; border-radius: 5px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #A9B6C3; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 11px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #C4CED9; border-radius: 5px; min-width: 30px; }}

QStatusBar {{ background: {BRANCO}; border-top: 1px solid {CINZA_BORDA}; color: {CINZA_SUAVE}; }}
QGroupBox {{
    border: 1px solid {CINZA_BORDA}; border-radius: 8px; background: {BRANCO};
    margin-top: 14px; padding: 12px; font-weight: 600; color: {AZUL_ESCURO};
}}
QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 4px; }}
QProgressBar {{
    border: 1px solid {CINZA_BORDA}; border-radius: 6px; background: {BRANCO};
    text-align: center; height: 18px;
}}
QProgressBar::chunk {{ background: {AZUL}; border-radius: 5px; }}

QToolTip {{
    background: {AZUL_ESCURO}; color: {BRANCO};
    border: 1px solid {AZUL_ESCURO_2}; border-radius: 6px;
    padding: 8px 10px; font-size: 9pt;
}}
"""
