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
# Versão canônica (fonte única): src/gestao_estoque/versao.py.
from gestao_estoque.versao import VERSAO as APP_VERSAO

# ---------------------------------------------------------------------------
# Ambiente do Qt (equivalentes ao antigo INICIAR_WINDOWS.bat)
# ---------------------------------------------------------------------------
# Precisa ser aplicado ANTES de importar PySide6/QtWebEngine. Usa ANGLE/D3D11
# no Windows para aceleração de GPU sem o bug de tela preta do OpenGL nativo.
# Defina ``ESTOQUE_SEM_GPU=1`` caso um driver legado precise de fallback em CPU.
def _flags_chromium(sem_gpu: bool | None = None) -> str:
    if sem_gpu is None:
        sem_gpu = os.environ.get("ESTOQUE_SEM_GPU", "").strip().lower() in ("1", "true", "sim")
    flags_gpu = (
        "--disable-gpu --disable-gpu-compositing --disable-software-rasterizer"
        if sem_gpu
        else "--use-gl=angle --use-angle=d3d11 --enable-gpu-rasterization"
    )
    return (
        f"{flags_gpu} --num-raster-threads=4 "
        "--disable-extensions --disable-background-networking --log-level=3"
    )


AMBIENTE_QT = {
    "PYTHONUTF8": "1",
    "QSG_RHI_BACKEND": "d3d11",
    "QTWEBENGINE_CHROMIUM_FLAGS": _flags_chromium(),
}


def aplicar_ambiente_qt() -> None:
    """Aplica os flags do Qt sem sobrescrever valores já definidos no ambiente."""
    valores = {
        **AMBIENTE_QT,
        "QTWEBENGINE_CHROMIUM_FLAGS": _flags_chromium(),
    }
    for chave, valor in valores.items():
        os.environ.setdefault(chave, valor)


aplicar_ambiente_qt()

# ---------------------------------------------------------------------------
# Arquivo .env (opcional)
# ---------------------------------------------------------------------------
# Procurado, nesta ordem: ``ESTOQUE_ENV_FILE`` (caminho explícito); ao lado do
# executável (PyInstaller); raiz do repositório (desenvolvimento). Variáveis já
# definidas no ambiente do sistema NUNCA são sobrescritas pelo .env — isso
# garante que a suíte de testes (que define ESTOQUE_DATA_DIR/ESTOQUE_DB_PATH
# antes de importar este módulo) continue isolada do banco real.


def _candidatos_env() -> list[Path]:
    explicito = os.environ.get("ESTOQUE_ENV_FILE")
    if explicito:
        return [Path(explicito)]
    if getattr(sys, "frozen", False):
        return [Path(sys.executable).resolve().parent / ".env"]
    return [Path(__file__).resolve().parents[2] / ".env"]


def _ler_env_simples(caminho: Path) -> None:
    """Leitor mínimo de .env (usado só se o python-dotenv não estiver instalado)."""
    for linha in caminho.read_text(encoding="utf-8-sig").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        chave, _, valor = linha.partition("=")
        chave = chave.strip().removeprefix("export ").strip()
        valor = valor.strip()
        if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in "\"'":
            valor = valor[1:-1]
        if chave and chave not in os.environ:
            os.environ[chave] = valor


def carregar_env() -> Path | None:
    """Carrega o primeiro .env encontrado. Retorna o caminho usado (ou None)."""
    for caminho in _candidatos_env():
        if not caminho.is_file():
            continue
        try:
            from dotenv import load_dotenv
        except ImportError:
            _ler_env_simples(caminho)
        else:
            load_dotenv(caminho, override=False, encoding="utf-8")
        return caminho
    return None


ENV_FILE: Path | None = carregar_env()

# ---------------------------------------------------------------------------
# Supabase (fonte oficial de dados operacionais) — chave publicável, segura.
# Os valores padrão garantem que o executável funcione mesmo sem .env.
# ---------------------------------------------------------------------------
SUPABASE_URL = os.environ.get(
    "SUPABASE_URL", "https://amhqvmnqtdcdrxgcijzt.supabase.co")
SUPABASE_PUBLISHABLE_KEY = os.environ.get(
    "SUPABASE_PUBLISHABLE_KEY", "sb_publishable_j0zJq0cZ3yUSitvQD4qqMA_ejfPPyza")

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

# Bases operacionais 2026 (faturamento e cadastro oficial de produtos).
FATURAMENTO_2026_NOME = "Faturamento 2026.xlsx"
CADASTRO_PRODUTOS_2026_NOME = "Cadastro Produtos.xlsx"
CURVA_ABC_2026_NOME = "Curva A.B.C.xlsx"

# ---------------------------------------------------------------------------
# Localização das planilhas de amostra (``data/samples``)
# ---------------------------------------------------------------------------
# As planilhas foram reorganizadas em subpastas (13/11/2026). O resolvedor
# procura o arquivo pelo nome na raiz e, se preciso, em qualquer subpasta, de
# modo que app, scripts e suíte não dependam do layout físico do diretório.
_MEIPASS = getattr(sys, "_MEIPASS", None)
SAMPLES_DIR: Path = (
    Path(_MEIPASS) / "data" / "samples"
    if _MEIPASS
    else Path(__file__).resolve().parents[2] / "data" / "samples"
)


def localizar_amostra(nome: str) -> Path | None:
    """Retorna o caminho de uma planilha de amostra, ou ``None`` se ausente.

    Aceita tanto o layout plano antigo (``data/samples/<nome>``) quanto o
    layout em subpastas (``data/samples/<pasta>/<nome>``).
    """
    if not nome:
        return None
    direto = SAMPLES_DIR / nome
    if direto.is_file():
        return direto
    if not SAMPLES_DIR.is_dir():
        return None
    for caminho in sorted(SAMPLES_DIR.rglob(nome)):
        if caminho.is_file():
            return caminho
    return None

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

# Critério ativo para a Curva ABC operacional ("volume" ou "valor").
# O padrão operacional para transferência é "volume".
CHAVE_CRITERIO_ABC = "criterio_abc"
CRITERIO_ABC_PADRAO = "volume"
CRITERIOS_ABC_VALIDOS = ("volume", "valor")

# Lista de códigos SKU manualmente incluídos/excluídos pelo usuário em "Compra recomendada"
# e histórico de compras sugeridas já confirmadas (concluídas).
CHAVE_SKUS_COMPRA_MANUAL = "skus_compra_manual"
CHAVE_SKUS_COMPRA_EXCLUIDOS = "skus_compra_excluidos"
CHAVE_COMPRAS_CONFIRMADAS = "compras_confirmadas"
ARQUIVO_SKUS_COMPRA_MANUAL: Path = DATA_DIR / "skus_compra_manual.json"
ARQUIVO_SKUS_COMPRA_EXCLUIDOS: Path = DATA_DIR / "skus_compra_excluidos.json"
ARQUIVO_COMPRAS_CONFIRMADAS: Path = DATA_DIR / "compras_confirmadas.json"
ARQUIVO_CONFIG_VISUAL: Path = DATA_DIR / "config_visual.json"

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

# Fatores e constantes de negócio extraídos da planilha original (legado).
DIAS_MES = 30          # "Estoque / dia" = Venda média/mês / 30 (coluna Giro!D)
CAP_POSICAO_MULT = 3   # Capacidade total/Posição (P) = Capacidade + Norma * 3
USO_POSICAO_PALLET = 4 # Capacidade total/Posição/Pallet (Q) = 4 (valor fixo da planilha)
LIMITE_ABC_A = 0.50    # Legado: Acumulado < 50%  -> Classe A
LIMITE_ABC_B = 0.80    # Legado: Acumulado < 80%  -> Classe B (resto -> C)

# ---------------------------------------------------------------------------
# Regras operacionais 2026 (Demanda oficial, ABC, Estoque de Segurança, ROP)
# ---------------------------------------------------------------------------
ANO_OPERACIONAL = 2026
PERIODO_ESTATISTICO_INICIO = "2026-08-01"
PERIODO_ESTATISTICO_FIM = "2026-10-31"
DIAS_TRIMESTRE_2026 = 92       # Agosto (31) + Setembro (30) + Outubro (31) = 92 dias
MESES_TRIMESTRE_2026 = 3

# Limites aprovados da Curva ABC 2026 (aplicados independentemente em Volume e Valor)
LIMITE_ABC_2026_A = 0.80       # Classe A: até 80% do acumulado
LIMITE_ABC_2026_B = 0.95       # Classe B: até 95% do acumulado (restante: Classe C)

# Parâmetros estatísticos de reposição (Fábrica no RJ -> CD em MG)
LEAD_TIME_DIAS = 3.0           # Lead time operacional confirmado: L = 3 dias
PERIODO_REVISAO_DIAS = 7.0     # Ciclo operacional de reposição/cobertura alvo: R = 7 dias
NIVEL_SERVICO_PADRAO = 0.95    # Nível de serviço de 95%
Z_PADRAO_95 = 1.645            # Fator z para 95% de nível de serviço

# Critérios de demanda intermitente / concentrada (Syntetos-Boylan ADI > 1.32 ou >= 80% dias sem venda)
LIMIAR_ADI_INTERMITENTE = 1.32
LIMIAR_PCT_SEM_VENDA_CONCENTRADA = 0.80

# ---------------------------------------------------------------------------
# Capacidade física operacional do armazém (paletes)
# ---------------------------------------------------------------------------
# Valores informados pela operação. NÃO são derivados da planilha: representam
# a capacidade física real do armazém, distinta da "capacidade das posições"
# calculada (Controle!P = Capacidade + Norma * 3, em unidades de cada produto).
CAPACIDADE_PISO_PALLETS = 90       # piso (chão)
CAPACIDADE_GONDOLAS_PALLETS = 558  # gôndolas
CAPACIDADE_FISICA_PALLETS = CAPACIDADE_PISO_PALLETS + CAPACIDADE_GONDOLAS_PALLETS  # 648
