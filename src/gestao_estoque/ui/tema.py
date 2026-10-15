"""Tema visual do aplicativo (paleta de cores e folha de estilo QSS).

A identidade visual segue o logotipo da empresa: tons de **laranja/âmbar** sobre
fundo branco. Mantém um visual sóbrio e consistente em todas as telas: barra
lateral escura em marrom-carvão, área de conteúdo clara em tom quente e cartões
brancos com destaque nas métricas.
"""
from __future__ import annotations

# --- Identidade da marca (extraída do logotipo: laranja/âmbar sobre branco) ---
MARCA = "#ED9420"           # laranja principal da marca
MARCA_ESCURA = "#C8781A"    # variação escura (hover/ênfase)
MARCA_AMBAR = "#F2BD2E"     # âmbar/amarelo de apoio
MARCA_CLARA = "#FDF2E2"     # tom claro de fundo (faixas, seleção)
MARCA_CLARA_2 = "#F7E3C4"   # tom claro intermediário (bordas/realce)
MARCA_QUEIMADA = "#D97B2B"  # laranja intermediário para séries/categorias

# --- Superfícies neutras (tons quentes, harmônicos com a marca) ---------------
GRAFITE = "#2B2521"         # barra lateral (marrom-carvão)
GRAFITE_2 = "#3B322B"       # estado ativo/hover da barra lateral
CINZA_FUNDO = "#F7F4EF"     # fundo da área de conteúdo
CINZA_BORDA = "#E8E0D4"     # bordas e divisores
CINZA_TEXTO = "#3A342E"     # texto principal
CINZA_SUAVE = "#8C8377"     # texto secundário
BRANCO = "#FFFFFF"

# --- Cores semânticas (alertas, status e gráficos) ---------------------------
VERDE = "#2E9E6B"
VERDE_CLARO = "#E7F6EE"
AMBAR = "#E0901F"
AMBAR_CLARO = "#FBF0DC"
VERMELHO = "#D64541"
VERMELHO_CLARO = "#FBEAE8"
INFO = "#5B7A93"
INFO_CLARO = "#EBF1F5"

# Cores por gravidade de alerta (usadas nos cards de inconsistência).
COR_GRAVIDADE = {
    "critico": VERMELHO,
    "aviso": AMBAR,
    "info": INFO,
    "positivo": VERDE,
}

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
    background: {GRAFITE};
    border: none;
}}
QFrame#LogoFundo {{
    background: {BRANCO};
    border-radius: 10px;
}}
QLabel#Logotipo {{
    color: {BRANCO};
    font-size: 15pt;
    font-weight: 700;
    padding: 8px 18px 2px 18px;
}}
QLabel#SubtituloApp {{
    color: #C7BCAE;
    font-size: 8.5pt;
    padding: 0 18px 14px 18px;
}}
QPushButton#MenuBotao {{
    color: #DED5C8;
    background: transparent;
    border: none;
    border-left: 3px solid transparent;
    text-align: left;
    padding: 10px 16px;
    font-size: 10pt;
}}
QPushButton#MenuBotao:hover {{
    background: {GRAFITE_2};
    color: {BRANCO};
}}
QPushButton#MenuBotao:checked {{
    background: {GRAFITE_2};
    color: {BRANCO};
    border-left: 3px solid {MARCA};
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
    color: {GRAFITE};
}}
QLabel#SubtituloPagina {{
    color: {CINZA_SUAVE};
    font-size: 9pt;
}}
QLabel#InfoConexao {{
    color: {CINZA_SUAVE};
    font-size: 8.5pt;
}}
QPushButton#BotaoBarra {{
    background: {MARCA_CLARA};
    border: 1px solid {MARCA_CLARA_2};
    border-radius: 8px;
    color: {MARCA_ESCURA};
    font-size: 15pt;
    font-weight: 700;
    padding: 0;
}}
QPushButton#BotaoBarra:hover {{
    background: {MARCA};
    border-color: {MARCA};
    color: {BRANCO};
}}

/* ---------- Cartões ---------- */
QFrame#Cartao {{
    background: {BRANCO};
    border: 1px solid {CINZA_BORDA};
    border-radius: 8px;
}}
/* KPI clicável: realce claro de hover e foco de teclado (acessibilidade). */
QFrame#Cartao[clicavel="true"]:hover {{
    border: 1px solid {MARCA};
    background: {MARCA_CLARA};
}}
QFrame#Cartao[clicavel="true"]:focus {{
    border: 2px solid {MARCA_ESCURA};
}}
QLabel#TituloCartao {{
    font-size: 11pt;
    font-weight: 700;
    color: {GRAFITE};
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
QLabel#IndicadorUnidade {{
    color: {CINZA_SUAVE};
    font-size: 10pt;
    font-weight: 600;
    padding-bottom: 4px;
}}
QLabel#IndicadorSub {{
    color: {CINZA_SUAVE};
    font-size: 8pt;
}}

/* ---------- Faixa de última atualização ---------- */
QFrame#FaixaAtualizacao {{
    background: {MARCA_CLARA};
    border: 1px solid {MARCA_CLARA_2};
    border-radius: 8px;
}}
QFrame#FaixaAcento {{
    background: {MARCA};
    border-radius: 2px;
}}
QLabel#FaixaRotulo {{
    color: {MARCA_ESCURA};
    font-size: 8pt;
    font-weight: 700;
    text-transform: uppercase;
}}
QLabel#FaixaValor {{
    color: {CINZA_TEXTO};
    font-size: 10.5pt;
    font-weight: 700;
}}
QLabel#FaixaDetalhe {{
    color: {CINZA_SUAVE};
    font-size: 8.5pt;
}}

/* ---------- Inconsistências e alertas ---------- */
QLabel#GrupoAlerta {{
    font-size: 9pt;
    font-weight: 700;
    text-transform: uppercase;
    padding: 2px 0;
}}
QLabel#GrupoAlerta[gravidade="critico"] {{ color: {VERMELHO}; }}
QLabel#GrupoAlerta[gravidade="aviso"] {{ color: {AMBAR}; }}
QLabel#GrupoAlerta[gravidade="info"] {{ color: {INFO}; }}
QLabel#GrupoAlerta[gravidade="positivo"] {{ color: {VERDE}; }}

QFrame#AlertaItem {{
    background: {BRANCO};
    border: 1px solid {CINZA_BORDA};
    border-left: 4px solid {CINZA_BORDA};
    border-radius: 6px;
}}
QFrame#AlertaItem:hover {{
    background: {MARCA_CLARA};
}}
QFrame#AlertaItem[gravidade="critico"] {{ border-left: 4px solid {VERMELHO}; }}
QFrame#AlertaItem[gravidade="aviso"] {{ border-left: 4px solid {AMBAR}; }}
QFrame#AlertaItem[gravidade="info"] {{ border-left: 4px solid {INFO}; }}
QFrame#AlertaItem[gravidade="positivo"] {{ border-left: 4px solid {VERDE}; }}

QFrame#AlertaItem[clicavel="true"] {{ cursor: pointer; }}

QLabel#AlertaBadge {{
    color: {BRANCO};
    font-size: 10pt;
    font-weight: 800;
    border-radius: 11px;
    background: {CINZA_SUAVE};
}}
QLabel#AlertaBadge[gravidade="critico"] {{ background: {VERMELHO}; }}
QLabel#AlertaBadge[gravidade="aviso"] {{ background: {AMBAR}; }}
QLabel#AlertaBadge[gravidade="info"] {{ background: {INFO}; }}
QLabel#AlertaBadge[gravidade="positivo"] {{ background: {VERDE}; }}

QLabel#AlertaTitulo {{
    font-size: 9.5pt;
    font-weight: 700;
    color: {CINZA_TEXTO};
}}
QLabel#AlertaDescricao {{
    color: {CINZA_SUAVE};
    font-size: 8.5pt;
}}
QLabel#AlertaQtd {{
    font-size: 17pt;
    font-weight: 800;
}}
QLabel#AlertaUnidade {{
    color: {CINZA_SUAVE};
    font-size: 8pt;
}}
QLabel#AlertaVazio {{
    color: {VERDE};
    font-size: 9.5pt;
    font-weight: 600;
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
    background: {MARCA_CLARA};
    border-color: {MARCA};
}}
QPushButton:disabled {{
    color: #B3ABA0;
    background: #F1EEE9;
}}
QPushButton#Primario {{
    background: {MARCA};
    border: 1px solid {MARCA};
    color: {BRANCO};
    font-weight: 600;
}}
QPushButton#Primario:hover {{
    background: {MARCA_ESCURA};
    border-color: {MARCA_ESCURA};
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
    border-color: {MARCA};
}}
QComboBox::drop-down {{ border: none; width: 22px; }}

/* ---------- Tabelas ---------- */
QTableView, QTableWidget {{
    background: {BRANCO};
    border: 1px solid {CINZA_BORDA};
    border-radius: 6px;
    gridline-color: #F0EBE4;
    selection-background-color: {MARCA_CLARA};
    selection-color: {CINZA_TEXTO};
    alternate-background-color: #FBF9F6;
}}
QHeaderView::section {{
    background: #F1ECE4;
    color: {GRAFITE};
    padding: 7px 8px;
    border: none;
    border-right: 1px solid {CINZA_BORDA};
    border-bottom: 1px solid {CINZA_BORDA};
    font-weight: 600;
}}
QTableCornerButton::section {{ background: #F1ECE4; border: none; }}

/* ---------- Diversos ---------- */
QTabWidget::pane {{ border: 1px solid {CINZA_BORDA}; border-radius: 6px; background: {BRANCO}; }}
QTabBar::tab {{
    background: #EDE6DB; border: 1px solid {CINZA_BORDA}; border-bottom: none;
    padding: 7px 16px; border-top-left-radius: 6px; border-top-right-radius: 6px;
    margin-right: 2px; color: {CINZA_SUAVE};
}}
QTabBar::tab:selected {{ background: {BRANCO}; color: {GRAFITE}; font-weight: 600; }}

QScrollBar:vertical {{ background: transparent; width: 11px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #CFC6B8; border-radius: 5px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #B8AC9B; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 11px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #CFC6B8; border-radius: 5px; min-width: 30px; }}

QStatusBar {{ background: {BRANCO}; border-top: 1px solid {CINZA_BORDA}; color: {CINZA_SUAVE}; }}
QGroupBox {{
    border: 1px solid {CINZA_BORDA}; border-radius: 8px; background: {BRANCO};
    margin-top: 14px; padding: 12px; font-weight: 600; color: {GRAFITE};
}}
QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 4px; }}
QProgressBar {{
    border: 1px solid {CINZA_BORDA}; border-radius: 6px; background: {BRANCO};
    text-align: center; height: 18px;
}}
QProgressBar::chunk {{ background: {MARCA}; border-radius: 5px; }}

QToolTip {{
    background: {GRAFITE}; color: {BRANCO};
    border: 1px solid {GRAFITE_2}; border-radius: 6px;
    padding: 8px 10px; font-size: 9pt;
}}
"""
