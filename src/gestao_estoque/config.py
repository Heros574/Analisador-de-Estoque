"""Configuração central do aplicativo (caminhos persistentes e constantes).

O banco de dados e os backups são guardados em um diretório persistente do
usuário (por padrão ``%LOCALAPPDATA%\\EstoqueDesktop`` no Windows), de forma
que atualizar ou reinstalar o executável NÃO apague os dados locais.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "EstoqueDesktop"
APP_TITULO = "Gestão de Estoque"
APP_VERSAO = "1.0.0"

# ---------------------------------------------------------------------------
# Diretório de dados persistente
# ---------------------------------------------------------------------------


def _data_dir() -> Path:
    """Retorna o diretório persistente de dados do aplicativo.

    Pode ser sobrescrito pela variável de ambiente ``ESTOQUE_DATA_DIR``
    (útil para testes automatizados e execução portátil).
    """
    override = os.environ.get("ESTOQUE_DATA_DIR")
    if override:
        p = Path(override)
    elif sys.platform.startswith("win"):
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        p = Path(base) / APP_NAME
    elif sys.platform == "darwin":
        p = Path.home() / "Library" / "Application Support" / APP_NAME
    else:
        p = Path(os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share"))) / APP_NAME
    p.mkdir(parents=True, exist_ok=True)
    return p


DATA_DIR: Path = _data_dir()
DB_PATH: Path = Path(os.environ.get("ESTOQUE_DB_PATH") or (DATA_DIR / "estoque.db"))
BACKUP_DIR: Path = DATA_DIR / "backups"
LOG_DIR: Path = DATA_DIR / "logs"
EXPORT_DIR: Path = DATA_DIR / "exportacoes"

for _d in (BACKUP_DIR, LOG_DIR, EXPORT_DIR):
    _d.mkdir(parents=True, exist_ok=True)

# Arquivos Excel usados para semear o banco na primeira execução, em ordem de
# preferência. Fonte única de verdade: o bootstrap, os testes e o empacotador
# (estoque.spec) usam sempre esta lista — manter o nome do golden aqui evita que
# a carga inicial e a suíte de testes apontem para arquivos diferentes.
EXCEL_PADRAO_NOMES = [
    "PLANILHA ATUALIZADA - COM ENTRADA DE PRODUTOS MANUAL _Original.xlsm",
]

# Abas esperadas na planilha de importação.
ABAS_ESPERADAS = {
    "entrada": ["Entrada de Produtos"],
    "controle": ["Controle de Reposição"],
    "norma": ["Norma para Transferência"],
    "giro": ["Giro"],
    "carteira": ["Carteira"],
    "plan1": ["Plan1"],
}

# Chave (tabela ``config``) com a data/hora de emissão do último extrato do
# ERP importado — o "vintage" dos dados atuais (ver ``import_service``).
CHAVE_VINTAGE = "vintage_dados"

# ---------------------------------------------------------------------------
# Atualização automática do aplicativo (ver ``gestao_estoque.atualizacao``)
# ---------------------------------------------------------------------------
# Canal padrão: manifesto anexado à última release do GitHub. Pode ser trocado
# na tela "Sobre/Atualizações" (ex.: pasta de rede ``\\servidor\estoque\manifest.json``)
# ou pela variável de ambiente ``ESTOQUE_ATUALIZACAO_URL``.
ATUALIZACAO_URL_PADRAO = (
    "https://github.com/Heros574/Analisador-de-Estoque/releases/latest/download/manifest.json"
)
CHAVE_ATUALIZACAO_URL = "atualizacao_url"
CHAVE_ATUALIZACAO_AUTO = "atualizacao_verificar_ao_iniciar"

# Fatores e constantes de negócio extraídos da planilha.
DIAS_MES = 30          # "Estoque / dia" = Venda média/mês / 30 (coluna Giro!D)
CAP_POSICAO_MULT = 3   # Capacidade total/Posição (P) = Capacidade + Norma * 3
USO_POSICAO_PALLET = 4 # Capacidade total/Posição/Pallet (Q) = 4 (valor fixo da planilha)
LIMITE_ABC_A = 0.50    # Acumulado < 50%  -> Classe A
LIMITE_ABC_B = 0.80    # Acumulado < 80%  -> Classe B (resto -> C)

# ---------------------------------------------------------------------------
# Capacidade física operacional do armazém (paletes)
# ---------------------------------------------------------------------------
# Valores informados pela operação. NÃO são derivados da planilha: representam
# a capacidade física real do armazém, distinta da "capacidade das posições"
# calculada (Controle!P = Capacidade + Norma * 3, em unidades de cada produto).
CAPACIDADE_PISO_PALLETS = 90       # piso (chão)
CAPACIDADE_GONDOLAS_PALLETS = 558  # gôndolas
CAPACIDADE_FISICA_PALLETS = CAPACIDADE_PISO_PALLETS + CAPACIDADE_GONDOLAS_PALLETS  # 648
